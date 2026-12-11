# CM-024 – Automatische Schnittprüfung vor Upload

Stand: 11.12.2026. **Status: In Arbeit, noch nicht deployt.** Branch `task/CM-024-automatic-quality`. Die vollständige reale Pipeline ist noch nicht abgenommen; hier steht kein Veröffentlichungsnachweis. Auftrag vom 10.12.2026: neue Clips automatisch auf Webcam-Zuordnung, Hauptausschnitt und Untertitel prüfen, erkennbare Probleme korrigieren, unsichere Fassungen zurückhalten. Die Qualität darf nicht zur Erfüllung einer Uploadmenge heruntergesetzt werden.

## Vertrag

- `automatic_quality` ist profilbezogen, Standard `False`. Erst nach Abnahme ist die gezielte Aktivierung für den beauftragten Twitch-Clip-Kanal vorgesehen. Bestehende Installationen erhalten durch einen Codewechsel allein keine stillschweigende Aktivierung; neue Profile bleiben zunächst deaktiviert.
- Fertige manuelle Imports sind nur mit beiden validierten Markierungen `source_kind=manual_import` und `imported_final=True` vom Twitch-Prüfpfad ausgenommen.
- Stil C bleibt: bewegte Einzelwörter, weiß/grüne Betonung und 640 Pixel Facecam über 1280 Pixel Hauptbild. **Kamera-Zoomimpulse sind im neuen Qualitätspfad ausgeschaltet**, weil der unabhängige Pixelabgleich dort statische Crops prüft. Der bisherige Renderpfad ohne `automatic_quality` wird dadurch nicht rückwirkend verändert.
- Eine Webcam ist eine Bildrolle, keine nachgewiesene Personenidentität. Gesichter im angesehenen Video dürfen nicht allein wegen ihrer Größe als Streamer-Kamera verwendet werden.
- Bei einer rechteckigen Kamera bleibt der Crop innerhalb des erkannten Panels. Eine freigestellte Kamera darf mit originalem Quellhintergrund auf das notwendige Seitenverhältnis erweitert werden; keine künstliche Unschärfefläche.
- Hauptobjekte müssen vollständig in den berechneten Ausschnitt passen. Quellcaptions und die ursprüngliche Webcam sollen nicht nochmals im unteren Bild erscheinen. Ist kein passender Ausschnitt möglich, wird gehalten.
- Nur zulässige, noch unveröffentlichte Jobs des richtigen Zielkanals dürfen in die Prüfung gelangen. Offene Problemberichte, vorhandene Uploadquittungen, Zielbindungen, Löschhistorie und Sperren bleiben wirksam. Keine gelöschten oder historischen Jobs reaktivieren und keine bestehenden Berichte automatisch schließen.

## Ablauf und Grenzen

1. Bestehender Stilleschnitt und lokale Whisper-Transkription. Wortwahrscheinlichkeiten und ASR-Segmentmesswerte werden jetzt erhalten.
2. `caption_quality.audit_transcript`: endliche/reihenfolgerichtige Zeiten, Clipgrenzen, Wiederholungen, auffällige Sprechgeschwindigkeit und vorhandene ASR-Messwerte. Fehlende Messwerte heißen unbekannt.
3. Bei Auffälligkeiten höchstens eine zweite lokale Transkription mit Whisper medium. Es wird nur eine vollständige plausible Fassung gewählt, keine vom Textmodell erfundene Wortkorrektur. Widerspruch bleibt gesperrt.
4. `quality.sample_plan` / `sample_times`: Anfang, Ende und erkannte Szenengrenzen als Pflichtproben; zusätzlich Zwei-Sekunden-Raster und Sprachabschnittsanfänge. Nur optionale Proben dürfen für das Limit von 24 ausgedünnt werden. Mehr als 24 Pflichtproben führen zum Halten. Szenengrenze und bis zu zwei Frames spätere Analyseprobe sind getrennt gespeichert, damit der Crop an der Grenze wechselt. **Diese Absicherung ist implementiert und synthetisch geprüft; die vollständige reale Pipeline-Abnahme steht aus.** Die Erkennung erfasst nicht zwingend jeden inhaltlich wichtigen Wechsel und ist keine bildgenaue semantische Prüfung jeder Videosekunde.
5. `visual_quality.analyze_frame`: getrennte lokale Fragen mit Qwen3-VL 8B nach Kamera, wesentlichem Hauptmotiv und bereits eingebrannten Dialoguntertiteln. Koordinaten und Unsicherheit werden streng geprüft; Modellantworten führen keine Werkzeuge aus. Falsche, formal gültige Modellantworten bleiben möglich.
6. `quality_framing`: deterministische Crops und zusammenhängende Timeline. Eine zu schmale Kamera-Box wird bei Bedarf in echte Quellpixel erweitert, um den vollständigen erkannten Kopf zu erhalten; keine künstlich unscharfen Flächen. Ähnliche Bildbereiche werden nur zusammengeführt, wenn auch spätere Köpfe und Hauptobjekte vollständig erhalten bleiben.
7. `choose_caption_position` prüft die tatsächlichen animierten Wortflächen zu ihren jeweiligen Einblendzeiten; bevorzugt mit gemeinsamem Anker, bei Bedarf mit möglichst wenigen sicheren Positionswechseln, ohne gleichzeitig erkannte Gesichter oder Hauptobjekte zu überdecken. Ein Wortereignis darf an einem Layoutwechsel aufgeteilt werden; Text und gesprochene Wortzeiten bleiben erhalten. Kein sicherer Platz bedeutet keine Freigabe.
8. Rendern ohne Kameraimpulse, vollständiges Decoding und `quality_pixels.inspect_pixels`: ausgewählte Quellrechtecke getrennt gegen oberes und unteres Ausgabepanel vergleichen, tatsächliche zeitabhängige Untertitelgrenzen ausmaskieren. Bei erkannten Bildproblemen gibt es höchstens einen weiteren Korrekturdurchlauf: **insgesamt maximal zwei Analyse-/Renderdurchläufe**, keine zwei zusätzlichen Retries. Nach erneutem Fehler bleibt der Job mit sichtbarer Fehlermeldung zurückgehalten; keine Endlosschleife.
9. Die Freigabe ist an Clip-ID, Prüfversion und SHA-256 der fertigen Datei gebunden. Engine, atomarer YouTube-Claim und TikTok-Übergabe prüfen diese Freigabe. Eine nachträglich veränderte Datei verliert sie.

