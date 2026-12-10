# Performance-Dashboard und Streamer-Profile (CM-021)

## Zweck und Informationsarchitektur

Die Startseite zeigt YouTube-Reichweite statt Verarbeitung und Warteschlange. `Dashboard` enthält Kanal-/Streamerfilter, aktuelle Videozahlen und einen Quellenvergleich. `Streamer` führt zu Profilen mit dem vollständigen lokalen Videobestand und dessen Performance. `Betrieb`, `Warteschlange` und `Aktivität` bleiben separate Arbeitsbereiche. Alle bisher vorhandenen Schnitt-, Feedback-, Import- und Kontofunktionen bleiben erreichbar.

Die Auswahl eines Statistikkanals ist rein lesend. Sie aktiviert kein Konto, verschiebt keine Jobs und ändert kein Veröffentlichungsprofil. Historische Streamer erscheinen aufgrund vorhandener Jobs; dadurch werden sie nicht wieder als Clipquelle aktiviert.

## Welche Zahlen bedeuten was?

- **Gesamter YouTube-Kanal:** `channels.list(part=snippet,statistics)` liefert aktuelle Kanalaufrufe, öffentliche Videoanzahl und den von YouTube gerundeten bzw. versteckten Abonnentenstand. Diese Zahlen sind keine Summe der lokalen Clips und kein reiner Shorts-Zähler.
- **In ClipMac erfasste Videos:** `videos.list(part=snippet,statistics,status)` liefert Aufrufe, Likes und Kommentare je bekannter YouTube-ID. Vor dem Zuordnen wird `snippet.channelId` geprüft. Mehrere lokale Jobs derselben YouTube-ID werden einmal gezählt. Nicht gemessene, unzugängliche und widersprüchlich zugeordnete Videos werden nicht zu erfundenen Nullwerten.
- **Aktuelle Videozahlen:** Ein rollender Filter wählt Videos nach ihrem Veröffentlichungszeitpunkt in den letzten 7, 28 oder 90 Tagen. Angezeigte Uhrzeiten beziehen sich auf Europe/Berlin. Die angezeigten Zähler sind deren bisherige Werte, nicht ausschließlich die in diesem Zeitraum erzielten Views.
- **YouTube-Zeitraum:** Optionale Analytics-Berichte beziehen sich auf 7, 28, 90 Tage oder seit Kanalerstellung, jeweils bis zum vorherigen Pacific-Kalendertag. Die Analytics API verarbeitet Daten verzögert; auch ein vollständig abgefragter Bericht kann die letzten Tage noch nicht enthalten. Ein fehlender Berichtstag ist kein belegter Tag mit null Aufrufen.
- **Abos pro Video/Streamer:** `subscribersGained` und `subscribersLost` in nach Videos gefilterten Berichten beziehen sich auf Abonnements über die jeweilige Videoseite. Sie sind keine vollständige Zuordnung aller Kanal-Abos. Kanalzuwachs wird nicht proportional zu Views verteilt.
- **Vergleich:** Summen, Mittelwert und Median pro Video getrennt darstellen. Vorhandene 24-Stunden-Checkpoints erlauben einen eigenen Vergleich ähnlichen Videoalters; Stichprobe und tatsächliches Messalter bleiben sichtbar. Kein Ranking beweist eine kausale Wirkung oder zukünftige Viralität.

Bereits aus ClipMac gelöschte Datensätze lassen sich nicht nachträglich zuverlässig einem Streamer zuordnen. Reine manuelle/externe Uploads sind nur in den Kanalgesamtwerten enthalten, solange kein lokaler Job sie erfasst.

## Datenfluss und Trennung

```mermaid
flowchart LR
  J[Lokale Jobs und vorhandene Messungen] --> C[InsightsService]
  O[Bestehender kanalgebundener YouTube-Zugang] --> D[YouTube Data API]
  D --> C
  A[Zusätzlicher separater Analytics-Lesezugang] --> Y[YouTube Analytics API]
  Y --> C
  C --> K[Privater atomarer Insights-Cache]
  K --> S[Lokaler GET /api/state]
  J --> S
  S --> U[Dashboard und Streamer-Profile]
  U -->|Explizit aktualisieren| C
```

