# CM-025: gespeicherter Veröffentlichungsplan

## Problem und Verhalten

Der bisherige globale Startzustand lebte nur in einem `threading.Event`: Nach einem Neustart liefen die Worker, aber die Automatik blieb pausiert. Zudem ist eine vorhandene MP4-Datei kein Nachweis aktueller Veröffentlichungsfähigkeit. Viele Bibliotheksdateien wurden vor der aktuellen Qualitätsprüfung erstellt oder lagen außerhalb ihres früheren Auswahlfensters. Eine manuelle Einzelfreigabe löste dieses Betriebsproblem nicht.

Der neue Plan speichert ausdrücklich ausgewählte Clips, Zielkanal, feste UTC-Zeitfenster und Aktivierungszustand in SQLite. Das Dashboard zeigt Berliner Zeiten, Vorschauen, Streamer, Prüffortschritt und konkrete Sperrgründe. Sechs ausgewählte Plätze pro Tag sind ein Planungsumfang, keine garantierte Zahl erfolgreicher Veröffentlichungen. Der normale Höchstwert von zehn Veröffentlichungen pro Tag bleibt bestehen.

## Vertrag

- Ein aktueller Plan enthält 1–90 eindeutige Clips für genau einen verbundenen Zielkanal, höchstens 14 Tage voraus. Jeder Termin hat ein 30–60-minütiges Ausführungsfenster. Dies sind lokale Uploadtermine, keine vorab bei YouTube hochgeladenen geplanten Videos.
- Erstellung pausiert; Aktivierung ist ausdrücklich. `Engine.launch()` stellt einen aktiv gespeicherten Plan wieder her, ein allein erzeugtes `Engine`-Hilfsobjekt nicht. Benutzer-Pause bleibt gespeichert; normales Serverende löscht den Startwunsch nicht.
- Solange ein Plan installiert ist, werden ausschließlich seine Clips verarbeitet und veröffentlicht. Keine zusätzliche Suche, keine automatische Befüllung aus fremden Jobs und kein Rückfall auf die allgemeine Automatik nach Abschluss.
- Vorbereitungen laufen seriell vor dem Termin. Ein ungeprüfter Clip erhält höchstens einen automatischen Vorbereitungsauftrag im Plan, einschließlich der vorhandenen begrenzten Qualitätskorrektur. Fehler und unterbrochene Vorbereitungen werden einzeln gehalten. Kein endloser Neuversuch.
- Ein fertiger Clip wird erst mit tatsächlich bestandenem Qualitätsnachweis und passender SHA-256-Dateibindung freigegeben. Keine nachträglich erfundenen Prüfbelege. Quelle, Alter, Ziel, offene Problemberichte und Datei werden vor dem Upload erneut geprüft.
- Auswahl, aktiver Plan, Zeitfenster und Dateiprüfwert werden in derselben SQLite-Transaktion wie die dauerhafte Uploadreservierung geprüft. Bestehende Quittungen, Löschhistorie, `upload_unknown`, Tages-/Quellen-/Stundenlimits und YouTube-Backoff bleiben wirksam.
- Überschrittene Zeitfenster werden als verpasst angezeigt. Keine Sammelnachholung und kein automatischer Ersatzclip. Auch nach Abschluss bleibt die Auswahlgrenze installiert.
- Harte Planobergrenzen: zehn pro Berliner Tag, fünf je Quelle, drei je Stunde; strengere Profilregeln gelten zusätzlich. Es gibt keine Übertragung früherer Tagesausnahmen.

## Komponenten und API

- `clipmac/publishing_plan.py`: additive Tabellen, Validierung, Snapshot, Aktivierung, Vorbereitung, Dateibindung und atomare Claim-Prüfung.
- `clipmac/state.py`: Migration und Integration in Uploadreservierung; alte Einzelterminänderungen für Planmitglieder gesperrt.
- `clipmac/engine.py`: dieselben vorhandenen Verarbeitungs-/Uploadworker, keine zweite Uploadpipeline.
- `clipmac/server.py`: `GET /api/publishing-plan`, `POST /api/publishing-plan`, `POST /api/publishing-plan/start`; vorhandenes `POST /api/pause` speichert die Pause. Lokaler Host-/Origin-/CSRF-Schutz bleibt.
- `clipmac/studio.py`, `studio.js`, `studio.css`, `ui.html`: echte Planeinträge statt geschätzter Sammelwarteschlange; Start/Pause und verständliche Zustände.
- `clipmac/background.py`: Start ohne Browser, wartet auf den lokalen Modelldienst und startet erst dann den Hauptserver. Entwicklungsmodus bleibt gesperrt.

## Qualitätskorrektur an Szenengrenzen

Ein echter Bibliotheksclip belegte eine falsche Zurückhaltung: Der Pixelvergleich maskiert konservativ Untertitel innerhalb eines Frames vor und nach dem Probezeitpunkt. Dieselbe Maskenvereinigung wurde bisher gegen den Kopf der neuen Layoutsektion geprüft. Ein bereits am Schnitt beendeter alter Textanker konnte so mit einem erst danach gültigen Kopf kollidieren.

`quality_pixels._caption_rectangles` kann für die Kopfprüfung jetzt die tatsächliche, halb offene Überschneidung zwischen Untertitelereignis und Layoutsektion berücksichtigen. Die konservative Pixelmaske bleibt unverändert. Text, der die Grenze wirklich überquert, sowie innerhalb derselben Sektion nahe liegende Frames behalten die volle Prüfung mit 16 Pixel Abstand. Synthetische Regressionen prüfen beide Seiten des Schnitts und echte verbleibende Kollisionen. Dies behebt keine allgemein falsche semantische Kamerawahl.

