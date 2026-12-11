"""Persistent YouTube budget by Berlin calendar day, independent of gallery jobs."""
import json
import math
import re
import time
from datetime import date as calendar_date, datetime, time as wall_time, timedelta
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


def active_exception(cfg, day):
    """Return a bounded, explicitly dated bonus; malformed values grant nothing.

    ``day`` must come from day_window(), so an exception expires at Berlin
    midnight even when UTC still has the preceding date. It never resets usage
    and does not change streamer quotas or the anchored publishing window.
    """
    exception = cfg.get("daily_publish_exception")
    if not isinstance(exception, dict) or set(exception) != {"date", "extra"}:
        return 0, None
    label, extra = exception["date"], exception["extra"]
    if (not isinstance(label, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", label)
            or type(extra) is not int or not 1 <= extra <= 10):
        return 0, None
    try:
        calendar_date.fromisoformat(label)
    except ValueError:
        return 0, None
    return (extra, label) if label == day else (0, None)


def configured_streamer_limits(cfg):
    """An empty map disables source quotas; a nonempty map is an allowlist.

    Do not require coverage of cfg.streamers here: discovery temporarily narrows
    that list while keeping the channel's authoritative quota map.
    """
    limits = cfg.get("streamer_daily_limits", {})
    if not isinstance(limits, dict) or len(limits) > 30:
        raise ValueError("Streamer-Tageslimits müssen eine Zuordnung mit höchstens 30 Quellen sein.")
    for login, limit in limits.items():
        if not isinstance(login, str) or not re.fullmatch(r"[a-z0-9_]{3,25}", login):
            raise ValueError("Streamer-Tageslimits benötigen normalisierte Twitch-Kanalnamen.")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Jedes Streamer-Tageslimit muss eine ganze Zahl zwischen 1 und 100 sein.")
    return dict(limits)


def streamer_login(clip):
    """Use the source identity, never an inferred display name or title."""
    if isinstance(clip, str):
        try:
            clip = json.loads(clip)
        except (ValueError, TypeError):
            return ""
    value = clip.get("streamer_login", "") if isinstance(clip, dict) else ""
    value = value.strip().lower() if isinstance(value, str) else ""
    return value if re.fullmatch(r"[a-z0-9_]{3,25}", value) else ""


def streamer_available(daily, login):
    if daily["blocked"]:
        return False
    quotas = daily.get("streamers", {})
    return not quotas or quotas.get(login, {}).get("remaining", 0) > 0


def streamer_priority(daily, login):
    """Prefer the least consumed fraction; other ordering resolves ties."""
    quotas = daily.get("streamers", {})
    quota = quotas.get(login)
    return quota["used"] / quota["limit"] if quota else (float("inf") if quotas else 0)


def _timestamp(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def record_job(db, row):
    """Keep confirmed history forever; an unknown outcome never frees a slot."""
    if row is None:
        return
    owner = row["target_channel_id"] or ""
    login = streamer_login(row["clip"])
    existing = db.execute("SELECT * FROM publication_ledger WHERE clip_id=?", (row["id"],)).fetchone()
    if existing is not None and not existing["streamer_login"] and login:
        db.execute("UPDATE publication_ledger SET streamer_login=? WHERE clip_id=? AND streamer_login=''",
                   (login, row["id"]))
    confirmed = row["status"] in {"published", "uploaded_private"} or bool(row["youtube_id"] and _timestamp(row["published"]))
    if confirmed and _timestamp(row["published"]):
        db.execute("""INSERT INTO publication_ledger
            (clip_id,target_channel_id,state,published_at,youtube_id,observed_at,streamer_login)
            VALUES (?,?,'confirmed',?,?,?,?) ON CONFLICT(clip_id) DO UPDATE SET
            target_channel_id=excluded.target_channel_id,state='confirmed',
            published_at=excluded.published_at,youtube_id=excluded.youtube_id""",
            (row["id"], owner, row["published"], row["youtube_id"], row["updated"], login))
    elif existing is None and (confirmed or row["status"] in {"uploading", "upload_unknown"}):
        # Undated legacy statuses reduce only the observation day's budget. They
        # must not be presented as confirmed publications on an invented date.
        state = "legacy_undated" if confirmed else "reserved"
        db.execute("""INSERT INTO publication_ledger
            (clip_id,target_channel_id,state,observed_at,youtube_id,streamer_login) VALUES (?,?,?,?,?,?)""",
            (row["id"], owner, state, row["updated"], row["youtube_id"], login))


def record_deleted(db, clip_id, youtube_id, deleted_at, clip=None):
    # Old tombstones have neither target nor upload timestamp. Their deletion
    # date is only a conservative budget reservation, never a confirmed upload.
    login = streamer_login(clip)
    if login:
        db.execute("UPDATE publication_ledger SET streamer_login=? WHERE clip_id=? AND streamer_login=''",
                   (login, clip_id))
    db.execute("""INSERT INTO publication_ledger
        (clip_id,target_channel_id,state,observed_at,youtube_id,streamer_login)
        VALUES (?,'','legacy_deleted',?,?,?) ON CONFLICT(clip_id) DO UPDATE SET
        state='legacy_deleted',observed_at=excluded.observed_at
        WHERE publication_ledger.state IN ('reserved','legacy_undated')""",
        (clip_id, deleted_at, youtube_id, login))


def migrate(db):
    for row in db.execute("SELECT * FROM jobs").fetchall():
        record_job(db, row)
    for row in db.execute("SELECT * FROM deleted_clips").fetchall():
        record_deleted(db, row["id"], row["youtube_id"], row["deleted_at"], row["clip"])


def anchored_status(db, cfg, now=None):
    """Durable budget for the existing anchored pack window, not a rolling hour.

    Older unfinished packs can finish after their creation window. Their actual
    uploads must consume the current window before a new pack can be admitted.
    Unanchored packs retain their existing pause-after-completion semantics.
    """
    anchor = cfg.get("publish_batch_anchor", 0)
    limit = cfg.get("publish_batch_size", 1)
    if not anchor or limit <= 1:
        return None
    now = time.time() if now is None else now
    gap = cfg["publish_batch_interval_minutes"] * 60
    start = anchor + math.floor((now - anchor) / gap) * gap
    reset = start + gap
    rows = db.execute("""SELECT state,COUNT(*) AS count FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND
        ((state='confirmed' AND published_at>=? AND published_at<?) OR state='reserved' OR
         (state IN ('legacy_deleted','legacy_undated') AND observed_at>=? AND observed_at<?))
        GROUP BY state""", (cfg.get("channel_id", ""), start, reset, start, reset)).fetchall()
    published = sum(row["count"] for row in rows if row["state"] == "confirmed")
    reserved = sum(row["count"] for row in rows if row["state"] != "confirmed")
    remaining = max(0, limit - published - reserved)
    return {"start_at": start, "reset_at": reset, "limit": limit, "published": published,
            "reserved": reserved, "remaining": remaining, "blocked": remaining == 0}


def status(db, cfg, now=None):
    start, reset, date = day_window(now)
    owner, base_limit = cfg.get("channel_id", ""), configured_limit(cfg)
    extra, exception_date = active_exception(cfg, date)
    limit = min(100, base_limit + extra)
    published = db.execute("""SELECT COUNT(*) FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND state='confirmed'
        AND published_at>=? AND published_at<?""", (owner, start, reset)).fetchone()[0]
    ongoing = db.execute("""SELECT COUNT(*) FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND state='reserved'""", (owner,)).fetchone()[0]
    legacy = db.execute("""SELECT COUNT(*) FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND state IN ('legacy_deleted','legacy_undated')
        AND observed_at>=? AND observed_at<?""", (owner, start, reset)).fetchone()[0]
    reserved = ongoing + legacy
    channel_remaining = max(0, limit - published - reserved)
    quotas = configured_streamer_limits(cfg)
    source_counts = db.execute("""SELECT streamer_login,state,COUNT(*) AS count FROM publication_ledger
        WHERE target_channel_id IN ('',?) AND
        ((state='confirmed' AND published_at>=? AND published_at<?) OR state='reserved' OR
         (state IN ('legacy_deleted','legacy_undated') AND observed_at>=? AND observed_at<?))
        GROUP BY streamer_login,state""", (owner, start, reset, start, reset)).fetchall() if quotas else []
    unattributed = sum(row["count"] for row in source_counts if not row["streamer_login"])
    streams = {}
    for login, source_limit in quotas.items():
        confirmed = sum(row["count"] for row in source_counts if row["streamer_login"] == login and row["state"] == "confirmed")
        # A legacy receipt without source cannot be silently assigned elsewhere
        # to reopen a quota. It consumes a conservative reservation per source.
        held = unattributed + sum(row["count"] for row in source_counts if row["streamer_login"] == login and row["state"] != "confirmed")
        used = confirmed + held
        left = max(0, source_limit - used)
        streams[login] = {"limit": source_limit, "published": confirmed, "reserved": held,
                          "used": used, "remaining": left, "blocked": left == 0}
    remaining = min(channel_remaining, sum(s["remaining"] for s in streams.values())) if streams else channel_remaining
    return {"limit": limit, "base_limit": base_limit, "exception_extra": limit - base_limit,
            "exception_date": exception_date, "published": published, "reserved": reserved,
            "legacy_reserved": legacy, "remaining": remaining,
            "channel_remaining": channel_remaining, "streamers": streams, "unattributed": unattributed,
            "hourly": anchored_status(db, cfg, now),
            "reset_at": reset, "timezone": TIMEZONE, "date": date,
            "blocked": remaining == 0}
