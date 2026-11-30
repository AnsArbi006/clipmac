# Lemo-Opuscar → ClipMac

Bestätigte Quelle: https://github.com/lemomo-ai/lemo-opuscar (vom Nutzer am 30.11.2026 bestätigt).

Lemo-Opuscar erzeugt Filme durch einen Coding-Agenten; ClipMac führt in diesem Ausbau weder dessen Agenten noch dessen Rendering aus. Die Verbindung ist die Übernahme einer fertigen lokalen Videodatei. Kein Generator-Account, API-Key oder kostenpflichtiger Inferenzdienst wird hinzugefügt.

## Einfachster Weg

1. Lemo einen fertigen MP4-Film im Hochformat exportieren lassen (höchstens drei Minuten, 500 MiB).
2. In ClipMac unter „Video importieren“ die Datei wählen.
3. Bereits verbundenen Zielkanal, Titel und Beschreibung wählen.
4. Das Video landet fertig in dessen Warteschlange; aktiviertem Profil und laufender Automatik entsprechend kann es automatisch veröffentlicht werden. Zum vorherigen Prüfen das Kanalprofil deaktiviert lassen.

## Übergabe aus einem Generator-Ablauf

```sh
python3 scripts/import_finished_video.py /absoluter/pfad/film.mp4 \
  --channel UC_DEINE_VERBUNDENE_KANAL_ID \
  --title "Titel des fertigen Films" \
  --description "#Geschichte #Animation"
```

Der Befehl spricht ausschließlich das lokale Studio auf 127.0.0.1:8768 an. Die tatsächliche Kanal-ID steht bei den gespeicherten Konten bzw. in der lokalen Kontenübersicht. Keine Tokens in Generator-Prompts oder GitHub hinterlegen. Gleiche Datei und gleicher Zielkanal werden beim Import dedupliziert; dieselbe Datei für einen ausdrücklich anderen verbundenen Kanal ist ein eigener Auftrag.

## Vorlagen

- Kids: fertige Kinderfilme importieren; „Für Kinder“ ist beim Kids-Preset eingeschaltet. Der Betreiber muss die Einstufung und den tatsächlichen Inhalt prüfen.
- Black Stories: fertige Geschichten importieren; keine Twitch-Facecam-Pflicht für diese bereits fertig erzeugten Videos.
- Clips: bestehende Twitch-Suche und strenge Facecam-Prüfung bleiben erhalten.

Offen: Die echten YouTube-Kanal-Links/-IDs und die erste tatsächliche Lemo-Exportdatei fehlen noch. Daher keine Behauptung einer live getesteten Lemo-Produktion oder Anmeldung dieser zwei Kanäle. Kein automatisch überwachter Exportordner, keine selbstständige Themen-/Drehbucherzeugung in diesem Ausbau.
