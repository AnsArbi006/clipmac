# ClipMac Studio: Konten und Veröffentlichungsübersicht

CM-023: Über „Handy-Zugang öffnen“ in der Desktop-Seitenleiste lässt sich die aktuelle geschützte Mobiladresse öffnen. Dort sind Status und Videozahlen ausschließlich lesend verfügbar. [Betrieb und Grenzen](MOBILE-ACCESS.md).

CM-022 ergänzt die [Studio-Analyseansicht](STUDIO-ANALYTICS-LAYOUT.md). Automatik starten/pausieren ist unter „Betrieb“ erreichbar; der Statuslink im Kopf führt dorthin.

CM-021 setzt Reichweite und Streamer-Vergleiche vor die Betriebsansicht. [Performance-Dashboard: Datendefinitionen, Analytics-Zugang und Abnahme](PERFORMANCE-DASHBOARD.md).

Die neue Informationsarchitektur und Abnahme von CM-020 sind in [STUDIO-REWORK.md](STUDIO-REWORK.md) beschrieben. Die folgenden Betriebsregeln gelten weiterhin.

Stand: 07.12.2026. Spezifikation und Abnahmegrenzen für CM-014 bis CM-017. Alle vier Ausbaustufen sind lokal integriert und bereitgestellt. Mock-Tests, lokale UI-/Migrationsprüfung und echte Betriebsnachweise werden unten getrennt ausgewiesen.

## Ein neues YouTube-Konto verbinden

Der vorgesehene Ablauf ist:

1. Im Studio „YouTube-Kanal verbinden“ auswählen.
2. Im Google-Fenster das gewünschte Konto beziehungsweise den gewünschten YouTube-Kanal wählen und den Zugriff bestätigen.
3. Nach erfolgreicher Rückkehr erscheint der Kanal in der Kontoliste.
4. Unter „Kanalprofile“ den verbundenen Kanal wählen, Inhaltsvorlage und Regeln einstellen und das Profil ausdrücklich aktivieren. „Als Standard“ ändert nur die Auswahl der bisherigen Einstellungen; es aktiviert keinen weiteren Worker.

Die bereits hinterlegte OAuth-Client-Konfiguration wird wiederverwendet. Deshalb ist für jeden weiteren Kanal keine neue OAuth-Datei vorgesehen. Die erste Google-Projekteinrichtung bleibt erforderlich. Google kann weitere Zustimmung, Kontoprüfungen oder eine erneute Anmeldung verlangen; das Studio kann diese Schritte nicht umgehen. Eine noch nicht genehmigte oder abgebrochene Anmeldung darf nicht als verbundener Kanal erscheinen.

Anmeldung und Zielwechsel sind getrennt. Eine zusätzliche Anmeldung darf den bisherigen Zugang nicht ersetzen. Zugangsdaten bleiben lokal und werden nicht über die Status-API oder GitHub ausgegeben.

## Mehrere Kanäle sicher verwalten

Mehrere verbundene Kanalprofile können gleichzeitig aktiviert sein. Ein Verarbeitungsworker und ein Uploadworker bedienen die aktivierten Profile abwechselnd. Uploads erfolgen nacheinander; es gibt keine parallele Encoder-Farm. Ein Kontofehler soll nur den betroffenen Kanal blockieren, während andere aktivierte Profile weiter bedient werden. Projektweite API-Quoten können weiterhin alle Konten desselben Google-Projekts betreffen.

Der ausgewählte Kanal bestimmt die bearbeitete Ansicht beziehungsweise die bisherigen Einstellungsfelder. Er ist nicht alleiniger Veröffentlichungsbereich: Ob ein Profil arbeitet, bestimmt seine eigene Aktivierung. Neue Kontenprofile starten deaktiviert. Eigene Twitch-Auswahl, Uploadabstand, Paketgröße, Beschreibungsvorlage und Zielgruppenflag sind pro Kanal einstellbar.

