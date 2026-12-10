"""Persistent upload packs; one streamer per turn, with a rotating fifth slot."""
import json
import time
from datetime import datetime, timezone

from .content_policy import rejection_reason
from .daily_limit import status as daily_status, streamer_available, streamer_login, streamer_priority

PENDING = {"queued", "downloading", "editing", "ready", "uploading", "upload_unknown"}


def _login(row, clip=None):
    clip = json.loads(row["clip"]) if clip is None else clip
    if clip.get("source_kind") == "manual_import" and json.loads(row["result"]).get("imported_final") is True:
        return "__manual__"
    return streamer_login(clip)


def _available(daily, login, planned):
    quota = daily.get("streamers", {}).get(login)
    return streamer_available(daily, login) and (quota is None or quota["remaining"] > planned.get(login, 0))


def _priority(daily, login, planned):
    quota = daily.get("streamers", {}).get(login)
    return (quota["used"] + planned.get(login, 0)) / quota["limit"] if quota else streamer_priority(daily, login)


def _latest(db, cfg=None):
    batch = db.execute("SELECT * FROM publish_batches WHERE target_channel_id IN ('',?) ORDER BY id DESC LIMIT 1", ((cfg or {}).get("channel_id", ""),)).fetchone()
    if not batch:
        return None, []
    jobs = db.execute("""SELECT j.*, i.streamer, i.position FROM publish_batch_items i
        LEFT JOIN jobs j ON j.id=i.clip_id WHERE i.batch_id=? ORDER BY i.position""", (batch["id"],)).fetchall()
    return batch, jobs


