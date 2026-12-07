# CM-018: Gewählter Videostil C

Stand: 07.12.2026. **Zur Prüfung**, lokal bereitgestellt auf `task/CM-018-kinetic-style`, aufgebaut auf CM-017 / [PR #9](https://github.com/AnsArbi006/clipmac/pull/9). Kein Merge. Dieses Dokument hält den freigegebenen Stil und die technischen Prüfbelege und offenen Grenzen fest.

## Auftrag und Geltungsbereich

Der Betreiber hat die lokale Vorschau C ausgewählt: große bewegte Einzelwörter, weiß/grüne Betonung, etwas strafferer Pausenschnitt und kurze Kameraimpulse. Die Wahl autorisiert diesen Standard für neue Render. Die integrierte Verarbeitung und das Produktionsdeployment wurden danach gesondert geprüft; siehe Verifikation unten.

Bereits fertige oder veröffentlichte Videos behalten ihre Dateien und Metadaten. Kein automatisches Requeue, kein erneuter Upload und keine Migration alter Renderfassungen. Zum Zeitpunkt der lesenden Vorprüfung wartete ein fertiger Clip; auch dieser behält seinen bisherigen Stil. Vorschauen und Videos bleiben lokal und gehören nicht in Git.

Der Betrieb bleibt nur Papaplatte, höchstens zehn lokale YouTube-Uploads je Berliner Kalendertag und höchstens drei pro Stunde. Kids bleibt deaktiviert. Die Freigabe des Stils ändert weder Konten noch Tageszählung, Zielbindung, Facecam-Prüfung oder Behandlung unklarer Uploads.

Bei der späteren Betriebsprüfung am 07.12.2026 waren zehn von zehn Tagesplätzen verbraucht. Diesen Verbrauch beim Deployment behalten; keine zusätzliche Veröffentlichung für einen Stiltest freigeben. Der nächste Berliner Kalendertag eröffnet regulär ein neues Budget, unter Beibehaltung der übrigen Sperren und Stundenregeln.

## Technischer Aufbau

| Bereich | Vorgabe für CM-018 | Code und Nachweis |
| --- | --- | --- |
| Untertitel | Version 3, einzelne Wörter, Impact, Ausgangsgröße 116, Anker `(520, 850)` bei 1080×1920 | `clipmac/captions.py`, `caption-layout.json`, `result.json` |
| Animation | Kurze Bewegung, Größenimpuls und Rotation; weiß/grüne Betonung durch feste Regeln | ASS-Ereignisse und Grenzen je Wort; keine selbst trainierte Betonungserkennung |
| Kamera | Layoutversion 5, optionale Impulse mit maximal 6,5 Prozent zusätzlichem Zoom | `clipmac/layout.py`, `render.camera_punch_ins`, `render.camera_zoom_max` |
| Häufigkeit | Maximal 20 Impulse, mindestens 2,4 Sekunden Abstand | `clipmac.media.caption_punch_ins()` auf betonten Wörtern der geschnittenen Zeitachse |
| Pausenschnitt | `silence_min_seconds`: 0,8 → 0,6 Sekunden; `silence_padding_seconds`: 0,15 unverändert | `clipmac.state.DEFAULTS`, `clipmac.media.cut_silence()` und gespeicherte Schnittparameter |
| Ausgabeverhältnis | Weiterhin 1080×1920; bei freigegebenem Split 640 Pixel Kamera und 1280 Pixel Inhalt | Vorhandene Layout- und Facecam-Prüfungen bleiben gültig |

Impact und Arial Bold sind lokale Systemschrift-Abhängigkeiten; keine Schriftdateien werden mitgeliefert oder automatisch heruntergeladen. Fehlt Impact, muss der neue Untertitelschritt mit einer verständlichen Fehlermeldung abbrechen, statt still eine abweichende Gestaltung zu rendern. Lange Wörter und der maximale Animationsausschlag müssen innerhalb des sicheren Textbereichs bleiben.

Die Kameraimpulse verändern nur den bereits gewählten Kameraausschnitt. Der Hauptinhalt und der reine Portraitmodus bleiben ohne diesen Effekt. Überlappende Impulse dürfen sich nicht zu stärkerem Zoom addieren. Zeiten stammen aus dem geschnittenen Gesamtvideo; beim Aufteilen in Szenen müssen sie auf die jeweilige Szene bezogen werden, ohne Untertitel oder Audio zu verschieben. Nicht verwendbare optionale Impulsdaten deaktivieren den Effekt und verlängern das Video nicht.

## Gemeinsame Zeitachse und Grenzen

`media.process()` behält diese Reihenfolge:

1. Nachgewiesene Stille in Bild und Ton gemeinsam kürzen.
2. Das bereits geschnittene Video transkribieren und Wortzeiten erzeugen.
3. Untertitel und Betonungsinformationen aus diesen Wortzeiten schreiben.
4. Facecam-Layout, optionale Kameraimpulse und Untertitel auf demselben Video rendern.

Eine Lücke zwischen ASR-Wörtern ist kein ausreichender Stillebeleg. Keine zusätzlichen Schnitte aus solchen Lücken vornehmen. Die Änderung ist keine semantische Montage, Sprechererkennung oder automatische Bewertung lustiger Momente. Musik und Hintergrundgeräusche können Stilleschnitt verhindern; falsche Worterkennung bleibt möglich. Die geänderten Schwellen und Effekte belegen keine Verbesserung der Reichweite.

Ergebnisversionen und tatsächlich angewendete Parameter festhalten: `caption_version`, `caption_style`, `render.layout_version`, Impulszeiten, maximaler Kamera-Zoom sowie Stillegrenze, Pegel und Randabstand. Alte Ergebnisse behalten ihre ursprünglichen Versionsangaben.

## Sichere Übernahme in die lokale Installation

Das Deployment wurde am 07.12.2026 um 18:10 Uhr durchgeführt; diese Schritte bleiben der Wiederholungs- und Rückwegplan. Produktionsort ist `~/Library/Application Support/ClipMac`; die Entwicklung unter `~/Projects/clipmac-studio` darf keinen zweiten Live-Worker starten.

1. Aktuellen Automatikstatus, laufende Aufträge und Bestand fertiger/veröffentlichter Clips erfassen. Keine Zugangsdaten protokollieren.
2. Automatik über die bestehende lokale Oberfläche pausieren. `Engine.pause()` wartet nicht synchron: `active=false`, `stage="Pausiert"` und keine `downloading`-/`editing`-/`uploading`-Jobs abwarten. Wartende und fertige Jobs behalten.
3. Server geordnet beenden und Ende des Listeners prüfen. Code, Einstellungen und SQLite konsistent lokal sichern; keine Produktionsdaten in das Entwicklungsrepository kopieren.
4. Nur freigegebene Code-Dateien übernehmen. In den produktiven Einstellungen gezielt `silence_min_seconds=0.6` setzen: Der gespeicherte alte Wert 0,8 würde sonst den neuen Default überschreiben. Andere Regeln nicht nebenbei ändern.
5. Aus dem Produktionsordner neu starten. Der Start bleibt zunächst pausiert. Bestehende Dateien, Zustände, Quittungen und Tagesverbrauch vergleichen; Limit zehn, Paketgröße drei und 60 Minuten Abstand bestätigen.
6. Nach erfolgreicher Prüfung den vorherigen Automatikstatus wiederherstellen. Eine neue Fassung und eine echte Veröffentlichung getrennt nachweisen, sofern sie im beauftragten Betrieb entstehen.

Bei einem Neustart setzt `Store.recover()` nur unterbrochene Downloads/Render auf `queued` und unklare Uploads auf `upload_unknown`; fertige/veröffentlichte Jobs dürfen nicht für diesen Stilwechsel zurückgesetzt werden. Deshalb vor dem Stop laufende Arbeit abschließen lassen. Der bestehende fertige Clip bekommt keine neue Stilversion allein durch Neustart.

Rückweg: auf den gesicherten CM-017-Code und den vorherigen Stillewert zurückgehen, aktuelle Datenbank und Uploadquittungen behalten. Neue oder alte fertige Dateien nicht löschen oder automatisch neu veröffentlichen. Niemals auf eine Version ohne Tageslimit zurückgehen und die Automatik unbeaufsichtigt weiterlaufen lassen.

## Verifikation und Grenzen am 07.12.2026

- 251 Tests ausgeführt, acht bestehende TikTok-Umgebungsskips, keine Fehler. Neue Prüfungen für Timingreparaturen, extreme Zeiten, fehlendes Impact trotz Fontcache, ASS-Injection und den vollständigen animierten Textbereich bestanden.
- Synthetische FFmpeg-Prüfung: 25/30/60-fps-Quellen mit acht nicht framegenauen Szenengrenzen ergeben jeweils genau 60 Bilder zu zwei Sekunden Audio. Kameraimpulse sichtbar, Hauptbild-Pixel unverändert. Ein weiterer synthetischer Test entfernt mit der neuen Schwelle eine 0,7-Sekunden-Stille zwischen zwei Tönen; A/V-Endlängen unterscheiden sich dort um weniger als einen Frame.
- Veröffentlichungsscan: 103 Dateien, keine gesperrten Laufzeitdateien oder erkannten Secrets. Kein JavaScript geändert. Review des Code-Diffs ohne blockierende Befunde; GitHub-Review/Merge stehen aus.
- Produktion nach Pause und Worker-Abschluss gesichert unter `runtime/code-backups/kinetic-c-20261207-181006`; Code übernommen, gespeicherter Stillewert 0,6, genau ein Listener, SQLite `quick_check=ok`. Die vorher aktive Automatik wurde wiederhergestellt. Job-/Ledger-Fingerprints und Hash der bereits fertigen Datei blieben unverändert. Tagesverbrauch weiterhin zehn von zehn, keine Worker-/Kanalfehler bei Abnahme.
- Vollständige lokale Verarbeitung einer vorhandenen Quelle ohne Download oder Upload: Stilleschnitt → lokales Whisper → lokale Metadaten → neuer Render. Ausgabe 1080×1920, 30 fps, 28,366667 Sekunden, Impact/kinetic-word v3, 81 Wortereignisse, Kamera640, Layoutv5 mit sechs Impulsen. Alle animierten Textgrenzen innerhalb des sicheren Bereichs; vollständige Decodierung fehlerfrei. Dateien und Belege nur unter `runtime/style-previews/2026-12-07-production-c/`, nicht im Repository.
- Bild-/Ton-Endlängen sind beim echten Beispiel nicht exakt gleich: Video 28,366667 s, Audio 28,300000 s. Bereits das geschnittene Eingabevideo hat rund 69,5 ms Differenz; der neue Layoutschritt erhält die Video-Dauer exakt und erhöht diese Differenz nicht. Die Endlängenprüfung ist kein unabhängiger Nachweis wortgenauer ASR-Ausrichtung.
- Visuelle Stichproben zeigen große Impact-Einzelwörter, Weiß/Grün und die erhaltene Drittel-Facecam. Der automatische Inhaltscrop bleibt der bestehende Pipeline-Crop. Die Stilvorschau verwendete einen manuell auf das Auto ausgerichteten Ausschnitt; diese clipbezogenen Koordinaten wurden nicht pauschal für andere Quellen übernommen. Bereits eingebrannte Quelluntertitel bleiben im automatischen Crop gegebenenfalls sichtbar. CM-018 implementiert keine OCR oder automatische Entfernung dieser Originaluntertitel.
- Der Stil gilt für neue Render. Ein bereits fertiger Clip behält noch seine vorherige Gestaltung. Keine neue Stil-C-Fassung als Teil der Abnahme veröffentlicht; das ausgeschöpfte Tageslimit wurde eingehalten. Künftige Plattformannahme und subjektive Schnittqualität sind keine Zusage dieser lokalen Prüfung.
