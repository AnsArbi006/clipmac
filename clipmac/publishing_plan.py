"""Durable, finite allowlisted publication plans; no second upload worker.

A plan never grants quality approval, resets a job, or expands source age. Its
presence also blocks unrelated uploads after pause/completion until explicitly
replaced. Times are local execution windows, not YouTube scheduled uploads.
"""
import json
import math
import re
import time
import uuid
from collections import Counter
from datetime import datetime, timezone

from .content_policy import rejection_reason, facecam_reason
from .daily_limit import day_window, status as daily_status, streamer_login, streamer_available
from .quality_gate import rejection_reason as quality_reason, sha256_file

CURRENT_KEY = 'publishing_plan_current'
TERMINAL = {'published', 'held', 'missed'}


def initialize(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS publishing_plans (
            id TEXT PRIMARY KEY, channel_id TEXT NOT NULL, created REAL NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 0, completed_at REAL
        );
        CREATE TABLE IF NOT EXISTS publishing_plan_entries (
            plan_id TEXT NOT NULL, clip_id TEXT NOT NULL, streamer_login TEXT NOT NULL,
            scheduled_at REAL NOT NULL, expires_at REAL NOT NULL,
            expected_sha256 TEXT NOT NULL DEFAULT '', processing_attempted INTEGER NOT NULL DEFAULT 0,
            hold_reason TEXT NOT NULL DEFAULT '', PRIMARY KEY(plan_id,clip_id)
        );
        CREATE INDEX IF NOT EXISTS publishing_plan_due
            ON publishing_plan_entries(plan_id,scheduled_at);
    ''')


def _current(db):
    row = db.execute('''SELECT p.* FROM publishing_plans p JOIN meta m
        ON m.key=? AND m.value=p.id''', (CURRENT_KEY,)).fetchone()
    return dict(row) if row else None


def installed(store):
    with store.db() as db:
        return _current(db)


def _entries(db, plan):
    return [dict(row) for row in db.execute(
        'SELECT * FROM publishing_plan_entries WHERE plan_id=? ORDER BY scheduled_at,clip_id', (plan['id'],))]


def _job(db, clip_id):
    row = db.execute('SELECT * FROM jobs WHERE id=?', (clip_id,)).fetchone()
    return {**dict(row), 'clip': json.loads(row['clip']), 'result': json.loads(row['result'])} if row else None


def _reported(db, clip_id):
    return db.execute("SELECT 1 FROM reports WHERE clip_id=? AND status='open'", (clip_id,)).fetchone() is not None


def _identity_reason(job, entry, owner):
    if job['target_channel_id'] != owner:
        return 'Zielkanal wurde verändert.'
    if streamer_login(job['clip']) != entry['streamer_login']:
        return 'Streamer-Zuordnung wurde seit der Planung verändert.'
    return ''


def _source_wait(db, owner, login, daily, now):
    if not streamer_available(daily, login):
        return 'Tagesbudget für diesen Streamer verbraucht; nächster Budgetwechsel um Mitternacht.'
    start, end, _ = day_window(now)
    used = db.execute("""SELECT COUNT(*) FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND streamer_login IN ('',?)
        AND (state='reserved' OR (state='confirmed' AND published_at>=? AND published_at<?))""",
        (owner, login, start, end)).fetchone()[0]
    return 'Höchstens fünf Clips dieses Streamers pro Tag.' if used >= 5 else ''


def _state(entry, job, reported, now):
    if not job:
        return 'held', 'Clip fehlt; kein Ersatzclip wird ungefragt veröffentlicht.'
    if job['status'] in {'uploading', 'upload_unknown'}:
        return job['status'], 'Upload-Ergebnis prüfen.' if job['status'] == 'upload_unknown' else ''
    if job['status'] in {'published', 'uploaded_private'}:
        return 'published', '' if job['status'] == 'published' else 'Upload vorhanden; Sichtbarkeit separat prüfen.'
    if job.get('youtube_id'):
        return 'held', 'Upload-ID vorhanden, aber Veröffentlichungsstatus ungeklärt.'
    if now >= entry['expires_at']:
        return 'missed', 'Zeitfenster verpasst; keine automatische Nachholung.'
    if reported:
        return 'held', 'Offener Problembericht sperrt diesen Clip.'
    if entry['hold_reason']:
        return 'held', entry['hold_reason']
    if job['status'] in {'failed', 'policy_blocked', 'skipped'}:
        return 'held', (job.get('error') or 'Clip ist zurückgehalten.')[:300]
    if job['status'] == 'ready' and entry['expected_sha256']:
        return 'prepared', ''
    return 'pending_quality', 'Ausgewählter Clip wird vor dem Termin geprüft.'


def snapshot(store, now=None):
    now = time.time() if now is None else now
    with store.db() as db:
        plan = _current(db)
        if not plan:
            return {'exists': False, 'enabled': False, 'status': 'none', 'entries': [], 'counts': {}, 'next_at': None}
        from . import profiles
        cfg = profiles.config_for(plan['channel_id'])
        daily = daily_status(db, cfg, now) if cfg else None
        entries = []
        for entry in _entries(db, plan):
            job = _job(db, entry['clip_id'])
            state, reason = _state(entry, job, _reported(db, entry['clip_id']), now)
            if state == 'prepared' and entry['scheduled_at'] <= now and daily is not None:
                reason = _source_wait(db, plan['channel_id'], entry['streamer_login'], daily, now)
                if not reason and (daily.get('hourly') or {}).get('blocked'):
                    reason = 'Stundenbudget verbraucht; der nächste Termin wird abgewartet.'
            clip, result = (job['clip'], job['result']) if job else ({}, {})
            entries.append({'clip_id': entry['clip_id'], 'streamer': entry['streamer_login'],
                'title': result.get('metadata', {}).get('title') or clip.get('title') or entry['clip_id'],
                'thumbnail': clip.get('thumbnail_url', ''), 'scheduled_at': entry['scheduled_at'],
                'expires_at': entry['expires_at'], 'status': state, 'reason': reason,
                'youtube_id': job.get('youtube_id', '') if job else ''})
        complete = plan['completed_at'] is not None or all(e['status'] in TERMINAL for e in entries)
        return {'exists': True, 'id': plan['id'], 'channel_id': plan['channel_id'], 'created': plan['created'],
                'enabled': bool(plan['enabled']) and not complete,
                'status': 'complete' if complete else ('active' if plan['enabled'] else 'paused'),
                'entries': entries, 'counts': dict(Counter(e['status'] for e in entries)),
                'next_at': None if complete else min((e['scheduled_at'] for e in entries if e['status'] not in TERMINAL), default=None)}


def create(store, cfg, entries, now=None):
    now = time.time() if now is None else now
    owner = cfg.get('channel_id')
    if not owner or not isinstance(entries, list) or not 1 <= len(entries) <= 90:
        raise ValueError('Ein Plan benötigt einen verbundenen Zielkanal und 1–90 konkrete Clips.')
    prepared, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - {'clip_id', 'scheduled_at', 'expires_at', 'expected_sha256'}:
            raise ValueError('Ungültiger Planeintrag.')
        cid, start, end = entry.get('clip_id'), entry.get('scheduled_at'), entry.get('expires_at')
        expected = entry.get('expected_sha256', '')
        if not isinstance(cid, str) or not cid or cid in seen:
            raise ValueError('Jeder Clip darf genau einmal im Plan stehen.')
        if (any(type(t) not in (int, float) or not math.isfinite(t) for t in (start, end))
                or not now <= start <= now + 14 * 86400 or not 1800 <= end - start <= 3600):
            raise ValueError('Termine müssen in den nächsten 14 Tagen liegen; Zeitfenster 30–60 Minuten.')
        if not isinstance(expected, str) or (expected and not re.fullmatch('[0-9a-f]{64}', expected)):
            raise ValueError('Ungültiger Dateiprüfwert.')
        seen.add(cid)
        prepared.append({'clip_id': cid, 'scheduled_at': start, 'expires_at': end, 'expected_sha256': expected})
    prepared.sort(key=lambda e: (e['scheduled_at'], e['clip_id']))
    plan_id = uuid.uuid4().hex
    with store.db() as db:
        db.execute('BEGIN IMMEDIATE')
        current = _current(db)
        if current and current['enabled']:
            raise ValueError('Bitte den laufenden Plan zuerst pausieren.')
        if db.execute("SELECT 1 FROM jobs WHERE status IN ('uploading','upload_unknown') LIMIT 1").fetchone():
            raise ValueError('Laufenden oder unklaren Upload zuerst abschließen.')
        counts, sources, hours = Counter(), Counter(), Counter()
        for entry in prepared:
            cid = entry['clip_id']; job = _job(db, cid)
            if not job or job['status'] not in {'queued', 'ready'} or job['target_channel_id'] != owner:
                raise ValueError('Nur wartende oder fertige Clips mit genau diesem Zielkanal können geplant werden.')
            if job['youtube_id'] or job['published'] or _reported(db, cid) or db.execute(
                    'SELECT 1 FROM publication_ledger WHERE clip_id=? UNION ALL SELECT 1 FROM deleted_clips WHERE id=?', (cid, cid)).fetchone():
                raise ValueError('Veröffentlichter, gelöschter oder gemeldeter Clip bleibt gesperrt.')
            reason = rejection_reason(job['clip'], cfg, datetime.fromtimestamp(entry['expires_at'], timezone.utc))
            if reason:
                raise ValueError('Clip am geplanten Termin nicht zulässig: ' + reason)
            login = streamer_login(job['clip']); day = day_window(entry['scheduled_at'])[2]
            hour = int(entry['scheduled_at'] // 3600)
            daily = daily_status(db, cfg, entry['scheduled_at'])
            counts[day] += 1; sources[day, login] += 1; hours[hour] += 1
            quota = daily.get('streamers', {}).get(login, {})
            if (counts[day] > min(10 - daily['published'] - daily['reserved'], daily['remaining'])
                    or sources[day, login] > min(5 - quota.get('used', 0), quota.get('remaining', 5))
                    or hours[hour] > 3):
                raise ValueError('Der Plan überschreitet Tages-, Quellen- oder Stundenbudget.')
            if job.get('not_before', 0) > entry['scheduled_at']:
                raise ValueError('Vorhandener Einzeltermin liegt nach dem Plantermin.')
            entry['streamer_login'] = login
            verified = False
            if job['status'] == 'ready' and not quality_reason(job['clip'], job['result'], cfg, verify_file=True):
                try:
                    actual = sha256_file(job['result']['file'])
                except (KeyError, OSError, TypeError):
                    actual = ''
                if actual:
                    if entry['expected_sha256'] and entry['expected_sha256'] != actual:
                        raise ValueError('Geplante Videodatei stimmt nicht mit ihrem Prüfwert überein.')
                    if not facecam_reason(job['result'].get('render', {}), cfg):
                        entry['expected_sha256'] = actual
                        verified = True
            if entry['expected_sha256'] and not verified:
                raise ValueError('Ein Dateiprüfwert darf nur eine bereits fertig geprüfte Datei binden.')
        db.execute('INSERT INTO publishing_plans(id,channel_id,created) VALUES (?,?,?)', (plan_id, owner, now))
        db.executemany('''INSERT INTO publishing_plan_entries
            (plan_id,clip_id,streamer_login,scheduled_at,expires_at,expected_sha256) VALUES (?,?,?,?,?,?)''',
            [(plan_id, e['clip_id'], e['streamer_login'], e['scheduled_at'], e['expires_at'], e['expected_sha256']) for e in prepared])
        db.execute('INSERT OR REPLACE INTO meta(key,value) VALUES (?,?)', (CURRENT_KEY, plan_id))
    return snapshot(store, now)


def pause(store):
    with store.db() as db:
        plan = _current(db)
        if plan:
            db.execute('UPDATE publishing_plans SET enabled=0 WHERE id=?', (plan['id'],))


def refresh(store, now=None, *, recovering=False):
    now = time.time() if now is None else now
    with store.db() as db:
        db.execute('BEGIN IMMEDIATE')
        plan = _current(db)
        if not plan:
            return None
        entries = _entries(db, plan)
        if recovering:
            for entry in entries:
                job = _job(db, entry['clip_id'])
                if entry['processing_attempted'] and job and job['status'] == 'queued':
                    db.execute('UPDATE publishing_plan_entries SET hold_reason=? WHERE plan_id=? AND clip_id=?',
                        ('Qualitätsprüfung unterbrochen; keine automatische Wiederholung.', plan['id'], entry['clip_id']))
            entries = _entries(db, plan)
        complete = all(_state(e, _job(db, e['clip_id']), _reported(db, e['clip_id']), now)[0] in TERMINAL for e in entries)
        if complete:
            db.execute('UPDATE publishing_plans SET enabled=0,completed_at=COALESCE(completed_at,?) WHERE id=?', (now, plan['id']))
            plan.update(enabled=0, completed_at=plan.get('completed_at') or now)
        return plan


def start(store, cfg, now=None):
    now = time.time() if now is None else now
    refresh(store, now)
    with store.db() as db:
        db.execute('BEGIN IMMEDIATE'); plan = _current(db)
        if not plan or plan['completed_at'] is not None:
            raise ValueError('Kein offener Veröffentlichungsplan vorhanden.')
        if cfg.get('channel_id') != plan['channel_id'] or not cfg.get('enabled', True) or not cfg.get('publish_enabled'):
            raise ValueError('Das Zielprofil ist nicht zum Veröffentlichen aktiviert.')
        db.execute('UPDATE publishing_plans SET enabled=1 WHERE id=?', (plan['id'],))
    return snapshot(store, now)


def bind_ready(store, cfg, now=None):
    """Pin only a real, currently valid final file; never manufacture a receipt."""
    now = time.time() if now is None else now
    with store.db() as db:
        db.execute('BEGIN IMMEDIATE'); plan = _current(db)
        if not plan or not plan['enabled'] or plan['channel_id'] != cfg.get('channel_id'):
            return
        for entry in _entries(db, plan):
            job = _job(db, entry['clip_id'])
            if not job or job['status'] != 'ready' or _state(entry, job, _reported(db, entry['clip_id']), now)[0] in TERMINAL:
                continue
            reason = _identity_reason(job, entry, plan['channel_id'])
            if reason:
                db.execute('UPDATE publishing_plan_entries SET hold_reason=? WHERE plan_id=? AND clip_id=?',
                           (reason, plan['id'], entry['clip_id']))
                continue
            if entry['expected_sha256'] and now < entry['scheduled_at']:
                continue
            reason = rejection_reason(job['clip'], cfg, datetime.fromtimestamp(now, timezone.utc)) or facecam_reason(job['result'].get('render', {}), cfg)
            reason = reason or quality_reason(job['clip'], job['result'], cfg, verify_file=True)
            if reason:
                if entry['expected_sha256'] or entry['processing_attempted']:
                    db.execute('UPDATE publishing_plan_entries SET hold_reason=? WHERE plan_id=? AND clip_id=?',
                               (reason[:300], plan['id'], entry['clip_id']))
                continue
            try:
                actual = sha256_file(job['result']['file'])
            except (KeyError, OSError, TypeError):
                actual = ''
            if not actual or (entry['expected_sha256'] and entry['expected_sha256'] != actual):
                db.execute('UPDATE publishing_plan_entries SET hold_reason=? WHERE plan_id=? AND clip_id=?',
                           ('Geplante Datei fehlt oder wurde verändert.', plan['id'], entry['clip_id']))
            elif not entry['expected_sha256']:
                db.execute('UPDATE publishing_plan_entries SET expected_sha256=? WHERE plan_id=? AND clip_id=?',
                           (actual, plan['id'], entry['clip_id']))


def prepare_one(store, cfg, now=None):
    """Claim at most one preparation per selected clip, earliest deadline first."""
    now = time.time() if now is None else now
    with store.db() as db:
        db.execute('BEGIN IMMEDIATE'); plan = _current(db)
        if not plan or not plan['enabled'] or plan['channel_id'] != cfg.get('channel_id'):
            return None
        for entry in _entries(db, plan):
            job = _job(db, entry['clip_id'])
            if (not job or job['status'] not in {'queued', 'ready'} or entry['expected_sha256']
                    or entry['processing_attempted'] or _state(entry, job, _reported(db, entry['clip_id']), now)[0] in TERMINAL):
                continue
            if db.execute('SELECT 1 FROM publication_ledger WHERE clip_id=?', (entry['clip_id'],)).fetchone():
                continue
            reason = _identity_reason(job, entry, plan['channel_id']) or rejection_reason(job['clip'], cfg, datetime.fromtimestamp(now, timezone.utc))
            if reason:
                db.execute('UPDATE publishing_plan_entries SET hold_reason=? WHERE plan_id=? AND clip_id=?', (reason, plan['id'], entry['clip_id']))
                continue
            db.execute('UPDATE publishing_plan_entries SET processing_attempted=1 WHERE plan_id=? AND clip_id=?', (plan['id'], entry['clip_id']))
            if job['status'] == 'ready':
                db.execute("UPDATE jobs SET status='queued',updated=? WHERE id=? AND status='ready'", (now, entry['clip_id']))
                job['status'] = 'queued'
            return job
    return None


def finish_preparation(store, clip_id):
    with store.db() as db:
        plan = _current(db)
        if not plan:
            return
        job = _job(db, clip_id)
        if job and job['status'] == 'queued':
            db.execute('''UPDATE publishing_plan_entries SET hold_reason=?
                WHERE plan_id=? AND clip_id=? AND processing_attempted=1 AND hold_reason='' ''',
                ('Vorbereitung konnte nicht abgeschlossen werden; Clip bleibt zur Prüfung zurück.', plan['id'], clip_id))


def ready_job(store, now, cfg):
    with store.db() as db:
        plan = _current(db)
        if not plan or not plan['enabled'] or plan['channel_id'] != cfg.get('channel_id'):
            return None
        if now < store.upload_blocked_until(cfg.get('channel_id')) or now < store.last_publish(cfg.get('channel_id')) + cfg.get('publish_interval_minutes', 0) * 60:
            return None
        daily = daily_status(db, cfg, now)
        if daily['blocked'] or (daily.get('hourly') or {}).get('blocked'):
            return None
        if db.execute("SELECT 1 FROM jobs WHERE target_channel_id=? AND status IN ('uploading','upload_unknown')", (plan['channel_id'],)).fetchone():
            return None
        for entry in _entries(db, plan):
            job = _job(db, entry['clip_id'])
            if (job and entry['scheduled_at'] <= now < entry['expires_at']
                    and not _identity_reason(job, entry, plan['channel_id'])
                    and not _source_wait(db, plan['channel_id'], entry['streamer_login'], daily, now)
                    and _state(entry, job, _reported(db, entry['clip_id']), now)[0] == 'prepared'):
                return job
    return None


def claim_allowed(db, row, cfg, now):
    """Called inside the same BEGIN IMMEDIATE as the durable upload reservation."""
    plan = _current(db)
    if not plan:
        return True
    if (not plan['enabled'] or plan['completed_at'] is not None or not cfg.get('enabled', True)
            or not cfg.get('publish_enabled') or cfg.get('channel_id') != plan['channel_id']
            or row['target_channel_id'] != plan['channel_id']):
        return False
    entry = db.execute('SELECT * FROM publishing_plan_entries WHERE plan_id=? AND clip_id=?', (plan['id'], row['id'])).fetchone()
    if (not entry or entry['hold_reason'] or not entry['expected_sha256']
            or not entry['scheduled_at'] <= now < entry['expires_at']):
        return False
    clip, result = json.loads(row['clip']), json.loads(row['result'])
    if streamer_login(clip) != entry['streamer_login'] or rejection_reason(clip, cfg, datetime.fromtimestamp(now, timezone.utc)) or facecam_reason(result.get('render', {}), cfg):
        return False
    try:
        if sha256_file(result['file']) != entry['expected_sha256']:
            return False
    except (KeyError, OSError, TypeError):
        return False
    daily = daily_status(db, cfg, now)
    quota = daily.get('streamers', {}).get(entry['streamer_login'], {})
    if (daily['published'] + daily['reserved'] >= 10 or quota.get('used', 0) >= 5
            or _source_wait(db, plan['channel_id'], entry['streamer_login'], daily, now)):
        return False
    # Extra plan guard also works if a profile later changes legacy pack size.
    start = math.floor(now / 3600) * 3600
    used = db.execute('''SELECT COUNT(*) FROM publication_ledger WHERE target_channel_id IN ('',?)
        AND (state='reserved' OR (state='confirmed' AND published_at>=? AND published_at<?))''',
        (plan['channel_id'], start, start + 3600)).fetchone()[0]
    return used < 3
