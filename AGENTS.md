# Arbeiten an ClipMac

Lies zuerst [CODEX.md](CODEX.md), [README.md](README.md), den aktuellen Auftrag in [Aufgaben.md](Aufgaben.md) und bei Studio-Arbeit [docs/STUDIO.md](docs/STUDIO.md). Prüfe den tatsächlichen Code und Laufzustand; Dokumentation ist kein Live-Nachweis.

## Arbeitsorte und Zuständigkeit

- Dieses GitHub-Repository ist eine Entwicklungskopie. Für UI-Vorschauen `python -m clipmac.dev` mit synthetischen Daten verwenden, nicht `clipmac.launch`.
- Die lokale Produktion liegt seit 26.11.2026 unter `~/Library/Application Support/ClipMac`, außerhalb von iCloud. Der frühere Ordner unter `~/Documents/Codex/2026-11-17/frage-gibt-also-ich-hab-geh` ist eine Wiederherstellungsquelle; seine Startwege leiten zur Produktion weiter.
- Nie den alten Datenbestand starten, eine aktuelle Datenbank durch eine alte Kopie ersetzen oder einen zweiten Upload-Worker gegen dieselben Konten starten.
- Produktionszugänge und Betriebsdaten nicht in die Entwicklung übernehmen. Tests verwenden temporäre oder synthetische Daten und Mock-APIs. Vorhandene Entwicklungs-Sperren nicht umgehen.
- Echte Anmeldungen, Uploads, Löschungen, Deployment und Merge nur im vom Betreiber ausdrücklich autorisierten Umfang. Frühere Veröffentlichungsaufträge sind keine pauschale Freigabe für neue Test-Uploads oder zusätzliche Zielkonten. Eine vom Betreiber bereits erteilte Freigabe nicht erneut verlangen.

## Aktuelle Produktentscheidungen

- CM-023: Handy-Zugriff ist eine getrennte schreibgeschützte Ansicht hinter einem E-Mail-geschützten Tunnel. Hauptserver-Port 8768 bleibt lokal. Nur explizit ausgewählte Status-/Videofelder weitergeben; keine allgemeinen API-/Datei-Proxys, keine Tokens, Logs oder Pairinglinks. Temporäre Tunneladresse nicht als dauerhaftes Hosting ausgeben. [Betrieb und Grenzen](docs/MOBILE-ACCESS.md).

- CM-022: Nutzer möchte Gestaltung und Statistikansicht ähnlich YouTube Studio. Helle Studio-Navigation, große Analysefläche, Metrikumschaltung, echte vorhandene Tagesberichte und Top-Videos. Fehlende Daten nicht durch dekorative Trends ersetzen; keine Kanalzeitreihe als Streamerverlauf ausgeben. Automatiksteuerung unter Betrieb, Statuslink im Kopf. [Vertrag](docs/STUDIO-ANALYTICS-LAYOUT.md).

- CM-021: Performance als Startseite, historische Streamer-Profile und separate Betriebsansicht. Kanalgesamtwerte, Summe bekannter Videos und Analytics-Zeiträume strikt unterscheiden. Aktuelle Zähler gefilterter Veröffentlichungskohorten sind keine Zeitraum-Views. Fehlende Daten nicht als null ausgeben. Analytics-Lesezugänge getrennt von Uploader-Tokens speichern; keine automatische Rechteerweiterung. [Vertrag und Abnahme](docs/PERFORMANCE-DASHBOARD.md).

- CM-020: sieben getrennte Dashboard-Ansichten statt einer langen Sammelseite. Die Kanalauswahl in der Übersicht ist rein lesend; Kontoaktivierung und Profilaktivierung bleiben getrennt. Bestehende API-Sperren und Produktionsregeln erhalten. UI-/Testvertrag: [docs/STUDIO-REWORK.md](docs/STUDIO-REWORK.md). Frontenddateien können ohne Worker-Neustart bereitgestellt werden; keine Datenrücksetzung für einen Designwechsel.