Jeder wartende Job soll an seinen Zielkanal gebunden sein. Ein Wechsel des aktiven Kanals darf bestehende Jobs nicht auf den neuen Kanal umleiten. Vor einem Upload muss der angemeldete Google-Zugang zum gespeicherten Ziel passen. Fehlt der passende Zugang, wird der Job sichtbar blockiert.

Der Import der bisherigen Einzelkonto-Konfiguration muss idempotent erfolgen: Bestehende Zugänge und Veröffentlichungsquittungen bleiben erhalten; die Migration darf keine zweite Veröffentlichung auslösen.

## Automatisches Erweitern der Clip-Suche (CM-016)

Im Kanalprofil lässt sich „Suchzeitraum bei leerer Warteschlange erweitern“ einschalten. Das Startfenster bleibt frei wählbar; die Obergrenze beträgt höchstens 30 Tage. Bei sieben Stunden startet die Suche mit 7, danach bei Bedarf 24, 72, 168, 336 und 720 Stunden, jeweils nur bis zur gewählten Grenze. Sobald geeignete unbekannte Quellen vorhanden sind, endet die Erweiterung. Die automatische Schnittprüfung folgt erst danach und kann einzelne Clips weiterhin ablehnen.

In diesem optionalen Modus werden bekannte Clip-IDs und überlappende VOD-Abschnitte vor dem Top-Limit entfernt. Veröffentlichte, gelöschte oder fehlgeschlagene Jobs werden nicht wiederbelebt. Solange im betreffenden Kanal noch offene Aufträge liegen, wird kein weiterer Vorrat angelegt. Der verwendete Suchhorizont bleibt am Clip gespeichert; Verarbeitung und Upload beachten weiterhin die aktuellen Profilregeln. Ein kleineres Maximum oder das Ausschalten der Erweiterung kann daher bereits wartende ältere Clips sperren. Andere Kanalprofile bleiben unverändert.

## Höchstens zehn Veröffentlichungen am Tag (CM-017)

Die neueste Vorgabe vom 06.12.2026 gilt für den Papaplatte-Betrieb: höchstens zehn Veröffentlichungen je Kalendertag in der Zeitzone `Europe/Berlin`, zusätzlich höchstens drei pro Stunde. Das sind zwei gleichzeitige Grenzen. Ein Suchlauf darf weiterhin bis zu zehn neue Aufträge liefern; mehrere Suchläufe erhalten dadurch kein zusätzliches Tagesbudget. Das Kids-Profil bleibt deaktiviert.

Gemeint sind YouTube-Uploads dieser ClipMac-Installation je Zielprofil. Manuelle oder andere externe Uploads und der separate Windows-Worker werden nicht durch API-Abgleich in diesen Zähler aufgenommen. Der angezeigte Verbrauch ist somit kein vollständiger Zähler des YouTube-Kanals; das lokale Limit ist auch keine von YouTube vorgegebene Plattformgrenze.

CM-017 ergänzt das Profilfeld `daily_publish_limit` mit Standard zehn. Die dauerhafte Zählung in `publication_ledger` berücksichtigt bestätigte heutige Uploads, vorsichtig auch private Videos, und reservierte, möglicherweise bereits übermittelte Uploads. Sie bleibt unabhängig von sichtbaren Jobkarten erhalten: Löschen, Neustarten oder Wechseln der Ansicht erzeugt keine neuen Plätze. Die Reservierung wird vor dem Upload zusammen mit der aktuellen Zielbindung atomar geprüft. Ein unklarer Ausgang wird erst nach eindeutiger Klärung freigegeben.

Ältere Löschquittungen ohne belegten Veröffentlichungszeitpunkt dürfen nur konservativ anhand ihres Löschdatums berücksichtigt werden. Diese Ersatzzählung ist kein Nachweis einer Veröffentlichung an genau diesem Tag; neue Verbrauchsquittungen müssen den tatsächlichen Uploadablauf getrennt festhalten.

