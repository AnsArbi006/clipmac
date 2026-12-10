# Studio-Rework (CM-020)

Stand: 10.12.2026. Auftrag: vollständige Neuordnung der bestehenden lokalen Oberfläche. Keine neue Veröffentlichungsautomatik und keine Änderung von Kanalregeln, Konten oder Datenbankschema.

## Arbeitsbereiche

| Ansicht | Zweck |
| --- | --- |
| Übersicht | Kanalbezogener Betriebszustand, Tagesbudget, Quellenanteile und nächste Videos |
| Warteschlange | Anstehende, veröffentlichte und zu prüfende Jobs; Zielkanalfilter, Vorschau, frühester Termin |
| Videobibliothek | Große Vorschaubilder, Titel-/Streamersuche, Statusfilter, Bewertungen und Problemberichte |
| Kanäle & Regeln | YouTube verbinden, Standardkanal wählen, einzelne Kanalprofile bearbeiten |
| Video importieren | Fertige MP4 einem ausdrücklich gewählten Zielkanal zuordnen |
| Integrationen | Vorhandene TikTok- und Telegram-Steuerung |
| Aktivität | Betriebsbericht, Verarbeitungsstatus und Ereignisse |

Die Navigation verwendet URL-Fragmente (`#overview`, `#plan`, `#library`, `#channels`, `#import`, `#integrations`, `#activity`). Genau eine Arbeitsansicht ist sichtbar. Alte Links wie `#publishing-plan` und `#video-library` bleiben auflösbar. Browser-Zurück/-Vorwärts bleibt verwendbar. Filter und Formulare werden bei einem Ansichtswechsel nicht neu erzeugt. Fokus wechselt zur Seitenüberschrift; sichtbare Fokusrahmen und reduzierte Bewegung werden berücksichtigt.

Die Kanalauswahl in der Übersicht ist ausschließlich eine Anzeige. Sie ruft weder Kontoaktivierung noch Profiländerung auf. „Als Standard“ und „Kanalprofil aktivieren“ bleiben getrennte, serverseitig geschützte Aktionen.

## Anzeigen ohne falsche Versprechen

- „Heute hochgeladen“ verwendet den dauerhaften Tagesverbrauch des ausgewählten Kanalprofils. Auch private Uploadquittungen können zählen. Es handelt sich nicht um vollständige YouTube-Kanalstatistiken.
- „Fertig geschnitten“ zählt `ready`-Jobs. Das ist keine Uploadfreigabe: Berichte, Konten, Zeitfenster, Facecam und Budgets werden weiterhin geprüft.
- „Zu prüfen“ zählt fehlgeschlagene, unklare und gesperrte Jobs sowie offene Problemberichte des ausgewählten Kanals. Der Zeitraum ist der aktuelle Bestand, nicht nur heute.
- Tageslimit, Pause, deaktiviertes Profil, fehlende Anmeldung und ungeklärter Empfang erhalten eigene Hinweise. Ein Fehler einer zusätzlichen Google-Anmeldung erscheint als Hinweis, ohne die bestehende Kontoverbindung als unterbrochen auszugeben.
- Uploadtermine bleiben Schätzungen. Ein `not_before`-Termin ist eine Untergrenze und wird unter „Termin anpassen“ bearbeitet.
- Vorschaubilder werden als Original-/Demo-Vorschau gekennzeichnet. Die abspielbare lokale Schnittfassung öffnet sich im Dialog. Ein Quellbild beweist nicht das gerenderte Layout.
- Verbindungsfehler zeigen einen sichtbaren Warnhinweis auf möglicherweise veraltete Daten. Gleichzeitige Statusabfragen werden zusammengefasst.

## Technische Grenzen

Die bisherige Python-/SQLite-API und ihre Authentifizierungs-, Entwicklungs- und Uploadsperren bleiben bestehen. Die Oberfläche besteht weiterhin aus HTML, CSS und JavaScript ohne Build-System oder neue externe CDN-/Schriftabhängigkeiten. `studio.css` enthält die gemeinsamen Layout- und Farbregeln; `gallery.css` bleibt auf die Videobibliothek begrenzt. Die bestehende Schnittpipeline wird nicht verändert.

Die Galerie bewahrt unveränderte Karten bei Statusabfragen. Ein geöffnetes Video oder ein gerade fokussiertes Bewertungsfeld wird nicht durch jeden Poll neu erzeugt. Der Plan zeigt Einträge in begrenzten Gruppen und lädt weitere lokal nach. Die API liefert weiterhin den gesamten Jobbestand; eine serverseitige paginierte API bleibt eine spätere Skalierungsaufgabe.

## Synthetische Prüfung

```sh
python -m clipmac.dev --data-dir .clipmac-dev/studio-rework --studio-fixture --with-video
```

Das optionale Flag erzeugt zwölf ausdrücklich synthetische Jobs und zwei Demo-Kanalansichten, einschließlich ungeklärtem Upload, Facecam-Sperre, privatem Upload und offenem Problembericht. Kontenregistry, Zugangsdaten und gültige externe Kanal-IDs werden nicht angelegt. Die Darstellung simuliert Zustände; es laufen keine echten Verarbeitungs- oder Uploadaufträge. `--with-video` erzeugt lokale Testmuster mit FFmpeg. Ohne dieses Flag ist die bisherige Drei-Job-Vorschau unverändert.

Automatisierte Tests prüfen Zustandsanzeigen, Kanaltrennung, Route/DOM-Verträge, Galerieauswahl und weiterhin gesperrte produktive Aktionen in der Entwicklung. Browserprüfung erfolgt mit synthetischen Daten; sie belegt keine neue OAuth-Anmeldung oder Plattformveröffentlichung.

## Bereitstellung und Rückweg

Die produktive Installation liegt unter `~/Library/Application Support/ClipMac`. Nur geprüfte Frontenddateien übernehmen. Der Server liest diese Dateien bei jedem Request neu; für diesen Umbau ist kein Worker-Neustart und keine Datenbankmigration nötig. Vorherige Dateien privat unter `runtime/code-backups/` sichern. Zum Rückweg genau diese Oberflächendateien wiederherstellen und die Seite neu laden. Keine Datenbank, Konten, fertigen Videos, Quittungen oder Konfigurationsdateien zurücksetzen.

Am 10.12.2026 lokal um 05:19 Uhr bereitgestellt, ohne Worker-Neustart. 314 Tests ausgeführt, acht bestehende Umgebungsskips, keine Fehler. Sieben Ansichten bei 375 CSS-Pixeln ohne horizontalen Seitenüberlauf; Desktop bei 1600 CSS-Pixeln geprüft. Synthetische Vorschau abspielbar (360×640), Bewertung und Dialogfokus verifiziert. Reduzierte Bewegung deaktiviert die Ansichtsanimation; gestoppter Testserver zeigt eine sichtbare Verbindungswarnung. Die echte Produktion bestätigt die neue Oberfläche und unveränderte Daten/Konfiguration. Weitere Nachweise und Sicherung in CODEX.md. Review und Merge bleiben getrennt.