- Auftrag CM-014: einfaches Verbinden mehrerer YouTube-Kanäle, verständlicher Veröffentlichungsplan, breites Studio-Dashboard und dauerhafte Übergabedokumentation.
- CM-015 erweitert CM-014: mehrere aktivierte Kanalprofile werden abwechselnd von seriellen Verarbeitungs- und Upload-Workern bedient. Die ausgewählte Dashboard-Ansicht ist nicht die Liste der laufenden Profile. Keine parallele Videoverarbeitung oder beliebige Skalierung behaupten.
- Neue Kanalprofile starten deaktiviert. Konten für Kids-/Black-Stories-Inhalte sind erst nach echter Google-Anmeldung verbunden; eine UI-Vorlage ist keine Kontoverbindung. Regeln, Beschreibungsvorlage und Zielgruppenflag sind kanalbezogen.
- Fertige MP4-Dateien können gezielt einem verbundenen Kanal übergeben werden. Nur der geprüfte Importer darf `source_kind=manual_import` und `imported_final=True` setzen. Nur zusammen erlauben sie den Verzicht auf Twitch-Facecam-Prüfung; Twitch-Clips behalten die strenge Prüfung.
- Das YouTube-Flag `made_for_kids` unmittelbar vor Upload aus dem aktuellen Zielprofil prüfen; Profiländerungen während eines Uploads nicht zulassen. Kanalart und rechtliche Einstufung nicht aus Videonamen erraten.
- Lemo-Opuscar ist als Quelle bestätigt; integriert sind fertige MP4-Übergabe und lokales Importscript, nicht Generator-Ausführung oder -Installation. Details in [docs/LEMO-HANDOFF.md](docs/LEMO-HANDOFF.md).
- Kanalzugänge getrennt speichern. Neue Anmeldung darf weder einen vorhandenen Zugang überschreiben noch wartende Videos unbemerkt auf einen anderen Kanal umleiten. Die Zielbindung eines Jobs muss vor dem Upload geprüft werden.
- Wechsel des ausgewählten Kontos nur im sicheren, pausierten Zustand ohne laufenden Upload. Auswahl der Ansicht, Konto verbinden und Aktivierung eines Kanalprofils sind unterschiedliche Aktionen. Bereits an einen Kanal gebundene Jobs nie umleiten.
- Aktueller Produktionsauftrag (10.12.2026, CM-019): Papaplatte und ohnePixel je zur Hälfte, fünf Veröffentlichungen je Streamer, höchstens **zehn Veröffentlichungen je Kalendertag in Europe/Berlin**. Innerhalb dieses Tagesbudgets bleiben höchstens drei Veröffentlichungen pro Stunde bestehen. Die Begrenzung auf zehn neue Aufträge je Suche ist eine separate Suchregel und erfüllt das Tageslimit nicht. Suche zunächst sieben Stunden, bei leerer Warteschlange schrittweise bis maximal 30 Tage; keine Telegram-Freigabe, ein Drittel Facecam und zwei Drittel Inhalt. Das Kids-Profil bleibt deaktiviert. Vor Änderungen den aktuellen Stand prüfen; das frühere GTA-6-Profil ist historisch.
- CM-019: `streamer_daily_limits={"papaplatte":5,"ohnepixel":5}` zusätzlich zum unveränderten Gesamtbudget. Quellenverbrauch in der dauerhaften Uploadquittung erhalten; kein Auffüllen einer fehlenden Hälfte durch die andere Quelle. Adaptive Suche erweitert je Quelle unabhängig und füllt nur deren leere Warteschlange. `streamer_languages={"papaplatte":"de","ohnepixel":"en"}` steuert Transkription und Titel. Keine bezahlten Kampagnen, Bewerbungen oder Kampagnenregeln integrieren. Bereits heute verbrauchte Plätze nicht zurücksetzen.
- CM-016: Adaptive Suche ist profilbezogen und optional. Bereits bekannte, gelöschte, gesperrte oder fehlgeschlagene Clips nicht automatisch zurücksetzen. Jede spätere Veröffentlichung prüft das aktuell erlaubte Maximalalter erneut. Bei vorhandener Warteschlange nicht weiter auffüllen oder erweitern; mit CM-019 gilt diese Sperre je Quelle statt für alle Quellen gemeinsam.
- CM-017 ist implementiert und seit 07.12.2026 lokal bereitgestellt: `daily_publish_limit` je Kanalprofil, Standard zehn. Tagesverbrauch und Uploadreservierung werden persistent und vor dem Upload atomar geprüft. Bereits bestätigte Veröffentlichungen und möglicherweise erfolgreiche, noch unklare Versuche berücksichtigen; Löschung eines Jobs, Neustart oder Profilwechsel darf kein verbrauchtes Budget zurückgeben. Mitternacht in Europe/Berlin beginnt einen neuen Kalendertag, ohne ausgefallene Tage nachzuholen oder das Stundenlimit aufzuheben. Abnahmegrenzen stehen in CODEX.md und docs/STUDIO.md. Die damalige Anmeldesperre wurde am 07.12.2026 später behoben; den datierten Nachweis in CODEX.md und den aktuellen Live-Status unterscheiden.
- Die Tagesgrenze gilt für YouTube-Uploads dieser ClipMac-Installation je Zielprofil. Manuelle/externe Uploads und der eigenständige Windows-Worker werden nicht über YouTube abgeglichen oder mitgezählt. Keine globale Plattformgrenze oder kanalweite Vollständigkeit behaupten.
- CM-018 ist seit 07.12.2026 lokal bereitgestellt (Review offen): Der Betreiber hat Vorschau C als Standard für neue Render gewählt. Einzelwort-Untertitel in Impact mit Bewegung und weiß/grüner Betonung, sparsame Kamera-Zoomimpulse bis 6,5 Prozent und belegte Stillepausen ab 0,6 Sekunden. Spezifikation, Prüfbelege und Grenzen: [docs/KINETIC-STYLE.md](docs/KINETIC-STYLE.md). Bestehende fertige oder veröffentlichte Dateien nicht neu rendern oder zurücksetzen; keine Änderung von Tageslimit, Stundenpaketen oder Facecam-Freigabe.
- Neue Untertitel- und Layoutversionen nachvollziehbar im Ergebnis speichern. Keine Schrift automatisch herunterladen; fehlende Impact-Schrift klar melden. Wortzeitlücken allein sind kein Beleg für Stille und dürfen keinen zusätzlichen Schnitt auslösen. Betonungen und Zoomimpulse sind Heuristiken, kein eigenes Modelltraining und keine semantische Montage.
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
