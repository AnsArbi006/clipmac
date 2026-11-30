# ClipMac – Übergabe für den nächsten Codex-Chat

Stand: 30.11.2026. Diese Datei beschreibt Arbeitsorte, Entscheidungen und offene Abnahmen. Aktuelle Konten, Warteschlangen und Veröffentlichungen immer live prüfen; keine Zugangsdaten hier ablegen.

## Wo anfangen?

1. [AGENTS.md](AGENTS.md) lesen und den aktuellen Nutzerauftrag gegen ältere Entscheidungen abgleichen.
2. `git status` und die Änderungen des aktiven Branches prüfen; laufende Arbeit anderer Agenten erhalten.
3. Für das Studio [docs/STUDIO.md](docs/STUDIO.md), für den Backlog [Aufgaben.md](Aufgaben.md) lesen.
4. Entwicklung mit synthetischen Daten über `python -m clipmac.dev` starten. Produktive Zustände nicht als Testdaten übernehmen.

## Projekt und Betrieb

| Bereich | Ort / Bedeutung |
| --- | --- |
| Quellcode | [AnsArbi006/clipmac](https://github.com/AnsArbi006/clipmac) |
| Aktuelle Studio-Entwicklung auf diesem Mac | `~/Projects/clipmac-studio`, Branch `task/CM-015-channel-workflows` |
| Lokale Produktion | `~/Library/Application Support/ClipMac` |
| Historischer Projektordner | `~/Documents/Codex/2026-11-17/frage-gibt-also-ich-hab-geh`; Wiederherstellungsquelle, kein zweiter Runtime-Start |
| Lokales Dashboard | `http://127.0.0.1:8768` |
| Synthetische Entwicklungsvorschau | standardmäßig `http://127.0.0.1:8769` |

GitHub verwaltet den Quellcode. Google verbindet den YouTube-Zielkanal. Ein GitHub-Login ersetzt keine Google-OAuth-Freigabe. Lokale Dateien und Zugangsdaten nicht öffentlich machen.

## Letzter ausdrücklich beauftragter Betriebsmodus

- Papaplatte allein; die besten zehn Twitch-Clips der letzten sieben Tage nach Aufrufzahlen.
- Bis zu drei Shorts pro Stunde; geeignete Clips nacheinander veröffentlichen. Kein Versprechen, dass immer drei geeignete neue Clips vorliegen.
- Facecam oben etwa ein Drittel, Inhalt unten zwei Drittel; unsichere Schnitte nicht ungeprüft veröffentlichen.
- Keine Telegram-Freigabe erforderlich. Bereits veröffentlichte Clips nicht duplizieren.

Diese Angaben sind ein Entscheidungsschnappschuss, keine Bestätigung des aktuellen Laufzustands. Bei Widerspruch gilt die neuere ausdrückliche Nutzeranweisung.

## Warum die bisherigen Betriebsregeln wichtig sind

- iCloud hatte Code und Modelle ausgelagert; dadurch entstanden Dateizugriffs-Timeouts und Datenbankfehler. Produktion bleibt außerhalb synchronisierter Dokumente-Ordner.
- Ungültige Google-Anmeldungen und unklare Upload-Antworten hatten die Veröffentlichung angehalten. Fehler sichtbar halten; unklare Uploads zunächst anhand vorhandener YouTube-Daten abgleichen.
- Unfertige Clips durften fertige Clips nicht dauerhaft in einem Paket blockieren. Neue Studio-Änderungen müssen diese Reparaturen erhalten.
- Der Mac kann im Ruhezustand keine Clips verarbeiten. Eine Kalenderansicht macht aus einem lokalen Rechner keinen ständig verfügbaren Server.

## Aktueller Ausbau CM-014 / CM-015

CM-014 speichert YouTube-Kanäle getrennt und bindet Jobs an ihr Ziel. CM-015 ergänzt eigene aktivierbare Kanalprofile, Beschreibungsvorlagen, Zielgruppenflag, früheste Veröffentlichungszeit und Import fertiger MP4-Dateien. Mehrere aktivierte Profile werden abwechselnd durch dieselben seriellen Worker bedient. Eine ausgewählte Dashboard-Ansicht deaktiviert andere aktivierte Profile nicht. Neue Konten verwenden den vorhandenen OAuth-Client; initiale Google-Einrichtung und Googles eigene Zustimmung bleiben erforderlich.

Es gibt keine parallelen Encoder-Pipelines und keinen öffentlich erreichbaren Webdienst. Die echten zusätzlichen Kids-/Black-Stories-Kanäle sind noch nicht verbunden; Vorlage und Profil ersetzen die Anmeldung nicht. Lemo-Opuscar wurde als Quelle bestätigt. Die Integration übernimmt fertige lokale MP4-Dateien per Dashboard oder `scripts/import_finished_video.py`; der Generator wird weder installiert noch automatisch ausgeführt. Details: [Studio](docs/STUDIO.md) und [Lemo-Übergabe](docs/LEMO-HANDOFF.md).

## Verifikation und Übergabe

CM-015 ist lokal integriert und am 30.11.2026 um 01:23 Uhr nach Sicherung von Code, SQLite und Einstellungen in die lokale Produktion übernommen. Der Server antwortet auf Port 8768; es existiert nur ein Listener. SQLite `quick_check` liefert `ok`, die additive Spalte `not_before` ist vorhanden. Der bestehende Kanal wurde als verbundenes, aktiviertes Profil mit Papaplatte/168 Stunden/Top10/3 je 60 Minuten übernommen. Die globale Automatik war vor dem Deployment pausiert und bleibt pausiert; dies ist von der Profilaktivierung getrennt. Keine fertigen Clips warteten auf Upload.

- [Draft-PR #7](https://github.com/AnsArbi006/clipmac/pull/7), Branch: `task/CM-015-channel-workflows`, basiert auf dem noch offenen CM-014-PR #6; kein Merge.
- `python -m unittest discover -s tests`: 194 Tests ausgeführt, 8 übersprungen, keine Fehler (Python 3.10.5).
- Getestet: getrennte Konto-/Profilkonfiguration, Mehrkanal-Fehlerisolation, frühester Termin am atomaren Upload-Claim, Kids-Flag, MP4-Validierung, Import-Deduplizierung und sichere Wiederholung.
- JS-Syntax und synthetische Desktop-/Mobilvorschau geprüft. Die genaue UI-Abnahme steht in [STUDIO.md](docs/STUDIO.md).
- Keine neuen echten Google-Konten verbunden und keine Testuploads ausgeführt. Kids/Black Stories und die erste tatsächliche Lemo-Exportdatei sind noch offen.
- Lemo-Integration: fertige MP4-Datei per Dashboard oder CLI; keine installierte Generierungspipeline.

Keine Tokens, Browserprofile, echte Lerndaten oder Kopien der produktiven Datenbank als Übergabe-Artefakte verwenden.
