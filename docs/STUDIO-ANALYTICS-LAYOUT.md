# Studio-Analyseansicht (CM-022)

## Nutzerauftrag

Die Oberfläche soll sowohl in ihrer Gestaltung als auch in der Statistikansicht näher an YouTube Studio liegen. CM-022 baut auf CM-021 auf und ändert ausschließlich Darstellung, Navigation und Auswertung bereits vorhandener Messwerte im Browser. Es ergänzt keine Uploads, Kontorechte, Modelle oder Backend-Abfragen.

## Aufbau

- Helle Navigation, neutrale Flächen, blaue Analyse- und Aktionsfarben sowie kompakter Kopfbereich. ClipMac bleibt als eigenes Produkt benannt.
- „Analytics“ führt zu den Kanalanalysen. Die Automatiksteuerung liegt unter „Betrieb“; ein Statuslink bleibt oben erreichbar. Der Verbindungsstatus ist vom Automatikstatus getrennt.
- Große Analysefläche mit umschaltbaren Kennzahlen und einem tatsächlichen Tagesverlauf, sofern ein passender Analytics-Bericht vorhanden ist.
- Die erfolgreichsten bekannten Videos erhalten eine Tabelle mit Vorschaubild, Quelle und Messwerten. Streamer-Profile, Quellenvergleich, Suchfilter und lokale bzw. YouTube-Vorschauen bleiben verfügbar.
- Kanalgesamtstand und Datenhinweise werden kompakter dargestellt. Detaillierte Methodik steht hinter einer ausklappbaren Erläuterung.

## Datengrenzen

Die bestehenden Regeln aus [PERFORMANCE-DASHBOARD.md](PERFORMANCE-DASHBOARD.md) gelten weiter. Aktuelle kumulative Videozähler sind keine Tageswerte. Ein Veröffentlichungsfilter ist kein Berichtszeitraum. Der Tagesverlauf stammt ausschließlich aus `channel.analytics.periods[range].daily` und verwendet die Berichtstage von YouTube (`America/Los_Angeles`).

Ein Quellenfilter darf keine ungefilterte Kanalzeitreihe als Streamerverlauf darstellen: Das bestehende Backend liefert keine täglichen Streamerwerte. Fehlende Tage bleiben Lücken, ausdrücklich gemeldete Nullwerte bleiben null. Kanalberichte werden nur bei identischem Start-/Enddatum und gleicher Zeitzone zusammengefasst; ein fehlender Kanalwert darf keinen künstlich vollständigen Tag erzeugen. Kumulierte Views werden nicht auf Tage verteilt.

Aufrufe, Wiedergabeminuten, Likes und direkt erfasste Abogewinne können für passende Berichte summiert werden. Durchschnittswerte dürfen nicht einfach über Kanäle gemittelt werden. Ein Vergleich zum vorherigen Zeitraum, Echtzeitwerte und YouTubes „typischer Bereich“ werden mangels passender Daten nicht behauptet.

Fehlende Statistikrechte oder eine deaktivierte API bleiben sichtbare Zustände. In der Produktion war bei Beginn dieses Auftrags der Analytics-OAuth-Zugang zwar gespeichert, die API-Aktivierung jedoch wegen Googles Zwei-Faktor-Anforderung noch offen. Der manuelle Browser-Schritt darf durch UI-Arbeit nicht unterbrochen werden.

## Prüfung und Bereitstellung

Tests verwenden synthetische Tagesberichte und prüfen Scope, Kalenderlücken, echte Nullwerte, unterschiedliche Zeiträume, Filterzustände und Chart-Geometrie. Zusätzliche Qualitätsprüfung: Tastaturbedienung, Textalternativen für SVG, responsive Raster und reduzierte Bewegung. Eine aktuelle visuelle Browserabnahme ist noch offen: Die manuelle Google-Anmeldung wurde dem Betreiber übergeben und darf ohne seine Rückgabe nicht durch Browserautomation unterbrochen werden. Die frühere Desktop-/Mobilabnahme von CM-021 gilt nicht als Beleg für das neue Layout.

Die Bereitstellung betrifft ausschließlich Frontenddateien. Ein Worker-Neustart, Datenbankwechsel oder Reset von Quoten ist dafür nicht nötig. Vorherige Dateien werden lokal gesichert. Ein Rückweg übernimmt nur diese Dateien; vorhandene Jobs und Uploadquittungen bleiben erhalten.

## Referenz

Die offizielle [YouTube-Studio-Hilfe zur Übersicht](https://support.google.com/youtubecreatorstudio/answer/9314414?hl=en) nennt Aufrufe, Wiedergabezeit, Abonnenten und die erfolgreichsten Inhalte. Dies dient als strukturelle Orientierung; ClipMac behauptet keine vollständige YouTube-Studio-Funktionsgleichheit.

## Technischer Nachweis am 10.12.2026

- Gesamtsuite: 373 Tests ausgeführt, 365 bestanden, acht bestehende TikTok-Umgebungsskips, keine Fehler. Davon 30 isolierte UI-Tests für die Insights-Ansicht einschließlich zehn neuer CM-022-Fälle.
- Neue Fälle: aktiver Standardkanal und explizite Alle-Auswahl; echte Nullwerte und unterbrochene Kurven; vollständige Mehrkanaltage; inkompatible Berichtsintervalle; Quellenfilter; Kanal-/Videometriken; SVG-Textalternative und Datentabelle; isolierter Nullpunkt; API-deaktiviert trotz gespeicherter Anmeldung; Fokus beim Metrikwechsel.
- Alle JavaScript-Dateien bestehen `node --check`; `git diff --check` ist sauber. Statische Prüfung bestätigt eindeutige Button-IDs und weiterhin sichtbare Einstellungen auf Mobilgeräten. Kontrast Blau/Weiß 5,84:1, Sekundärtext/Weiß 6,29:1.
- Keine neue visuelle Desktop-/Mobilprüfung, kein produktiver Analytics-Tagesbericht und keine OAuth-/Upload-Ende-zu-Ende-Prüfung in CM-022. SVG-Darstellung, mobile Umbrüche und visuelle Akzeptanz bleiben bis zur Rückgabe des Browsers gesondert offen.

## Lokale Bereitstellung

Am 10.12.2026 um 06:07 Berlin wurden ausschließlich `ui.html`, `studio.js`, `studio.css`, `insights.js` und `insights.css` übernommen. Alle fünf Dateien werden über den bestehenden HTTP-Server ausgeliefert; der Serverprozess blieb derselbe und die Automatik aktiv. Vorher/Nachher-Prüfung: 1409 Jobs, identische Jobs-, Uploadquittungs- und Löschhistorien, identische Konfigurations-/Kontendateien, `SQLite quick_check=ok`, Tagesverbrauch weiter zehn von zehn. Keine zusätzlichen Veröffentlichungen und kein Neustart durch CM-022.

Sicherung: `runtime/code-backups/studio-analytics-20261210-060714`. Rückweg: nur die fünf gesicherten Frontenddateien zurückkopieren und das Dashboard neu laden. Nicht die Datenbank oder Quoten zurücksetzen. Die HTTP-Prüfung belegt die Auslieferung, keine visuelle Browserabnahme.
