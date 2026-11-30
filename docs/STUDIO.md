# ClipMac Studio: Konten und Veröffentlichungsübersicht

Stand: 30.11.2026. Spezifikation und Abnahmegrenzen für CM-014. Die Implementierung ist in Arbeit; die Prüfliste unten ist kein abgeschlossener Live-Nachweis.

## Ein neues YouTube-Konto verbinden

Der vorgesehene Ablauf ist:

1. Im Studio „YouTube-Kanal verbinden“ auswählen.
2. Im Google-Fenster das gewünschte Konto beziehungsweise den gewünschten YouTube-Kanal wählen und den Zugriff bestätigen.
3. Nach erfolgreicher Rückkehr erscheint der Kanal in der Kontoliste.
4. Den Kanal ausdrücklich als Ziel aktivieren, wenn er künftig verwendet werden soll. Bei laufender Verarbeitung oder Veröffentlichung zuerst den sicheren, pausierten Zustand abwarten.

Die bereits hinterlegte OAuth-Client-Konfiguration wird wiederverwendet. Deshalb ist für jeden weiteren Kanal keine neue OAuth-Datei vorgesehen. Die erste Google-Projekteinrichtung bleibt erforderlich. Google kann weitere Zustimmung, Kontoprüfungen oder eine erneute Anmeldung verlangen; das Studio kann diese Schritte nicht umgehen. Eine noch nicht genehmigte oder abgebrochene Anmeldung darf nicht als verbundener Kanal erscheinen.

Anmeldung und Zielwechsel sind getrennt. Eine zusätzliche Anmeldung darf den bisherigen Zugang nicht ersetzen. Zugangsdaten bleiben lokal und werden nicht über die Status-API oder GitHub ausgegeben.

## Mehrere Kanäle sicher verwalten

Die erste Ausbaustufe speichert mehrere YouTube-Verbindungen, hat aber einen aktiven Veröffentlichungsbereich. Das ist kein paralleler Betrieb beliebig vieler unabhängiger Kanal-Pipelines.

Jeder wartende Job soll an seinen Zielkanal gebunden sein. Ein Wechsel des aktiven Kanals darf bestehende Jobs nicht auf den neuen Kanal umleiten. Vor einem Upload muss der angemeldete Google-Zugang zum gespeicherten Ziel passen. Fehlt der passende Zugang, wird der Job sichtbar blockiert.

Der Import der bisherigen Einzelkonto-Konfiguration muss idempotent erfolgen: Bestehende Zugänge und Veröffentlichungsquittungen bleiben erhalten; die Migration darf keine zweite Veröffentlichung auslösen.

## Was die Übersicht zeigen soll

| Anzeige | Bedeutung |
| --- | --- |
| Verbundene Kanäle | Separat gespeicherte Verbindungen und ausdrücklich aktiver Zielkanal |
| Vorschau und Titel | Welcher Clip verarbeitet oder veröffentlicht werden soll |
| Zielkanal | Wohin genau dieser Job gehört, unabhängig von einer späteren Auswahl |
| Bereit / in Verarbeitung | Tatsächlicher lokaler Jobstatus |
| Geplantes Zeitfenster | Schätzung anhand vorhandener Queue und Veröffentlichungsregeln |
| Veröffentlicht | Plattform-ID und bekannter Uploadstatus; Verarbeitung oder Sichtbarkeit gegebenenfalls gesondert benennen |
| Blockiert | Konkreter Grund und nächste sinnvolle Aktion |

Eine Schätzung ist keine garantierte Veröffentlichung. Verarbeitungsdauer, fehlende Clips, Facecam-Prüfung, Kontofreigabe, API-Limits, Verbindungsfehler und Ruhezustand können den Zeitpunkt verschieben. Eine leere Warteschlange ist kein Fehler. Das Dashboard darf keine erfundenen Videos als fest eingeplante Uploads anzeigen.

## Was GitHub damit zu tun hat

[Das GitHub-Repository](https://github.com/AnsArbi006/clipmac) enthält Quellcode und Übergabedokumentation. Die YouTube-Kanäle werden über Google verbunden. GitHub ist weder eine Anmeldung für YouTube noch der Upload-Server. Das lokale Dashboard ist nur auf dem Mac erreichbar; öffentlicher Fernzugriff ist ein eigener Ausbau mit eigener Authentifizierung.

## Abnahme vor Freigabe

Noch durch den integrierenden Agenten zu dokumentieren:

- [ ] Bestehendes Einzelkonto bleibt nach Migration verwendbar; keine Geheimnisse in API-Antworten.
- [ ] Zweites synthetisches Konto überschreibt das erste nicht.
- [ ] Kanalwechsel ist während eines laufenden Uploads ausgeschlossen.
- [ ] Bereits wartende Jobs behalten ihr Ziel nach einem Kanalwechsel.
- [ ] Fehlender oder falscher Kanalzugang wird vor Upload erkannt.
- [ ] Abgebrochene/fehlgeschlagene OAuth-Anmeldung erzeugt kein scheinbar verbundenes Konto.
- [ ] Kalender zeigt Schätzungen, tatsächliche Veröffentlichungen und Sperrgründe verständlich getrennt.
- [ ] Desktop, schmaler Bildschirm, Tastaturbedienung und reduzierte Bewegung geprüft.
- [ ] Entwicklungsmodus sperrt echte Anmeldungen und Uploads weiterhin.
- [ ] Tests, JS-Syntax und Veröffentlichungsscan ausgeführt; konkrete Ergebnisse im PR festgehalten.
- [ ] Autorisiertes Deployment und echte Konto-Abnahme getrennt von Mock-Ergebnissen dokumentiert.

## Noch kein Bestandteil dieser Ausbaustufe

- Vollständig unabhängige, gleichzeitig arbeitende Verarbeitungspipelines pro Kanal.
- Öffentlich gehostetes Studio, Mehrbenutzer-Rollen oder Betrieb bei ausgeschaltetem Mac.
- Garantierte Veröffentlichung von drei geeigneten neuen Shorts pro Stunde.
- Eigene Modelltrainingspipeline allein durch das Speichern von Feedback.


## Integrationsprüfung am 30.11.2026

- Gesamtsuite: 159 Tests ausgeführt, 8 übersprungen, keine Fehler (Python 3.10.5).
- Neue Kontentests: Legacy-Migration, getrennte Tokens, Kanalidentität, Kontowechsel und Entwicklungs-Sperren; keine zusätzlichen echten Google-Konten für Tests verbunden.
- Dashboard mit synthetischen Daten auf 1512px und 390px geprüft, keine JS-Fehler oder horizontaler Überlauf. JS-Syntax geprüft.
- Laufende Installation nach SQLite-/Code-Sicherung aktualisiert. Bestehender Kanal übernommen; Automatik aktiv, Papaplatte/168 Stunden/Top10 unverändert.
- Die zweite echte Google-Anmeldung ist noch nicht vom Nutzer durchgeführt. Gleichzeitige unabhängige Kanal-Worker sind nicht implementiert.
- Veröffentlichungsprüfung vor GitHub-Push zusätzlich ausgeführt; keine Laufzeitdaten oder Zugangsdaten im Commit.
