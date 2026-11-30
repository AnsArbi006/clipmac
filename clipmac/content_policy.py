"""Fail-closed category and freshness gates for discovery and publication."""
from datetime import datetime, timedelta, timezone


def rejection_reason(clip, cfg, now=None):
    # Only the validated raw-file importer creates this source kind. Twitch
    # category, streamer and freshness filters do not apply to finished imports.
    if clip.get("source_kind") == "manual_import":
        return ""
    if cfg.get("required_game_name") and not cfg.get("required_game_id"):
        return "Spielkategorie noch nicht bestätigt."
    if cfg.get("required_game_id") and str(clip.get("game_id", "")) != cfg["required_game_id"]:
        return "Nicht in der freigegebenen Twitch-Spielkategorie."
    if clip.get("streamer_login", "").lower() not in cfg["streamers"]:
        return "Streamer nicht mehr freigegeben."
    now = now or datetime.now(timezone.utc)
    try:
        created = datetime.fromisoformat(clip["created_at"].replace("Z", "+00:00"))
        if created.tzinfo is None:
            raise ValueError("missing timezone")
    except (KeyError, ValueError, TypeError, AttributeError):
        return "Clip-Alter nicht verifizierbar."
    if not now - timedelta(hours=cfg["lookback_hours"]) <= created <= now:
        return "Clip liegt außerhalb des aktuellen Zeitfensters."
    return ""


def ranked_pool(clips, cfg, limit, now=None):
    eligible = [c for c in clips if not rejection_reason(c, cfg, now)]
    ranked = sorted(eligible, key=lambda c: (-int(c.get("view_count", 0)), c["id"]))
    if cfg.get("selection_scope", "per_streamer") == "global":
        return ranked[:limit]
    counts, selected = {}, []
    for clip in ranked:
        login = clip["streamer_login"]
        if counts.get(login, 0) < limit:
            selected.append(clip)
            counts[login] = counts.get(login, 0) + 1
    return selected


def facecam_reason(render, cfg):
    """Require continuous verified split-layout metadata; unknown is not approval."""
    if not cfg.get("require_split_facecam", False):
        return ""
    import math
    reason = "Facecam-Prüfung nötig: durchgehend oben 640 Pixel Kamera und unten 1280 Pixel Inhalt erforderlich."
    try:
        if render.get("width") != 1080 or render.get("height") != 1920:
            return reason
        duration = float(render["duration"])
        if not math.isfinite(duration) or duration <= 0:
            return reason
        cursor = 0.0
        for section in render["timeline"]:
            start, end = float(section["start"]), float(section["end"])
            layout = section["layout"]
            face = section.get("face")
            if (not all(math.isfinite(v) for v in (start,end)) or abs(start-cursor)>0.05
                    or end <= start or section["mode"] != "split" or not face
                    or layout["mode"] != "split" or layout["camera_height"] != 640
                    or not layout.get("camera") or not layout.get("content")):
                return reason
            for key in ("camera", "content"):
                crop = layout[key]
                if any(not math.isfinite(float(crop[k])) or float(crop[k]) < 0 for k in ("x","y","w","h")) or crop["w"] <= 0 or crop["h"] <= 0:
                    return reason
            cursor = end
        if abs(cursor-duration)>0.05:
            return reason
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return reason
    return ""