## Lokaler Betrieb

Produktion liegt weiterhin unter `~/Library/Application Support/ClipMac`; Entwicklung und historische Documents-Kopie dürfen nicht als parallele Worker starten. Lokal installierte Benutzer-LaunchAgents `local.clipmac.server` und `local.clipmac.ollama` verwalten Hauptserver und lokalen Ollama-Dienst. `RunAtLoad` startet nach Benutzeranmeldung, `KeepAlive` startet abgestürzte Prozesse erneut. Der Hauptserver hält seine exklusive `runtime/app.lock` und nutzt den bestehenden `caffeinate`-Schutz gegen Leerlaufschlaf. Zugeklappter oder ausgeschalteter Mac, fehlende Anmeldung und fehlendes Internet bleiben Betriebsgrenzen.

Die lokale Sichtprüfung wählt konkrete Bibliotheksclips neu aus und prüft ihre Verfügbarkeit frisch bei Twitch. Ein erweitertes Auswahlfenster wird nur für diese erneut ausgewählten Clips mit Datum und Herkunft dokumentiert, innerhalb der vorhandenen maximal 30 Tage. Historische Veröffentlichungen, gelöschte Clips und offene Problemberichte werden nicht reaktiviert. Andere Profile bleiben unverändert. Modelle, Videos, Konten, Startdateien mit lokalen Pfaden und Betriebsbelege gehören nicht in dieses öffentliche Repository.

## Abnahme und Rückweg

Code `d030819` wurde am 12.12.2026 um 01:24 Berlin zunächst pausiert bereitgestellt. SQLite `quick_check=ok`; alle 1456 bestehenden Jobs, 306 Uploadquittungen, 78 Löschquittungen und vier Berichte blieben bei der additiven Migration unverändert. Die anschließende ausdrücklich beauftragte Neuauswahl änderte nur 18 vorher unveröffentlichte Jobs. Offene Problemberichte und bereits veröffentlichte Clips wurden ausgeschlossen.

18 gespeicherte Plätze gelten für den 12.–14.12.2026, jeweils drei Papaplatte und drei ohnePixel. Am 12.12.: erster Termin 01:34, danach 10/12/14/16/18 Uhr; am 13. und 14.12.: 10/12/14/16/18/20 Uhr. Jedes Fenster dauert 30 Minuten. Bei Aktivierung war ein Clip fertig geprüft und 17 warteten auf die eigene Qualitätsvorbereitung; der Plan ist ausdrücklich keine Behauptung, alle 18 seien schon freigegeben. Für das Clip-Profil wird frische primäre Whisper-medium-Transkription verwendet; andere Profile und Standards blieben unverändert.

Der erste vorbereitete Clip bestand nach echter erneuter Schnitt-/ASR-Provenienzprüfung den vollständigen Gate-Lauf mit 18 Quell- und Renderproben, Decode und Untertitelkontrolle in 272,57 Sekunden sowie eine separate visuelle Stichprobenabnahme aller 18 Paare. Dies belegt die geprüfte Fassung, keine kontinuierliche semantische oder unabhängige akustische Abnahme aller Clips.

Die Planaktivierung wurde ohne laufenden Server gespeichert. Nach anschließendem LaunchAgent-Start meldeten die API und das Studio denselben aktiv wiederhergestellten Plan mit 18 Einträgen; nur der nächste ausgewählte Clip wurde vorbereitet. Beide lokalen Dienste laufen unter launchd, je ein Listener. Um 01:34 Berlin startete der normale Uploadworker den ersten Termin, ohne Aufruf eines manuellen Einzeluploads. Eine echte YouTube-ID und die dauerhafte Quittung wurden gespeichert; die API bestätigte das richtige Zielkonto und öffentliche Sichtbarkeit. Der anschließende API-Abgleich bestätigte zusätzlich `uploadStatus=processed` und `processingStatus=succeeded`. Stand nach diesem Upload: ein bestätigter Tagesplatz, keine offene Reservierung, neun verbleibende Tagesplätze; Plan aktiv. Ein anderer Clip wurde wegen unsicherer Untertitel einzeln gehalten, während der nächste ausgewählte Clip bereits automatisch verarbeitet wurde. Damit ist genau diese planbasierte Wiederaufnahme bis zur Plattform belegt, nicht der Erfolg aller späteren Termine.

645 Tests ausgeführt, acht Umgebungsskips, keine Fehler; darunter 33 Plan-, drei Hintergrundstart- und drei neue Caption-Grenzfallregressionen. Node-Syntax, Diff-Prüfung und Veröffentlichungsscan über 151 Dateien sauber. Beide CI-Läufe für `d030819` bestanden. Unabhängige Prüfung und Regression beseitigten eine Quotenblockade, bei der ein gesperrter Streamer die Auswahl einer anderen Quelle verhindern konnte. Mock-Tests sind kein Nachweis dauerhafter Internet-, Konten- oder semantischer Videoqualität. Browseransicht wurde in dieser Arbeit nicht bedient, weil eine frühere manuelle Kontofreigabe noch offen ist; API-, Frontend-Syntax- und synthetische UI-Vertragstests sind davon getrennt.

Vor Deployment: Code und SQLite sichern, bestehende Automatik pausiert und ohne Upload prüfen, nur einen Server stoppen/starten, Schema additiv migrieren und alte Quittungen erhalten. Rückweg: Plan pausieren, Hauptdienst stoppen und vorherigen Code wiederherstellen, aktuelle Datenbank behalten. Alten Code nicht automatisch starten lassen: Er versteht die neue Auswahlgrenze nicht. Erst nach ausdrücklicher neuer Betriebsentscheidung wieder veröffentlichen.