Ein bestandener ASR-/Bildcheck beweist keine perfekte Wortgenauigkeit oder durchgehende semantische Richtigkeit. Modellkonfidenz ist kein kalibrierter Qualitätswert. Es wird kein eigenes Modell trainiert. Menschliche Problemberichte behalten Vorrang; sie werden nicht automatisch durch eine Modellantwort geschlossen.

## Warum der Pixelabgleich kein semantischer Qualitätsnachweis ist

Der experimentelle Zweibildvergleich `visual_quality.inspect_render` lieferte auf echten Quell-/Finalpaaren unzuverlässige Aussagen. Er ist **kein Freigabegate** in `quality.process_quality`. Eine formal valide Antwort desselben VLM wäre auch keine unabhängige Bestätigung seiner vorherigen Ausschnittwahl.

Stattdessen prüft `quality_pixels.inspect_pixels` mit PIL und NumPy, ob der gewählte Quellbereich tatsächlich im zugehörigen Finalpanel angekommen ist. Quellkoordinaten werden auf die verkleinerten Bilder abgebildet; die Vergleiche erfolgen auf gemeinsamen Auflösungen von 270×160 für die Kamera und 270×320 für den Inhalt. Leichte Glättung und höchstens ein Vergleichspixel Versatz tolerieren JPEG-/Skalierungsrundung. Aktive Untertitel werden anhand ihrer animierten Begrenzung maskiert. Flache Bilder, zu wenig verbleibende Fläche, ungültige Daten oder aktive Kameraimpulse erlauben keine Freigabe.

Aktuelle technische Schwellen: normalisierter RGB-MAE höchstens 0,12, Luminanz-Korrelation mindestens 0,78, Luminanz-Standardabweichung mindestens 0,025 und mindestens 60 Prozent unmaskierte Vergleichsfläche. Diese Schwellen beschreiben einen technischen Abgleich, keinen gelernten Qualitätsscore. Wenn eine falsche Facecam bereits als Quelle ausgewählt und anschließend korrekt gerendert wurde, kann der Pixelabgleich diesen semantischen Fehler nicht erkennen. Die verbleibende Abhängigkeit von der Quellbildanalyse muss bei der realen Abnahme ausdrücklich bewertet werden.

## Modelle und Betrieb

Ollama wird ausschließlich unter der festen lokalen Adresse `127.0.0.1:11435` angesprochen. Proxys und Weiterleitungen sind gesperrt. Es gibt keinen Cloud-Fallback und keinen automatischen Modelldownload während der Clipverarbeitung. Modellfehler führen zu einer Sperre.

