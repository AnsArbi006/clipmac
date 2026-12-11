# ClipMac – Übergabe für den nächsten Codex-Chat

Stand: 11.12.2026. Diese Datei beschreibt Arbeitsorte, Entscheidungen und offene Abnahmen. Aktuelle Konten, Warteschlangen und Veröffentlichungen immer live prüfen; keine Zugangsdaten hier ablegen.

## Wo anfangen?

1. [AGENTS.md](AGENTS.md) lesen und den aktuellen Nutzerauftrag gegen ältere Entscheidungen abgleichen.
2. `git status` und die Änderungen des aktiven Branches prüfen; laufende Arbeit anderer Agenten erhalten.
3. Für das Studio [docs/STUDIO.md](docs/STUDIO.md), für den Backlog [Aufgaben.md](Aufgaben.md) lesen.
4. Entwicklung mit synthetischen Daten über `python -m clipmac.dev` starten. Produktive Zustände nicht als Testdaten übernehmen.

## Projekt und Betrieb

| Bereich | Ort / Bedeutung |
| --- | --- |
| Quellcode | [AnsArbi006/clipmac](https://github.com/AnsArbi006/clipmac) |
| Aktuelle Studio-Entwicklung auf diesem Mac | `~/Projects/clipmac-studio`, Branch `task/CM-024-automatic-quality` |
| Lokale Produktion | `~/Library/Application Support/ClipMac` |
| Historischer Projektordner | `~/Documents/Codex/2026-11-17/frage-gibt-also-ich-hab-geh`; Wiederherstellungsquelle, kein zweiter Runtime-Start |
| Lokales Dashboard | `http://127.0.0.1:8768` |
| Synthetische Entwicklungsvorschau | standardmäßig `http://127.0.0.1:8769` |

GitHub verwaltet den Quellcode. Google verbindet den YouTube-Zielkanal. Ein GitHub-Login ersetzt keine Google-OAuth-Freigabe. Lokale Dateien und Zugangsdaten nicht öffentlich machen.

## Letzter ausdrücklich beauftragter Betriebsmodus

- Ab 10.12.2026: Papaplatte und ohnePixel zu gleichen Teilen, höchstens fünf je Streamer und insgesamt zehn pro Tag. Bezahlprogramme ausdrücklich verworfen. Suche seit 02.12.2026: zunächst sieben Stunden; bei leerer Warteschlange schrittweise bis maximal 30 Tage zurückgehen. Beste noch unbekannte geeignete Clips nach Aufrufen, höchstens zehn neue Aufträge je Suche.
- Neu beauftragt am 06.12.2026: **höchstens zehn Shorts pro Kalendertag in Europe/Berlin**. Innerhalb dieses Budgets bleiben höchstens drei pro Stunde bestehen. Zehn Suchergebnisse sind kein Tageslimit; mehrere Suchläufe dürfen nicht jeweils zehn neue Veröffentlichungen freigeben. Geeignete Clips werden nacheinander veröffentlicht; zehn ist eine Obergrenze, keine garantierte Menge.
- Facecam oben etwa ein Drittel, Inhalt unten zwei Drittel; unsichere Schnitte nicht ungeprüft veröffentlichen.
- Am 07.12.2026 gewählte Vorschau C für **neue** Render: bewegte Einzelwort-Untertitel, weiß/grüne Betonung und sparsame Kameraimpulse. CM-018 ist lokal bereitgestellt; vorhandene fertige und veröffentlichte Videos behalten ihre Fassung.
- Keine Telegram-Freigabe erforderlich. Bereits veröffentlichte Clips nicht duplizieren.
- Die zusätzliche Freigabe für höchstens zwei geprüfte Clips am 10.12.2026 ist abgelaufen. Am 11.12.2026 gilt das normale Budget zehn / fünf je Quelle / höchstens drei pro Stunde; keine ausgefallenen Mengen nachholen.

Diese Angaben sind ein Entscheidungsschnappschuss, keine Bestätigung des aktuellen Laufzustands. Bei Widerspruch gilt die neuere ausdrückliche Nutzeranweisung.

## Aktueller Auftrag CM-024

Status: **Zur Prüfung, lokal bereitgestellt**. [Draft-PR #16](https://github.com/AnsArbi006/clipmac/pull/16), Branch `task/CM-024-automatic-quality`, kein Merge. Auftrag vom 10.12.2026: neue Clips automatisch auf richtige Facecam, sinnvollen Hauptausschnitt und plausible Untertitel prüfen, erkennbare Probleme vor dem Upload korrigieren und unsichere Fassungen zurückhalten. [Technischer Vertrag, Befunde und Rückweg](docs/AUTOMATIC-QUALITY.md).

Implementiert und lokal bereitgestellt: Quellbildanalyse mit `qwen3-vl:8b-instruct`, strenge Geometrieprüfung, erhaltene Whisper-Wort-/Segmentkonfidenzen und höchstens eine zweite Transkription mit lokalem `medium`, höchstens zwei Analyse-/Renderdurchläufe, vollständiges Decoding und unabhängiger PIL-/NumPy-Pixelabgleich. Ähnliche Webcam-Beobachtungen werden anhand echter Panelgrenzen zu Kameraabschnitten mit gemeinsamem Crop zusammengefasst. Tatsächliche animierte Wortflächen werden zeitabhängig geprüft; falls nötig wechseln Anker mit möglichst wenigen Wechseln. Dasselbe Wortereignis darf an einem Szenenschnitt lückenlos geteilt werden, ohne Text oder ASR-Zeiten zu ändern. 640/1280-Split und animierte Stil-C-Untertitel bleiben; Kamera-Zoomimpulse sind im neuen Qualitätspfad deaktiviert. Die Freigabe ist an Clip-ID, Version und Datei-SHA-256 gebunden und wird vor YouTube-/TikTok-Übergabe erneut geprüft.

**Wichtige Grenze:** Der lokale VLM-Vergleich zweier Bilder war in realen Stichproben unzuverlässig und wird nicht als Freigabegate verwendet. Der unabhängige Pixelabgleich belegt, dass die gewählten Quellrechtecke gerendert wurden. Er belegt nicht, dass die Quellwahl semantisch richtig war. Qwen-Inferenz, Konfidenzregeln und Feedbackspeicherung sind kein eigenes Modelltraining.

**Verifizierter Teilbefund vom 11.12.2026:** Auf zwei vorhandenen manuell korrigierten Clips (Papaplatte und ohnePixel/RDR2) wurden je acht Quell-/Finalpaare mit identischem Frameindex und geprüftem PTS verglichen: 16 korrekte Paare akzeptiert, 16 absichtlich falsche Kamera-Ausschnitte und 16 falsche Hauptausschnitte abgewiesen. Kameraimpulse waren an diesen Zeitpunkten inaktiv; beim RDR2-Clip wurde der Ausschnittwechsel bei 7,8 / 7,9 / 8,0 Sekunden einbezogen. Das ist ein begrenzter technischer Test, keine allgemeine Erkennungsquote. Private Videos, Bilder und Prüfberichte bleiben außerhalb von Git.

**Realer Qualitäts-/Renderdurchlauf am 11.12.2026:** Auf einem bereits geschnittenen ohnePixel-/RDR2-Clip mit 29,933 Sekunden und zuvor lokal erzeugtem Whisper-small-Transkript wurden 17 Quellbilder analysiert, der Clip neu gerendert, vollständig decodiert und alle 17 Quell-/Finalpaare geprüft. Ein Durchlauf, 225,2 Sekunden, Ausgabe 1080×1920. Visuelle Kontrolle bestätigte die stabile Kamera, den passenden Wechsel von Detroit zu RDR und den Untertitel-Ankerwechsel. Anfang, Ende, erkannte Szenengrenzen und zusätzliche Proben werden berücksichtigt; mehr als 24 Pflichtproben führen zum Halten. Dieser Test umfasst den vollständigen Qualitäts-/Renderpfad, aber keinen neuen Download, erneute ASR oder Upload. Der alte Testclip wurde wegen der bestehenden Altersgrenze nicht veröffentlicht. Keine allgemeine Genauigkeit oder Stundenleistung aus diesem Einzeltest ableiten.

**Tests und Review:** 570 Tests, acht Umgebungsskips, keine Fehler; Veröffentlichungsscan über 144 Dateien bestanden. Der erste CI-Lauf scheiterte an fehlendem NumPy im isolierten Entwicklungs-Lockfile. Commit `aceafa5` ergänzt diese Abhängigkeit; CI auf dem nachfolgenden Commit `9b8c135` ist erfolgreich abgeschlossen. Draft-PR #16 bleibt offen, kein Merge.

**Lokale Bereitstellung:** Code `c098a0b` am 11.12.2026 um 01:40 Berlin als 21 Dateien bereitgestellt. Sicherung: `runtime/code-backups/automatic-quality-20261211-014046` in der lokalen Produktion. Danach genau ein Hauptserver, SQLite-Prüfung erfolgreich; Fingerprints veröffentlichter Jobzeilen, dauerhafter Uploadquittungen und Löschhistorie unverändert. `automatic_quality=True` nur im beauftragten Clip-Profil und seinem Globalspiegel; übrige Profile unverändert, Code-Default weiterhin `False`. Automatik um 01:42 wieder aktiviert. Automatisches TikTok-Posten bleibt unverändert deaktiviert, keine Browseraktion. Tageslimit zehn, Quellenlimits 5+5 und Stundenlimit drei bleiben erhalten. Die datierte Extra-2-Ausnahme vom 10.12.2026 wurde produktiv nicht aktiviert und ist abgelaufen.

**Nachtrag vom 11.12.2026:** Die frühe Geometrieprüfung aus `5a549ab` wurde um 01:54:10 Berlin bereitgestellt; Sicherung `runtime/code-backups/quality-early-hold-20261211-015410`. Nicht darstellbare Quellausschnitte werden bereits nach der jeweiligen Bildanalyse erkannt, statt erst nach allen Quellproben. Bis zur anschließenden Zwischenprüfung wurden null neue Produktionsuploads beobachtet. Der detaillierte Vergleich von primary und medium bei den zurückgehaltenen ASR-Fällen ergab mehrere Wortunterschiede und niedrige Konfidenzen; keine belegte Fehlblockade durch nur ein isoliertes schwaches Wort. Keine Schwellen gelockert und keine gehaltenen Jobs blind wieder eingeplant. Eine zusätzliche Präzisierung der ASR-Fehlermeldung im Entwicklungsstand sagt nur noch, dass nach dem zweiten Modell keine ausreichend verlässliche Fassung vorliegt; sie verändert kein Gate und ist noch nicht bereitgestellt.

**Ergänzung 02:08 Berlin:** `9b8c135` behebt EOF-Proben durch gerundete Dauer und prüft frisch exportierte JPEGs vor Übernahme. Backup `runtime/code-backups/quality-frame-export-20261211-020828`; Automatik nach Einzelserver-/SQLite-/Quittungsprüfung wieder aktiv. 570 Tests/acht Skips und 17/17 reale Pixelpaare mit dem neuen Export bestanden. Promptversion 2 bleibt: zwei Gesprächs-Fokusvarianten wurden wegen negativer Spielkarten-Gegenproben verworfen. Unnötig große Fokusboxen bleiben eine bekannte Ursache falscher Zurückhaltungen.

**Noch offen:** Neuer Produktionsupload unter dem Qualitätsgate einschließlich Plattformbestätigung, unabhängiges Review. Die Wiederaufnahme des Dienstes ist noch kein Veröffentlichungsnachweis. Keine gelöschten/historischen Jobs reaktivieren, keine offenen Problemberichte automatisch schließen und keine veröffentlichten Dateien oder Quittungen verändern. Rückweg: Automatik sicher pausieren, laufende Arbeiten beenden und ausschließlich gesicherten Code/Konfiguration wiederherstellen; aktuelle Datenbank, Uploadquittungen, Löschhistorie und Videos nicht durch alte Sicherungen ersetzen. Danach Einzelserver, SQLite und gültige Tagesbudgets erneut prüfen.

## Vorheriger Auftrag CM-023

Status: Zur Prüfung, lokal bereitgestellt. [Draft-PR #15](https://github.com/AnsArbi006/clipmac/pull/15). Branch `task/CM-023-mobile-observer`, auf CM-022 aufgebaut. Betreiber möchte den Veröffentlichungsstand und Zugriff vom Handy. Separate lesende Mobilansicht, Loopback-Observer und geschützter Cloudflare-Tunnel mit E-Mail-Einmalcode; kein VPN am Handy. [Sicherheitsvertrag und Betrieb](docs/MOBILE-ACCESS.md).

CM-023 um 21:05 Berlin ohne Neustart des Hauptservers bereitgestellt. 408 Tests (acht bestehende Skips), HTTP-Sperren und externe Cloudflare-Anmeldesperre geprüft. Observer und geschützter Tunnel laufen als getrennte Benutzer-LaunchAgents; die Adresse kann nach Tunnelneustart wechseln. Der Link im lokalen Desktop-Studio führt zur jeweils gespeicherten Adresse. Eine erfolgreiche E-Mail-Anmeldung auf dem echten Handy und visuelle Browserabnahme stehen noch aus; die Google-Übergabe bleibt unberührt.

Publishing am 10.12.2026 geprüft: zehn bestätigte heutige Veröffentlichungen, letzte um 03:00 Berlin. Die Automatik war nach einer abgebrochenen Upload-Kontoanmeldung seit 13:12 pausiert und wurde auf aktuellen Betreiberauftrag wieder gestartet. Das Tageslimit bleibt zehn; neues Budget frühestens 11.12. um 00:00 Berlin. Keine Zusatzveröffentlichung oder Budgetrücksetzung durch den Handy-Zugang.

## Vorheriger Auftrag CM-022

Status: Zur Prüfung, lokal bereitgestellt. [Draft-PR #14](https://github.com/AnsArbi006/clipmac/pull/14). Branch `task/CM-022-studio-analytics-layout`, auf CM-021 aufgebaut. Der Betreiber möchte sowohl Optik als auch Statistikansicht ähnlich YouTube Studio. Reine Frontendarbeit: helles Studio, große Kennzahlen-/Verlaufsfläche, Top-Videos und kompakte Kanalübersicht. Keine neuen Google-Rechte oder Produktionsregeln. [Datengrenzen und Abnahme](docs/STUDIO-ANALYTICS-LAYOUT.md).

CM-022 am 10.12.2026 um 06:07 Berlin als fünf Frontenddateien ohne Neustart bereitgestellt. 373 Tests ausgeführt, acht bestehende Skips, keine Fehler. HTTP-Auslieferung, unveränderte Jobs/Quittungen/Konfiguration und aktiver Einzelserver bestätigt. Neue visuelle Desktop-/Mobilabnahme noch offen wegen der laufenden manuellen Google-Übergabe; die frühere CM-021-Sichtprüfung ist dafür kein Nachweis.

Der manuelle Google-Schritt aus CM-021 bleibt offen: Zwei-Faktor-Anmeldung im Google-Konto, danach Analytics API im vorhandenen Projekt aktivieren. Noch keine echten Tages- oder Abo-Berichte als verifiziert ausgeben.

## Vorheriger Auftrag CM-021

Status: Zur Prüfung, [Draft-PR #13](https://github.com/AnsArbi006/clipmac/pull/13), Branch `task/CM-021-performance-dashboard`, auf CM-020 aufgebaut. Performance ist die Startseite; historische Streamer erhalten Profile mit Videobestand, Aufrufen und optionalen Analytics-Daten. Betrieb/Warteschlange bleiben getrennt. Ein privater Cache aktualisiert bekannte Videos auch nach den bisherigen 1-/2-/24h-Checkpoints weiter. Faktenvertrag und Abnahme: [PERFORMANCE-DASHBOARD.md](docs/PERFORMANCE-DASHBOARD.md).

Kanalgesamtwerte, Summe bekannter Videos und echte Analytics-Zeiträume nicht vermischen. Der aktuelle Videozahlenmodus filtert Veröffentlichungskohorten; Abos werden nur als direkt über Videos gewonnene Abos aus Analytics ausgewiesen. Fehlende Messwerte bleiben fehlend. Keine Modelle werden trainiert. Analytics nutzt eine zusätzliche ausdrücklich beauftragte Lesefreigabe in separaten Tokendateien; Uploadkonten, 5+5, Tageslimit und Zielbindungen bleiben erhalten.

CM-021 ist am 10.12.2026 um 05:36 Berlin lokal bereitgestellt. 363 Tests ausgeführt, acht bestehende Skips, keine Fehler. Desktop-/Mobilprüfung und reale Data-API-Messung erfolgreich: 225 von 226 bekannten Veröffentlichungen abrufbar, keine Testuploads. Jobs, dauerhafte Uploadquittungen, Löschhistorie und Konfiguration beim Neustart unverändert; Automatik wieder aktiv. Zusätzlicher Analytics-Lesezugang ist nach ausdrücklicher Betreiberfreigabe separat gespeichert und kanalverifiziert. Noch offen: Analytics API im vorhandenen Google-Projekt aktivieren; Google Cloud verlangt vorher Zwei-Faktor-Anmeldung des Kontos. Keine Abogewinne als live geprüft ausgeben. Details und Rückweg stehen in PERFORMANCE-DASHBOARD.md.

## Vorheriger Auftrag CM-020

Status: Zur Prüfung, Branch `task/CM-020-studio-rework`, auf CM-019 aufgebaut. Vollständiges UI-/UX-Rework mit sieben getrennten Ansichten, kanalbezogener Übersicht, sichtbaren Wartegründen, großen Videovorschauen und fokuserhaltender Galerie. Alle Uploadregeln und Kontodaten bleiben erhalten. Design und Prüffälle: [STUDIO-REWORK.md](docs/STUDIO-REWORK.md). Am 10.12.2026 um 05:19 Uhr lokal bereitgestellt. 314 Tests ausgeführt, acht bestehende TikTok-Umgebungsskips, keine Fehler; JS-Syntax und diff-check sauber. Synthetische Browserprüfung: alle sieben Ansichten bei 375 CSS-Pixeln ohne horizontalen Seitenüberlauf; Desktop bei 1600 CSS-Pixeln, Navigation, Such-/Kanalfilter, echtes lokales Testvideo, Bewertung im Dialog, Terminaufklappen, reduzierte Bewegung und sichtbare Verbindungswarnung nach Serverstopp. Eine neue OAuth-Anmeldung oder Veröffentlichung wurde damit nicht getestet.

Bereitstellung ausschließlich von sieben Frontenddateien, ohne Worker-Neustart. Sicherung: `runtime/code-backups/studio-rework-20261210-051952`. Gleicher Server-PID vor/nach Übernahme, Automatik weiterhin aktiv, 1409 Jobs, unveränderte Jobs/Quittungen/Löschhistorie sowie Konfigurations- und Kontodateien; SQLite quick_check=ok. Produktive UI zeigt den tatsächlichen Wartegrund: zehn von zehn heutigen Uploadplätzen verbraucht, drei fertige Schnitte vorhanden, nächstes geschätztes Fenster 11.12.2026 um 00:00 Berlin. Keine zusätzlichen Uploads oder Änderungen am 5+5-Modus durch diesen Auftrag. Die Codeübergabe und menschliche Designabnahme bleiben Review, kein Merge.

## Vorheriger Auftrag CM-019

Status: Zur Prüfung, Branch `task/CM-019-balanced-streamers`, auf CM-018 aufgebaut. Zusätzliche Quoten je Quelle in `streamer_daily_limits`, Sprache je Quelle in `streamer_languages`. Gesamtbudget, Stundenpakete, Kanalbindung, Facecam-Pflicht und Stil C bleiben erhalten. Fehlende geeignete Clips eines Streamers geben dessen Plätze nicht für den anderen frei. Quellenverbrauch über Löschen und Neustart erhalten, unbekannte historische Quellen konservativ behandeln. Suche erweitert getrennt pro Streamer; vorhandene Papaplatte-Queue darf ohnePixel nicht blockieren. Metadaten und Transkription für ohnePixel auf Englisch, Papaplatte weiter Deutsch.

Live-Vorprüfung am 10.12.2026: bereits zehn von zehn veröffentlicht, alle Papaplatte; zwei fertige Clips warten. Kein zusätzlicher Upload zur Umstellung und kein Budgetreset. Neue Aufteilung kann frühestens am nächsten Berliner Kalendertag greifen. Verifiziert vor Deployment: 295 synthetische/Mock-Tests, acht bestehende TikTok-Umgebungsskips, keine Fehler; JS-Syntax und unabhängiges Review bestanden. Synthetische Desktop- und schmale Ansicht bestätigen lesbare 5+5-Anzeige und bedienbares Quotenfeld. Ein bestehender allgemeiner Seitenüberlauf in schmaler Ansicht wurde nicht als vollständig behoben behauptet. Zusätzlich schützt das persistente aktuelle Ankerfensterbudget vor Uploadserien aus verspäteten Paketen; rückgestellte Paketmitglieder bleiben am nächsten Tag auswählbar. Produktiv am 10.12.2026 um 03:23 Uhr bereitgestellt, Sicherung unter `runtime/code-backups/balanced-streamers-20261210-032353`. Jobs, Quittungen, Löschhistorie und die zwei vorhandenen fertigen Dateien vor/nach Migration unverändert; SQLite quick_check=ok, genau ein Server und keine Worker-/Kanalfehler. Vorher aktive Automatik wiederhergestellt. Twitch hat beide Logins bestätigt. Die reguläre Suche fand fünf ohnePixel-Clips im Sieben-Stunden-Fenster; erster Clip ist fertig, Transkript/Metadaten Englisch, 1080x1920, kinetic-word v3, Layout v5 mit Kamera640 und geprüftem Split. Eine Stichprobe des Ausgabevideos zeigt Facecam oben und Inhalt unten. Heute weiterhin zehn verbrauchte Plätze und null verbleibend, keine Zusatzveröffentlichung; 5+5 kann frühestens am 11.12.2026 beginnen. Eine vollständige reale 5+5-Tagesfolge ist noch nicht beobachtet. Ein nichtssagender Originaltitel kann trotz Modellanweisung weiterhin einen schwachen Titel ergeben; die Quellenverteilung ist keine semantische Qualitätsbewertung.

## Vorheriger Auftrag CM-018

Status: **Zur Prüfung**, lokal bereitgestellt, Branch `task/CM-018-kinetic-style`, auf CM-017 / [PR #9](https://github.com/AnsArbi006/clipmac/pull/9) aufgebaut. Kein Merge. Der Nutzer hat die lokale Vorschau C akzeptiert; die integrierte Pipeline und das Deployment wurden anschließend separat geprüft. Vorschau- und Videodateien bleiben lokal.

Ziel: Untertitelversion 3 mit Impact, einzelnen Wörtern, Bewegung und heuristischer weiß/grüner Betonung; Layoutversion 5 mit optionalen Kameraimpulsen bis 6,5 Prozent. Maximal 20 Impulse, mindestens 2,4 Sekunden Abstand; Hauptinhalt und Portraitmodus bekommen keinen Zoom. Ablauf bleibt Stilleschnitt → Transkript mit Wortzeiten → Untertitel → Rendering auf derselben geschnittenen Zeitachse. `silence_min_seconds` wird von 0,8 auf 0,6 Sekunden gesenkt, der Randabstand von 0,15 Sekunden bleibt. Keine zusätzlichen Schnitte nur aufgrund von ASR-Wortlücken. Details und Nachweisfelder: [KINETIC-STYLE.md](docs/KINETIC-STYLE.md).

Vor Deployment die Automatik pausieren und laufende Verarbeitung abschließen lassen. Nur neue Render verwenden den Stil; vorhandene `ready`-/`published`-Jobs, Videodateien, Quittungen und Tagesverbrauch bleiben erhalten. Bei der lesenden Vorprüfung war ein Job bereits `ready`; diesen nicht zum Stilwechsel zurücksetzen. Der gespeicherte produktive Wert für `silence_min_seconds` muss beim autorisierten Deployment gezielt ebenfalls auf 0,6 gesetzt werden, sonst überschreibt der bisherige Wert 0,8 den neuen Code-Default. Tageslimit zehn, Paketgröße drei und Stundenabstand bleiben unverändert.

Die spätere Betriebsprüfung am 07.12.2026 meldete das heutige Tagesbudget mit zehn von zehn ausgeschöpft. Ein Deployment eröffnet keine neuen Plätze; eine weitere Veröffentlichung kann frühestens am nächsten Berliner Kalendertag und nur unter den übrigen Freigaberegeln erfolgen. Auch dafür keinen fertigen Clip zurücksetzen oder das Budget verändern.

**Verifiziert am 07.12.2026, 18:10 Uhr:** 251 Tests, acht bestehende TikTok-Umgebungsskips, keine Fehler; Veröffentlichungsscan über 103 Dateien sauber. Synthetische FFmpeg-Prüfungen mit 25/30/60 fps, Kamera-/Hauptbildtrennung und Stilleschnitt bestanden. Nach Pause und vollständigem Worker-Abschluss Code plus SQLite gesichert unter `runtime/code-backups/kinetic-c-20261207-181006`, neue Dateien übernommen, Stillewert auf 0,6 gesetzt, Server neu gestartet und vorherige aktive Automatik wiederhergestellt. Genau ein Listener, SQLite `quick_check=ok`, Job-/Ledger-Fingerprints und fertige Datei unverändert, Tagesstand weiter zehn von zehn, keine Worker-/Kanalfehler. Ein lokaler vollständiger Render ohne Upload bestätigt Impact/kinetic-word v3, 1080×1920, Kamera640 und Layoutv5 mit sechs Impulsen. Grenzen zu bereits eingebrannten Quelluntertiteln und A/V-Endlängen stehen in KINETIC-STYLE.md. Review/Merge und eine regulär neu veröffentlichte Stil-C-Fassung stehen noch aus; keine Reichweitenverbesserung behaupten.

## Abgeschlossene Umsetzung CM-017, Review noch offen

Status: **Zur Prüfung**, lokal implementiert und bereitgestellt. Profilbezogenes `daily_publish_limit` mit Standard zehn und dauerhafter Budgetzählung in `publication_ledger`. Ein Upload reserviert unmittelbar vor dem Start atomar einen freien Platz. Bestätigte Uploads dieses Berliner Kalendertags zählen mit; unklare Übermittlungen werden nicht vorschnell als gescheitert freigegeben. Job-Löschungen, Neustarts und Profilwechsel setzen bereits verwendete Plätze nicht zurück. Mitternacht eröffnet den nächsten Tag; ausgefallene Tage werden nicht zusätzlich nachgeholt. Stundenlimit, Facecam-Prüfung, Zielbindung und Sperre unklarer Uploads bleiben erhalten.

Geltungsbereich: YouTube-Uploads dieser lokalen ClipMac-Installation je Zielprofil. Manuelle oder andere externe YouTube-Uploads sowie der separate Windows-Worker werden nicht per API abgeglichen oder mitgezählt. Die angezeigte Zahl ist daher kein vollständiger Uploadzähler des YouTube-Kanals und keine von YouTube vorgegebene Plattformgrenze.

Die Betriebsprüfung zu Beginn des Auftrags am 06.12.2026 ergab null heutige Veröffentlichungen. Die Automatik war für die Umstellung pausiert und wurde nach Deployment wieder aktiviert; der YouTube-Zugang war bei dieser Abnahme abgelaufen oder widerrufen. Dieser Kontofehler ist von der Tagesbegrenzung getrennt; das Limit repariert keine Anmeldung. Die spätere Wiederanmeldung ist unten getrennt dokumentiert. Kids bleibt deaktiviert. Aktuellen Status nach Änderungen erneut prüfen.

Verifiziert: 231 Tests ausgeführt, acht bestehende TikTok-Umgebungstests übersprungen, keine Fehler; darunter 14 neue Tageslimit-Tests, Profilmigration und Planungsgrenzen. JS-Syntax und synthetische Desktop-/Mobilbedienung bestanden. Produktion am 07.12.2026 um 00:03 Uhr nach Sicherung `runtime/code-backups/daily-limit-20261207-000302` aktualisiert; SQLite `quick_check=ok`, ein Listener und übereinstimmende produktive Code-Dateien. Die Migration erhielt 186 bestätigte Uploaddatensätze und 78 historische Löschquittungen. Live-Status am 07.12.: Limit zehn, null verbraucht/reserviert, zehn verfügbar; Originalprofil aktiviert, Kids deaktiviert. Der separate Auth-Test bestätigt weiterhin den Anmeldefehler. Weitere Belege in [STUDIO.md](docs/STUDIO.md).

Bei Rücknahme von CM-017 die Automatik pausiert lassen, bis eine gleichwertige Tagesgrenze aktiv ist: Ältere Versionen kennen das Limit nicht. Aktuelle Datenbank und Verbrauchsquittungen behalten.

### Späterer Betriebsstand am 07.12.2026, 02:16 Uhr

Auf Betreiberauftrag wurde die bestehende Google-Verbindung für den ursprünglichen Clip-Kanal mit denselben YouTube-Rechten erneuert. Kanalidentität anschließend per API bestätigt und die durch den Anmeldevorgang pausierte Automatik ausdrücklich wieder gestartet. Ein neuer Papaplatte-Upload wurde über die YouTube-API als öffentlich, verarbeitet und erfolgreich bestätigt. Der Tagesstand war danach eins von zehn, ohne laufende Reservierung oder Uploadfehler; Kids blieb deaktiviert. Die Anmeldesperre aus der Deployment-Abnahme weiter oben ist damit für diesen Zeitpunkt behoben. Keine Aussage über dauerhafte Token-Gültigkeit; aktuellen Zugang und Tagesstand weiterhin live prüfen. Keine Code- oder Limitänderung bei dieser Wiederaufnahme.

## Warum die bisherigen Betriebsregeln wichtig sind

- iCloud hatte Code und Modelle ausgelagert; dadurch entstanden Dateizugriffs-Timeouts und Datenbankfehler. Produktion bleibt außerhalb synchronisierter Dokumente-Ordner.
- Ungültige Google-Anmeldungen und unklare Upload-Antworten hatten die Veröffentlichung angehalten. Fehler sichtbar halten; unklare Uploads zunächst anhand vorhandener YouTube-Daten abgleichen.
- Unfertige Clips durften fertige Clips nicht dauerhaft in einem Paket blockieren. Neue Studio-Änderungen müssen diese Reparaturen erhalten.
- Der Mac kann im Ruhezustand keine Clips verarbeiten. Eine Kalenderansicht macht aus einem lokalen Rechner keinen ständig verfügbaren Server.

## Aktueller Ausbau CM-014 / CM-015

CM-014 speichert YouTube-Kanäle getrennt und bindet Jobs an ihr Ziel. CM-015 ergänzt eigene aktivierbare Kanalprofile, Beschreibungsvorlagen, Zielgruppenflag, früheste Veröffentlichungszeit und Import fertiger MP4-Dateien. Mehrere aktivierte Profile werden abwechselnd durch dieselben seriellen Worker bedient. Eine ausgewählte Dashboard-Ansicht deaktiviert andere aktivierte Profile nicht. Neue Konten verwenden den vorhandenen OAuth-Client; initiale Google-Einrichtung und Googles eigene Zustimmung bleiben erforderlich.

Es gibt keine parallelen Encoder-Pipelines und keinen öffentlich erreichbaren Webdienst. Am 02.12.2026 ist zusätzlich ein Kids-Kanal verbunden, sein Profil bleibt deaktiviert. Das Black-Stories-Konto ist noch nicht erfolgreich registriert; eine OAuth-Rückkehrseite allein bestätigt die Verbindung nicht. Lemo-Opuscar wurde als Quelle bestätigt. Die Integration übernimmt fertige lokale MP4-Dateien per Dashboard oder `scripts/import_finished_video.py`; der Generator wird weder installiert noch automatisch ausgeführt. Details: [Studio](docs/STUDIO.md) und [Lemo-Übergabe](docs/LEMO-HANDOFF.md).

## Historische Verifikation CM-015 am 30.11.2026

CM-015 ist lokal integriert und am 30.11.2026 um 01:23 Uhr nach Sicherung von Code, SQLite und Einstellungen in die lokale Produktion übernommen. Der Server antwortet auf Port 8768; es existiert nur ein Listener. SQLite `quick_check` liefert `ok`, die additive Spalte `not_before` ist vorhanden. Der bestehende Kanal wurde als verbundenes, aktiviertes Profil mit Papaplatte/168 Stunden/Top10/3 je 60 Minuten übernommen. Die globale Automatik war vor dem Deployment pausiert und bleibt pausiert; dies ist von der Profilaktivierung getrennt. Keine fertigen Clips warteten auf Upload.

- [Draft-PR #7](https://github.com/AnsArbi006/clipmac/pull/7), Branch: `task/CM-015-channel-workflows`, basiert auf dem noch offenen CM-014-PR #6; kein Merge.
- `python -m unittest discover -s tests`: 194 Tests ausgeführt, 8 übersprungen, keine Fehler (Python 3.10.5).
- Getestet: getrennte Konto-/Profilkonfiguration, Mehrkanal-Fehlerisolation, frühester Termin am atomaren Upload-Claim, Kids-Flag, MP4-Validierung, Import-Deduplizierung und sichere Wiederholung.
- JS-Syntax und synthetische Desktop-/Mobilvorschau geprüft. Die genaue UI-Abnahme steht in [STUDIO.md](docs/STUDIO.md).
- Keine neuen echten Google-Konten verbunden und keine Testuploads ausgeführt. Kids/Black Stories und die erste tatsächliche Lemo-Exportdatei sind noch offen.
- Lemo-Integration: fertige MP4-Datei per Dashboard oder CLI; keine installierte Generierungspipeline.

Keine Tokens, Browserprofile, echte Lerndaten oder Kopien der produktiven Datenbank als Übergabe-Artefakte verwenden.

## Abgeschlossene Umsetzung CM-016, Review noch offen

Leere Clip-Auswahl nach belegtem Top-10/Deduplizierungsproblem repariert. Optionaler profilbezogener Suchlauf erweitert bei leerer Warteschlange bis zur aktuellen Obergrenze; bekannte IDs/VOD-Überlappungen werden vor dem Top-Limit ausgeschlossen. Die Suche hört beim ersten Fenster mit geeigneten unbekannten Quellen auf, auch wenn weniger als zehn vorliegen. Facecam-Fehler bleiben eine getrennte Ursache; die Qualitätsprüfung wurde nicht entfernt. Ein bereits im Hauptinhalt sichtbares Gesicht löst beim Wegsehen/Aufstehen des Streamers nicht mehr allein einen falschen Fullcam-Wechsel aus. Die Gesichtserkennung identifiziert keine Personen und garantiert keinen guten Schnitt.

- 209 Tests ausgeführt, 8 übersprungen, keine Fehler (Python 3.10.5); JS-Syntax und synthetische Desktop-/Mobilbedienung geprüft.
- Produktion am 02.12.2026 um 12:22 Uhr nach Code-/SQLite-/Profilsicherung aktualisiert. Sicherung: `runtime/code-backups/adaptive-20261202-122202`; SQLite-Prüfung `ok`.
- Originalprofil aktiv: nur Papaplatte, Basis 7 Stunden, Maximum 720 Stunden, Top10, bis zu drei je 60 Minuten. Kids bleibt deaktiviert. Automatik aktiv.
- Erster echter Suchlauf: sieben Stunden ohne geeignete unbekannte Quellen, Erweiterung auf 24 Stunden, zehn neue Aufträge. Erster tatsächlicher Upload um 12:22:56 Uhr; drei neue Videos wurden über die YouTube-API als öffentlich und erfolgreich verarbeitet bestätigt. Anschließend zwei fertige Aufträge für das nächste Zeitfenster und fünf von der Facecam-Prüfung abgelehnte Quellen. Damit ist der zuvor leere Durchlauf bis zur Plattform live belegt, nicht dauerhaft fehlerfreier Betrieb.
- Stichproben des ersten Renders zeigen richtige Streamer-Kamera und Drittelaufteilung. Originalbanner bleiben im Bild, Untertitel können sie überlagern. Videochat mit mehreren Gesichtern und Kopfbewegungen bleiben Grenzen; einige neue Quellen werden weiterhin von der unveränderten strengen Facecam-Prüfung gesperrt.
- Stichproben der weiteren zwei veröffentlichten Clips zeigen ebenfalls Papaplatte oben. Ein aus dem allgemeinen Streamtitel abgeleiteter Werwolf-Titel beschreibt den tatsächlichen Reaction-Inhalt ungenau; Metadatenqualität bleibt ein eigener Verbesserungsbedarf.
- [Draft-PR #8](https://github.com/AnsArbi006/clipmac/pull/8) basiert auf CM-015 / PR #7. Weitere Angaben und Rückweg: [STUDIO.md](docs/STUDIO.md). Dieser Branch benötigt Review; kein Merge ausgeführt.
