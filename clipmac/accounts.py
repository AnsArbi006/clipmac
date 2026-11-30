"""Local YouTube identities; credentials never appear in dashboard responses.

Only one channel is active for the legacy processing pipeline. Callers must pause
and finish in-flight work before activate(); merely connecting a channel does not
retarget the current queue.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from .environment import DEVELOPMENT, require_live
from .state import RUNTIME, atomic_json, settings

_LOCK = threading.RLock()
_CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")


def _valid_id(channel_id):
    if not isinstance(channel_id, str) or not _CHANNEL_ID.fullmatch(channel_id):
        raise ValueError("Ungültige YouTube-Kanal-ID.")
    return channel_id


def _registry_path():
    return RUNTIME / "youtube_accounts.json"


def _read():
    path = _registry_path()
    if not path.exists():
        return {"version": 1, "accounts": {}}
    data = json.loads(path.read_text())
    if data.get("version") != 1 or not isinstance(data.get("accounts"), dict):
        raise RuntimeError("Die lokale Kontenliste ist ungültig. Bitte die Sicherung prüfen.")
    return data


def token_path(channel_id):
    """Return a channel-specific path, never fall back to a different account."""
    return RUNTIME / "credentials" / "youtube" / (_valid_id(channel_id) + ".json")


def ensure_legacy():
    """Idempotent, additive migration; retain the original token as a recovery copy."""
    if DEVELOPMENT:
        return
    with _LOCK:
        cfg = settings()
        channel_id = cfg.get("channel_id")
        legacy = RUNTIME / "credentials" / "youtube_token.json"
        if not channel_id or not legacy.is_file():
            return
        path = token_path(channel_id)
        data = _read()
        # A registered channel must never be repopulated with another channel's
        # legacy token after the active channel has changed.
        if data["accounts"]:
            return
        if not path.exists():
            payload = json.loads(legacy.read_text())
            atomic_json(path, payload, private=True)
        data["accounts"][channel_id] = {
            "id": channel_id, "title": cfg.get("channel_title") or channel_id,
            "connected_at": legacy.stat().st_mtime, "source": "legacy",
        }
        atomic_json(_registry_path(), data, private=True)


def register(channel_id, title, credentials):
    """Save an authenticated channel; activate only the first connected account."""
    require_live("YouTube-Konto verbinden")
    channel_id = _valid_id(channel_id)
    if not isinstance(credentials, dict) or not credentials.get("refresh_token"):
        raise ValueError("Google hat keinen dauerhaften Zugang erteilt. Bitte erneut verbinden.")
    with _LOCK:
        ensure_legacy()
        data = _read()
        atomic_json(token_path(channel_id), credentials, private=True)
        data["accounts"][channel_id] = {
            "id": channel_id, "title": str(title or channel_id)[:200],
            "connected_at": time.time(), "source": "oauth",
        }
        atomic_json(_registry_path(), data, private=True)
        cfg = settings()
        if not cfg.get("channel_id") or cfg["channel_id"] == channel_id:
            cfg.update(channel_id=channel_id, channel_title=str(title or channel_id)[:200])
            atomic_json(RUNTIME / "settings.json", cfg)
        return data["accounts"][channel_id].copy()


def activate(channel_id):
    """Caller must stop processing/uploading first; this function does no network I/O."""
    require_live("YouTube-Zielkanal wechseln")
    channel_id = _valid_id(channel_id)
    with _LOCK:
        ensure_legacy()
        account = _read()["accounts"].get(channel_id)
        if not account or not token_path(channel_id).is_file():
            raise ValueError("Diesen Kanal bitte zuerst mit Google verbinden.")
        cfg = settings()
        cfg.update(channel_id=channel_id, channel_title=account["title"])
        atomic_json(RUNTIME / "settings.json", cfg)
    return snapshot()


def snapshot():
    """Public metadata only. 'connected' means a local token exists, not validation."""
    with _LOCK:
        ensure_legacy()
        cfg = settings()
        active_id = cfg.get("channel_id", "")
        items = []
        for channel_id, account in _read()["accounts"].items():
            items.append({"id": channel_id, "title": account.get("title", channel_id),
                          "active": channel_id == active_id,
                          "connected": token_path(channel_id).is_file(),
                          "connected_at": account.get("connected_at")})
        items.sort(key=lambda item: (not item["active"], item["title"].casefold()))
        return {"items": items, "active_id": active_id,
                "oauth_client_configured": (RUNTIME / "credentials" / "youtube_client.json").is_file()}