- Bildmodell: `qwen3-vl:8b-instruct`, Q4_K_M. Beim lokalen Einrichtungsdownload geprüfter Manifestdigest: `70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb`. Der Tag selbst ist veränderlich; der Digest ist ein Einrichtungsnachweis, keine automatische Versionsfixierung.
- ASR: vorhandenes `small`; bei Bedarf `medium` im bestehenden lokalen faster-whisper-Cache. Beide werden mit CTranslate2 auf CPU/int8 ausgeführt.
- Neue Modellgewichte und Clip-/Prüfbilder gehören nicht ins öffentliche Repository. Der beauftragte Mac hat 24 GB RAM; eine gemessene Mindesthardware oder Leistung auf anderen Macs liegt nicht vor.
- Inferenzaufrufe und Versuche sind begrenzt. Zwischen den Arbeitsschritten gilt ein Zeitbudget von zehn Minuten; bei Überschreitung wird der Clip zurückgehalten. Laufende Bibliotheks-/HTTP-Aufrufe werden damit nicht hart abgebrochen. Der HTTP-Timeout ist ein Socket-/I/O-Timeout, keine harte gesamte Laufzeitgarantie. Zusätzliche Bildprüfung verlängert die Verarbeitung.

Nach erfolgreicher Vorbereitung sind Modellaufrufe lokale Skriptarbeit; dafür muss kein Codex-Chat weiterlaufen. Mac, Hauptdienst und lokaler Modelldienst müssen laufen. Die bisherige Start-/Anmeldepolitik wird hierdurch nicht geändert.

## Einmalige Tagesausnahme

Der Betreiber genehmigte am 10.12.2026 einmalig bis zu zwei zusätzliche erfolgreich geprüfte Clips. **Diese Genehmigung ist abgelaufen. Am 11.12.2026 gelten wieder höchstens zehn pro Berliner Kalendertag, höchstens fünf Papaplatte und fünf ohnePixel sowie höchstens drei pro Stunde.** `daily_publish_exception={"date":"2026-12-10","extra":2}` kann das effektive Budget nur an genau diesem Berliner Kalendertag erhöhen. Das Basislimit, Quittungen, Quellenquoten und Stundenbudget werden nicht zurückgesetzt. Eine abgelaufene Genehmigung wird nicht auf einen anderen Tag übertragen; ausgefallene Mengen werden nicht nachgeholt.

## Prüfung und Bereitstellung

Mock-/synthetische Tests prüfen unter anderem fehlerhafte Modellantworten, nicht verfügbare lokale Dienste, Crop-/Textüberdeckung, fehlende Konfidenz, begrenzte Wiederholungen, veränderte Dateien, Zielbindung, Problembericht-Sperren und atomare Uploadgrenzen. Diese Tests sind kein Beleg tatsächlicher Erkennungsqualität.

**Begrenzte reale Pixelprüfung vom 11.12.2026:** Auf zwei vorhandenen manuell korrigierten Clips wurden je acht Quell-/Finalpaare geprüft. Alle 16 korrekten Paare wurden akzeptiert. Für dieselben Paare wurden separat absichtlich falsche Kamera- und Hauptausschnitte vorgegeben; alle 32 Negativkontrollen wurden abgewiesen. Die Quell- und Finalextraktionen verwendeten identische Frameindizes und geprüfte PTS bei 30 fps. Alle Proben lagen außerhalb der Kameraimpulse; beim ohnePixel-/RDR2-Clip waren 7,8 / 7,9 / 8,0 Sekunden um den Ausschnittwechsel enthalten. Die positive RGB-Abweichung lag zwischen 0,00314 und 0,00514, die Korrelation bei mindestens 0,999739. Die technischen Schwellen wurden dafür nicht gelockert. Videos, Frames, Dateihashes und vollständiger Bericht bleiben private lokale Prüfartefakte außerhalb des Repositories.

Dieser Test bestätigt nur die technische Crop-Umsetzung auf diesen beiden Fassungen. Er misst weder allgemeine Webcam-Erkennung noch Untertitelgenauigkeit, Montagequalität, Durchsatz oder erfolgreiche Veröffentlichungen. Eine vollständige reale Ausführung der neuen Pipeline ist weiterhin offen. Auch die 13 synthetischen Pixeltests ersetzen diese Abnahme nicht.

Vor Aktivierung: Pflicht-Sampling in der vollständigen Pipeline ohne Upload mit echten lokalen Positiv-/Negativfällen verifizieren und Ergebnisse samt Laufzeit festhalten. Danach finale Gesamttests und Veröffentlichungsscan durchführen, laufende Arbeit sicher beenden, Code/SQLite/Konfiguration sichern und veröffentlichte Dateien sowie Quittungen unangetastet lassen. Nach kontrollierter Bereitstellung genau einen Hauptserver starten, ausschließlich das beauftragte Clip-Profil samt Globalspiegel konsistent aktivieren und die zuvor beauftragte Automatik unter den normalen Budgets wiederherstellen. Keine gelöschten/historischen Jobs zurücksetzen oder neu einplanen. Produktionsprüfung, finale Testergebnisse und Rückweg werden erst nach tatsächlicher Abnahme ergänzt.
