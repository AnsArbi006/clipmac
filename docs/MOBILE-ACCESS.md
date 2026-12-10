# Geschützter Handy-Zugang (CM-023)

## Auftrag und Umfang

Der Betreiber möchte Veröffentlichungen und Warteschlange unterwegs ansehen. Frühere Präferenz: keine VPN-/Tailscale-App am Handy. CM-023 ergänzt eine eigene schreibgeschützte Webansicht; die Uploadverwaltung bleibt im bestehenden lokalen Studio.

Die Handyansicht zeigt Automatikstatus, Tagesbudget, nächste geschätzte Veröffentlichung, operative Warteschlange, zuletzt veröffentlichte Videos mit YouTube-Vorschaubildern und Aufrufständen sowie Kanal-/Quellenfilter. Ganze Kanalwerte und die Summe bekannter ClipMac-Videos sind getrennt. Alle Messwerte tragen ihren Erfassungszeitpunkt; fehlende Werte bleiben fehlend. Die vollständigen Clipaggregate werden vor der Begrenzung auf die letzten 50 Videokarten berechnet.

## Architektur und Schutz

```mermaid
flowchart LR
    Phone[Handybrowser] -->|HTTPS und E-Mail-Einmalcode| Access[Cloudflare Protected Quick Tunnel]
    Access -->|ausgehende Tunnelverbindung| Tunnel[cloudflared]
    Tunnel -->|feste Origin 127.0.0.1:8770| Observer[Getrennter lesender Observer]
    Observer -->|nur GET /api/state| Studio[Bestehendes ClipMac auf 127.0.0.1:8768]
    Studio --> Publisher[Bestehende Uploadautomatik]
```

- `clipmac/mobile.py` importiert weder Engine noch Store und öffnet keine Datenbank oder Zugangsdaten. Ein fester HTTP-GET liest den bestehenden Status, ohne Redirects oder Umgebungsproxys. Zeitlimit vier Sekunden, Antwortgrenze 32 MiB, Lesecache höchstens fünf Sekunden.
- `project_snapshot()` erzeugt ein neues Datenobjekt aus ausdrücklich ausgewählten Feldern. Keine Einstellungen, Dateipfade, Rohlogs, Job-Ergebnisse, Telegram-Pairinglinks, OAuth-Daten oder ursprünglichen Fehlermeldungen werden weitergereicht. Vorschaubilder werden ausschließlich aus gültigen YouTube-IDs erzeugt.
- Nur Loopback-Bindung, genauer einzelner Host-Header, feste Routen und statische Dateien; verändernde und unbekannte HTTP-Methoden sind gesperrt. Kein allgemeiner Proxy auf die Studio-API und kein zweiter Uploadworker.
- Die Authentifizierung übernimmt der vorgeschaltete Protected Quick Tunnel. `scripts/mobile_tunnel.py` verlangt eine einzelne konfigurierte E-Mail-Adresse und eine cloudflared-Version mit `--allowed-mail`; kein ungeschützter Ersatzpfad. Origin und Host sind fest auf Port 8770 begrenzt. Eine leere explizite Cloudflare-Konfiguration und eine bereinigte Umgebung verhindern fremde Ingress-/Token-Einstellungen.
- Der Supervisor verwaltet genau einen Kindprozess und einen Dateilock. Seine private Statusdatei enthält nur Zustand, geschützte Basisadresse und Zeitangaben. Fehlerlogs zeigen keine Rohantworten oder Zugangsdaten. `online` bedeutet erfolgreiche Tunnelregistrierung, keine dauerhafte Erreichbarkeitsgarantie.
- `/connection` leitet ausschließlich zur validierten HTTPS-Adresse einer einzelnen `trycloudflare.com`-Subdomain aus dieser festen Statusdatei weiter. Im Desktop-Studio führt „Handy-Zugang öffnen“ dorthin. So lässt sich nach einem Tunnelneustart die aktuelle Adresse wiederfinden.

## Betrieb und Grenzen

Die Installation liegt unter `~/Library/Application Support/ClipMac`. Es existieren zwei getrennte per-user LaunchAgents:

- `local.clipmac.mobile-observer`: startet nur `python -m clipmac.mobile --port 8770`.
- `local.clipmac.mobile-tunnel`: startet nur `scripts/mobile_tunnel.py` mit der privaten Konfiguration.

Sie starten beim Benutzerlogin und nach einem Prozessabbruch erneut. Sie starten nicht die Uploadautomatik und ändern deren Tagesbudget nicht. ClipMac selbst und der Mac müssen verfügbar sein. Ruhezustand, Offlinebetrieb und ein beendetes ClipMac verhindern aktuelle Daten. Der Browser fragt alle 20 Sekunden ab, solange die Seite sichtbar ist, und kennzeichnet Verbindungsfehler beziehungsweise den letzten erfolgreichen Stand.

