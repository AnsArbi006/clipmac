"""Loopback-only observer for a separately authenticated mobile tunnel.

This process never imports the application, opens its database or launches a
worker. The only application request it can make is GET /api/state on 8768.
Internet authentication belongs to the protected tunnel in front of this port.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import contextmanager
from datetime import date
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

UPSTREAM_URL = "http://127.0.0.1:8768/api/state"
MAX_SOURCE_BYTES = 32 * 1024 * 1024
UPSTREAM_TIMEOUT = 4
CACHE_SECONDS = 5
PUBLISHED_LIMIT = 50
QUEUE_LIMIT = 100
ROOT = Path(__file__).resolve().parent.parent
ASSET_DIR = Path(__file__).resolve().parent
PUBLISHED = {"published", "uploaded_private"}
QUEUE_STATUSES = {"queued", "downloading", "editing", "ready", "uploading", "upload_unknown"}
ID = re.compile(r"[A-Za-z0-9_-]{1,180}\Z")
YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
SOURCE_ID = re.compile(r"[a-z0-9_]{1,64}\Z")
SENSITIVE_TEXT = re.compile(r"(?:access[_ -]?token|refresh[_ -]?token|client[_ -]?secret|authorization\s*:|bearer\s+|/" r"Users/|/home/|file://|[A-Za-z]:\\)", re.I)
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; "
       "img-src 'self' https://i.ytimg.com; connect-src 'self'; "
       "object-src 'none'; media-src 'none'; frame-src 'none'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class SnapshotUnavailable(RuntimeError):
    """Safe error without upstream exception text or response contents."""


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _rows(value):
    return [item for item in value[:20000] if isinstance(item, dict)] if isinstance(value, list) else []


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 10**18 else None


def _timestamp(value):
    number = _number(value)
    return number if number is not None and 0 < number < 4102444800 else None


def _identifier(value):
    return value if isinstance(value, str) and ID.fullmatch(value) else ""


def _text(value, fallback="", limit=200):
    if not isinstance(value, str) or SENSITIVE_TEXT.search(value):
        return fallback
    return re.sub(r"\s+", " ", "".join(c for c in value if c >= " " and c != "\x7f")).strip()[:limit] or fallback


def _source(video):
    login = video.get("streamer_login")
    if isinstance(login, str) and SOURCE_ID.fullmatch(login.lower()):
        return login.lower()
    return "__imports__" if video.get("source_kind") == "manual_import" else "__unknown__"


def _source_title(video, login):
    default = "Eigene Imports" if login == "__imports__" else "Unbekannte Quelle" if login == "__unknown__" else login
    return _text(video.get("streamer"), default, 80)


def _thumbnail(video_id):
    # Never forward arbitrary URLs, source thumbnails, signed URLs or local paths.
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if isinstance(video_id, str) and YOUTUBE_ID.fullmatch(video_id) else None


def _budget(value, channel_id=""):
    data = _mapping(value)
    day = data.get("date")
    try:
        day = date.fromisoformat(day).isoformat() if isinstance(day, str) else None
    except ValueError:
        day = None
    result = {key: _number(data.get(key)) for key in ("limit", "published", "reserved", "remaining")}
    result.update(channel_id=channel_id, date=day, reset_at=_timestamp(data.get("reset_at")), timezone="Europe/Berlin")
    result["streamers"] = {login: {key: _number(_mapping(counts).get(key)) for key in ("limit", "published", "reserved", "remaining")}
                          for login, counts in _mapping(data.get("streamers")).items()
                          if isinstance(login, str) and SOURCE_ID.fullmatch(login)}
    return result


def _sum_known(values):
    values = [value for value in values if value is not None]
    return sum(values) if values else None


def project_snapshot(state, observed_at=None):
    """Create a new allowlisted DTO; no nested source objects are returned."""
    if not isinstance(state, dict) or not isinstance(state.get("active"), bool) or not isinstance(state.get("jobs"), list) or not isinstance(state.get("insights"), dict):
        raise SnapshotUnavailable("ClipMac-Status ist vorübergehend nicht verfügbar.")
    now = time.time() if observed_at is None else observed_at
    insights, studio = state["insights"], _mapping(state.get("studio"))
    raw_channels = _rows(insights.get("channels"))
    active_id = next((_identifier(channel.get("id")) for channel in raw_channels if channel.get("active") is True), "")
    if not active_id:
        active_id = _identifier(_mapping(studio.get("accounts")).get("active_id"))
    budgets = {_identifier(profile.get("channel_id")): _budget(profile.get("daily_publish"), _identifier(profile.get("channel_id")))
               for profile in _rows(studio.get("profiles")) if _identifier(profile.get("channel_id"))}
    channels, channel_names = [], {}
    analytics_issue = False
    for channel in raw_channels:
        channel_id = _identifier(channel.get("id"))
        if not channel_id or channel_id in channel_names:
            continue
        title = _text(channel.get("title"), channel_id, 100)
        channel_names[channel_id] = title
        raw = _mapping(channel.get("stats"))
        stats = {key: _number(raw.get(key)) for key in ("views", "subscribers", "video_count")}
        stats.update(observed_at=_timestamp(raw.get("observed_at")), stale=raw.get("stale") is not False)
        if raw.get("hidden_subscribers") is True:
            stats["subscribers"] = None
        channels.append({"id": channel_id, "title": title, "active": channel_id == active_id,
                         "stats": stats, "budget": budgets.get(channel_id)})
        analytics = _mapping(channel.get("analytics"))
        analytics_issue = analytics_issue or bool(raw.get("error") or raw.get("collection_error") or any(_mapping(analytics.get("errors")).values()))
    budget = budgets.get(active_id) or _budget(state.get("daily_publish"), active_id)
    jobs = {job_id: job for job in _rows(state.get("jobs")) if (job_id := _identifier(job.get("id")))}
    videos = {video_id: video for video in _rows(insights.get("videos")) if (video_id := _identifier(video.get("id")))}
    published, seen_youtube, source_names = [], set(), {}
    for video in videos.values():
        video_id = video.get("youtube_id")
        if video.get("counts_toward_totals") is not True or video.get("status") not in PUBLISHED or not isinstance(video_id, str) or not YOUTUBE_ID.fullmatch(video_id) or video_id in seen_youtube:
            continue
        raw = _mapping(video.get("stats"))
        if raw.get("availability") == "wrong_channel":
            continue
        seen_youtube.add(video_id)
        channel_id = _identifier(video.get("channel_id"))
        login = _source(video)
        source_names[login] = _source_title(video, login)
        available = raw.get("availability") in {"public", "not_public", "available"}
        published.append({"id": video["id"], "title": _text(video.get("title"), "Clip ohne Titel"),
                          "streamer_id": login, "streamer": source_names[login], "channel_id": channel_id,
                          "channel_title": channel_names.get(channel_id, "Nicht zugeordnet"),
                          "published_at": _timestamp(video.get("published_at")),
                          "youtube_url": "https://www.youtube.com/watch?v=" + video_id,
                          "thumbnail_url": _thumbnail(video_id),
                          "views": _number(raw.get("views")) if available else None,
                          "likes": _number(raw.get("likes")) if available else None,
                          "observed_at": _timestamp(raw.get("observed_at")),
                          "stale": raw.get("stale") is not False,
                          "visibility": "not_public" if raw.get("availability") == "not_public" or video.get("status") == "uploaded_private" else "public" if raw.get("availability") == "public" else "unknown"})
    grouped = defaultdict(list)
    for video in published:
        grouped[(video["channel_id"], video["streamer_id"])].append(video)
    aggregates = []
    for (channel_id, login), group in sorted(grouped.items()):
        observations = [video["observed_at"] for video in group if video["views"] is not None and video["observed_at"] is not None]
        aggregates.append({"channel_id": channel_id, "streamer_id": login, "published": len(group),
                           "measured": sum(video["views"] is not None for video in group),
                           "views": _sum_known(video["views"] for video in group),
                           "likes": _sum_known(video["likes"] for video in group),
                           "observed_at": min(observations) if observations else None,
                           "stale": any(video["stale"] or video["views"] is None for video in group)})
    plan = _mapping(studio.get("plan"))
    planned = {_identifier(item.get("id")): item for item in _rows(plan.get("items")) if _identifier(item.get("id"))}
    queue = []
    for job_id, job in jobs.items():
        status = job.get("status")
        if status not in QUEUE_STATUSES:
            continue
        item, video, clip = planned.get(job_id, {}), videos.get(job_id, {}), _mapping(job.get("clip"))
        login = _source(video or {"streamer_login": clip.get("streamer_login"), "source_kind": clip.get("source_kind")})
        display = _source_title(video or {"streamer": clip.get("broadcaster_name")}, login)
        source_names.setdefault(login, display)
        channel_id = _identifier(job.get("target_channel_id")) or _identifier(video.get("channel_id"))
        estimate = _timestamp(item.get("estimated_at")) if state["active"] and status == "ready" else None
        metadata = _mapping(_mapping(job.get("result")).get("metadata"))
        queue.append({"id": job_id, "title": _text(video.get("title") or item.get("title") or metadata.get("title") or clip.get("title"), "Clip ohne Titel"),
                      "streamer_id": login, "streamer": display, "channel_id": channel_id,
                      "channel_title": channel_names.get(channel_id, "Nicht zugeordnet"),
                      "status": status, "estimated_at": estimate, "thumbnail_url": None})
    priority = {"uploading": 0, "upload_unknown": 1, "ready": 2, "editing": 3, "downloading": 3, "queued": 4}
    queue.sort(key=lambda item: (priority[item["status"]], item["estimated_at"] is None, item["estimated_at"] or 0,
                                 -(_timestamp(jobs[item["id"]].get("created")) or 0), item["id"]))
    estimates = [item["estimated_at"] for item in queue if item["estimated_at"] is not None]
    counts = {"published_known": len(published), "ready": sum(job.get("status") == "ready" for job in jobs.values()),
              "processing": sum(job.get("status") in {"queued", "downloading", "editing", "uploading"} for job in jobs.values()),
              "issues": sum(job.get("status") in {"failed", "policy_blocked", "upload_unknown"} for job in jobs.values())}
    unknown = any(job.get("status") == "upload_unknown" for job in jobs.values())
    worker_issue = bool(_mapping(state.get("worker_errors")))
    account_issue = bool(_mapping(state.get("channel_errors")) or state.get("auth_error"))
    notices = []
    if not state["active"]:
        notices.append({"code": "paused", "message": "Die Automatik ist pausiert. Änderungen sind nur am Mac möglich."})
    if budget["remaining"] == 0:
        notices.append({"code": "daily_limit", "message": "Das Tagesbudget ist ausgeschöpft. Weitere Uploads müssen auf das nächste erlaubte Zeitfenster warten."})
    if unknown:
        notices.append({"code": "upload_unknown", "message": "Mindestens ein Upload muss am Mac abgeglichen werden. Er wird nicht blind erneut veröffentlicht."})
    if worker_issue or account_issue:
        notices.append({"code": "attention", "message": "ClipMac meldet eine Verarbeitungs- oder Verbindungsstörung. Bitte die Details am Mac prüfen."})
    if counts["issues"] and not unknown:
        notices.append({"code": "clips_blocked", "message": "Im Bestand gibt es fehlgeschlagene oder gesperrte Clips. Sie sind keine anstehenden Uploads."})
    if analytics_issue:
        notices.append({"code": "statistics", "message": "Ein Teil der YouTube-Messwerte konnte nicht aktualisiert werden. Gespeicherte Messzeiten beachten."})
    streamers = []
    for login, title in sorted(source_names.items(), key=lambda pair: pair[1].casefold()):
        groups = [group for group in aggregates if group["streamer_id"] == login]
        streamers.append({"id": login, "title": title, "published": sum(group["published"] for group in groups),
                          "measured": sum(group["measured"] for group in groups),
                          "views": _sum_known(group["views"] for group in groups), "likes": _sum_known(group["likes"] for group in groups)})
    published.sort(key=lambda video: (video["published_at"] or 0, video["id"]), reverse=True)
    return {"version": 1, "available": True, "observed_at": now, "source_at": _timestamp(insights.get("generated_at")),
            "stale": False, "error": None, "active": state["active"], "stage": "running" if state["active"] else "paused",
            "budget": budget, "next_slot": {"at": min(estimates) if estimates else None, "estimated": True},
            "known_error": bool(worker_issue or account_issue or unknown or analytics_issue),
            "notices": notices, "channels": channels, "streamers": streamers, "aggregates": aggregates,
            "published": published[:PUBLISHED_LIMIT], "published_total": len(published), "published_truncated": len(published) > PUBLISHED_LIMIT,
            "queue": queue[:QUEUE_LIMIT], "queue_total": len(queue), "queue_truncated": len(queue) > QUEUE_LIMIT,
            "counts": counts}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        raise URLError("Upstream redirects are disabled")


def fetch_local_state():
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    request = Request(UPSTREAM_URL, headers={"Accept": "application/json"}, method="GET")
    with opener.open(request, timeout=UPSTREAM_TIMEOUT) as response:
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise SnapshotUnavailable("ClipMac antwortet nicht mit einem gültigen Status.")
        length = response.headers.get("Content-Length")
        if length and (not length.isdigit() or int(length) > MAX_SOURCE_BYTES):
            raise SnapshotUnavailable("ClipMac-Status ist zu groß.")
        raw = response.read(MAX_SOURCE_BYTES + 1)
    if len(raw) > MAX_SOURCE_BYTES:
        raise SnapshotUnavailable("ClipMac-Status ist zu groß.")
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError) as error:
        raise SnapshotUnavailable("ClipMac-Status ist nicht lesbar.") from error


class MobileSnapshotCache:
    def __init__(self, loader=fetch_local_state, clock=time.monotonic, wall_clock=time.time):
        self.loader, self.clock, self.wall_clock = loader, clock, wall_clock
        self.lock = threading.Lock()
        self.cached, self.cached_at, self.failed_at = None, None, None

    def get(self):
        with self.lock:
            now = self.clock()
            if self.cached is not None and self.cached_at is not None and 0 <= now - self.cached_at < CACHE_SECONDS:
                return self.cached
            if self.failed_at is not None and 0 <= now - self.failed_at < 1:
                raise SnapshotUnavailable("ClipMac ist am Mac vorübergehend nicht erreichbar.")
            try:
                snapshot = project_snapshot(self.loader(), self.wall_clock())
            except Exception:
                self.cached, self.cached_at, self.failed_at = None, None, self.clock()
                raise SnapshotUnavailable("ClipMac ist am Mac vorübergehend nicht erreichbar.") from None
            self.cached, self.cached_at, self.failed_at = snapshot, self.clock(), None
            return snapshot


def connection_url(data_dir):
    """Only the fixed supervisor status file may supply a strict tunnel origin."""
    try:
        fd = os.open(Path(data_dir) / "mobile-access.json", os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 8192:
                return None
            data = json.loads(stream.read(8193))
        if not isinstance(data, dict) or data.get("state") != "online" or not isinstance(data.get("url"), str):
            return None
        url = urlsplit(data["url"])
        if url.scheme != "https" or url.username or url.password or url.port is not None or url.path not in {"", "/"} or url.query or url.fragment:
            return None
        host = url.hostname or ""
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.trycloudflare\.com", host):
            return None
        return "https://" + host + "/"
    except (OSError, ValueError, UnicodeError, TypeError):
        return None


class ObserverHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name = "localhost"
        self.server_port = self.server_address[1]


def make_server(port=8770, *, cache=None, data_dir=None, asset_dir=None):
    source = cache or MobileSnapshotCache()
    directory = Path(data_dir) if data_dir is not None else ROOT / "runtime"
    assets = Path(asset_dir) if asset_dir is not None else ASSET_DIR

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *_):
            pass

        def valid_host(self):
            hosts = self.headers.get_all("Host", [])
            return len(hosts) == 1 and hosts[0] in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

        def send(self, value, status=200, content_type="application/json; charset=utf-8", extra_headers=None):
            body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "private, no-store, max-age=0")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Connection", "close")
            for key, value in (extra_headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.close_connection = True
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            if not self.valid_host():
                return self.send({"error": "Ungültiger Host"}, 403)
            try:
                target = urlsplit(self.path)
            except ValueError:
                return self.send({"error": "Ungültige Anfrage"}, 400)
            if target.scheme or target.netloc:
                return self.send({"error": "Ungültige Anfrage"}, 400)
            path = target.path
            if path == "/health":
                return self.send({"status": "ok", "mode": "readonly"})
            if path == "/api/mobile":
                try:
                    return self.send(source.get())
                except SnapshotUnavailable:
                    return self.send({"version": 1, "available": False, "observed_at": time.time(), "source_at": None,
                                      "stale": True, "error": {"code": "source_unavailable", "message": "ClipMac ist am Mac gerade nicht erreichbar. Mac und ClipMac müssen eingeschaltet sein."}}, 503)
            if path == "/connection":
                url = connection_url(directory)
                if url:
                    return self.send(b"", 302, extra_headers={"Location": url})
                return self.send(b'<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ClipMac Handyzugriff</title><h1>Die Handyverbindung ist noch nicht bereit.</h1><p>Bitte kurz warten und die Seite erneut laden. ClipMac und die geschuetzte Verbindung muessen auf dem Mac laufen.</p></html>', 503, "text/html; charset=utf-8")
            routes = {"/": ("mobile.html", "text/html; charset=utf-8"), "/mobile.js": ("mobile.js", "text/javascript; charset=utf-8"), "/mobile.css": ("mobile.css", "text/css; charset=utf-8")}
            if path in routes:
                name, mime = routes[path]
                try:
                    return self.send((assets / name).read_bytes(), content_type=mime)
                except OSError:
                    return self.send({"error": "Die mobile Ansicht ist noch nicht bereit."}, 503)
            return self.send({"error": "Nicht gefunden"}, 404)

        def reject_method(self):
            if not self.valid_host():
                return self.send({"error": "Ungültiger Host"}, 403)
            return self.send({"error": "Diese Ansicht ist ausschließlich lesend."}, 405, extra_headers={"Allow": "GET"})

        def __getattr__(self, name):
            if name.startswith("do_"):
                return self.reject_method
            raise AttributeError(name)

    return ObserverHTTPServer(("127.0.0.1", port), Handler)


@contextmanager
def observer_lock(data_dir):
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    fd = os.open(directory / "mobile-observer.lock", os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Die mobile ClipMac-Ansicht läuft bereits.") from None
        yield
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Getrennte lesende ClipMac-Handyansicht hinter einem geschützten Tunnel.")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "runtime", help="Verzeichnis für Observer-Lock und mobilen Verbindungsstatus; keine Datenbankzugriffe.")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("Der Port muss zwischen 1 und 65535 liegen.")
    with observer_lock(args.data_dir):
        server = make_server(args.port, data_dir=args.data_dir)
        print(f"ClipMac Handyansicht: http://127.0.0.1:{args.port} · ausschließlich lesend", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