`clipmac/insights.py` liest Jobs, vorhandene Performance-Samples und Checkpoints. Ein einzelner Hintergrund-Collector aktualisiert auch ältere veröffentlichte Videos alle sechs Stunden. Data-API-Videoabfragen werden in Paketen zu höchstens 50 IDs ausgeführt; Analytics-Videoabfragen in Paketen bis 200 explizite IDs. Eine Top-200-Liste wird nicht als vollständiger Bestand ausgegeben. Die Oberfläche liest nur den Cache; dreisekündiges Polling erzeugt keine Google-Abfragen.

Der Collector schreibt ausschließlich `runtime/insights-cache.json` atomar und privat. Er ändert weder Jobs noch Feedbacklabels, Uploadquittungen, Tageslimits oder Zielkonten. Gleichzeitige Aktualisierungen werden zusammengefasst, wiederholte Klicks begrenzt und Fehler frühestens nach einer Wartezeit erneut versucht. Alte Messwerte bleiben mit Alter und Fehlerhinweis sichtbar. Kein eigenes ML-Training entsteht durch diese Auswertung.

## OAuth und Zugänge

`clipmac/analytics_auth.py` speichert neue Zugänge getrennt unter `runtime/credentials/youtube_analytics/<channel_id>.json`, mit Dateimodus 0600. Die bestehenden Uploader-Tokens werden nicht überschrieben; Kontoregistrierung und Aktivierung bleiben unberührt. Es werden ausschließlich `youtube.readonly` und `yt-analytics.readonly` angefordert. Die von Google gewählte Kanal-ID muss exakt zum vorhandenen Zielkanal passen, bevor ein Zugang gespeichert wird.

Eine lokale Tokendatei belegt noch keine aktuell gültige API-Verbindung. Fehlende/abgelehnte Rechte, abgelaufene Anmeldung, deaktivierte Analytics API oder falsche Kanalwahl bleiben Fehlerzustände. Eine erteilte Analytics-Lesefreigabe ersetzt keine ggf. nötige Aktivierung der YouTube Analytics API im vorhandenen Google-Projekt. Dafür sind weder neue kostenpflichtige KI-Dienste noch Cloud-Hosting erforderlich.

## Dateien und Schnittstellen

| Bereich | Datei / Schnittstelle |
| --- | --- |
| Cache, Aktualisierung, Deduplizierung | `clipmac/insights.py`, `InsightsService` |
| Sichere Analytics-Anmeldung | `clipmac/analytics_auth.py`, `connect`, `status`, `service_for_channel` |
| Berichtsabfrage und Antwortprüfung | `clipmac/youtube_analytics.py`, `fetch_reports`, `fetch_channel_totals` |
| Dashboard und Profile | `clipmac/insights.js`, `clipmac/insights.css` |
| Navigation und Einbindung | `clipmac/ui.html`, `clipmac/studio.js`, `clipmac/server.py` |
| Cache lesen | `GET /api/state`, Feld `insights` |
| Einmalig aktualisieren | `POST /api/insights/refresh`, `channel_id`, `period` (`7`, `28`, `90`, `all`) |
| Zusätzliche Anmeldung | `POST /api/analytics/connect`, vorhandene `channel_id` |

Die schreibenden HTTP-Endpunkte behalten Host-, Origin- und CSRF-Prüfungen. Im Entwicklungsmodus sind Kontozugriffe und externe Aktualisierungen gesperrt.

## Abnahme und Rückweg

Mock-Tests belegen fachliche Zuordnung, fehlende Werte, Deduplizierung, Kanaltrennung, Zeiträume, Anmeldesperren und nicht produktive UI-Aktionen. Sie beweisen keine echte OAuth-Freigabe und keine Verfügbarkeit sämtlicher Analytics-Metriken für einen realen Kanal.

Für die lokale Übernahme sind Code und Datenbank zuerst zu sichern, laufende Verarbeitung kontrolliert abzuwarten und genau ein Server neu zu starten. Der Cache ist additiv; es gibt keine Schemaänderung an der Job-Datenbank. Ein Rückweg übernimmt ausschließlich den zuvor gesicherten Code und startet denselben Datenbestand. Eine alte Datenbank darf dabei nicht zurückkopiert werden, weil zwischenzeitliche Uploadquittungen erhalten bleiben müssen.