Um 00:00 Uhr in Europe/Berlin beginnt der nächste Kalendertag; das ist kein rollendes 24-Stunden-Fenster. Sommer- und Winterzeit berücksichtigen. Nicht verwendete Plätze werden nicht zusätzlich auf den nächsten Tag übertragen. Wartende Clips unterliegen weiterhin Alter, Stundenpaketen, Facecam-Prüfung, Konto- und Plattformstatus; es gibt keine Aufholserie für ausgefallene Tage.

Dashboard und Plan zeigen Tagesverbrauch, verbleibende Plätze und das Warten bis zum nächsten Tag. Termine bleiben Schätzungen. Ein erreichtes Tageslimit ist von einer abgelaufenen Google-Anmeldung zu unterscheiden. Nachweise zu CM-017 stehen am Ende dieses Dokuments.

## Was die Übersicht zeigen soll

| Anzeige | Bedeutung |
| --- | --- |
| Verbundene Kanäle | Separat gespeicherte Verbindungen und ausdrücklich aktiver Zielkanal |
| Vorschau und Titel | Welcher Clip verarbeitet oder veröffentlicht werden soll |
| Zielkanal | Wohin genau dieser Job gehört, unabhängig von einer späteren Auswahl |
| Bereit / in Verarbeitung | Tatsächlicher lokaler Jobstatus |
| Geplantes Zeitfenster | Schätzung anhand vorhandener Queue und Veröffentlichungsregeln |
| Tagesbudget (CM-017) | Verbrauch und Restplätze pro Kanal für den Berliner Kalendertag; nach Ausschöpfung Wartegrund anzeigen |
| Veröffentlicht | Plattform-ID und bekannter Uploadstatus; Verarbeitung oder Sichtbarkeit gegebenenfalls gesondert benennen |
| Blockiert | Konkreter Grund und nächste sinnvolle Aktion |

Eine Schätzung ist keine garantierte Veröffentlichung. Verarbeitungsdauer, fehlende Clips, Facecam-Prüfung, Kontofreigabe, API-Limits, Verbindungsfehler und Ruhezustand können den Zeitpunkt verschieben. Eine leere Warteschlange ist kein Fehler. Das Dashboard darf keine erfundenen Videos als fest eingeplante Uploads anzeigen.

## Fertige Filme und Lemo-Übergabe

Die Kids-/Black-Stories-Vorlagen bereiten Regeln vor, erzeugen aber weder einen Google-Kanal noch ein Video. Eine zusätzliche Anmeldung muss erfolgreich registriert sein. Am 02.12.2026 ist ein Kids-Konto verbunden, aber deaktiviert; das Story-Konto noch nicht registriert. Die Einstufung „Für Kinder“ ist ausdrücklich im Profil zu prüfen; sie wird unmittelbar vor Veröffentlichung für den Zielkanal erneut übernommen.

[Die Lemo-Übergabe](LEMO-HANDOFF.md) verwendet fertige lokale MP4-Dateien: im Dashboard importieren oder `scripts/import_finished_video.py` aus dem Generator-Ablauf aufrufen. Lemo selbst wird nicht installiert oder gestartet. Akzeptiert werden MP4-Dateien mit Videospur, Hochformat oder quadratischem Bild, mehr als null bis maximal 180 Sekunden und bis zu 500 MiB. Ton ist optional und wird als vorhanden/fehlend ausgewiesen.

Der Import ist ein Auftrag für den ausdrücklich gewählten verbundenen Zielkanal. Bei aktiviertem Profil und laufender Automatik kann die fertige Datei direkt veröffentlicht werden; zum vorherigen Prüfen das Profil deaktiviert lassen. Der ursprüngliche Schnitt bleibt erhalten, einschließlich eigener Untertitel. Importierte fertige Filme benötigen keine Twitch-Facecam. Ein frühester Zeitpunkt verschiebt die frühestmögliche Veröffentlichung, garantiert aber keinen exakten Termin.

