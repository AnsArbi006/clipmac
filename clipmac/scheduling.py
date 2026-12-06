"""Persistent upload packs; one streamer per turn, with a rotating fifth slot."""
import json
import time
from datetime import datetime, timezone

from .content_policy import rejection_reason
from .daily_limit import status as daily_status

PENDING = {"queued", "downloading", "editing", "ready", "uploading", "upload_unknown"}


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
    return max(_batch_due(db, cfg, now), daily["reset_at"] if daily["blocked"] else 0)


def next_batch_time(store, cfg, now=None):
    with store.db() as db:
        return _due(db, cfg, now)


def _refill_current(db, now, cfg):
    """Fill unused/failed slots only within the current hourly window."""
    batch, jobs = _latest(db, cfg)
    anchor = cfg.get("publish_batch_anchor", 0)
    if not batch or not anchor:
        return
    gap = cfg["publish_batch_interval_minutes"] * 60
    end = anchor if batch["created"] < anchor else anchor + (int((batch["created"] - anchor) // gap) + 1) * gap
    if now >= end:
        return
    slots = [j["position"] for j in jobs if j["status"] in {"failed", "policy_blocked", "skipped"}]
    slots += list(range(len(jobs), cfg["publish_batch_size"]))
    used = {j["streamer"] for j in jobs if j["status"] not in {"failed", "policy_blocked", "skipped"}}
    candidates = db.execute("""SELECT * FROM jobs WHERE status='ready' AND not_before<=?
        AND NOT EXISTS (SELECT 1 FROM publish_batch_items WHERE clip_id=jobs.id)
        AND NOT EXISTS (SELECT 1 FROM reports WHERE clip_id=jobs.id AND status='open')""", (now,)).fetchall()
    candidates = [(r, json.loads(r["clip"])) for r in candidates if r["target_channel_id"] in ("", cfg.get("channel_id", ""))]
    candidates = [(r,c) for r,c in candidates if not rejection_reason(c,cfg,datetime.fromtimestamp(now,timezone.utc))]
    for slot in slots:
        if not candidates:
            break
        candidates.sort(key=lambda pair:(pair[1].get("streamer_login") in used,-int(pair[1].get("view_count",0))))
        row, clip = candidates.pop(0)
        login = clip.get("streamer_login", "__manual__")
        db.execute("DELETE FROM publish_batch_items WHERE batch_id=? AND position=?",(batch["id"],slot))
        db.execute("INSERT INTO publish_batch_items VALUES (?,?,?,?)",(batch["id"],slot,row["id"],login))
        db.execute("UPDATE publish_batches SET finished=NULL WHERE id=?",(batch["id"],))
        used.add(login)


def batch_job(store, now, cfg):
    """Seal a pack before uploading. Its order and wait survive process restarts."""
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        daily = daily_status(db, cfg, now)
        if daily["blocked"]:
            return None
        _refill_current(db, now, cfg)
        if now < _due(db, cfg, now):
            return None
        batch, jobs = _latest(db, cfg)
        pending = [j for j in jobs if j["status"] in PENDING] if batch and batch["finished"] is None else []
        if not pending:
            if batch and batch["finished"] is None:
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
                login = "__manual__" if clip.get("source_kind") == "manual_import" and json.loads(row["result"]).get("imported_final") is True else clip.get("streamer_login", "").lower()
                if login in groups and not rejection_reason(clip, cfg, datetime.fromtimestamp(now, timezone.utc)):
                    groups[login].append((row, clip))
            for group in groups.values():
                group.sort(key=lambda pair: (-int(pair[1].get("view_count", 0)), pair[0]["created"], pair[0]["id"]))
            cursor_key = "publish_streamer_cursor:" + cfg.get("channel_id", "")
            saved = db.execute("SELECT value FROM meta WHERE key=?", (cursor_key,)).fetchone()
            cursor = int(saved[0]) % len(channels) if saved else 0
            chosen = []
            while len(chosen) < min(cfg["publish_batch_size"], daily["remaining"]) and any(groups.values()):
                login = channels[cursor]
                cursor = (cursor + 1) % len(channels)
                if groups[login]:
                    chosen.append((groups[login].pop(0)[0], login))
            if not chosen:
                return None
            batch_id = db.execute("INSERT INTO publish_batches(created,target_channel_id) VALUES (?,?)", (now,cfg.get("channel_id", ""))).lastrowid
            db.executemany("INSERT INTO publish_batch_items VALUES (?,?,?,?)",
                           [(batch_id, i, row["id"], login) for i, (row, login) in enumerate(chosen)])
            db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (cursor_key, str(cursor)))
            pending = [row for row, _ in chosen]
        # An old pack may still contain unfinished jobs. They must not block
        # another ready member while processing or a download is stalled.
        first = next((row for row in pending if row["status"] == "ready" and row["not_before"] <= now and not db.execute(
            "SELECT 1 FROM reports WHERE clip_id=? AND status='open'", (row["id"],)).fetchone()), None)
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