def _batch_due(db, cfg, now):
    batch, jobs = _latest(db, cfg)
    gap = cfg["publish_batch_interval_minutes"] * 60
    if not batch:
        last = db.execute("SELECT COALESCE(MAX(published),0) FROM jobs WHERE target_channel_id IN ('',?)", (cfg.get("channel_id", ""),)).fetchone()[0]
        return last + gap if last else 0
    if batch["finished"] is None and any(j["status"] in PENDING for j in jobs):
        return 0
    end = batch["finished"] or max([batch["created"]] + [j["published"] or j["updated"] or 0 for j in jobs])
    anchor = cfg.get("publish_batch_anchor", 0)
    if anchor:
        boundary = anchor if batch["created"] < anchor else anchor + (int((batch["created"] - anchor) // gap) + 1) * gap
        vacancies = len(jobs) < cfg.get("publish_batch_size", 3) or any(j["status"] in {"failed", "policy_blocked", "skipped"} for j in jobs)
        if now < boundary and vacancies and db is not None and db.execute("""SELECT 1 FROM jobs WHERE status='ready' AND not_before<=? AND target_channel_id IN ('',?)
                AND NOT EXISTS (SELECT 1 FROM publish_batch_items WHERE clip_id=jobs.id)
                AND NOT EXISTS (SELECT 1 FROM reports WHERE clip_id=jobs.id AND status='open') LIMIT 1""", (now, cfg.get("channel_id", ""))).fetchone():
            return 0
        return boundary
    return end + gap


def _due(db, cfg, now=None):
    now = time.time() if now is None else now
    daily = daily_status(db, cfg, now)
    hourly = daily.get("hourly") or {}
    return max(_batch_due(db, cfg, now), daily["reset_at"] if daily["blocked"] else 0,
               hourly["reset_at"] if hourly.get("blocked") else 0)


def next_batch_time(store, cfg, now=None):
    with store.db() as db:
        return _due(db, cfg, now)


def _refill_current(db, now, cfg, daily):
    """Refill current slots without lending another streamer's daily budget.

    Unclaimed members that reached their quota may be replaced even in an old
    unfinished pack. Their jobs remain ready for another day, never reset.
    """
    batch, jobs = _latest(db, cfg)
    anchor = cfg.get("publish_batch_anchor", 0)
    if not batch:
        return
    gap = cfg["publish_batch_interval_minutes"] * 60
    end = anchor if batch["created"] < anchor else anchor + (int((batch["created"] - anchor) // gap) + 1) * gap
    anchored_window = bool(anchor) and now < end
    quotas = daily.get("streamers", {})
    quota_slots = [j["position"] for j in jobs if quotas and batch["finished"] is None
                   and j["status"] in {"queued", "downloading", "editing", "ready"}
                   and not streamer_available(daily, _login(j))]
    if not anchored_window and not quota_slots:
        return
    slots = list(quota_slots)
    if anchored_window:
        slots += [j["position"] for j in jobs if j["status"] in {"failed", "policy_blocked", "skipped"}]
        slots += list(range(len(jobs), cfg["publish_batch_size"]))
    slots = sorted(set(slots))
    used = {j["streamer"] for j in jobs if j["status"] not in {"failed", "policy_blocked", "skipped"}}
    planned = {}
    for row in jobs:
        if row["position"] not in slots and row["status"] in PENDING:
            login = _login(row)
            if streamer_available(daily, login):
                planned[login] = planned.get(login, 0) + 1
    remaining = min(daily["remaining"], (daily.get("hourly") or {}).get("remaining", daily["remaining"]))
    available_slots = max(0, remaining - sum(planned.values()))
    candidates = db.execute("""SELECT * FROM jobs WHERE status='ready' AND not_before<=?
        AND NOT EXISTS (SELECT 1 FROM publish_batch_items WHERE clip_id=jobs.id)
        AND NOT EXISTS (SELECT 1 FROM reports WHERE clip_id=jobs.id AND status='open')""", (now,)).fetchall()
    candidates = [(r, json.loads(r["clip"])) for r in candidates if r["target_channel_id"] in ("", cfg.get("channel_id", ""))]
    candidates = [(r,c) for r,c in candidates if not rejection_reason(c,cfg,datetime.fromtimestamp(now,timezone.utc))]
    for slot in slots:
        eligible = [(r,c) for r,c in candidates if _available(daily, _login(r,c), planned)]
        if not eligible or available_slots <= 0:
            break
        eligible.sort(key=lambda pair:(_priority(daily, _login(*pair), planned), _login(*pair) in used, -int(pair[1].get("view_count",0))))
        row, clip = eligible[0]
        candidates.remove((row, clip))
        login = _login(row, clip)
        db.execute("DELETE FROM publish_batch_items WHERE batch_id=? AND position=?",(batch["id"],slot))
        db.execute("INSERT INTO publish_batch_items VALUES (?,?,?,?)",(batch["id"],slot,row["id"],login))
        db.execute("UPDATE publish_batches SET finished=NULL WHERE id=?",(batch["id"],))
        used.add(login)
        planned[login] = planned.get(login, 0) + 1
        available_slots -= 1


def batch_job(store, now, cfg):
    """Seal a pack before uploading. Its order and wait survive process restarts."""
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        daily = daily_status(db, cfg, now)
        if daily["blocked"] or (daily.get("hourly") or {}).get("blocked"):
            return None
        _refill_current(db, now, cfg, daily)
        if now < _due(db, cfg, now):
            return None
        batch, jobs = _latest(db, cfg)
        pending = [j for j in jobs if j["status"] in PENDING and streamer_available(daily, _login(j))] if batch and batch["finished"] is None else []
        if not pending:
            if batch and batch["finished"] is None:
                # Quota-deferred jobs must remain selectable tomorrow. A closed
                # pack's membership would otherwise hide them from every query.
                deferred = [j["id"] for j in jobs if j["status"] in {"queued", "downloading", "editing", "ready"}
                            and not streamer_available(daily, _login(j))]
                db.executemany("DELETE FROM publish_batch_items WHERE batch_id=? AND clip_id=?",
                               [(batch["id"], clip_id) for clip_id in deferred])
                if deferred:
                    kept = db.execute("SELECT position FROM publish_batch_items WHERE batch_id=? ORDER BY position", (batch["id"],)).fetchall()
                    for position, row in enumerate(kept):
                        if position != row["position"]:
                            db.execute("UPDATE publish_batch_items SET position=? WHERE batch_id=? AND position=?",
                                       (position, batch["id"], row["position"]))
                end = max([batch["created"]] + [j["published"] or j["updated"] or 0 for j in jobs])
                db.execute("UPDATE publish_batches SET finished=? WHERE id=?", (end, batch["id"]))
            candidates = db.execute("""SELECT * FROM jobs WHERE status='ready' AND not_before<=?
                AND NOT EXISTS (SELECT 1 FROM publish_batch_items WHERE clip_id=jobs.id)
                AND NOT EXISTS (SELECT 1 FROM reports WHERE clip_id=jobs.id AND status='open')""", (now,)).fetchall()
            channels = list(cfg["streamers"])
            if any(json.loads(row["clip"]).get("source_kind") == "manual_import" and json.loads(row["result"]).get("imported_final") is True for row in candidates):
                channels.append("__manual__")
            if not channels:
                return None
            groups = {s: [] for s in channels}
            for row in candidates:
                if row["target_channel_id"] not in ("", cfg.get("channel_id", "")):
                    continue
                clip = json.loads(row["clip"])
                login = _login(row, clip)
                if login in groups and streamer_available(daily, login) and not rejection_reason(clip, cfg, datetime.fromtimestamp(now, timezone.utc)):
                    groups[login].append((row, clip))
            for group in groups.values():
                group.sort(key=lambda pair: (-int(pair[1].get("view_count", 0)), pair[0]["created"], pair[0]["id"]))
            cursor_key = "publish_streamer_cursor:" + cfg.get("channel_id", "")
            saved = db.execute("SELECT value FROM meta WHERE key=?", (cursor_key,)).fetchone()
            cursor = int(saved[0]) % len(channels) if saved else 0
            chosen = []
            planned = {}
            remaining = min(daily["remaining"], (daily.get("hourly") or {}).get("remaining", daily["remaining"]))
            while len(chosen) < min(cfg["publish_batch_size"], remaining) and any(groups.values()):
                order = channels[cursor:] + channels[:cursor]
                available = [s for s in order if groups[s] and _available(daily, s, planned)]
                if not available:
                    break
                login = min(available, key=lambda s: _priority(daily, s, planned))
                cursor = (channels.index(login) + 1) % len(channels)
                chosen.append((groups[login].pop(0)[0], login))
                planned[login] = planned.get(login, 0) + 1
            if not chosen:
                return None
            batch_id = db.execute("INSERT INTO publish_batches(created,target_channel_id) VALUES (?,?)", (now,cfg.get("channel_id", ""))).lastrowid
            db.executemany("INSERT INTO publish_batch_items VALUES (?,?,?,?)",
                           [(batch_id, i, row["id"], login) for i, (row, login) in enumerate(chosen)])
            db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (cursor_key, str(cursor)))
            pending = [row for row, _ in chosen]
        # An old pack may still contain unfinished jobs. They must not block
        # another ready member while processing or a download is stalled.
        available = [row for row in pending if row["status"] == "ready" and row["not_before"] <= now
                     and streamer_available(daily, _login(row)) and not db.execute(
            "SELECT 1 FROM reports WHERE clip_id=? AND status='open'", (row["id"],)).fetchone()]
        first = min(available, key=lambda row: streamer_priority(daily, _login(row)), default=None)
        if first is None:
            return None
        return {**dict(first), "clip": json.loads(first["clip"]), "result": json.loads(first["result"])}


def batch_snapshot(store, cfg):
    if cfg.get("publish_batch_size", 1) <= 1:
        return None
    with store.db() as db:
        batch, jobs = _latest(db, cfg)
        return {"size": cfg["publish_batch_size"], "pause_minutes": cfg["publish_batch_interval_minutes"],
                "next_batch_at": _due(db, cfg), "batch_id": batch["id"] if batch else None,
                "items": [{"id": j["id"], "streamer": j["streamer"], "status": j["status"]} for j in jobs]}
