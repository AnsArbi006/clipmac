"""Persistent YouTube budget by Berlin calendar day, independent of gallery jobs."""
import math
import time
from datetime import datetime, time as wall_time, timedelta
from zoneinfo import ZoneInfo

TIMEZONE = "Europe/Berlin"
ZONE = ZoneInfo(TIMEZONE)


def day_window(now=None):
    now = time.time() if now is None else now
    date = datetime.fromtimestamp(now, ZONE).date()
    start = datetime.combine(date, wall_time.min, ZONE)
    end = datetime.combine(date + timedelta(days=1), wall_time.min, ZONE)
    return start.timestamp(), end.timestamp(), date.isoformat()


def configured_limit(cfg):
    limit = cfg.get("daily_publish_limit", 10)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Tageslimit muss eine ganze Zahl zwischen 1 und 100 sein.")
    return limit


def _timestamp(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def record_job(db, row):
    """Keep confirmed history forever; an unknown outcome never frees a slot."""
    if row is None:
        return
    owner = row["target_channel_id"] or ""
    existing = db.execute("SELECT * FROM publication_ledger WHERE clip_id=?", (row["id"],)).fetchone()
    confirmed = row["status"] in {"published", "uploaded_private"} or bool(row["youtube_id"] and _timestamp(row["published"]))
    if confirmed and _timestamp(row["published"]):
        db.execute("""INSERT INTO publication_ledger
            (clip_id,target_channel_id,state,published_at,youtube_id,observed_at)
            VALUES (?,?,'confirmed',?,?,?) ON CONFLICT(clip_id) DO UPDATE SET
            target_channel_id=excluded.target_channel_id,state='confirmed',
            published_at=excluded.published_at,youtube_id=excluded.youtube_id""",
            (row["id"], owner, row["published"], row["youtube_id"], row["updated"]))
    elif existing is None and (confirmed or row["status"] in {"uploading", "upload_unknown"}):
        # Undated legacy statuses reduce only the observation day's budget. They
        # must not be presented as confirmed publications on an invented date.
        state = "legacy_undated" if confirmed else "reserved"
        db.execute("""INSERT INTO publication_ledger
            (clip_id,target_channel_id,state,observed_at,youtube_id) VALUES (?,?,?,?,?)""",
            (row["id"], owner, state, row["updated"], row["youtube_id"]))


def record_deleted(db, clip_id, youtube_id, deleted_at):
    # Old tombstones have neither target nor upload timestamp. Their deletion
    # date is only a conservative budget reservation, never a confirmed upload.
    db.execute("""INSERT INTO publication_ledger
        (clip_id,target_channel_id,state,observed_at,youtube_id)
        VALUES (?,'','legacy_deleted',?,?) ON CONFLICT(clip_id) DO UPDATE SET
        state='legacy_deleted',observed_at=excluded.observed_at
        WHERE publication_ledger.state IN ('reserved','legacy_undated')""",
        (clip_id, deleted_at, youtube_id))


def migrate(db):
    for row in db.execute("SELECT * FROM jobs").fetchall():
        record_job(db, row)
    for row in db.execute("SELECT * FROM deleted_clips").fetchall():
        record_deleted(db, row["id"], row["youtube_id"], row["deleted_at"])


def status(db, cfg, now=None):
    start, reset, date = day_window(now)
    owner, limit = cfg.get("channel_id", ""), configured_limit(cfg)
    published = db.execute("""SELECT COUNT(*) FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND state='confirmed'
        AND published_at>=? AND published_at<?""", (owner, start, reset)).fetchone()[0]
    ongoing = db.execute("""SELECT COUNT(*) FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND state='reserved'""", (owner,)).fetchone()[0]
    legacy = db.execute("""SELECT COUNT(*) FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND state IN ('legacy_deleted','legacy_undated')
        AND observed_at>=? AND observed_at<?""", (owner, start, reset)).fetchone()[0]
    reserved = ongoing + legacy
    remaining = max(0, limit - published - reserved)
    return {"limit": limit, "published": published, "reserved": reserved,
            "legacy_reserved": legacy, "remaining": remaining,
            "reset_at": reset, "timezone": TIMEZONE, "date": date,
            "blocked": remaining == 0}
