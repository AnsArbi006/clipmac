"""Bounded local import of finished portrait videos, without scripts or paths.

Imported files are validated before one atomic ready-job insertion. Registering a
job can make it eligible for the channel's configured automatic publication.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
import time
import uuid
from datetime import datetime, timezone

from . import accounts, media
from .environment import require_live
from .state import RUNTIME

MAX_BYTES = 500 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024


def _channel_config(channel_id):
    from .profiles import config_for
    return config_for(channel_id)


def probe_import(path):
    """Only parse a local MP4 container; never follow uploaded playlists/URLs."""
    with path.open('rb') as source:
        signature = source.read(12)
    if len(signature) < 12 or signature[4:8] != b'ftyp':
        raise ValueError('Bitte eine MP4-Datei mit gültigem Dateikopf wählen.')
    result = media.run([media.binary('ffprobe'), '-protocol_whitelist', 'file,pipe',
                        '-f', 'mov', '-v', 'error', '-show_streams', '-show_format',
                        '-of', 'json', path], timeout=30)
    return json.loads(result.stdout)


def _video_details(info):
    try:
        streams = info['streams']
        video = next(s for s in streams if s.get('codec_type') == 'video'
                     and not s.get('disposition', {}).get('attached_pic'))
        width, height = int(video['width']), int(video['height'])
        duration = float(info['format']['duration'])
        if width <= 0 or height < width:
            raise ValueError('Das fertige Video muss Hochformat oder quadratisch sein.')
        if not math.isfinite(duration) or not 0 < duration <= 180:
            raise ValueError('Das fertige Video muss länger als 0 und höchstens 180 Sekunden sein.')
        # The upload path uses video/mp4 and the dashboard plays an MP4 file.
        formats = set(str(info['format'].get('format_name', '')).split(','))
        if not formats.intersection({'mov', 'mp4'}):
            raise ValueError('Bitte ein fertiges MP4-Video importieren.')
        return {'width': width, 'height': height, 'duration': duration,
                'has_audio': any(s.get('codec_type') == 'audio' for s in streams)}
    except (KeyError, TypeError, StopIteration, OverflowError) as exc:
        raise ValueError('Videospur, Auflösung oder Dauer konnten nicht geprüft werden.') from exc


def receive(store, stream, length, channel_id, title, description=''):
    """Consume exactly Content-Length raw bytes; return public receipt metadata.

    Audio is optional for deliberately finished videos. Its absence is reported
    to the caller as has_audio=False. Same-file same-channel imports are deduped;
    the same finished video may be explicitly imported to a different channel.
    """
    require_live('Fertige Videos importieren')
    if isinstance(length, bool) or not isinstance(length, int) or not 0 < length <= MAX_BYTES:
        raise ValueError('Die Videodatei muss zwischen 1 Byte und 500 MiB groß sein.')
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 100 or '\x00' in title:
        raise ValueError('Bitte einen Titel mit 1 bis 100 Zeichen angeben.')
    if not isinstance(description, str) or len(description) > 4900 or '\x00' in description:
        raise ValueError('Die Beschreibung darf höchstens 4900 Zeichen enthalten.')
    title = ' '.join(title.split())
    channel = next((a for a in accounts.snapshot().get('items', [])
                    if a.get('id') == channel_id and a.get('connected')), None)
    if not channel:
        raise ValueError('Den Zielkanal bitte zuerst mit Google verbinden.')
    cfg = _channel_config(channel_id)
    made_for_kids = cfg.get('made_for_kids', False)
    if not isinstance(made_for_kids, bool):
        raise ValueError('Bitte die Zielgruppeneinstellung des Kanals prüfen.')

    clip_id = 'import-' + uuid.uuid4().hex
    temporary_dir = RUNTIME / 'imports'
    temporary_dir.mkdir(parents=True, exist_ok=True)
    temporary = temporary_dir / (clip_id + '.part')
    folder = RUNTIME / 'clips' / clip_id
    final = folder / 'final.mp4'
    committed = False
    cleanup_file = None
    cleanup_folder = None
    try:
        digest = hashlib.sha256()
        with temporary.open('xb') as output:
            os.fchmod(output.fileno(), 0o600)
            remaining = length
            while remaining:
                chunk = stream.read(min(CHUNK_BYTES, remaining))
                if not isinstance(chunk, bytes) or not chunk or len(chunk) > min(CHUNK_BYTES, remaining):
                    raise ValueError('Die Videodatei wurde nicht vollständig übertragen.')
                output.write(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
            output.flush()
            os.fsync(output.fileno())
        try:
            info = probe_import(temporary)
        except Exception as exc:
            raise ValueError('Die Datei konnte nicht als Video gelesen werden. Bitte eine gültige MP4-Datei wählen.') from exc
        details = _video_details(info)
        import_hash = digest.hexdigest()
        now = time.time()
        clip = {'id': clip_id, 'source_kind': 'manual_import', 'import_hash': import_hash,
                'created_at': datetime.fromtimestamp(now, timezone.utc).isoformat(),
                'title': title, 'duration': details['duration'], 'view_count': 0,
                'streamer_login': 'manual_import', 'broadcaster_name': 'Import',
                'url': '', 'thumbnail_url': '', 'game_name': ''}
        result = {'file': str(final), 'imported_final': True, 'render': details,
                  'metadata': {'title': title, 'description': description, 'tags': [],
                               'made_for_kids': made_for_kids}}
        # Serialize deduplication and insertion. No queued intermediate state is
        # exposed: the processing worker must never try to redownload an import.
        outcome = None
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute('SELECT id,clip,status,result FROM jobs WHERE target_channel_id=?', (channel_id,)).fetchall()
            for row in rows:
                existing = json.loads(row['clip'])
                if existing.get('source_kind') != 'manual_import' or existing.get('import_hash') != import_hash:
                    continue
                previous = json.loads(row['result'])
                old_folder = RUNTIME / 'clips' / row['id']
                old_final = old_folder / 'final.mp4'
                # Only restore a failed, missing managed file. Published,
                # unknown, skipped and report-held jobs must not be requeued.
                can_restore = (row['status'] == 'failed'
                    and re.fullmatch(r'import-[a-f0-9]{32}', row['id'])
                    and previous.get('imported_final') is True
                    and not old_folder.is_symlink()
                    and Path(previous.get('file', '')).absolute() == old_final.absolute()
                    and not old_final.exists()
                    and not db.execute("SELECT 1 FROM reports WHERE clip_id=? AND status='open'", (row['id'],)).fetchone())
                if can_restore:
                    if not old_folder.exists():
                        old_folder.mkdir(parents=True, exist_ok=False)
                        cleanup_folder = old_folder
                    temporary.replace(old_final)
                    cleanup_file = old_final
                    previous.update(file=str(old_final), render=details)
                    db.execute("UPDATE jobs SET status='ready',result=?,error='',updated=? WHERE id=? AND status='failed'",
                               (json.dumps(previous, ensure_ascii=False), now, row['id']))
                    outcome = {'id': row['id'], 'status': 'ready', 'duplicate': True,
                               'restored': True, 'target_channel_id': channel_id,
                               'has_audio': details['has_audio']}
                    break
                return {'id': row['id'], 'status': row['status'], 'duplicate': True,
                        'target_channel_id': channel_id, 'has_audio': details['has_audio']}
            if outcome is None:
                folder.mkdir(parents=True, exist_ok=False)
                cleanup_folder = folder
                temporary.replace(final)
                cleanup_file = final
                db.execute('''INSERT INTO jobs(id,clip,status,created,updated,result,target_channel_id)
                              VALUES (?,?,?,?,?,?,?)''',
                           (clip_id, json.dumps(clip, ensure_ascii=False), 'ready', now, now,
                            json.dumps(result, ensure_ascii=False), channel_id))
                outcome = {'id': clip_id, 'status': 'ready', 'duplicate': False,
                           'target_channel_id': channel_id, 'has_audio': details['has_audio']}
        committed = True
        return outcome
    finally:
        temporary.unlink(missing_ok=True)
        if not committed:
            if cleanup_file is not None:
                cleanup_file.unlink(missing_ok=True)
            if cleanup_folder is not None:
                cleanup_folder.rmdir()
