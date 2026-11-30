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
| Aktuelle Studio-Entwicklung auf diesem Mac | `~/Projects/clipmac-studio`, Branch `task/CM-014-channel-studio` |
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

## Aktueller Ausbau CM-014

Mehrere YouTube-Kanäle getrennt speichern, einen Kanal ausdrücklich aktivieren, wartende Jobs an ihr vorgesehenes Ziel binden und geplante/erfolgte/blockierte Veröffentlichungen verständlich darstellen. Neue Konten sollen den vorhandenen OAuth-Client wiederverwenden; initiale Google-Einrichtung und Googles eigene Zustimmung bleiben erforderlich.

Die erste Ausbaustufe ist kein Nachweis mehrerer parallel laufender Kanal-Pipelines oder eines öffentlich erreichbaren Webdienstes. Details und Abnahmegrenzen: [Studio-Dokumentation](docs/STUDIO.md).

## Verifikation und Übergabe

CM-014 befindet sich in Arbeit. Dokumentation allein belegt weder Deployment noch erfolgreiche Anmeldung eines zweiten echten Kanals. Der integrierende Agent ergänzt nach der Prüfung:

- geprüften Commit/Branch, Testbefehle und Ergebnisse;
- Desktop-/Mobilvorschau und bekannte UI-Grenzen;
- Migrationsprüfung: bestehendes Konto, unveränderte Zielbindung, fehlender Token, abgebrochene Anmeldung;
- ob und wann ein autorisiertes Deployment erfolgte;
- welche Konto-/Upload-Aktionen tatsächlich live verifiziert wurden.

Keine Tokens, Browserprofile, echte Lerndaten oder Kopien der produktiven Datenbank als Übergabe-Artefakte verwenden.
