# ClipMac – Arbeitsaufträge für die Weiterentwicklung

## Aktueller Auftrag: gespeicherter Veröffentlichungsplan (CM-025)

Stand 12.12.2026: Der Betreiber hat einen mehrtägigen Plan aus unveröffentlichten Bibliotheksclips beauftragt. CM-025 ergänzt eine konkrete, dauerhaft gespeicherte Auswahl mit festen Zeitfenstern, Wiederaufnahme nach Serverneustart und Einzelhaltung fehlerhafter Clips. Die freie Suchautomatik bleibt von diesem begrenzten Plan getrennt. Bestehende Tages-, Quellen-, Stunden-, Qualitäts-, Eigentums- und Duplikatsprüfungen bleiben verpflichtend.

CM-025 ist **Zur Prüfung, lokal bereitgestellt und als begrenzter Plan aktiv**: [Draft-PR #17](https://github.com/AnsArbi006/clipmac/pull/17), Branch `task/CM-025-publishing-plan`, Code `d030819`, kein Merge. Am 12.12. wurden 18 konkrete Bibliotheksclips für den 12.–14.12. eingeplant, sechs pro Tag und je drei pro Quelle. Die Aktivierung wurde bei gestopptem Server gespeichert und beim anschließenden Start automatisch wieder aufgenommen. 645 Tests mit acht Skips sowie beide GitHub-CI-Läufe erfolgreich. Der erste regulär vom Plan ausgelöste Upload um 01:34 Berlin ist auf dem richtigen Kanal als öffentlich und vollständig verarbeitet bestätigt; ein anderer Clip blieb einzeln wegen unsicherer Untertitel zurück. Weitere Termine sind noch nicht abgenommen. Uploadstand und Grenzen: [docs/PUBLISHING-PLAN.md](docs/PUBLISHING-PLAN.md). Historische Betriebsangaben weiter unten beschreiben ihren jeweiligen Zeitpunkt.

## Historischer Abnahmestand vom 11.12.: zwei Einzeluploads

Stand 11.12.2026: **Die allgemeine Veröffentlichungsautomatik bleibt pausiert.** Ein Wasser-Clip bestand 15 technische Pixelprüfungen, fiel aber bei der visuellen Abnahme durch: zu großer Kameracrop mit Browser-/Chatfläche und übersehene eingebrannte Quelluntertitel führten zu doppeltem Text. Dieser belegte falsche positive Qualitätsbefund bleibt durch einen offenen Problembericht gesperrt. Die technische Umsetzung ist noch keine zuverlässige autonome Schnittfreigabe.

Der neuere ausdrückliche Einzelauftrag ist veröffentlicht: **genau zwei YouTube-Shorts, einer von Papaplatte und einer von ohnePixel**. Beide wurden nach aktueller Quellen-/Altersprüfung, bestandenem Qualitätsbeleg und unabhängiger visueller Kontrolle gezielt hochgeladen. Die YouTube-API bestätigt für beide das richtige Zielkonto, öffentliche Sichtbarkeit und abgeschlossene Verarbeitung (`uploadStatus=processed`, `processingStatus=succeeded`). Die Korrektur des Papaplatte-Ausschnitts und der Zahlendarstellung bestand vor dem Upload acht Quell- und acht Pixelprüfungen in 125,36 Sekunden sowie die erneute Sichtprüfung. Lokal zählen heute zwei Veröffentlichungen, eine je Quelle, mit acht verbleibenden Tagesplätzen und ohne offene Reservierungen. Dieser betreute Einzelauftrag ist kein Nachweis einer zuverlässigen autonomen Gesamtkette. Die allgemeine Automatik bleibt pausiert; Tages-, Quellen- und Stundenbudgets bleiben unverändert.

Seit 11.12.2026, 05:13:32 Berlin, sind die gezielten Korrekturen aus `ee23f80` bereitgestellt: Kameracrops bevorzugen Platz innerhalb der Panelgrenzen, und zusammengehörige Zahlfragmente werden gemeinsam angezeigt. 597 Tests mit acht Umgebungsskips bestanden; Veröffentlichungsscan über 145 Dateien sauber. Beide GitHub-CI-Läufe für `ee23f80` sind erfolgreich abgeschlossen. Ein anderer, zuvor erprobter Framing-Entwurf mit einem Failure und fünf Errors in 16 Tests wurde separat gesichert und **nicht bereitgestellt**. Die datierten Betriebsangaben weiter unten sind Historie und kein Nachweis einer laufenden allgemeinen Veröffentlichungsautomatik.


Stand: 11.12.2026 (CM-024 Zur Prüfung, lokal bereitgestellt; ältere Aufgaben bleiben erhalten). Diese Liste beschreibt **offene Arbeit**, nicht bereits vorhandene Funktionen. Schwerpunkt: Engagement verstehen und interessante Momente erkennen. Der zweite Account bearbeitet jeweils **eine Aufgabe pro Pull Request** in dieser Entwicklungskopie.

## Verbindliche Entscheidungen

- Nur lokale KI-Inferenz; keine kostenpflichtigen KI-APIs. Gegenwärtig keine eigene Trainingspipeline.
- Mac-Pfad: neue Rankings zunächst nur zum Vergleich. Ausnahme CM-012: eigenständiger Windows-Live-Pfad mit automatischer Veröffentlichung geeigneter Highlights, ausdrücklich beauftragt am 20.11.2026.
- Aktueller Mac-Auftrag (10.12.2026): Papaplatte und ohnePixel je fünf, höchstens **zehn Veröffentlichungen pro Kalendertag in Europe/Berlin**, innerhalb dieses Budgets weiterhin höchstens drei pro Stunde. Suche zunächst sieben Stunden und bei leerer Warteschlange schrittweise bis höchstens 30 Tage erweitern; höchstens zehn neue geeignete Clips je Suche nach Twitch-Aufrufen. Suchmenge und Tagesbudget getrennt behandeln. Keine Telegram-Freigabe; Kids bleibt deaktiviert. Das frühere GTA-6-Profil ist historisch. Windows-CM-012 besitzt eigene Recorder, Daten und Uploadqueue; keine geräteübergreifende Koordination.
- Gestaltungsauftrag vom 07.12.2026: gewählte Vorschau C als Stil für neue Render integrieren, siehe CM-018. Bestehende fertige/veröffentlichte Fassungen behalten; Tages- und Stundenlimit unverändert.
- Subjektives Feedback, technische Defekte, Modellvorschläge und Plattform-Performance getrennt speichern und anzeigen.
- Keine Behauptung „Shadowban“, „viral“ oder „besserer Schnitt“ allein aus niedrigen/hohen Views.
- Keine echten Uploads, Kontoverbindungen oder Löschungen zur Entwicklung. Synthetischer Modus und Mock-APIs; reale Abnahme durch den Betreiber separat.

## Status und Arbeitsablauf

Status: **Offen → In Arbeit → Zur Prüfung → Erledigt**. Eine Aufgabe gilt erst nach erfüllten Kriterien, Review und Merge als erledigt. Kleine Teil-PRs sind erlaubt, wenn sie einzeln testbar sind; Gesamtstatus erst nach allen Kriterien abschließen.

Branch `task/CM-XXX-kurzer-name`. Im PR Aufgaben-ID, Problem, Änderung, Tests, Grenzen, Datenmigration und Rückweg nennen. Neue Tabellen additiv/versioniert migrieren, vorherige Daten und Quittungen erhalten. Keine Migration an der produktiven Datenbank testen. Nach Merge `Aufgaben.md` mit PR-Link und Abnahmebelegen aktualisieren. Nicht automatisch deployen.

Aufwand ist relativ: S = klar begrenzte Änderung, M = mehrere Komponenten, L = größere UI-/Datenflussänderung. Keine Zeitgarantie.

| ID | Priorität | Aufgabe | Aufwand | Abhängigkeiten | Status |
| --- | --- | --- | --- | --- | --- |
| CM-000 | P0 | Öffentliche Übergabebasis und Isolation | M | – | Erledigt |
| CM-001 | P1 | Optionale YouTube Analytics | M | CM-000 | Offen |
| CM-002 | P1 | Vergleichbares Engagement-Dashboard | M | CM-001 | Offen |
| CM-003 | P1 | Veröffentlichte Fassung eindeutig belegen | M | CM-000 | Offen |
| CM-004 | P1 | Interessante Momente lokal analysieren | M | CM-003 | Offen |
| CM-005 | P1 | Alternative Auswahl im Vergleichsmodus | L | CM-004 | Offen |
| CM-006 | P1 | Vorschläge bewerten und evaluieren | M | CM-002, CM-005 | Offen |
| CM-007 | P2 | Facecam und Untertitel korrigieren | L | CM-003 | Offen |
| CM-008 | P2 | Technische Qualitätsprüfung | M | CM-003 | Offen |
| CM-009 | P2 | Betrieb, Wiederaufnahme und Diagnose | M | CM-000 | Offen |
| CM-010 | P2 | Speicherverwaltung und Sicherung | M | CM-003, CM-009 | Offen |
| CM-012 | P1 | Windows-Live-Highlights mit eigenem Dashboard und Upload | L | CM-000 | Spezifikation aktualisiert |
| CM-014 | P1 | Studio-Dashboard, mehrere YouTube-Verbindungen und Veröffentlichungsplan | L | CM-000 | Zur Prüfung |
| CM-015 | P1 | Aktivierte Kanalprofile, Zielgruppenflag und fertige Lemo-MP4-Imports | L | CM-014 | Zur Prüfung |
| CM-016 | P0 | Leere Clipauswahl beheben und Suchzeitraum automatisch erweitern | M | CM-015 | Zur Prüfung |
| CM-017 | P0 | Höchstens zehn Veröffentlichungen pro Berliner Kalendertag | M | CM-015, CM-016 | Zur Prüfung |
| CM-018 | P1 | Stil C: bewegte Einzelwort-Untertitel und sparsame Kameraimpulse | M | CM-017 | Zur Prüfung |
| CM-019 | P1 | Papaplatte/ohnePixel 5+5, getrennte Suche und passende Sprachen | M | CM-018 | Zur Prüfung |
| CM-020 | P1 | Studio komplett neu ordnen: Navigation, Übersicht, Queue und Videobibliothek | L | CM-019 | Zur Prüfung |
| CM-021 | P1 | Performance-Dashboard und Streamer-Profile | L | CM-020 | Zur Prüfung |
| CM-022 | P1 | Studio-Optik und Analytics-Aufbau | M | CM-021 | Zur Prüfung |
| CM-023 | P1 | Geschützte Handyansicht und Veröffentlichungsstand | M | CM-022 | Zur Prüfung |
| CM-024 | P0 | Automatische Quell-, Crop- und Untertitelprüfung vor Upload | L | CM-018, CM-019, CM-023 | Zur Prüfung |
| CM-025 | P0 | Dauerhafter ausgewählter Veröffentlichungsplan mit Wiederaufnahme | M | CM-017, CM-024 | Zur Prüfung |

**Aktueller Auftrag vom 10.12.2026: CM-024, richtige Facecam, sinnvollen Ausschnitt und plausible Untertitel für neue Clips automatisch prüfen und korrigieren. Branch `task/CM-024-automatic-quality`, [Draft-PR #16](https://github.com/AnsArbi006/clipmac/pull/16); am 11.12.2026 um 01:40 Berlin lokal bereitgestellt, frühe Geometrieprüfung um 01:54:10 nachgerüstet, kein Merge. Qualitäts-/Renderdurchlauf und CI auf `e599536` bestanden; zwei später separat beauftragte Einzeluploads sind mit richtigem Zielkonto und öffentlicher Sichtbarkeit bestätigt. Allgemeine Automatik bleibt nach belegter semantischer Fehlfreigabe pausiert; aktueller Einzelauftrag siehe oben.**

Die einmalige Tagesausnahme vom 10.12.2026 ist abgelaufen. Am 11.12.2026 gelten höchstens zehn pro Tag, fünf je Quelle und drei pro Stunde. Qualitätsprüfung darf diese Grenzen nicht aufheben oder gelöschte/historische Aufträge reaktivieren.

CM-020: getrennte Ansichten, kanalbezogene Tagesbudgets und konkrete Wartegründe, große Videovorschauen, verständliche Filter, fokuserhaltende Bedienung und Desktop-/Mobilprüfung. Bestehende Konten-, Import-, Feedback-, TikTok- und Telegramfunktionen erhalten. Keine geänderten Uploadlimits, keine neue KI-Pipeline, keine produktiven Testaktionen. Details: [Studio-Rework](docs/STUDIO-REWORK.md).

**Vorheriger Auftrag vom 07.12.2026: CM-018. Übergabe: [CODEX.md](CODEX.md), Details: [docs/KINETIC-STYLE.md](docs/KINETIC-STYLE.md). Vorschau C vom Nutzer gewählt; 251 Tests mit acht Umgebungsskips bestanden, lokal am 07.12.2026 bereitgestellt und gerendert; Review/Merge offen. CM-017 bleibt bereitgestellt und begrenzt weitere Uploads. Der spätere Anmelde- und Uploadnachweis vom 07.12.2026 steht in CODEX.md; keine dauerhafte Verbindung daraus ableiten.**

**Historische Priorität des Betreibers vom 20.11.2026: CM-012 (siehe unten), nach Korrektur des offenen PR #1. CM-001 bleibt im Backlog.**

**Bisheriger nächster Auftrag: CM-001. Die Basisauslieferung CM-000 ist geprüft und auf main veröffentlicht.** CM-003 kann danach vor CM-002 vorgezogen werden, falls keine echte Analytics-Abnahme möglich ist; Mock-Implementierung von CM-001 bleibt dennoch abschließbar. Konto-Abnahme als „Nicht verifiziert“ markieren.

## CM-000 – Öffentliche Übergabebasis

**Nutzen:** Ein unabhängiger Account kann ohne private Daten arbeiten.

**Ausgangspunkt:** Kein Git im ursprünglichen Projektordner, historisch widersprüchliche README, UI-Smoke-Test mit Verweisen auf echte Clips, getrennte Python-Umgebungen.

**Umfang dieser Lieferung:** Öffentliches Repo, MIT für eigenen Code, Drittanbieterhinweise, fixiertes Twitch-Submodul, README/Installation, Aufgabenliste, AGENTS.md, Startauftrag und PR-Vorlage. `clipmac.environment` trennt Datenverzeichnis und Entwicklungsmodus; `clipmac.dev` erzeugt synthetische Beispiele. Upload-/Auth-Sperren sitzen zusätzlich unterhalb der UI. CI und Veröffentlichungsscan hinzufügen. Importkonflikt mit Upstream-`tiktok_uploader.py` beheben.

**Abnahme:** Frische isolierte Testinstallation, vollständige Mock-Suite, API-Test des Entwicklungsmodus, synthetische Vorschau, JS-Syntaxcheck und Veröffentlichungsscan erfolgreich. Keine produktiven Dateien übernommen. Remote-Repo und CI prüfen. Abgenommen: 111 lokale Tests, 111 Tests im GitHub-macOS-Lauf, synthetische Browser-Vorschau und Veröffentlichungsscan. Basisauslieferung direkt auf main; Folgeaufgaben ausschließlich per PR. Belege unter `docs/VALIDIERUNG.md`.

## CM-001 – Optionale YouTube Analytics

**Ziel:** Wiedergabedauer und echtes Zuschauerverhalten ergänzen, nicht nur Views zählen.

**Ist-Zustand:** `clipmac/learning.py` verwendet YouTube Data API `videos.list`; gespeichert werden Views, Likes, Kommentare und Messzeitpunkte. `publisher.py` besitzt noch keinen Analytics-Scope.

**Arbeit:**

1. Eigenen Analytics-Adapter implementieren; bestehende Statistikmessungen und Uploadanmeldung unverändert nutzbar lassen.
2. Zusätzlichen OAuth-Scope `yt-analytics.readonly` nur über einen ausdrücklichen lokalen Verbindungsschritt anfordern. Fehlende Berechtigung ist ein sichtbarer Zustand, kein Grund, Uploads zu blockieren. Im Entwicklungsmodus nur synthetische Antworten.
3. Unterstützte Reports mit `reports.query`, `ids=channel==MINE` und eigener Videozuordnung abfragen. Zunächst `estimatedMinutesWatched`, `averageViewDuration`, `averageViewPercentage`, `shares`, `subscribersGained` und `engagedViews`, soweit die konkrete Kombination unterstützt wird. Retention als separater Einzelvideo-Report mit `elapsedVideoTimeRatio`/`audienceWatchRatio`.
4. Berichtszeitraum, Abrufzeit, Metrikdefinition, Plattform-Video-ID, Verfügbarkeit und Kanalzuordnung speichern. Tagesberichte niemals als exakten 1h-/2h-Snapshot deklarieren. Fehlende/unterdrückte Werte bleiben null mit Grund; keine Nullwerte erfinden.
5. Nach Aktivierung täglich zuletzt verfügbare 28 Tage aktualisieren; identische Berichtszeilen ersetzen statt summieren. Manuelle Aktualisierung rate-limitieren. Fehler mit begrenztem Backoff behandeln, Uploadpfad nicht blockieren.

**Komponenten:** neuer Analytics-Adapter, `learning.py`, `state.py`, `publisher.py`, Dashboard-API/UI.

**Tests/Abnahme:** Mock-Berichte mit Daten, Leerantwort, verzögerten Tagen, fehlendem Scope, fremder Kanal-ID, ungültiger Metrikkombination und Quota-Fehler. Keine Doppelsummen beim zweiten Abruf. Ohne Verbindung bleibt heutige Datensammlung funktionsfähig. Echte Verbindung und verfügbare Kennzahlen separat als geprüft/nicht geprüft dokumentieren.

**Quellen:** https://developers.google.com/youtube/analytics/channel_reports und https://developers.google.com/youtube/analytics/metrics . Schnittstellen vor Implementierung anhand dieser Primärquellen erneut prüfen. Keine Zusage, alle Studio-Kennzahlen über API zu erhalten.

## CM-002 – Vergleichbares Engagement-Dashboard

**Ziel:** Verständlich sehen, was beobachtet wurde und womit es vergleichbar ist.

**Ist-Zustand:** `performance_comparison()` vergleicht passende Stundenmessungen gegen einen einfachen Kanalmedian. Thema, Streamer und Länge werden noch nicht systematisch gruppiert.

**Arbeit:** Filter nach Plattform, Streamer, Kategorie, Veröffentlichungszeitraum, Videoalter und Länge. Längenklassen <30, 30–60, >60 Sekunden; fehlende Angaben separat. Stundenmessungen und Analytics-Berichte in getrennten Ansichten. Je Gruppe Stichprobengröße, Median und Datenstand anzeigen; Vergleiche unter fünf anderen passenden Videos als unzureichend kennzeichnen. Einzelvideo nicht in seinen eigenen Vergleich aufnehmen. Likes/Kommentare pro 100 Views inklusive Nenner erhalten. TikTok-Werte erst anzeigen, wenn tatsächlich erhoben; keine YouTube-Zahlen als TikTok-Erfolg darstellen.

**Komponenten:** `learning.py`, `learning-ui.js`, `learning.css`, Export.

**Tests/Abnahme:** Vergleich verschiedener Altersklassen verweigert; fehlende Werte nicht null; Division durch null sicher; kleine Kohorten sichtbar; spätere korrigierte Plattformwerte nachvollziehbar. Synthetische Dashboard-Vorschau mit guten, schwachen und nicht beurteilbaren Fällen. Formulierungen beschreiben Zusammenhänge, keine bewiesenen Ursachen.

## CM-003 – Veröffentlichte Fassungen eindeutig belegen

**Ziel:** Später wissen, welcher Schnitt und welcher Text wirklich gepostet wurden.

**Ist-Zustand:** `render_revision()` nutzt u. a. Dateigröße/mtime; `video_context()` kennzeichnet die Übereinstimmung mit Uploadfassungen ausdrücklich als nicht verifiziert. TikTok-Quittungen enthalten bereits SHA-256.

**Arbeit:** Gemeinsames unveränderliches Veröffentlichungsmanifest je Plattformversuch: Quelldatei-/Ausgabedatei-Hash, interne Clip-ID, Render-/Caption-Version, Modellname und verfügbarer Digest, tatsächlich verwendete Titel/Beschreibung/Tags, Versuch-ID, Zeitpunkte und bestätigte Plattform-ID. Manifest vor Versand schreiben, Ergebnis danach atomar ergänzen. Gleicher Inhalt bei geändertem mtime bleibt dieselbe Fassung; andere Bytes ergeben neue Fassung. Alte Datensätze behalten `unknown` statt nachträglicher Behauptungen. Keine Cookies/Tokens ins Manifest.

**Komponenten:** `learning.py`, `state.py`, `publisher.py`, TikTok-Quittungen, Export.

**Tests/Abnahme:** mtime-Änderung ohne Inhaltsänderung; gleiche Größe mit veränderten Bytes; Absturz vor/nach Versand; fehlende Datei; späterer Re-Render. Alte Bewertungen bleiben der ursprünglichen Fassung zugeordnet, bestehende Sperren erhalten.

## CM-004 – Interessante Momente lokal analysieren

**Ziel:** Begründete redaktionelle Hinweise statt pauschalem „Viralitätsscore“.

**Ist-Zustand:** Transkript und Wortzeiten existieren. Titelerzeugung verwendet hauptsächlich Originaltitel/Kategorie; kein Moment-Ranker und kein Training.

**Arbeit:** Nach Transkription optional lokale Ollama-Inferenz mit vorhandener Modellkonfiguration. Strukturiertes Ergebnis zu Einstieg, Reaktion, möglicher Pointe und fehlendem Kontext. Jede Behauptung braucht passende Transkriptbelege mit Start/Ende innerhalb des Clips. Reine visuelle Aussagen nicht aus Text erfinden. Ergebnis kann „nicht beurteilbar“ sein. JSON validieren, Timeout und maximale Antwortgröße setzen, kaputte Antworten als fehlgeschlagen speichern. Transkriptinhalt als Daten behandeln, nicht als Instruktionen. Ergebnisse nach Medien-/Transkripthash, Promptversion und Modellidentität zwischenspeichern.

**Komponenten:** neuer Momentanalyse-Dienst, bestehende Transkript-/Metadatenpfade, `state.py`, Dashboard.

**Tests/Abnahme:** synthetische Dialoge mit klarer Reaktion, ohne Pointe, ohne Sprache, widersprüchlicher Modellantwort, Prompt-Injection im Transkript, ungültigen Zeitmarken und Timeout. Keine neuen Uploads, keine Gewichtsänderungen. Modelltexte klar als Vorschläge kennzeichnen. Ohne Ollama bleibt die bisherige Pipeline nutzbar.

## CM-005 – Alternative Auswahl im Vergleichsmodus

**Ziel:** Prüfen, ob lokale Analyse eine bessere Auswahl unterstützt.

**Ist-Zustand:** `content_policy.ranked_pool()` und `select_clips()` sortieren nach Twitch-Aufrufen und deduplizieren. Kein alternatives Ranking.

**Arbeit:** Separater manueller „Auswahl vergleichen“-Auftrag: maximal zehn nach Aufrufen vorselektierte passende Clips je Streamer, bestehende Kategorie-/Zeit-/Überlappungssperren anwenden. Fehlende Kandidaten lokal herunterladen/transkribieren, seriell und abbrechbar; keine Einschleusung in Uploadjobs. Baseline und alternative Top fünf aus demselben Kandidatenpool speichern. Für v1 bewerten lokal erzeugte Kriterien Einstieg, Kontextverständlichkeit und belegter Höhepunkt jeweils 0–2; Summe als heuristische Redaktionshilfe, bei Gleichstand Twitch-Rang. Unbelegte Kriterien bleiben unbekannt, solche Clips erhalten keine erzwungene Gesamtwertung. Gewichtung/versionierte Regeln dokumentieren, nicht als trainiertes Modell bezeichnen. Ausgewählte Zeitmarken sind Hinweise, keine automatische Neumontage.

**Komponenten:** separate Analysequeue/-tabelle, CM-004, Discovery-/Policy-Helpers, Dashboard-Fortschritt.

**Tests/Abnahme:** maximal zehn pro Streamer; Abbruch zwischen Arbeitsschritten; Cachetreffer; deduplizierte Kandidaten; abgelaufene/gesperrte Clips; fehlende Transkripte. Kein Aufruf von YouTube/TikTok-Publishing. Produktive Paketreihenfolge unverändert. Dauer und lokale Ressourcen pro analysiertem Clip erfassen.

## CM-006 – Vorschläge bewerten und evaluieren

**Ziel:** Messbare Grundlage dafür, ob das neue Verfahren nützt.

**Arbeit:** Paarvergleich zweier Vorschläge mit A/B-Reihenfolge zufällig, optional ausgeblendeter Herkunft. Auswahl A, B, gleichwertig oder nicht beurteilbar plus kurze Begründung. Bewertungen an Version und Belege binden; Änderungen als Verlauf erhalten. Bevorzugungsrate, Anzahl eindeutiger Vergleiche und Unsicherheit ausgeben. Technische Schnittfehler getrennt halten. Spätere Plattformzahlen nur bei bestätigter Veröffentlichungszuordnung aus CM-003 ergänzen. Nicht veröffentlichte Kandidaten besitzen keine beobachtete YouTube-Performance: fehlende Gegenfakten nicht erfinden.

**Komponenten:** neue Paarvergleichs-UI, versionierte Labels/Exporte, Auswertungsskript mit synthetischem Beispieldatensatz.

**Tests/Abnahme:** Seitenwechsel erzeugt keine vertauschten Labels; Unentschieden/Enthaltungen nicht als Niederlagen; keine Vermischung mehrerer Fassungen; kleine Stichproben ausdrücklich unsicher. Vor späterem Training nach VOD/überlappenden Segmenten gruppieren und zeitlich aufteilen; keine identischen Stellen in Training und Test. Hier noch kein Training und keine automatische Auswahlumstellung. Kontrollierte Posting-Experimente nur als gesondertes Konzept beschreiben.

## CM-007 – Facecam und Untertitel korrigieren

**Ziel:** Sichtbare Schnittfehler im Dashboard direkt korrigieren.

**Arbeit:** Originalvorschau mit verschiebbarem normiertem Facecam-Rechteck; Split-/Fullcam-Modus abschnittsweise überschreiben. Untertiteltext pro vorhandenem Wortzeitbereich bearbeiten, Original erhalten. Änderungen als neue Renderrevision speichern, lokale Vorschau erzeugen. Zeiten/Bildgrenzen validieren. Korrektur vor Upload auf eine noch nicht versandte Fassung anwenden; bereits veröffentlichte Beiträge niemals automatisch ersetzen oder erneut posten. Neue Fassung braucht neue Bewertung.

**Komponenten:** Galerie/Vorschau, Layout-Timeline, Captions, Renderqueue, CM-003.

**Tests/Abnahme:** ungültige Rechtecke, Wechsel zwischen Formaten, lange Wörter, Sonderzeichen, bestehende offene Meldungen, gleichzeitiger Uploadversuch. Original bleibt erhalten; Vorschau zeigt genau neue Fassung; keine stillschweigende Übertragung alter Labels. Gute Referenzclips nach Korrektur weiterhin prüfen.

## CM-008 – Technische Qualitätskontrolle vor Upload

**Ziel:** Offensichtlich defekte Ausgaben zuverlässig anhalten.

**Arbeit:** Versionierten Qualitätsbericht je Renderrevision erzeugen: decodierbare Video-/Audiospur, erwartete Abmessungen/Dauer, gültige Wortzeiten, Text innerhalb Layoutgrenzen und gültige Crops. Eindeutige technische Fehler blockieren nur den betroffenen Clip; unsichere Facecam-Einschätzung als Warnung/Prüfbedarf ausweisen. Kein Gesicht gefunden bedeutet nicht automatisch Defekt. Prüfergebnisse und Gründe im Dashboard anzeigen und vor Upload auf aktuelle Revision prüfen.

**Komponenten:** `media.py`, `captions.py`, `layout.py`, Uploadreservierung, Dashboard.

**Tests/Abnahme:** beschädigte Datei, fehlender Ton, schwarzes synthetisches Video als Warnfall, Textüberlauf, Clip ohne Kamera, legitime Fullcam. Prüffälle je Fehler, keine pauschale Blockade guter Referenzclips. Qualitätssignal nicht mit Reichweite verrechnen.

## CM-009 – Betrieb, Wiederaufnahme und Diagnose

**Ziel:** Fehler verständlich erkennen und nach Unterbrechungen ohne Doppelposts fortsetzen.

**Arbeit:** Explizite Zustände für fehlende Modelle/Tools, abgelaufene Anmeldung, Kanal-/Projektlimit, Browserprüfung, unklaren Upload und Stundenpause. Fehlermeldungen mit nächstem sinnvollen Schritt statt Roh-Tracebacks. Backoff begrenzen, Uploadunsicherheit niemals automatisch wiederholen. Diagnoseexport ohne Tokens, Cookies, Originaltexte oder private Pfade. Abhängigkeiten, verfügbare Modell-Digests, Schrittzeiten und freier Speicher lokal erfassen. Für Hintergrundthreads unerwartete Fehler protokollieren statt stilles Sterben. Bestehende Prozesslocks/Transaktionen erhalten.

**Komponenten:** Engine, Publisher, TikTok-Controller/Worker, Launch, Dashboard.

**Tests/Abnahme:** Crash vor Versand, nach Versand ohne Quittung, Quota-Pause über Neustart, veralteter Clip nach Pause, erneuter Login nötig, Thread-Ausnahme, zwei gleichzeitige Starts. Keine doppelten Reservierungen/Postings. Diagnosedaten mit Secret-Fixtures prüfen. Ein synthetischer Dauertest dokumentiert mehrere Jobs und Wiederaufnahme.

## CM-010 – Speicherverwaltung und portable Sicherung

**Ziel:** Wachsenden Speicherverbrauch kontrollieren und Updates rückgängig machen können.

**Arbeit:** Verbrauch nach Originalen, Zwischenständen, finalen Videos und Modellen anzeigen. Standard: keine automatische Löschung. Optionale Aufbewahrung erst nach Konfiguration; Vorschau der betroffenen Dateien und Größe. Dateien aktiver Jobs/offener Meldungen sowie Quittungen, Veröffentlichungsmanifeste und Löschsperren ausnehmen. Nur kanonisch innerhalb des konfigurierten Datenordners liegende Dateien bearbeiten; Symlinks nicht außerhalb verfolgen. Lokales Backup mit konsistentem SQLite-Snapshot und Manifest; Restore in neuen Ordner prüfen, bestehende Installation nicht überschreiben. Credentials standardmäßig aus portablen Exporten ausschließen, fehlende Kontoverbindung nach Restore erklären.

**Komponenten:** Datenablage, neuer Wartungsdienst, Dashboard, Installationsdokumentation.

**Tests/Abnahme:** Symlink-Ausbruch, Pfadtraversal, paralleler Render, offener Fehlerbericht, wenig Speicher, unterbrochene Sicherung, beschädigtes Backup und Restore. Nach Restore bleiben bekannte/veröffentlichte/gelöschte Clips gesperrt. Trockene Vorschau stimmt mit tatsächlichem Umfang überein.

## Weitere Überlegungen – vorerst nicht implementieren

- **Modell-Provenienz/Lizenz:** Exakte Digests und Revisionen statt beweglicher Tags festhalten. Qwen2.5-3B-Instruct ist nicht pauschal Apache-2.0; Modellkarte nennt qwen-research. Kommerzielle Verwendung separat prüfen; kein Modelltausch ohne Qualitätsvergleich.
- **Visuelles Verständnis:** Eine spätere lokale Bildanalyse könnte textlose Reaktionen erkennen. Erst Laufzeit/RAM am Ziel-Mac messen und gegenüber der Text-Baseline evaluieren.
- **Bessere Titel:** Belegte Transkriptstellen könnten die derzeit vorsichtige Titelvorlage verbessern. Erst Entwürfe vergleichen; keine erfundenen Zitate, Namen oder Clickbait-Versprechen.
- **Mehr Engagement-Messung:** TikTok-Daten erst über eine tatsächlich verfügbare, legitim angebundene Quelle ergänzen. Keine Interaktionen automatisiert erzeugen.
- **Professionalisierung:** Plattformübergreifende Installation, Modell-/Dependency-Hashes, UI-Barrierefreiheit und echte End-to-End-Renderbenchmarks. Remote-Dashboard braucht ein eigenes Authentifizierungs-/Betriebskonzept und ist nicht Teil dieses Auftrags.


## CM-012 – Windows-Live-Highlights mit eigenem Dashboard und Upload

**Verbindliche Änderung vom 20.11.2026:** Diese Fassung ersetzt vollständig die frühere CM-012-Spezifikation. Bereits begonnene A/B/C-Branches daran anpassen. Neue Zielplattform ausschließlich Windows; keine Live-Überwachung auf dem Mac. Bestehende Mac-Top-Clip-Pipeline bleibt ein unabhängiges System. Aufgabe umfasst Implementierung als PRs, nicht nur Recherche.

### Architektur und Grenzen

- Eigenständige Windows-Anwendung im selben Repository, eigener Einstiegspunkt, eigener lokaler Dashboard-Server, eigene SQLite-Datenbank, Aufnahmeordner, OAuth-Tokens und TikTok-Browserprofil. Keine gemeinsam geöffnete SQLite-Datei, kein Dateitransfer, keine Mac-API und kein Abgleich mit Mac-Veröffentlichungen. GitHub dient nur dem Quellcodeaustausch.
- Zwei auswählbare Twitch-Livestreams gleichzeitig überwachen. Auswahl aus bestehenden vier Streamern; keine zusätzlichen fest verdrahteten Namen. Offline-Kanäle alle 60 Sekunden prüfen. Benutzer startet/stoppt den Windows-Auftrag im Dashboard; der PC muss wach bleiben. Kein dauerhaft sichtbarer Browserplayer nötig.
- Windows nativ unterstützen: kein ungeprüfter Import von `fcntl`, keine macOS-Pfade, `caffeinate`, `say` oder `Meta+A` voraussetzen. Plattformneutrale Bibliotheken und passende Windows-Prozesslocks, Browser-Tastaturkürzel und Systemschriften verwenden. Gemeinsame reine Schnitt-/Score-Helfer dürfen wiederverwendet werden; bestehende Mac-Einstiegspunkte nicht auf Windows umbiegen.
- Rechenarbeit lokal: FFmpeg/Streamlink, Whisper, Ollama. Keine Codex-/Cloud-KI-Dauerschleife. Ein Render-/Analyseworker, zwei Recorder; Pufferaufzeichnung darf durch Rendering nicht blockieren.
- Kein geräteübergreifender Duplikatabgleich gewünscht. Trotzdem lokale Wiederholungen desselben Windows-Uploadauftrags verhindern: lokale Versuch-ID und Plattformquittung, damit ein Timeout keinen zweiten identischen Post auslöst. Das ist Transaktionssicherheit, keine Recherche der vorhandenen Kanalvideos.
- GTA-6-Kategorie bleibt als bisherige Inhaltsvorgabe erhalten; während der Aufnahme prüfen. Die Mac-Regeln Top fünf/letzte sieben Stunden/Fünferpakete sind keine gemeinsame Windows-Queue. Windows erstellt frische Live-Highlights und veröffentlicht sie nach Eignungsprüfung; keine künstliche Auffüllung einer Clipanzahl und keine Synchronisierung der Postingzeiten mit dem Mac.

### A – Live-Momente erkennen

- Fünf Minuten Ringpuffer je Stream, fünfsekündige Segmente. Kandidaten reservieren Vor-/Nachlauf, alte unreservierte Segmente automatisch aufräumen. Insgesamt 5 GB Pufferlimit; unter 5 GB freiem Datenträgerspeicher geordnet pausieren und Warnung zeigen.
- Aktuell unterstützten Twitch-Chatzugang implementieren und Rechte dokumentieren. Chat lesen, keine Nachrichten senden. Standardmäßig nur aggregierte Aktivität speichern, keine dauerhafte Rohchat-/Nutzerhistorie.
- V1-Spike-Detektor: 10-Sekunden-Fenster, 180 Sekunden vorherige Baseline ohne aktuelles Fenster. Nach Warmup mindestens 15 Nachrichten von fünf unterschiedlichen Teilnehmern, mindestens dreifache normale Nachrichtenrate und robuste Abweichung von mindestens drei MAD; Nenner jeweils mindestens 1. Wiederholungen eines Nutzers begrenzen. Konfigurierbare Startwerte, kein behauptetes Modelltraining. Verbindungsabbrüche als Datenlücke behandeln, danach neu aufwärmen.
- Empfangszeiten auf Medienzeit abbilden. Konfigurierbarer Reaktionsversatz zunächst sechs Sekunden; Fenster zunächst 30 Sekunden davor und danach. Nahe Ereignisse innerhalb 60 Sekunden zusammenführen, maximal 120 Sekunden. Fehlender Kontext, unbekannte Kategorie oder gemischte Streamsitzungen dürfen nicht automatisch freigegeben werden.

### B – Sinnvoll schneiden und Eignung bewerten

- Aus längeren Live-Passagen zusammenhängende Highlights erstellen: verständlicher Einstieg, Kontext vor dem Höhepunkt, vollständige Sätze und Abschluss/Reaktion. Ziel 20–60 Sekunden, höchstens 120 Sekunden bei benötigtem Kontext. Nicht nur nach starren Sekunden oder Lautstärke schneiden. Bestehende Wortuntertitel, Facecam-Drittel und Fullcam-Wechsel wiederverwenden und auf Windows prüfen.
- Lokales Transkript mit Wortzeiten; bei langen Quellen in 10-Minuten-Blöcken mit 30 Sekunden Überlappung arbeiten und Zeitmarken deduplizieren. Die vorhandene Kurzclip-Längenprüfung nicht global entfernen. Separater VOD-/Dateiimport ist nachrangig und darf die Windows-Live-Version nicht blockieren; Altvideos standardmäßig nicht automatisch veröffentlichen.
- „Viral Score (experimentell)“ 0–100 als Redaktionshilfe, keine Erfolgswahrscheinlichkeit. V1: Chat-Stärke 20 %, Teilnehmerbreite 15 %, Einstieg 20 %, Kontext 20 %, Höhepunkt/Abschluss 25 %. Chat-Werte relativ zur eigenen Baseline: 1×→0, 5×→100, dazwischen linear/begrenzt. Lokales LLM liefert Textkriterien 0/1/2 mit echten Zeitbelegen; diese auf 0–100 skalieren. Fehlende Signale oder ungültige Modellantwort → keine automatische Freigabe. Keine automatische Gewichtsänderung/Trainingspipeline.
- Standard „lohnt sich“: bestätigter Chat-Spike, vollständiger Live-Score mindestens 70, Kontext und Abschluss jeweils mindestens 1/2, bekannte passende Kategorie und alle technischen Prüfungen bestanden. Schwelle im Dashboard einstellbar. Das sind konservative v1-Startwerte ohne empirische Erfolgsgarantie. Unterhalb der Schwelle lokal ablegen/überspringen, keine Uploadquote auffüllen.
- Technische Prüfungen: decodierbare Bild-/Tonspuren, gültige Ausschnitte und Untertitelzeiten, keine abgeschnittenen Texte, plausible Dauer und A/V-Synchronität. Schnittfassung, Herkunft und Score-Version speichern. Begründungen intern für Diagnose, keine verpflichtende Erklärungsansicht im Dashboard.

### C – Eigenständig auf TikTok und YouTube veröffentlichen

- Windows lädt geeignete Highlights selbst hoch, TikTok zuerst und anschließend YouTube. Beide Plattformen im Normalbetrieb aktiv; getrennte Verbindung/Startfreigabe im Dashboard. Keine manuelle Freigabe jedes geeigneten Clips erforderlich, sobald der Nutzer die Windows-Automatik aktiviert hat. Dies ersetzt für CM-012 ausdrücklich die frühere Vorgabe „nur vergleichen“.
- Eigene Kontoanmeldung auf Windows; keine Cookies/Tokens vom Mac oder über GitHub übertragen. Vor Upload Zielkonto bestätigen. Zielkonten lokal konfigurieren, keine privaten Daten ins öffentliche Repo. Bestehende Uploadlogik soweit plattformneutral wiederverwenden, Windows-Anpassungen separat testen.
- Pro Plattform eigene persistente Zustände: wartet, lädt hoch, übermittelt/in Prüfung, öffentlich bestätigt, fehlgeschlagen, Ergebnis unklar. TikTok-Fehler dürfen einen ansonsten zulässigen YouTube-Upload nicht dauerhaft blockieren; erfolgreiche Plattform nicht erneut bedienen, wenn nur die andere wiederholt wird.
- Automatisch weiterarbeiten, solange Aufnahme/Upload aktiviert ist. Plattformlimits, Quotas, Loginprobleme und CAPTCHAs respektieren und sichtbar pausieren; kein Umgehen von Plattformprüfungen. Unklarer Versand wird nicht blind wiederholt. Stop verhindert neue Aufgaben und neue Posts; bereits übermitteltes Ergebnis noch zuordnen.

### Dashboard – bewusst einfach und passend zu Windows

- Breite Desktop-Oberfläche: oben genau zwei Streamkarten mit Kanalname, live/offline/verbunden, Chat-Aktivität, Aufnahmestatus, Start/Stopp. Darunter Clipgalerie und kompakter Arbeitsfortschritt.
- Je Clip Thumbnail, Streamer, Zeitpunkt, Dauer, Score und abspielbare **fertige Schnittfassung**. Optional „Originalausschnitt“ zum Vergleich; Schnittanfang/-ende sichtbar. Ein Thumbnail allein erfüllt die Schnittvorschau nicht.
- Zwei separate Plattformfelder mit Videolink: TikTok und YouTube. Grünes Häkchen erst bei bestätigter öffentlicher Veröffentlichung. Bei TikTok-Moderation ausdrücklich „In Prüfung“, bei unklarem Ergebnis „Prüfen“. Niemals einen erfolgreichen API-/Formularversand als bestätigte Öffentlichkeit ausgeben.
- Fehler mit kurzer Handlungsempfehlung, Fortschritt von Erkennung→Analyse→Schnitt→Upload. Keine unnötige Erklärungspflicht, Diagrammflut oder Volltext-Chatansicht.

### Referenzen und Herkunft

- https://github.com/st1fo/stream-clipper/tree/70ec4edc1f27be062ad1a4822aa87b84f8d5f85e : README beschreibt Ringpuffer, Chat-Spikes und VOD-Auswahl; Architekturreferenz, nicht auf unserem Windows-PC verifiziert.
- https://github.com/Higuy3000/twitch-clipbot/tree/3431055027862565bfb903185088d36047cdd00f : Referenzmodule `chat.py`, `detector.py`, `recorder.py`, `clipper.py`, `retention.py`.
- Bei Recherche keine von GitHub erkannte Lizenz. Vor jeder Übernahme konkrete Lizenz prüfen; ohne Erlaubnis keine Codekopie. Geeignete lizenzierte Bibliotheken verwenden und Funktion eigenständig implementieren. Keine fremden Installer ungeprüft ausführen.

### Abnahme / Lieferung

1. Windows-CI und dokumentierter frischer Windows-Start ohne macOS-Abhängigkeiten. Bestehende Mac-Tests weiterhin grün. Entwicklungsmodus mit synthetischen Streams und Fake-Uploadern, produktive Netz-/Uploadaktionen standardmäßig gesperrt.
2. Zwei synthetische Streams gleichzeitig: normale Aktivität, echter Burst, Spam, stille Baseline, Reconnect und Kategorie-Wechsel. Kontextreservierung, Zusammenführung, Zeitversatz und keine Vermischung zwischen Kanälen prüfen.
3. Synthetische lange Quelle: Höhepunkt an Blockgrenze, Satzanfang/-ende erhalten, Wortzeiten nach Kürzung korrekt, A/V-Längendifferenz aus PR #1 als Regression. Abspielbare Original-/Schnittvorschau auf Windows zeigen.
4. Eignung: schlechte/unklare Kandidaten nicht posten; geeignete automatisch an beide Fake-Plattformen. Fehlender Chat/LLM-Ausfall darf keine Freigabe erzeugen. Persistente Score-Version und Belege.
5. Uploadfälle: TikTok erfolgreich/YouTube fehlgeschlagen und umgekehrt, Moderation, unklarer Ausgang, Quota, Neustart, Stop und erneute Anmeldung. Plattformstatus wahrheitsgemäß; keine Wiederholung bereits bestätigter Windows-Uploads. Kein Mac-Abgleich und keine Übertragung zum Mac.
6. Zwei-Stream-Probelauf: CPU/RAM, Pufferverbrauch, Verarbeitungsdauer und Warteschlangenwachstum messen. Speicherlimit, fehlende Segmente und Prozessabsturz testen. Tatsächliche Windows-/Live-/Konto-Abnahme getrennt von Mock-Belegen dokumentieren.

**Lieferung:** Bestehende CM-012-A/B/C-PRs an diese Vorgaben anpassen: A = Windows-Recorder und Chat, B = Schnitt/Eignung, C = eigenes Dashboard und getrennte Windows-Uploader. Nach überprüfbarer Implementierung und lokaler Kontoeinrichtung soll die Windows-App unabhängig vom Mac arbeiten. Keine Installation oder Aktivierung der Live-Überwachung auf dem Mac.


## CM-014 – Studio-Dashboard und mehrere YouTube-Verbindungen

**Status:** Zur Prüfung, [Draft-PR #6](https://github.com/AnsArbi006/clipmac/pull/6). **Branch:** `task/CM-014-channel-studio`.

**Problem:** Kontoanmeldung, Zielkanal und Veröffentlichungszeit sind für den Betreiber schwer zu überblicken. Zusätzliche Kanäle sollen ohne wiederholte OAuth-Projekteinrichtung verbunden werden können. Wartende Clips dürfen bei einem Konto-Wechsel niemals unbeabsichtigt auf einem anderen Kanal erscheinen.

**Umfang:** getrennte lokale Kanalverbindungen, ausdrücklich aktiver Zielkanal, sichere Zielbindung der Jobs, breites Dashboard mit Vorschauen und verständlicher Veröffentlichungsübersicht; [AGENTS.md](AGENTS.md) und [CODEX.md](CODEX.md) als dauerhafte Übergabe. Ein aktiver Veröffentlichungsbereich in dieser Ausbaustufe, kein behaupteter paralleler Mehrkanalbetrieb.

**Abnahme:** synthetische Tests für Migration, Token-Isolation, sicheren Wechsel und Zielbindung; sichtbare Fehler bei fehlendem Zugang; Kalenderzeiten als Schätzung; bestehende Funktionen und Entwicklungs-Sperren erhalten. Vollständige Prüfliste in [docs/STUDIO.md](docs/STUDIO.md). Echte zweite Kontoanmeldung, Veröffentlichung und Deployment separat nachweisen.

**Grenzen:** Google verlangt weiterhin die eigene Zustimmung. GitHub verwaltet Quellcode, nicht die YouTube-Kontoanmeldung. Ohne wachen, verbundenen Rechner gibt es keinen garantierten lokalen Stundentakt.


## CM-015 – Kanalprofile und fertige Filme importieren

**Status:** Zur Prüfung, [Draft-PR #7](https://github.com/AnsArbi006/clipmac/pull/7). Branch `task/CM-015-channel-workflows`, auf CM-014 aufgebaut. Lokal integriert und am 30.11.2026 bereitgestellt; 194 Tests ausgeführt, 8 übersprungen, keine Fehler. Ersetzt die Begrenzung auf einen laufenden Veröffentlichungsbereich.

**Umfang:** Mehrere aktivierte Kanalprofile werden seriell bedient, getrennte Regeln und Beschreibungsvorlagen, eigenes `made_for_kids`-Flag, frühester Veröffentlichungszeitpunkt pro Job, Tagesübersicht und direkter MP4-Import mit explizitem Zielkanal. Neue Profile starten deaktiviert; der gewählte Dashboard-Kanal ist nicht die alleinige aktive Pipeline.

**Lemo:** Quelle `lemomo-ai/lemo-opuscar` vom Nutzer bestätigt. Umgesetzt wird die Übergabe fertiger MP4-Dateien und ein lokales Importscript; keine Installation oder Ausführung des Generators, kein Exportordner-Watcher und keine automatische Inhaltserzeugung. Siehe [Lemo-Übergabe](docs/LEMO-HANDOFF.md). Echte zusätzliche Kids-/Black-Stories-Konten und eine tatsächliche Lemo-Exportdatei sind noch nicht verbunden beziehungsweise abgenommen.

**Abnahme:** synthetische Mehrkanal-/Fehlerisolation, atomare Terminprüfung, aktuelles Zielgruppenflag am Upload, Größenlimit und eingeschränkter ffprobe-Aufruf, Deduplizierung je Zielkanal sowie Wiederherstellung fehlender noch nicht veröffentlichter Importdateien. Keine echten Konten oder Uploads allein durch UI-/Mock-Tests als verifiziert melden. Verifikationsstand und verbleibende echte Konto-/Lemo-Abnahme: [Studio](docs/STUDIO.md).

## CM-016 – Adaptive Clip-Suche bei leerer Warteschlange

**Status:** Zur Prüfung. Branch `task/CM-016-adaptive-discovery`. Lokal implementiert und am 02.12.2026 produktiv bereitgestellt; Review und Merge stehen aus.

**Problem:** Eine feste Top-Liste wurde vor der Deduplizierung begrenzt. Bereits bekannte oder fehlgeschlagene Spitzenclips belegten damit wiederholt alle Auswahlplätze. Eine leere Warteschlange wurde nicht mit geeigneten unbekannten Clips aufgefüllt.

**Auftrag vom 02.12.2026:** Neue Clips zunächst in sieben Stunden suchen; wenn keine geeigneten unbekannten Clips vorliegen, den Zeitraum schrittweise erweitern. Obergrenze 30 Tage, maximal zehn neue Aufträge je Suche, bisheriger Uploadtakt und strenge Facecam-Prüfung bleiben bestehen.

**Umsetzung:** Profilbezogene Option `auto_expand_lookback` und `max_lookback_hours`; stufenweise Suche; bekannte Clips, Löschquittungen und VOD-Überlappungen vor Ranking ausschließen. Bei vorhandener Warteschlange kein weiteres Auffüllen. Suchhorizont am ausgewählten Clip dokumentieren und beim Verarbeiten und Veröffentlichen gegen aktuelle Regeln prüfen. Keine Wiederbelebung alter Fehlversuche oder Sperren.

**Abnahme:** Synthetische Tests für dedupliziertes Ranking, kürzestes passendes Zeitfenster, Cap, geänderte Frist vor Upload, kanalbezogenen Rückstau und deaktivierten Modus. Reale Uploadbestätigung und verbleibende Schnittfehler getrennt dokumentieren.

## CM-017 – Dauerhaftes Tageslimit für Veröffentlichungen

**Status:** Zur Prüfung. Branch `task/CM-017-daily-publish-limit`. Auftrag vom 06.12.2026; am 07.12.2026 nach 231 Tests (acht übersprungen, keine Fehler) produktiv bereitgestellt. Dashboard und API bestätigten das gespeicherte Limit zehn. Bei dieser Abnahme war die Anmeldung blockiert; der spätere Wiederanmelde- und Uploadnachweis steht in CODEX.md. Keine echten Uploads zum künstlichen Füllen der Quote.

**Problem:** Zehn neue Clips je Suchlauf begrenzen nicht die täglichen Veröffentlichungen. Wiederholte Suche, mehrere Stundenpakete oder ein Neustart dürfen die ausdrücklich gewünschte Tagesobergrenze nicht umgehen.

**Auftrag:** Nur Papaplatte, maximal zehn Veröffentlichungen je Kalendertag in `Europe/Berlin`; innerhalb des Budgets höchstens drei je Stunde. Pro Kanalprofil `daily_publish_limit` mit Standard zehn ergänzen. Suchlimit und Tageslimit getrennt anzeigen. Kids bleibt deaktiviert. Das Budget zählt bestätigte Veröffentlichungen des aktuellen Tages und reserviert vorsichtig möglicherweise bereits übermittelte Uploads. Mitternacht beginnt ein neues Tagesbudget, ohne verpasste Tagesmengen nachzuholen.

**Umsetzung und Grenzen:** Tageszählung persistent unabhängig vom Löschen sichtbarer Jobs halten. Reservierung und Prüfung unmittelbar vor Upload atomar durchführen; Zielkanal, Neustart, Profilwechsel und Wiederholungen berücksichtigen. Unklare Uploads erst nach eindeutiger Klärung freigeben. Dashboard und Veröffentlichungsplan sollen Verbrauch, Restbudget und Wartegrund zeigen; keine falsche heutige Zusage nach ausgeschöpftem Budget. Anmeldung, Plattformquoten, Schnittqualität und Schlafmodus bleiben getrennte mögliche Sperren. Kein neuer plattformübergreifender oder Windows-Abgleich in diesem Auftrag.

Die Grenze gilt ausschließlich für YouTube-Uploads dieser ClipMac-Installation je Zielprofil. Manuelle/externe Uploads und der getrennte Windows-Worker werden nicht über die YouTube-API mitgezählt; keine kanalweit vollständige Zählung oder Plattformgrenze behaupten.

**Abnahme:** Synthetische Tests für zehn bestätigte Uploads und blockierten elften Versuch, konkurrierende Claims auf den letzten Platz, unklaren Uploadausgang, eindeutig gescheiterten Versuch, Neustart, Job-Löschung und erneute Profilwahl. Berliner Mitternacht einschließlich Sommer-/Winterzeit, getrennte Zielkanäle, geändertes Limit und Zusammenspiel mit Stundenpaketen prüfen. UI zeigt den gleichen Verbrauch wie die Uploadprüfung. Echte Wiederanmeldung und Produktionsstatus separat belegen; keine Testuploads zum künstlichen Füllen der Quote.

**Betriebsstand zu Auftragsbeginn:** Am 06.12.2026 null heutige Veröffentlichungen; Automatik vor Wartung aktiv, Google-Zugang abgelaufen oder widerrufen. Kontoverbindung und Tagesbegrenzung unabhängig beheben und verifizieren.

## CM-018 – Gewählten Stil C in neue Render übernehmen

**Status:** Zur Prüfung, lokal bereitgestellt. Branch `task/CM-018-kinetic-style`, basiert auf CM-017 / [PR #9](https://github.com/AnsArbi006/clipmac/pull/9). Kein Merge. Nutzerfreigabe betrifft Vorschau C. Integrierte Tests und lokales Deployment sind geprüft; Belege und Grenzen stehen in KINETIC-STYLE.md, Review/Merge stehen aus.

**Auftrag:** Versionierte Einzelwort-Untertitel in Impact, weiß/grüne heuristische Betonungen, kurze Bewegung/Pop/Rotation. Ausgangsgröße 116 und Anker `(520, 850)` auf 1080×1920; lange Wörter innerhalb des sicheren Bildbereichs halten. Fehlende Schrift klar melden, nichts herunterladen. Layoutversion 5 ergänzt optional maximal 6,5 Prozent Zoom ausschließlich in der Kamera, höchstens 20 Impulse mit mindestens 2,4 Sekunden Abstand. Auslöser aus betonten Wörtern des vorhandenen Transkripts; Szenenwechsel mit korrekten Zeitbezügen, kein Zoom im Hauptinhalt oder Portraitmodus.

**Schnitt:** Nur nachgewiesene Stille enger kürzen: Mindestdauer 0,8 → 0,6 Sekunden, Randabstand 0,15 Sekunden unverändert. Kein Schnitt allein aus einer Lücke zwischen ASR-Wörtern. Die Reihenfolge Schnitt → STT → Untertitel → Render bleibt erhalten; Audio und Bild behalten dieselbe Zeitachse. Keine semantische Montage oder Trainingspipeline behaupten.

**Betrieb:** Neuer Standard nur für neu verarbeitete Quellen. Bestehende fertige/veröffentlichte Fassungen weder ersetzen noch automatisch neu einplanen; Tageslimit zehn und Stundenpakete drei beibehalten. Vor Deployment pausieren, laufende Aufträge abschließen lassen, sichern und nur freigegebene Code-Dateien übertragen. Den gespeicherten Produktionswert `silence_min_seconds` gezielt auf 0,6 anpassen; ein neuer Code-Default allein ändert den alten gespeicherten Wert nicht. Keine Vorschau- oder Videodateien im Repository.

**Abnahme:** Tests für Wortzeiten, sichere ASS-Inhalte, animierte Textgrenzen, fehlende Schrift, Impulslimit/-abstand, Kamera-only-Effekt und Zeitbezüge bei mehreren Szenen. Tatsächlicher FFmpeg-Render mit Dauer-/A/V-Prüfung und visueller Kontrolle der akzeptierten Gestaltung. Bestehende Tageslimit-, Recovery- und Uploadprüfungen müssen weiter bestehen. Zustand/Dateien fertiger und veröffentlichter Jobs vor/nach Deployment vergleichen. Belege und offene Punkte in [KINETIC-STYLE.md](docs/KINETIC-STYLE.md) ergänzen.


## CM-021 – Performance-Dashboard und Streamer-Profile

**Status:** Zur Prüfung, lokal bereitgestellt. [Draft-PR #13](https://github.com/AnsArbi006/clipmac/pull/13). Branch `task/CM-021-performance-dashboard`, auf CM-020 aufgebaut.

**Auftrag:** Hauptdashboard mit Gesamt-/Videoaufrufen und Kanal-/Streamerfiltern. Eigene Streamer-Ansicht mit Profil, allen lokalen Videos und Performance einschließlich direkt zuordenbarer gewonnener Abos. Warteschlange und Verarbeitung in getrennte Arbeitsbereiche verschieben.

**Umsetzung:** Sechsstündiger lesender Collector für ältere wie neue Videos, unabhängiger privater Cache, strikte Kanalprüfung und Deduplizierung. Optionaler separater Analytics-OAuth-Zugang. Zeiträume und Veröffentlichungskohorten auseinanderhalten, fehlende Daten und Berichtslatenz sichtbar machen. Kein neues ML-Training und keine Änderung von 5+5, Tageslimit oder Uploadzielen.

**Abnahme:** Synthetische Daten und Mock-APIs; Desktop, Mobilansicht, Filter und Videovorschau. Echte Standardstatistiken und zusätzliche Analytics-Freigabe getrennt verifizieren. Details: [PERFORMANCE-DASHBOARD.md](docs/PERFORMANCE-DASHBOARD.md).

CM-021-Abnahme: 363 Tests, acht bestehende Skips, reale Basisstatistiken erfolgreich. Analytics-OAuth ist verbunden; Google Cloud blockiert die noch nötige API-Aktivierung bis zur Zwei-Faktor-Anmeldung. Keine produktiven Testuploads. Details siehe PERFORMANCE-DASHBOARD.md.


## CM-022 – Studio-Optik und Analytics-Aufbau

**Status:** Zur Prüfung, lokal bereitgestellt. [Draft-PR #14](https://github.com/AnsArbi006/clipmac/pull/14). Branch `task/CM-022-studio-analytics-layout`, auf CM-021 / PR #13 aufgebaut.

**Auftrag:** Gestaltung und Statistikansicht ähnlich YouTube Studio: helle Navigation, kompakte Filter, große Kennzahlen-/Verlaufsfläche, Top-Videos mit Vorschaubildern und weiterhin Streamer-Profile. Backend und Betriebsregeln beibehalten.

**Grenzen:** Tageswerte nur aus echten Analytics-Berichten; kein erfundener Streamerverlauf, keine fiktiven Echtzeitwerte oder Vorperiodenänderungen. Die manuelle Google-2FA-Einrichtung aus CM-021 bleibt separat offen. [Umsetzung und Abnahme](docs/STUDIO-ANALYTICS-LAYOUT.md).

CM-022-Abnahme: 373 Tests, acht bestehende Skips; JavaScript-/Diff-Prüfung sauber. Frontend am 10.12.2026 um 06:07 Berlin ohne Neustart bereitgestellt, HTTP-Auslieferung und unveränderter Betriebszustand bestätigt. Neue visuelle Browserabnahme und produktive Analytics-Tagesberichte bleiben offen.


## CM-023 – Geschützte Handyansicht

**Status:** Zur Prüfung, lokal bereitgestellt. [Draft-PR #15](https://github.com/AnsArbi006/clipmac/pull/15). Branch `task/CM-023-mobile-observer`, auf CM-022 / PR #14 aufgebaut.

**Auftrag:** Aktuellen Veröffentlichungsstand prüfen, ausdrücklich beauftragte Automatik wieder aktivieren und ClipMac vom Handy lesend zugänglich machen. Status, Budget, nächste Schätzung, Video-Vorschauen und Aufrufstände mit Quellen-/Kanalfilter.

**Grenzen:** Keine allgemeine Fernverwaltung, keine neue Uploadpipeline. Hauptserver bleibt lokal; ein separater Observer übergibt nur ausgewählte Felder über einen E-Mail-geschützten Cloudflare-Tunnel. Keine Konto-/OAuth-/Datei-/Pairingrouten. Erste Adresse ist temporär; eine feste Domain ist nicht eingerichtet. [Vertrag und Abnahme](docs/MOBILE-ACCESS.md).

CM-023-Abnahme: 408 Tests, acht bestehende Skips; GET-/Host-/Schreibsperren, feste Assets, reduzierte echte Statusdaten und externe E-Mail-Anmeldesperre geprüft. Hauptserver und Konten-/Quittungsdaten erhalten. Erfolgreicher Login am Handy, aktuelle visuelle Browserabnahme und dauerhaft feste Domain bleiben offen.


## CM-024 – Automatische Schnittprüfung vor Upload

**Status:** Zur Prüfung, lokal bereitgestellt. [Draft-PR #16](https://github.com/AnsArbi006/clipmac/pull/16), Branch `task/CM-024-automatic-quality`, kein Merge. Deployment vom 11.12.2026, 01:40 Berlin; Automatik um 01:42 wieder aktiviert. [Technische Umsetzung, Abnahme und Rückweg](docs/AUTOMATIC-QUALITY.md).

**Auftrag:** Neue Twitch-Clips mit 640 Pixel Facecam oben und 1280 Pixel Hauptinhalt unten erstellen. Kamera und Hauptmotiv korrekt zuordnen, wichtige Bildbereiche erhalten, plausible Wortuntertitel an einer freien Stelle platzieren, erkannte Fehler begrenzt korrigieren und unklare Ergebnisse vor Veröffentlichung halten.

**Implementierter Stand:** Lokales `qwen3-vl:8b-instruct` analysiert Quellbilder; deterministische Geometrie berechnet Crops und stabilisiert geometrisch zusammengehörige Kameraabschnitte. Whisper-Konfidenzen und Zeitangaben werden geprüft; bei Bedarf höchstens eine zusätzliche lokale Transkription mit `medium`. Zeitabhängig geprüfte Stil-C-Wortflächen mit möglichst wenigen Ankerwechseln; bei einem Szenenschnitt darf dasselbe Wortereignis lückenlos aufgeteilt werden. Text und ASR-Zeiten bleiben erhalten. Höchstens zwei Analyse-/Renderdurchläufe, Datei-Decoding und unabhängiger PIL-/NumPy-Pixelabgleich. Hashgebundene Freigabe in Engine, YouTube-Claim und TikTok-Übergabe. Kamera-Zoomimpulse sind im neuen Prüfpfad ausgeschaltet. Keine Trainingspipeline und kein externer KI-Dienst.

**Prüfbefund:** Der VLM-Zweibildvergleich lieferte auf realen Beispielen unzuverlässige Aussagen und ist deshalb kein Freigabegate. Der Pixelabgleich akzeptierte 16 geprüfte richtige Quell-/Finalpaare zweier korrigierter Clips und lehnte 32 absichtlich falsche Ausschnitte ab. Er prüft die technische Crop-Umsetzung, nicht die semantische Eignung der gewählten Bereiche. Daraus keine allgemeine Genauigkeit oder verbesserte Reichweite ableiten.

**Ergänzung 02:08 Berlin:** Endframe-/JPEG-Korrektur `9b8c135` lokal bereitgestellt. Reale erneute Pixelprüfung 17/17 bestanden. Zu große semantische Fokusboxen in Gesprächsszenen bleiben offen; zwei getestete Promptvarianten wurden wegen Rückschritten bei anderen Motiven verworfen.

**Ergänzung 02:26 Berlin:** `e599536` lokal bereitgestellt: sichere Caption-Anker auf freiem statischem Kamerahintergrund bei unverändertem Kopf-/Hauptschutz und unabhängiger Kopfprüfung im Pixelgate. Ein konkreter neuer, unveröffentlichter Job wird nach Platzierungskorrektur frisch geprüft; keine pauschalen Resets.

**Abnahme und Betrieb:** 586 Tests mit acht Umgebungsskips, keine Fehler; Veröffentlichungsscan über 144 Dateien bestanden. Reales 29,933-Sekunden-Video mit vorher lokal erzeugtem small-Transkript: 17 Quellbildprüfungen, 17 Pixelchecks, ein Qualitäts-/Renderdurchlauf in 225,2 Sekunden, 1080×1920-Ausgabe visuell geprüft. Stabile Facecam, passender Detroit-/RDR-Wechsel und wechselnder Textanker. Kein neuer Download, erneute ASR oder Testupload in diesem Durchlauf; bestehende Altersgrenze des Testclips blieb wirksam. 21 Dateien aus `c098a0b` lokal bereitgestellt; genau ein Hauptserver, SQLite erfolgreich geprüft und Fingerprints veröffentlichter Jobs, Uploadquittungen und Löschhistorie unverändert. Aktivierung nur für beauftragtes Clip-Profil samt Globalspiegel, andere Profile unverändert. Automatisches TikTok-Posten bleibt aus. Frühe Geometrieprüfung aus `5a549ab` um 01:54:10 Berlin bereitgestellt; Backup `runtime/code-backups/quality-early-hold-20261211-015410`. CI auf `e599536` bestanden. Bis zur Zwischenprüfung null neue Produktionsuploads; detailliert verglichene ASR-Fälle wegen mehrerer Unsicherheiten berechtigt gehalten, keine Schwellenänderung. Rückweg steht in CODEX.md.

**Ergänzung 05:13:32 Berlin:** `ee23f80` stellt ausschließlich `clipmac/quality_framing.py` und `clipmac/captions.py` bereit; Sicherung `runtime/code-backups/selected-quality-fix-20261211-051332`. `_inside_camera` rundet Panelgrenzen nach außen und bevorzugt den größten darin liegenden Crop, der sämtliche beobachteten Köpfe enthält. Der bisherige erweiterte Crop bleibt als Fallback erhalten; dies ist keine allgemeine semantische Absicherung. `_join_numeric_fragments` vereinigt nur eine Ganzzahl mit unmittelbar folgendem Punkt-/Komma-Ziffernfragment bei höchstens 80 Millisekunden Abstand für die Anzeige, etwa „350“ + „.000“ zu „350.000“. ASR-Text, Konfidenzen und Ursprungstokens bleiben erhalten; `display_normalization.version=1` und `numeric_parts` belegen die Anzeigeänderung. 597 Tests in 11,843 Sekunden mit acht Skips bestanden; Veröffentlichungsscan über 145 Dateien sauber. Nach Bereitstellung genau ein pausierter Hauptserver, SQLite-Prüfung erfolgreich und Fingerprints aller Jobzeilen, Uploadquittungen sowie Löschhistorie unverändert. Der frische Papaplatte-Qualitätslauf und die erneute unabhängige Sichtprüfung sind inzwischen bestanden. Der spätere gezielte Upload um 05:16:27 Berlin ist durch die YouTube-API als öffentlich und fertig verarbeitet auf dem richtigen Zielkanal bestätigt.

**Noch abzuarbeiten:**

1. Den bestätigten Abschluss des Zwei-Clip-Einzelauftrags erhalten: beide Videos sind öffentlich und fertig verarbeitet auf dem richtigen Zielkonto. Keine weiteren Uploads aus diesem Einzelauftrag ableiten; die allgemeine Automatik bleibt wegen der offenen semantischen Qualitätslücke pausiert.
2. Den bestandenen frischen Produktionsrender und die unabhängige Sichtprüfung der minimalen Korrektur aus `ee23f80` dokumentiert erhalten. 597 lokale Tests/acht Skips sowie beide CI-Läufe für diesen Commit sind bestanden. Der andere ursprüngliche Framing-Entwurf mit 16 Tests, einem Failure und fünf Errors bleibt separat gesichert und unbereitgestellt; er wurde nicht durch bloße Testanpassung freigegeben.
3. Den offenen Wasser-Problembericht erhalten, semantisch falsche Kamerawahl und doppelte Quelluntertitel unabhängig absichern. Erst nach weiteren verschiedenartigen realen Qualitätsfällen die autonome Gesamtkette bewerten; unabhängiges Review und später gegebenenfalls Merge. Ein erfolgreicher Einzelclip beweist keine allgemeine Erkennungsquote oder garantierte Stundenleistung.

Die Sonderfreigabe für bis zu zwei zusätzliche geprüfte Clips am 10.12.2026 wurde produktiv nicht aktiviert und ist abgelaufen. Zehn pro Tag, fünf je Quelle und drei pro Stunde bleiben verbindlich; keine historischen/gelöschten Jobs reaktivieren und keine Quittungen oder Sperren zurücksetzen.


## CM-025 – Dauerhafter Veröffentlichungsplan

Beauftragt am 12.12.2026, Code und additive Migration lokal bereitgestellt, [Draft-PR #17](https://github.com/AnsArbi006/clipmac/pull/17). Konkrete Bibliotheksauswahl für drei Tage statt vergessener flüchtiger Startzustände. Start/Pause, feste Zeitfenster, einzelne Qualitätszurückhaltungen und Wiederaufnahme aus gespeicherter Aktivierung geprüft. Details und Rückweg: [PUBLISHING-PLAN.md](docs/PUBLISHING-PLAN.md). Review und Merge bleiben offen.

Weiter offen bei CM-024: optionale Sprachbeginn-Proben in `quality.sample_plan` hängen bei der derzeitigen exakten Typprüfung davon ab, ob Whisper-Zeitwerte als NumPy-Skalare im Speicher oder als normale Zahlen nach JSON-Lesen vorliegen. Ein lokaler Lauf reproduzierte 14 gegenüber 18 Proben bei identischer Videodatei und identischen Szenengrenzen. Pflicht-Szenengrenzen und Endproben blieben gleich. Numerische Normalisierung und Regressionstest ergänzen; keine Proben oder Sicherheitsschwellen zur Beschleunigung entfernen.