Identische Bytes für denselben Kanal werden dedupliziert. Für einen anderen ausdrücklich gewählten Kanal ist ein eigener Import möglich. Falls eine noch nicht veröffentlichte Importdatei fehlt und der Job deshalb fehlgeschlagen ist, kann erneuter Import derselben Datei den bestehenden Job wiederherstellen. Veröffentlichte, unklare, übersprungene oder durch Problemberichte gesperrte Jobs werden dadurch nicht erneut freigegeben.

## Was GitHub damit zu tun hat

[Das GitHub-Repository](https://github.com/AnsArbi006/clipmac) enthält Quellcode und Übergabedokumentation. Die YouTube-Kanäle werden über Google verbunden. GitHub ist weder eine Anmeldung für YouTube noch der Upload-Server. Das lokale Dashboard ist nur auf dem Mac erreichbar; öffentlicher Fernzugriff ist ein eigener Ausbau mit eigener Authentifizierung.

## Prüfbereiche und Grenzen

Die automatisierten Nachweise verwenden synthetische Konten; sie belegen keine weitere echte OAuth-Anmeldung.

- [ ] Bestehendes Einzelkonto bleibt nach Migration verwendbar; keine Geheimnisse in API-Antworten.
- [x] Zweites synthetisches Konto überschreibt das erste nicht.
- [ ] Kanalwechsel ist während eines laufenden Uploads ausgeschlossen.
- [x] Bereits wartende Jobs behalten ihr Ziel nach einem Kanalwechsel.
- [x] Fehlender oder falscher Kanalzugang wird vor Upload erkannt.
- [ ] Abgebrochene/fehlgeschlagene OAuth-Anmeldung erzeugt kein scheinbar verbundenes Konto.
- [ ] Kalender zeigt Schätzungen, tatsächliche Veröffentlichungen und Sperrgründe verständlich getrennt.
- [ ] Desktop, schmaler Bildschirm, Tastaturbedienung und reduzierte Bewegung geprüft.
- [x] Entwicklungsmodus sperrt echte Anmeldungen und Uploads weiterhin.
- [x] Tests, JS-Syntax und Veröffentlichungsscan ausgeführt; konkrete Ergebnisse im PR festgehalten.
- [x] Aktivierte Profile werden unabhängig von der ausgewählten Ansicht seriell bedient; ein Kontofehler blockiert nicht andere Konten.
- [x] Frühester Zeitpunkt wird bei der atomaren Uploadreservierung erneut geprüft.
- [x] Kinderflag wird aus dem aktuellen Zielprofil unmittelbar vor Upload übernommen.
- [x] MP4-Importgrenzen, lokale Protokollbeschränkung, Deduplizierung und sichere Wiederherstellung geprüft.
- [ ] Autorisiertes Deployment und echte Konto-/Lemo-Abnahme getrennt von Mock-Ergebnissen dokumentiert.

## Noch kein Bestandteil dieser Ausbaustufe

- Gleichzeitig laufende Encoder-Pipelines pro Kanal; aktivierte Profile teilen sich die seriellen Worker.
- Eigene Generator-Installation, Agentensteuerung oder automatische Überwachung eines Lemo-Exportordners.
- Öffentlich gehostetes Studio, Mehrbenutzer-Rollen oder Betrieb bei ausgeschaltetem Mac.
- Garantierte Veröffentlichung von drei geeigneten neuen Shorts pro Stunde.
- Eigene Modelltrainingspipeline allein durch das Speichern von Feedback.


## Frühere CM-014-Integrationsprüfung am 30.11.2026

- Gesamtsuite: 159 Tests ausgeführt, 8 übersprungen, keine Fehler (Python 3.10.5).
- Neue Kontentests: Legacy-Migration, getrennte Tokens, Kanalidentität, Kontowechsel und Entwicklungs-Sperren; keine zusätzlichen echten Google-Konten für Tests verbunden.
- Dashboard mit synthetischen Daten auf 1512px und 390px geprüft, keine JS-Fehler oder horizontaler Überlauf. JS-Syntax geprüft.
- Laufende Installation nach SQLite-/Code-Sicherung aktualisiert. Bestehender Kanal übernommen; Automatik aktiv, Papaplatte/168 Stunden/Top10 unverändert.
- Die zweite echte Google-Anmeldung ist noch nicht vom Nutzer durchgeführt. Diese Ausbaustufe hatte nur einen aktiven Veröffentlichungsbereich; CM-015 erweitert ihn wie oben beschrieben.
- Veröffentlichungsprüfung vor GitHub-Push zusätzlich ausgeführt; keine Laufzeitdaten oder Zugangsdaten im Commit.

## CM-015-Integrationsprüfung am 30.11.2026

- Gesamtsuite: **194 Tests ausgeführt, 8 übersprungen, keine Fehler**, Python 3.10.5. Die acht ausgelassenen TikTok-Tests benötigen die separate `.venv-tiktok`.
- Neue Tests umfassen Profile, isolierte Kanalfehler, korrekten Zielkanal, Kids-Flag, persistente und atomar geprüfte Termine, Importgrenzen, Deduplizierung, Wiederherstellung fehlender Dateien und manuelles Retry ohne Twitch-Download.
- Veröffentlichungsscan des Git-Index: 96 Dateien, keine gesperrten Pfade oder bekannten Secret-Muster; kein vollständiger Sicherheitsnachweis.
- JS-Syntax geprüft; synthetische und leere Kontovorschau auf 1512px und 390px ohne horizontalen Überlauf oder JS-Fehler geprüft.
- Tatsächliche Produktionsoberfläche auf 1512px und 390px ebenfalls ausschließlich lesend geprüft: verbundenes aktiviertes Originalprofil, globale Pause, MP4-Picker, keine JS-Fehler oder horizontaler Überlauf.
- Lieferung: [Draft-PR #7](https://github.com/AnsArbi006/clipmac/pull/7), auf dem noch offenen [CM-014-PR #6](https://github.com/AnsArbi006/clipmac/pull/6) aufgebaut. Kein Merge.
- Deployment 01:23 Uhr nach lokaler Code-/SQLite-/Einstellungssicherung unter `runtime/code-backups/workflows-20261130-012329`. Datenbankprüfung `ok`, Spalte `not_before` vorhanden, ein Listener auf Port 8768.
- Bestehendes Kanalprofil und Papaplatte-Regeln unverändert übernommen. Keine Uploads als Teil der Abnahme ausgeführt. Die globale Automatik war vorher pausiert und bleibt pausiert; Profilaktivierung und Automatikstatus sind getrennt.
- Die zusätzlichen echten Kids-/Black-Stories-Kanäle sind noch nicht verbunden. Kein echter Lemo-Export übernommen und kein Generator installiert.

Rollback: Automatik pausieren, laufende Jobs abschließen lassen und den Server stoppen. Den gesicherten Code zurückkopieren; die additive Datenbankspalte darf bestehen bleiben. Nach neuen Veröffentlichungen niemals eine alte Datenbank über die aktuelle kopieren, sonst fehlen Quittungen. CM-014 kennt nur das ausgewählte Konto; nach Rücknahme des Mehrkanalbetriebs weitere Profile nicht als weiterlaufend darstellen.

## CM-016-Integrationsprüfung am 02.12.2026

- 209 Tests ausgeführt, acht bestehende TikTok-Tests ohne separate Umgebung übersprungen, keine Fehler. Zwölf neue Adaptive-Search-Regressionen und drei Szenenregressionen.
- Synthetische Browserprüfung auf 1512px und 390px: Profilwechsel, Speichern/Wiederladen, Obergrenzen und ausgeblendete Twitch-Felder für Importprofile; kein horizontaler Überlauf oder JS-Fehler. JS-Syntax geprüft.
- Produktion um 12:22 Uhr nach Sicherung `runtime/code-backups/adaptive-20261202-122202` aktualisiert; SQLite `quick_check=ok`, ein Listener auf Port 8768. Automatik aktiv, nur das bisherige Clip-Profil aktiviert, Kids deaktiviert.
- Live-Suche hat nach leerem Sieben-Stunden-Fenster auf 24 Stunden erweitert und zehn neue Aufträge angelegt. Drei neue Veröffentlichungen wurden danach direkt über die YouTube-API als öffentlich und erfolgreich verarbeitet bestätigt; zwei weitere waren fertig, fünf an der Facecam-Prüfung gescheitert. Keine Tokens, Datenbank oder Medien im Repository.
- Kamerastichproben des ersten neuen Renders sind korrekt zugeordnet. Ein Werbebanner aus der Quelle bleibt sichtbar und kann eigene Untertitel überlagern. Die geometrische Gesichtserkennung identifiziert keine Personen; Videochat mit mehreren Teilnehmern bleibt problematisch. Einige Clips scheitern weiterhin an der strengen Facecam-Prüfung.
- Das erste passende Suchfenster kann weniger als zehn Clips enthalten. Größere Fenster benötigen mehrere vollständige Twitch-Abfragen, ohne neuen Cache. Ein offener oder unklarer Job verhindert bewusst weiteres Auffüllen desselben Kanals. Altersfristen laufen weiter; bei späterem Upload oder engeren Regeln kann ein Job gesperrt werden.
- Weitere Kamerastichproben zeigen korrekte Streamer-Zuordnung, aber teils einen zu großzügigen Crop mit einem Rand des Hauptbilds. Allgemeine Streamtitel können den Inhalt eines Ausschnitts falsch beschreiben; eine semantische Prüfung der generierten Titel ist nicht umgesetzt.
- Lieferung als [Draft-PR #8](https://github.com/AnsArbi006/clipmac/pull/8), auf CM-015 / PR #7 aufgebaut. Kein Merge.

Rückweg CM-016: Automatik pausieren und laufende Jobs abschließen lassen, Server stoppen, gesicherten Code zurückkopieren. Die aktuelle Datenbank inklusive neuer Uploadquittungen behalten. Profilfelder und Clip-Marker sind additiv; der alte Code kann die erweiterten Altersgrenzen nicht anwenden und kann ältere neue Aufträge deshalb sperren. Danach Regeln und Status prüfen und die Automatik gezielt wieder starten.

## CM-017 – Verifikation und Deployment am 07.12.2026

- 231 Tests ausgeführt, acht bestehende TikTok-Umgebungstests übersprungen, keine Fehler. 14 neue Tageslimit-Tests, Profilmigration und Studio-Planung enthalten.
- Synthetisch geprüft: neun auf zehn Uploads, blockierter elfter Versuch, private Uploads, konkurrierende letzte Plätze, aktuelle Limitänderung nach OAuth, unbekannte Ausgänge, eindeutige Ablehnung, Löschung, Neustart, Migration mit bereits überschrittenem Budget und getrennte Zielkanäle.
- Berliner Mitternacht und Sommer-/Winterzeit berücksichtigt; längere bestehende Paketpausen bleiben gültig. Bestehende reine Stundenanker-Tests verwenden nun den getrennten Stundenberechner.
- Dashboard bei 1512px und 390px mit synthetischen Antworten geprüft: Speichern/Wiederladen, Kanalwechsel, Limits, Reservierungen und keine falschen heutigen Plantermine. Kein JS-Fehler oder horizontaler Überlauf. JavaScript-Syntax geprüft.
- Produktive Sicherung `runtime/code-backups/daily-limit-20261207-000302`, Bereitstellung um 00:03 Uhr. SQLite `quick_check=ok`, ein Listener auf Port 8768, produktive Laufzeitdateien stimmen mit dem getesteten Code überein.
- Additive Migration erhielt 186 bestätigte Uploaddatensätze und 78 historische Löschquittungen. Live-Status am 07.12.2026: Limit zehn, null verbraucht/reserviert, zehn verfügbar. Originalprofil und Automatik aktiv, Kids deaktiviert. Keine echten Testuploads zum Füllen des Budgets.
- Der separate Kontotest bestätigt weiterhin „YouTube-Anmeldung abgelaufen oder widerrufen“. Keine neue OAuth-Freigabe oder erfolgreiche Wiederveröffentlichung als Teil dieses Auftrags. Tageslimit und Anmeldung bleiben getrennte Befunde.

Rückweg: aktuelle Datenbank und Verbrauchsquittungen erhalten. Der vorherige Code kennt das Tageslimit nicht; bei Rücknahme die Automatik pausiert lassen, bis eine gleichwertige Tagesgrenze aktiv ist. Keine alte Datenbank über seitdem entstandene Quittungen kopieren.

## CM-019: Feste Aufteilung zwischen Streamern

Der Auftrag vom 10.12.2026 teilt das bisherige Tagesbudget zwischen Papaplatte und ohnePixel: höchstens fünf je Quelle, insgesamt höchstens zehn, weiterhin drei je Stundenfenster. `streamer_daily_limits` aktiviert persistente zusätzliche Quoten; eine leere Zuordnung erhält bisheriges Verhalten. Nur aufgeführte Quellen sind in diesem Modus zugelassen. Ein Quellenwechsel muss die Tagesanteile gemeinsam aktualisieren. Die Obergrenzen garantieren keine Clipmenge. Fehlende geeignete Clips werden nicht durch zusätzliche Clips der anderen Quelle ersetzt.

Die Uploadquittung speichert die Quelle unabhängig von Jobkarten. Unbekannte historische Quellen zählen konservativ gegen jede Quellenquote. Auswahl und atomare Uploadreservierung berücksichtigen die Quelle; bereits volle Quellen blockieren freie Quellen nicht. Das Dashboard zeigt Aufteilung, Verbrauch und Schätzzeiten. Adaptive Suche startet für jede Quelle bei sieben Stunden und erweitert nur deren leere Warteschlange bis maximal 30 Tage.

`streamer_languages` legt Deutsch für Papaplatte und Englisch für ohnePixel fest. Whisper, Titel und Hashtags verwenden diese Einstellung pro Clip; gemeinsame Konfiguration und fertige Dateien bleiben unverändert. Stil C und Facecam-Aufteilung gelten für beide. Es werden keine Bezahlprogramme verbunden oder Erlöse zugesagt.

CM-019 prüft zusätzlich den belegten Verbrauch im aktuell konfigurierten Ankerfenster gegen die Paketgröße. Ein verspätetes altes Paket eröffnet kein neues vollständiges Paket in derselben Stunde. Der atomare Upload-Claim und die Plananzeige verwenden dieses persistente Fensterbudget; ohne Anker bleibt die vorhandene Pausenlogik bestehen.

Abnahme am 10.12.2026: 295 Tests, acht bestehende TikTok-Umgebungsskips, keine Fehler; JS-Syntax und Veröffentlichungsscan über 107 Dateien bestanden. Lokale Bereitstellung, unveränderte Historie und fertige Dateien, laufende Automatik und erster englischer ohnePixel-Render verifiziert. Kein zusätzlicher Upload trotz Umstellung, da zehn Tagesplätze bereits belegt waren. Die tatsächliche 5+5-Verteilung eines vollständigen Folgetags bleibt als Laufzeitabnahme offen.