Die erste Einrichtung verwendet einen **temporären** Protected Quick Tunnel. Dafür sind weder eine eigene Domain noch ein Cloudflare-Konto erforderlich. Die Adresse ändert sich bei einem neuen Tunnelprozess; es gibt keine zugesicherte Verfügbarkeit. Für eine dauerhaft feste Adresse wäre später ein benannter Tunnel mit eigener Domain und ausdrücklich eingerichteter Zugriffsrichtlinie nötig. Das ist noch nicht eingerichtet. Quelle: [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

Die erlaubte E-Mail-Adresse und die jeweilige aktive URL werden nur lokal gespeichert. Sie gehören nicht ins öffentliche Repository. Der Benutzer löst den Versand seines Einmalcodes selbst beim Öffnen des Links aus. Der Code muss nicht im Chat geteilt werden.

## Reproduktion mit eigenen Zugangsdaten

1. `cloudflared` nach [offizieller Installationsanleitung](https://developers.cloudflare.com/tunnel/downloads/) installieren. `cloudflared tunnel --help` muss `--allowed-mail` anbieten (ab Version 2026.9.2 laut Anbieter).
2. In einem privaten Verzeichnis eine JSON-Datei mit ausschließlich `allowed_email` und der eigenen Adresse speichern; Dateimodus 600. Keine Platzhalter-Adresse produktiv freigeben.
3. Aus der ausdrücklich gewählten ClipMac-Installation `python -m clipmac.mobile --port 8770 --data-dir <privates-Verzeichnis>` starten.
4. Separat `python scripts/mobile_tunnel.py --config <privates-Verzeichnis>/mobile-tunnel.json --cloudflared <Pfad-zur-cloudflared-Datei>` starten. Beide Prozesse anschließend optional als eigene Benutzer-LaunchAgents einrichten.
5. Lokal `/health`, `/api/mobile` und den 302-Redirect unter `/connection` prüfen. Von außen müssen unangemeldete Anfragen vor sämtlichen Datenrouten an der E-Mail-Anmeldung enden. Nie den Hauptserver-Port 8768 direkt tunneln.

## Rückweg

Die beiden Benutzer-LaunchAgents über `launchctl bootout` entfernen; dabei beendet der Supervisor sein Tunnelkind. Ein Neustart des Hauptservers oder eine Datenbankwiederherstellung ist nicht nötig. Anschließend kann der zusätzliche Desktop-Link entfernt werden. Tagesquoten, Jobs, Konten und bestehende Uploadquittungen bleiben erhalten.

## Publishing-Diagnose am 10.12.2026

Der Statusauftrag zeigte zehn heutige bestätigte Veröffentlichungen und ein ausgeschöpftes Tagesbudget. Der vorhandene Data-API-Cache bestätigte alle zehn als öffentlich. Eine abgebrochene Verbindung des Upload-Kontos hatte die Automatik um 13:12 pausiert gelassen; um 13:15 war der Abbruch protokolliert. Der Initiator ist nicht protokolliert. Auf den erneuten Betreiberauftrag wurde die bestehende Automatik wieder gestartet, ohne das Tagesbudget zurückzusetzen. Nächstes freies Tagesbudget: 11.12.2026 um 00:00 Berlin. Das ist kein garantierter Uploadtermin; geeignete fertige Clips, Konto- und Plattformstatus bleiben Voraussetzungen.

## Abnahme

Am 10.12.2026 um 21:05 Berlin lokal bereitgestellt. Gesamtsuite: 408 Tests ausgeführt, 400 bestanden, acht bestehende TikTok-Umgebungsskips. Davon 19 neue Observer-, zehn mobile UI- und sechs Tunnelvertragsprüfungen. Alle JavaScript-Dateien und `git diff --check` sauber.

Die echten HTTP-Prüfungen bestätigen: Observer liefert den reduzierten Status und die drei festen Assets; fremder Host wird mit 403, Schreibanfrage mit 405 und nicht erlaubte API-/Dateirouten mit 404 abgewiesen. Die private E-Mail-Adresse und lokale Pfade kommen im ausgelieferten Datenobjekt nicht vor. Unangemeldete externe Anfragen auf Startseite, mobile API und gesperrte Verwaltungsrouten werden durch Cloudflare zur Anmeldung umgeleitet; keine Nutzdaten ohne Anmeldung beobachtet. Dies ist ein Schutzbeleg, noch keine erfolgreiche Anmeldung im Handybrowser.

Der Hauptserver blieb unverändert und aktiv; Konten-/Konfigurationsdateien und die dauerhaften Uploadquittungen sind vor/nach Übernahme identisch, SQLite-Prüfung `ok`. Separate Loopback-Listener für Hauptserver und Observer, kein zweiter Uploadworker. Sicherung: `runtime/code-backups/mobile-observer-20261210-210521`. Installiertes cloudflared: 2026.11.0, verpflichtende Schutzoption durch lokale Hilfe bestätigt. Die manuelle Google-Anmeldung aus CM-021 bleibt beim Betreiber; deshalb keine Browserautomation und keine behauptete Sichtprüfung auf einem echten Handy. Die vollständige E-Mail-Anmeldung im Handybrowser muss der Betreiber selbst abschließen.
