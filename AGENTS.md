# Arbeiten an ClipMac

Lies zuerst [CODEX.md](CODEX.md), [README.md](README.md), den aktuellen Auftrag in [Aufgaben.md](Aufgaben.md) und bei Studio-Arbeit [docs/STUDIO.md](docs/STUDIO.md). Prüfe den tatsächlichen Code und Laufzustand; Dokumentation ist kein Live-Nachweis.

## Arbeitsorte und Zuständigkeit

- Dieses GitHub-Repository ist eine Entwicklungskopie. Für UI-Vorschauen `python -m clipmac.dev` mit synthetischen Daten verwenden, nicht `clipmac.launch`.
- Die lokale Produktion liegt seit 26.11.2026 unter `~/Library/Application Support/ClipMac`, außerhalb von iCloud. Der frühere Ordner unter `~/Documents/Codex/2026-11-17/frage-gibt-also-ich-hab-geh` ist eine Wiederherstellungsquelle; seine Startwege leiten zur Produktion weiter.
- Nie den alten Datenbestand starten, eine aktuelle Datenbank durch eine alte Kopie ersetzen oder einen zweiten Upload-Worker gegen dieselben Konten starten.
- Produktionszugänge und Betriebsdaten nicht in die Entwicklung übernehmen. Tests verwenden temporäre oder synthetische Daten und Mock-APIs. Vorhandene Entwicklungs-Sperren nicht umgehen.
- Echte Anmeldungen, Uploads, Löschungen, Deployment und Merge nur im vom Betreiber ausdrücklich autorisierten Umfang. Frühere Veröffentlichungsaufträge sind keine pauschale Freigabe für neue Test-Uploads oder zusätzliche Zielkonten. Eine vom Betreiber bereits erteilte Freigabe nicht erneut verlangen.

## Aktuelle Produktentscheidungen

- Auftrag CM-014: einfaches Verbinden mehrerer YouTube-Kanäle, verständlicher Veröffentlichungsplan, breites Studio-Dashboard und dauerhafte Übergabedokumentation.
- Das Studio verwaltet mehrere verbundene Kanäle; die erste Ausbaustufe hat einen aktiven Veröffentlichungsbereich. Parallel arbeitende, vollständig unabhängige Kanal-Pipelines nicht als implementiert behaupten.
- Kanalzugänge getrennt speichern. Neue Anmeldung darf weder einen vorhandenen Zugang überschreiben noch wartende Videos unbemerkt auf einen anderen Kanal umleiten. Die Zielbindung eines Jobs muss vor dem Upload geprüft werden.
- Kanalwechsel nur im sicheren, pausierten Zustand ohne laufenden Upload. Konto verbinden und Konto als Ziel aktivieren sind unterschiedliche Aktionen.
- Zuletzt beauftragtes Produktionsprofil: nur Papaplatte, letzte sieben Tage, Top zehn nach Twitch-Aufrufen, bis zu drei Veröffentlichungen pro Stunde, keine Telegram-Freigabe, ein Drittel Facecam und zwei Drittel Inhalt. Das sind Betreiber-Einstellungen, keine unveränderlichen Standardwerte. Vor Änderungen den aktuellen Stand prüfen. Das frühere GTA-6-Profil ist historisch.
- Lokale KI-Inferenz beibehalten; keine neuen kostenpflichtigen KI-Dienste. Feedbackspeicherung ist kein Nachweis eigenen Modelltrainings.
- CM-012 bleibt ein eigenständiger Windows-Live-Pfad; nicht ungefragt mit der Mac-Produktion zusammenführen.

## Sicherheit und Betriebswahrheit

- Niemals Tokens, OAuth-Client-Secrets, Cookies oder andere Zugangsdaten ausgeben oder committen. Auch Browserprofile, Videos, Modelle, Logs und echte Lerndaten gehören nicht in Git.
- `upload_unknown` nie blind erneut posten. Vorhandenen Upload eindeutig mit YouTube abgleichen; bei Mehrdeutigkeit gesperrt lassen und sichtbar erklären.
- Ein lokaler Status oder `pending_review` ist kein Beleg öffentlicher Sichtbarkeit. Reale Veröffentlichungen nach Möglichkeit mit Plattform-ID und API-Status verifizieren.
- Kalenderzeiten als Schätzung kennzeichnen, wenn Schnittdauer, Verbindung oder Freigabe noch offen sind. Schlafender/offliner Mac und fehlende geeignete Clips verhindern den Stundentakt.
- Additive Migrationen zuerst mit synthetischen Daten testen; Quittungen und bestehende Zielzuordnungen erhalten. Kein destruktiver Schemawechsel als Nebenwirkung einer UI-Änderung.

## Umsetzung, Zusammenarbeit und Prüfung

- Eine zusammenhängende freigegebene Aufgabe pro Branch/PR: `task/CM-XXX-kurzer-name`. Keine ungefragten Merges.
- Vor paralleler Arbeit Datei-Zuständigkeiten festlegen. Nicht dieselben Dateien gleichzeitig bearbeiten; fremde Änderungen weder verwerfen noch ungeprüft überschreiben.
- Bestehende Render-, Feedback-, TikTok- und Telegram-Funktionen bei Dashboard-Arbeit erhalten. Neue Kontofunktionen müssen auch bei abgebrochener Anmeldung und fehlendem Token verständlich reagieren.
- Prüfe `python -m unittest discover -s tests -v`, JS-Syntax bei UI-Arbeit und `python scripts/check_publication.py`. `CLIPMAC_DEV` nicht global für die gesamte Mock-Suite setzen.
- Vorschau auf Desktop und schmalem Bildschirm prüfen; Tastaturbedienung, sichtbare Fokuszustände, Fehlermeldungen und reduzierte Bewegung berücksichtigen.
- Exakte Testergebnisse, Einschränkungen, Migration und Rückweg im PR dokumentieren. Ein grüner Mock-Test belegt keine echte OAuth-Anmeldung, TikTok-Kompatibilität oder semantische Schnittqualität.
- [CODEX.md](CODEX.md), [Aufgaben.md](Aufgaben.md) und relevante Detaildokumentation nach bestätigten Änderungen aktualisieren. Aufgabenstatus: Offen → In Arbeit → Zur Prüfung → Erledigt; Review und Merge nicht vorwegnehmen.
