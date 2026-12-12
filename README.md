# ClipMac

## Aktueller Auftrag: gespeicherter Veröffentlichungsplan (CM-025)

Stand 12.12.2026: Der Betreiber hat einen mehrtägigen Plan aus unveröffentlichten Bibliotheksclips beauftragt. CM-025 ergänzt eine konkrete, dauerhaft gespeicherte Auswahl mit festen Zeitfenstern, Wiederaufnahme nach Serverneustart und Einzelhaltung fehlerhafter Clips. Die freie Suchautomatik bleibt von diesem begrenzten Plan getrennt. Bestehende Tages-, Quellen-, Stunden-, Qualitäts-, Eigentums- und Duplikatsprüfungen bleiben verpflichtend.

CM-025 ist **Zur Prüfung, lokal bereitgestellt und als begrenzter Plan aktiv**: [Draft-PR #17](https://github.com/AnsArbi006/clipmac/pull/17), Branch `task/CM-025-publishing-plan`, Code `d030819`, kein Merge. Am 12.12. wurden 18 konkrete Bibliotheksclips für den 12.–14.12. eingeplant, sechs pro Tag und je drei pro Quelle. Die Aktivierung wurde bei gestopptem Server gespeichert und beim anschließenden Start automatisch wieder aufgenommen. 645 Tests mit acht Skips sowie beide GitHub-CI-Läufe erfolgreich. Der erste regulär vom Plan ausgelöste Upload um 01:34 Berlin ist auf dem richtigen Kanal als öffentlich und vollständig verarbeitet bestätigt; ein anderer Clip blieb einzeln wegen unsicherer Untertitel zurück. Weitere Termine sind noch nicht abgenommen. Uploadstand und Grenzen: [docs/PUBLISHING-PLAN.md](docs/PUBLISHING-PLAN.md). Historische Betriebsangaben weiter unten beschreiben ihren jeweiligen Zeitpunkt.

## Historischer Abnahmestand vom 11.12.: zwei Einzeluploads

Stand 11.12.2026: **Die allgemeine Veröffentlichungsautomatik bleibt pausiert.** Ein Wasser-Clip bestand 15 technische Pixelprüfungen, fiel aber bei der visuellen Abnahme durch: zu großer Kameracrop mit Browser-/Chatfläche und übersehene eingebrannte Quelluntertitel führten zu doppeltem Text. Dieser belegte falsche positive Qualitätsbefund bleibt durch einen offenen Problembericht gesperrt. Die technische Umsetzung ist noch keine zuverlässige autonome Schnittfreigabe.

Der neuere ausdrückliche Einzelauftrag ist veröffentlicht: **genau zwei YouTube-Shorts, einer von Papaplatte und einer von ohnePixel**. Beide wurden nach aktueller Quellen-/Altersprüfung, bestandenem Qualitätsbeleg und unabhängiger visueller Kontrolle gezielt hochgeladen. Die YouTube-API bestätigt für beide das richtige Zielkonto, öffentliche Sichtbarkeit und abgeschlossene Verarbeitung (`uploadStatus=processed`, `processingStatus=succeeded`). Die Korrektur des Papaplatte-Ausschnitts und der Zahlendarstellung bestand vor dem Upload acht Quell- und acht Pixelprüfungen in 125,36 Sekunden sowie die erneute Sichtprüfung. Lokal zählen heute zwei Veröffentlichungen, eine je Quelle, mit acht verbleibenden Tagesplätzen und ohne offene Reservierungen. Dieser betreute Einzelauftrag ist kein Nachweis einer zuverlässigen autonomen Gesamtkette. Die allgemeine Automatik bleibt pausiert; Tages-, Quellen- und Stundenbudgets bleiben unverändert.

Seit 11.12.2026, 05:13:32 Berlin, sind die gezielten Korrekturen aus `ee23f80` bereitgestellt: Kameracrops bevorzugen Platz innerhalb der Panelgrenzen, und zusammengehörige Zahlfragmente werden gemeinsam angezeigt. 597 Tests mit acht Umgebungsskips bestanden; Veröffentlichungsscan über 145 Dateien sauber. Beide GitHub-CI-Läufe für `ee23f80` sind erfolgreich abgeschlossen. Ein anderer, zuvor erprobter Framing-Entwurf mit einem Failure und fünf Errors in 16 Tests wurde separat gesichert und **nicht bereitgestellt**. Die datierten Betriebsangaben weiter unten sind Historie und kein Nachweis einer laufenden allgemeinen Veröffentlichungsautomatik.


[![Tests](https://github.com/AnsArbi006/clipmac/actions/workflows/tests.yml/badge.svg)](https://github.com/AnsArbi006/clipmac/actions/workflows/tests.yml)

Lokale Twitch-zu-Shorts-Pipeline für macOS: Clips auswählen, Stille kürzen, Hochformat mit Facecam erzeugen, deutsche Wortuntertitel einbrennen und über verbundene Konten veröffentlichen. Diese öffentliche Entwicklungskopie enthält **keine Konten, Clips oder produktiven Betriebsdaten**.

**Nächster Entwickler:** [Aufgaben.md](Aufgaben.md) → [Startauftrag](docs/STARTAUFTRAG.md) → [AGENTS.md](AGENTS.md).

## Automatische Qualitätsprüfung vor Upload

CM-024 ist **Zur Prüfung, lokal bereitgestellt** seit 11.12.2026, 01:40 Berlin: [Draft-PR #16](https://github.com/AnsArbi006/clipmac/pull/16), kein Merge. Der Pfad kombiniert lokale Quellbildanalyse mit Qwen3-VL 8B, Whisper-Konfidenzprüfung mit begrenzter medium-Wiederholung, deterministische Crops und einen unabhängigen Pixelabgleich des fertigen Renders. Unklare Ergebnisse bleiben gesperrt; höchstens zwei Analyse-/Renderdurchläufe. Das 640/1280-Layout und Stil-C-Untertitel bleiben. Zusammengehörige Kameraabschnitte werden stabilisiert; Untertitel können ihren geprüften Anker am Szenenwechsel ändern. Kamera-Zoomimpulse sind in diesem Prüfpfad ausgeschaltet.

Ein realer Qualitäts-/Renderdurchlauf auf einem bereits geschnittenen 29,933-Sekunden-Clip bestand 17 Quellbildprüfungen und 17 Pixelchecks in einem Durchlauf, Dauer 225,2 Sekunden. Die 1080×1920-Ausgabe wurde visuell geprüft. Dafür wurde ein zuvor lokal erzeugtes Whisper-small-Transkript verwendet; Download, erneute ASR und Upload waren nicht Teil dieses Runs. Im statischen Qualitätspfad dürfen Untertitel freie Kamerahintergründe nutzen; vollständige Köpfe und Hauptinhalte behalten 16 Pixel Schutzabstand. Zusätzliche Anker werden bei Bedarf aus geprüften Grenzen abgeleitet, ohne die Schrift zu verkleinern. Der Bildexport verwendet geprüfte frische JPEGs und vermeidet Endproben hinter dem letzten Frame. Zusätzlich: 586 Tests mit acht Umgebungsskips und Veröffentlichungsscan über 144 Dateien; CI auf `e599536` bestanden. Die frühe Geometrieprüfung wurde am 11.12.2026 um 01:54:10 Berlin nachgerüstet. Bis zur Zwischenprüfung null neue Produktionsuploads; untersuchte ASR-Fälle bleiben nach Detailprüfung berechtigt zurückgehalten. Kein Nachweis einer Fehlblockade allein durch einen isolierten Konfidenzwert und keine Schwellenänderung. Der Pixelabgleich belegt Crop-Umsetzung, keine allgemeine semantische Genauigkeit; es gibt kein eigenes Modelltraining. [Vertrag, Nachweise und Grenzen](docs/AUTOMATIC-QUALITY.md).

Die gezielte Ergänzung `ee23f80` bevorzugt Kameracrops innerhalb nach außen gerundeter Panelgrenzen, sofern alle beobachteten Köpfe hineinpassen. Der bisherige erweiterte Fallback bleibt. Benachbarte Zahlfragmente wie „350“ und „.000“ werden als eine Zahl angezeigt; Originaltranskript und ASR-Konfidenzen ändern sich dabei nicht. Die aktuelle echte Render-/Sichtprüfung ist im Abnahmestand oben dokumentiert.

Die zuvor beauftragte Automatik wurde um 01:42 Berlin zunächst wieder aktiviert und später nach der belegten semantischen Fehlfreigabe pausiert. Der aktuelle betreute Einzelauftrag steht oben. Automatisches TikTok-Posten bleibt deaktiviert. Das normale Budget bleibt zehn Veröffentlichungen pro Berliner Kalendertag, fünf je Quelle und höchstens drei pro Stunde. Die zusätzliche Freigabe vom 10.12.2026 wurde produktiv nicht aktiviert und ist abgelaufen.

## ClipMac Studio

CM-023 ergänzt eine schreibgeschützte Handyansicht mit Veröffentlichungsstand, Tagesbudget, Warteschlange und Videozahlen. Ein separater, E-Mail-geschützter Tunnel vermeidet eine VPN-App am Handy. Die erste Adresse ist temporär; der Mac muss erreichbar bleiben. [Einrichtung und Grenzen](docs/MOBILE-ACCESS.md).

CM-022 richtet die Analyseansicht an der Struktur von YouTube Studio aus: helle Oberfläche, große Kennzahlen-/Verlaufsfläche und Top-Videos. Tagesverläufe benötigen passende Analytics-Berichte; fehlende Werte bleiben sichtbar. [Aufbau und Grenzen](docs/STUDIO-ANALYTICS-LAYOUT.md).

CM-021 ergänzt ein Performance-Dashboard und Streamer-Profile: aktuelle Kanal- und Videozahlen, Quellenvergleich und optionale YouTube-Analytics-Zeiträume mit direkt zuordenbaren Abos. Warteschlange und Verarbeitung liegen im separaten Betriebsbereich. [Datendefinitionen und Grenzen](docs/PERFORMANCE-DASHBOARD.md).

CM-020 ordnet das Studio in getrennte Arbeitsbereiche: Übersicht, Warteschlange, Videobibliothek, Kanäle & Regeln, Import, Integrationen und Aktivität. Kanalbezogene Tagesbudgets und konkrete Wartegründe stehen direkt neben den nächsten Videos. Große Vorschauen, Such- und Statusfilter erleichtern die Schnittbewertung. [Aufbau und Abnahme](docs/STUDIO-REWORK.md).

Das Studio verwaltet mehrere verbundene YouTube-Kanäle mit eigenen Regeln, Zielgruppenflag und Warteschlangen. Aktivierte Profile werden abwechselnd von seriellen Workern bedient; die ausgewählte Ansicht ist unabhängig davon. Der Veröffentlichungsplan zeigt Vorschauen, Schätzzeiten und Wartegründe. Fertige MP4-Dateien, etwa aus Lemo-Opuscar, lassen sich einem Zielkanal übergeben und frühestens zu einem gewählten Zeitpunkt veröffentlichen. Ein bestehender OAuth-Client kann für weitere Google-Anmeldungen wiederverwendet werden. Bereits eingeplante Videos behalten ihren Zielkanal.

- Bedienung und Grenzen: [Studio](docs/STUDIO.md)
- Fertige Generator-Videos übernehmen: [Lemo-Übergabe](docs/LEMO-HANDOFF.md)
- Gewählter Videostil C und offene Abnahme: [Kinetic Style](docs/KINETIC-STYLE.md)
- Einstieg für weitere Codex-Chats: [CODEX.md](CODEX.md)
- Betriebs- und Sicherheitsregeln: [AGENTS.md](AGENTS.md)

Die Konten werden nur lokal gespeichert und sind nicht Bestandteil dieses Repositories. Die einmalige Google-OAuth-Grundeinrichtung bleibt erforderlich. Kalenderzeiten sind Prognosen, keine garantierten Veröffentlichungen.

### Tagesbegrenzung (CM-017)

Der Auftrag vom 06.12.2026 begrenzt den Papaplatte-Betrieb auf **höchstens zehn Veröffentlichungen je Kalendertag in Europe/Berlin**; innerhalb dieses Budgets bleiben höchstens drei pro Stunde erlaubt. CM-017 ergänzt dafür `daily_publish_limit` pro Kanalprofil mit Standard zehn. Die Zahl neuer Clips je Suche bleibt eine eigene Einstellung und darf das Tagesbudget nicht ersetzen.

Persistente Uploadreservierungen und Verbrauchszählung bleiben bei Job-Löschung oder Neustart erhalten; das Dashboard zeigt Verbrauch und Wartegrund. Ein unklarer Upload gibt keinen vermeintlich freien Platz zurück. Mitternacht beginnt den nächsten Kalendertag; ausgefallene Tage werden nicht nachgeholt. Am 07.12.2026 nach synthetischen Grenztests lokal bereitgestellt; Nachweise stehen in [Studio](docs/STUDIO.md). Die damalige Anmeldesperre wurde später am selben Tag behoben; datierter Wiederanmelde- und Uploadnachweis in [CODEX.md](CODEX.md), keine Garantie dauerhafter Kontoverbindung.

Die Grenze gilt für YouTube-Uploads dieser lokalen Installation je Zielprofil. Manuelle/externe Uploads und der separate Windows-Worker werden nicht per API mitgezählt. Sie ist keine globale YouTube-Grenze und kein vollständiger Kanalzähler.

### Gewählter Videostil C (CM-018)

Der Nutzer hat eine lokale Vorschau mit bewegten Einzelwort-Untertiteln in Impact, weiß/grünen Betonungen und sparsamen Kamera-Zoomimpulsen gewählt. CM-018 übernimmt diese Gestaltung für neue Render: Untertitelversion 3, Layoutversion 5 und Stillepausen ab 0,6 Sekunden. Die Kameraimpulse bleiben auf höchstens 6,5 Prozent begrenzt; der Hauptinhalt wird dadurch nicht gezoomt. Betonungen folgen festen Regeln, keiner trainierten Qualitäts- oder Viralitätsbewertung.

Bestehende fertige und veröffentlichte Videos behalten ihre Fassung. Tageslimit zehn und Stundenpakete drei bleiben erhalten. Am 07.12.2026 lokal bereitgestellt: 251 Tests, acht bestehende Umgebungsskips, keine Fehler; ein lokaler Render mit der vollständigen Pipeline bestätigt den neuen Stil. Review und Merge stehen aus, keine Testveröffentlichung. Details: [KINETIC-STYLE.md](docs/KINETIC-STYLE.md).

## Schnellstart für Entwicklung (ohne Konten)

Voraussetzungen: Git, macOS und Python **3.10–3.12** (CI: 3.11). Ein unversioniertes `python3` kann eine andere Version sein. Die Untertitel verwenden lokal installierte macOS-Systemschriften: Impact für den neuen Stil C, Arial Bold für bisherige Fassungen. Die benötigte Schrift muss vorhanden sein; CM-018 meldet fehlendes Impact ausdrücklich und lädt keine Schrift herunter. Für JavaScript-Prüfungen zusätzlich Node.js 22.

```sh
git clone --recurse-submodules https://github.com/AnsArbi006/clipmac.git
cd clipmac
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m clipmac.dev
```

Dashboard: **http://127.0.0.1:8769**. Es enthält drei ausdrücklich synthetische Beispielkarten und erfundene Performance-Messwerte. Ohne FFmpeg gibt es Vorschaubilder, aber keine abspielbaren Videos. Optional mit installiertem FFmpeg und einem frischen Datenverzeichnis:

```sh
.venv/bin/python -m clipmac.dev --data-dir .clipmac-dev/video-demo --with-video
```

Dies erzeugt kurze Farbmuster mit Testton. Keine Streamer-Videos und kein Modell werden heruntergeladen. Der Entwicklungsmodus startet kein Ollama. Stoppen: Strg+C im Terminal.

## Entwicklungsmodus und Datenverzeichnis

- `python -m clipmac.dev` setzt `CLIPMAC_DEV=1` vor dem Import der Anwendung und verwendet standardmäßig `.clipmac-dev/`.
- `--data-dir` bzw. `CLIPMAC_DATA_DIR` bestimmt einen eigenen Datenordner. Im Entwicklungsmodus muss dieser leer oder bereits als Entwicklung markiert sein; `runtime/` und Ordner mit Zugangsdaten werden abgelehnt.
- Uploads, produktive Suche, Kontoanmeldungen und TikTok-Worker sind im Entwicklungsmodus serverseitig gesperrt. Bewertungen, Fehlermeldungen und lokale Vorschauen bleiben testbar.
- Das ist ein Schutz gegen versehentliche Aktionen, keine Sandbox gegen absichtlich veränderten Code. Niemals Produktionsdaten in die Entwicklung kopieren.
- Ohne Entwicklungsmodus bleibt `runtime/` der Standard; `CLIPMAC_DATA_DIR` kann ihn überschreiben. Bestehende Installationen müssen nichts migrieren. Die Umgebungsvariablen vor dem Prozessstart setzen.
- Die komplette Mock-Testsuite **nicht** mit globalem `CLIPMAC_DEV=1` starten: Sie simuliert produktive Aufrufe mit Mock-Objekten. Eigene Isolationstests starten separate Entwicklungsprozesse.

## Was implementiert ist

| Bereich | Umsetzung und Grenze |
| --- | --- |
| Auswahl | Twitch Helix, Ranking nach Aufrufen, Zeitfenster und optionale Kategorieprüfung; Clip-ID- und VOD-Überlappungs-Deduplizierung. Optional bei leerer Warteschlange schrittweise bis maximal 30 Tage erweitern; dann erfolgt Deduplizierung vor dem Top-Limit. Keine ML-Auswahl. |
| Quellenverteilung | Optionale persistente Tagesanteile je Streamer, getrennte adaptive Suche und Sprache pro Quelle. Aktueller Auftrag: fünf Papaplatte (Deutsch) und fünf ohnePixel (Englisch), insgesamt höchstens zehn pro Berliner Tag. Keine Vergütungskampagnen. |
| Schnitt | FFmpeg-Stilleerkennung, Bild/Ton gemeinsam kürzen, kurze Audio-Fades. Musikpausen sind nicht automatisch Sprechpausen. |
| Hochformat | 1080×1920; standardmäßig ⅓ Facecam, ⅔ Inhalt; geometrisch erkannte Fullcam-Wechsel. YuNet erkennt Gesichter, die Layoutentscheidung ist heuristisch. |
| Untertitel | faster-whisper small, lokale CPU/int8-Inferenz mit Wortzeiten; ASS mit aktivem Wort, kurzen Gruppen und maximal zwei Zeilen. Eigennamen können falsch erkannt werden. |
| Metadaten | Lokales Ollama/Qwen 2.5 3B formuliert Originaltitel um. Hashtag-Beschreibungen folgen Metadaten; keine erfundenen Teilnehmer. |
| YouTube | OAuth, persistente Warteschlange, Pakete, Quota-Pause, Quittungen und Sperre bei unklarem Uploadausgang. |
| TikTok | Separater lokaler Browser-Worker, Start/Stopp/Fortschritt. Im Paketmodus werden vollständig abgeschlossene YouTube-Pakete übernommen; höchstens fünf Posts, anschließend konfigurierte Pause. Siehe [TikTok](TIKTOK-PILOT.md). |
| Feedback | Gut/Mittel/Schlecht je Schnittfassung; Fehlerbericht mit optionaler Sekunde und lokalen Vergleichsbildern. Korrektur erfolgt durch einen Entwickler. |
| Datensammlung | Views/Likes/Kommentare mit tatsächlichem Messalter; Zielmessungen 1/2/24 Stunden und getrennte Ratios. Kein Training, keine belegte Viralitätsvorhersage. |

Der vorhandene Code stammt aus einer lokal betriebenen Anwendung. Tests simulieren Plattformen; ein grüner CI-Lauf beweist weder aktuelle TikTok-Browser-Kompatibilität noch Live-Uploads, korrekte Facecam in jedem Clip oder bessere Reichweite.

## Profile statt persönlicher Betriebsdaten

Die Code-Defaults sind allgemeine historische Defaults, **nicht** die Konfiguration eines laufenden Kontos. Ein kontofreies Beispiel des vereinbarten GTA-6-Profils steht in [examples/settings.gta6.json](examples/settings.gta6.json): Papaplatte, Zarbex, Trymacs, MontanaBlack88; sieben Stunden, Top fünf pro Streamer, Pakete bis fünf, 60 Minuten Pause. Es enthält keine Kanal-ID und deaktiviert Veröffentlichungen. Die Kategorieprüfung beruht auf Twitch-Metadaten, nicht auf semantischer Prüfung jedes Frames.

Der Start einer Live-Installation bleibt pausiert. Ein ausgeschalteter oder schlafender Mac arbeitet nicht weiter. Lokal gestartete Verarbeitung und Upload-Worker benötigen keine Codex-Aufrufe. Entwicklungsgespräche sind davon unabhängig.

## Vollständige lokale Installation

Die schnelle Entwicklungsinstallation oben genügt für Dashboard/Tests. Für Rendering und echte Plattformanbindung zusätzlich [docs/INSTALLATION.md](docs/INSTALLATION.md) lesen. Modell-Downloads, Kontoverbindungen und Produktionsstart sind ausdrücklich separate Schritte. **GitHub hostet den Quellcode, nicht den laufenden Dashboard-Server.**

## Architektur

```mermaid
flowchart LR
  Twitch[Twitch Helix] --> Selection[Filter und Ranking]
  Selection --> DB[(SQLite Jobs und Pakete)]
  DB --> Download[yt-dlp]
  Download --> Edit[FFmpeg Pausenschnitt]
  Edit --> STT[Whisper Wortzeiten]
  Edit --> Faces[YuNet und Layoutregeln]
  STT --> Render[FFmpeg ASS Hochformat]
  Faces --> Render
  Render --> YT[YouTube Data API]
  YT --> TT[TikTok Browser-Worker]
  YT --> Stats[Views Likes Kommentare]
  Stats --> DB
  UI[Lokales Dashboard] --> Feedback[Bewertungen und Fehlerberichte]
  Feedback --> DB
  DB --> Export[Datensatzexport ohne Training]
```

## Tests und Veröffentlichung

```sh
.venv/bin/python -m unittest discover -s tests -v
for script in clipmac/*.js; do node --check "$script"; done
.venv/bin/python scripts/check_publication.py
```

Der Veröffentlichungstest prüft Git-Dateiliste und bekannte Geheimnismuster. Er ergänzt die manuelle Diff-Prüfung und ist kein Sicherheitsnachweis für beliebige Inhalte. CI benötigt keine Secrets, Browserinstallation, Modelle oder echten Uploads. Dependencies werden beim Einrichten aus öffentlichen Quellen installiert.

## Lizenz und Weiterentwicklung

Eigener Code: MIT, siehe [LICENSE](LICENSE). Fremdcode und Modelle behalten ihre eigenen Bedingungen: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Die Softwarelizenz erteilt keine Rechte zur Veröffentlichung fremder Clips. Keine automatischen Likes, Kommentare oder künstliche Reichweite; Engagement-Aufgaben betreffen Messung und redaktionelle Qualität.