Live-Nachweise und exakte Testergebnisse werden nach der Abnahme unten ergänzt.

## Quellen

- [YouTube-Kanalberichte](https://developers.google.com/youtube/analytics/channel_reports)
- [Analytics-Metriken und Abozuordnung](https://developers.google.com/youtube/analytics/metrics#subscribersGained)
- [Berichtsabfrage und Zeitraum](https://developers.google.com/youtube/analytics/reference/reports/query)
- [Datenmodell und verzögerte Daten](https://developers.google.com/youtube/analytics/data_model)
- [Kanalstatistiken](https://developers.google.com/youtube/v3/docs/channels)

## Abnahme am 10.12.2026

- 363 Tests ausgeführt, 355 bestanden, acht bestehende TikTok-Umgebungsskips, keine Fehler. 20 neue UI-Regressionstests, 16 Collector- und 13 API-/OAuth-Adaptertests. JavaScript-Syntax und diff-check sauber.
- Browser: echte Kanal-/Streamerfilter, Profilbestand und Such-/Statusfilter, nachvollziehbare fehlende Analytics-Daten, Desktop mit 1600 CSS-Pixeln und Mobilansicht mit 375 CSS-Pixeln ohne horizontalen Seitenüberlauf; keine beobachteten JS-Fehler. Synthetische Schnittvorschau spielt mit 360×640 und readyState 4. Keine Testuploads.
- Um 05:36 Berlin lokal bereitgestellt. Ein Server ersetzt den vorherigen; Automatikzustand wiederhergestellt. 1409 Jobs, unveränderte Jobs/Uploadquittungen/Löschhistorie und Konfigurationsdateien; SQLite quick_check=ok. Tagesverbrauch weiterhin zehn, kein Budgetreset. Sicherung: `runtime/code-backups/performance-dashboard-20261210-053640`.
- Reale Data-API-Messung: 226 bekannte veröffentlichte Video-IDs vollständig abgefragt, 225 mit aktuellen Messwerten, ein Video nicht abrufbar. Kanalgesamtwerte separat bestätigt. Das andere verbundene Profil liefert derzeit einen Zugriffsfehler, der ohne erfundene Werte angezeigt wird.
- Zusätzliche Analytics-OAuth-Freigabe vom Betreiber erteilt, im Browser bestätigt, Kanalidentität geprüft und mit Dateimodus 0600 separat gespeichert. Die eigentlichen Analytics-Berichte bleiben **nicht live verifiziert**: Die API ist im vorhandenen Google-Projekt nicht aktiviert. Der Zugriff auf dessen Cloud-Einstellungen wird von Google wegen fehlender Zwei-Faktor-Anmeldung gesperrt. Dieser manuelle Kontoschritt steht aus; Abogewinne bleiben bis dahin offen.
- Der Tagesverlauf aus `reports.daily` wird bereits abgefragt und gecacht, aber nicht als Zeitreihen-Grafik dargestellt. Die Oberfläche zeigt Zeitraum-Summen und den Streamer-Vergleich. Keine vollständige Kopie von YouTube Studio behaupten.

Die abschließende Prüfung fand fehlende lokale Renderdateien bei historischen Jobs. Insights prüft deshalb den tatsächlichen erwarteten Dateipfad, bevor ein Playbutton erscheint. Verfügbare YouTube-Links bleiben erhalten; keine Dateien wurden nachgeladen und keine Jobs zurückgesetzt. Der Nachtrag wurde ebenfalls kontrolliert bei pausierten Workern übernommen und der vorherige Automatikzustand wiederhergestellt.

Die Google-SDKs und ihre transitiven Abhängigkeiten sind zusätzlich im Entwicklungs-Lockfile fixiert. Damit sind die neuen isolierten OAuth-Adaptertests auch in einer frischen CI-Umgebung ausführbar; Browserfreigaben und API-Aufrufe bleiben gemockt.
