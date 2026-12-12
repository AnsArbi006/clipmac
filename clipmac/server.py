import fcntl
import json
import os
import subprocess
import secrets as random_secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from .state import ROOT, RUNTIME, atomic_json
from .engine import Engine
from . import publisher, accounts
from .environment import DEVELOPMENT, require_live
from . import studio, profiles
from .tiktok_service import TikTokController
from .telegram_review import TelegramReviews
from .insights import InsightsService


class LocalHTTPServer(ThreadingHTTPServer):
    def server_bind(self):
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name = "localhost"
        self.server_port = self.server_address[1]

def serve(port=8768):
    RUNTIME.mkdir(parents=True, exist_ok=True)
    process_lock = (RUNTIME / "app.lock").open("w")
    try:
        fcntl.flock(process_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise RuntimeError(f"ClipMac läuft schon: http://127.0.0.1:{port}")
    engine = Engine()
    tiktok = TikTokController(engine.store)
    telegram = TelegramReviews(engine.store)
    insights = InsightsService(engine.store, auth_lock=engine.auth_lock)
    csrf = random_secrets.token_urlsafe(32)
    auth_running = threading.Event()
    auth_error = {"message": ""}
    oauth_claim = threading.Lock()
    analytics_running = threading.Event()
    analytics_auth_state = {"error": "", "channel_id": ""}
    accounts.ensure_legacy()
    engine.store.bind_unassigned(accounts.snapshot().get("active_id", ""))
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, value, status=200, content_type="application/json; charset=utf-8"):
            body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get("Host") in allowed_hosts

        def do_GET(self):
            if not self.valid_host():
                return self.send({"error": "Ungültiger Host"}, 403)
            path = urlparse(self.path).path
            if path == "/":
                html = (ROOT / "clipmac" / "ui.html").read_text().replace("__CSRF__", csrf)
                if DEVELOPMENT:
                    html = html.replace("<body>", '<body><div role="status" style="padding:12px;background:#294436">Entwicklungsmodus · Alle Daten sind synthetisch · Uploads und Kontoanmeldungen gesperrt</div>')
                return self.send(html.encode(), content_type="text/html; charset=utf-8")
            if DEVELOPMENT and path == "/dev-thumbnail.svg":
                return self.send((ROOT / "clipmac" / "dev-thumbnail.svg").read_bytes(), content_type="image/svg+xml")
            if path == "/layout":
                return self.send((ROOT / "clipmac" / "layout-preview.html").read_bytes(), content_type="text/html; charset=utf-8")
            if path == "/feedback-ui.js":
                return self.send((ROOT / "clipmac" / "feedback-ui.js").read_bytes(), content_type="text/javascript; charset=utf-8")
            if path in ("/studio.js", "/studio.css", "/insights.js", "/insights.css", "/learning-ui.js", "/learning.css", "/gallery.js", "/gallery.css", "/tiktok-ui.js", "/tiktok.css"):
                mime = "text/javascript; charset=utf-8" if path.endswith(".js") else "text/css; charset=utf-8"
                return self.send((ROOT / "clipmac" / path[1:]).read_bytes(), content_type=mime)
            if path == "/api/learning/export":
                from .learning import learning_export
                return self.send(learning_export(engine.store))
            if path == "/api/publishing-plan":
                from .publishing_plan import snapshot
                return self.send(snapshot(engine.store))
            if path == "/api/telegram/state":
                return self.send(telegram.snapshot())
            if path == "/telegram-ui.js":
                return self.send((ROOT / "clipmac" / "telegram-ui.js").read_bytes(), content_type="text/javascript")
            if path in {"/api/state", "/api/studio"}:
                state = engine.snapshot()
                studio_state = studio.snapshot(state, engine.store)
                return self.send({**state, "studio": studio_state, "development": DEVELOPMENT,
                                  "insights": insights.snapshot(state, studio_state["accounts"]),
                                  "auth_running": auth_running.is_set(), "auth_error": auth_error["message"],
                                  "analytics_auth": {**analytics_auth_state, "running": analytics_running.is_set()},
                                  "youtube_connected": any(a["active"] and a["connected"] for a in studio_state["accounts"]["items"]),
                                  "demo_ready": (RUNTIME / "demo" / "final.mp4").exists()})
            if path == "/api/tiktok/state":
                try:
                    return self.send(tiktok.snapshot())
                except Exception:
                    return self.send({"error": "TikTok-Status konnte nicht gelesen werden. Lokale Daten prüfen."}, 500)
            if path.startswith("/feedback/"):
                import re
                match = re.fullmatch(r"/feedback/([a-f0-9]{32})/((?:output|source)-[0-2]\.jpg)", path)
                if match:
                    file = RUNTIME / "feedback" / match[1] / match[2]
                    if file.is_file():
                        return self.send(file.read_bytes(), content_type="image/jpeg")
                return self.send({"error": "Vergleichsbild nicht gefunden"}, 404)
            if path.startswith("/video/"):
                clip_id = path.removeprefix("/video/")
                job = engine.store.get(clip_id)
                file = RUNTIME / "clips" / clip_id / "final.mp4" if job else None
                if clip_id == "demo":
                    file = RUNTIME / "demo" / "final.mp4"
                if clip_id == "style-preview":
                    file = RUNTIME / "style-preview" / "preview.mp4"
                previews = {"layout-third": "third", "layout-half": "half", "layout-trymacs": "trymacs", "layout-switch": "switch"}
                if clip_id in previews:
                    file = RUNTIME / "layout-preview" / previews[clip_id] / "final.mp4"
                if file and file.is_file():
                    return self.video(file)
            return self.send({"error": "Nicht gefunden"}, 404)

        def video(self, path):
            size = path.stat().st_size
            start, end = 0, size - 1
            header = self.headers.get("Range", "")
            if header:
                import re
                match = re.fullmatch(r"bytes=(\d+)-(\d*)", header)
                if not match:
                    return self.send({"error": "Ungültiger Byte-Bereich"}, 416)
                start = int(match[1])
                end = min(int(match[2]) if match[2] else end, end)
                if start > end:
                    return self.send({"error": "Ungültiger Byte-Bereich"}, 416)
            self.send_response(206 if header else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if header:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with path.open("rb") as f:
                f.seek(start)
                remaining = end - start + 1
                while remaining:
                    block = f.read(min(256 * 1024, remaining))
                    if not block:
                        break
                    try:
                        self.wfile.write(block)
                    except (BrokenPipeError, ConnectionResetError):
                        break
                    remaining -= len(block)

        def do_POST(self):
            origin = self.headers.get("Origin")
            if not self.valid_host() or self.headers.get("X-ClipMac-Token") != csrf or (origin and urlparse(origin).netloc not in allowed_hosts):
                return self.send({"error": "Bitte die lokale ClipMac-Seite verwenden."}, 403)
            try:
                length = int(self.headers.get("Content-Length", 0))
                path = urlparse(self.path).path
                if path == "/api/import":
                    require_live("Video importieren")
                    from .imports import receive
                    params = parse_qs(urlparse(self.path).query)
                    self.connection.settimeout(30)
                    result = receive(engine.store, self.rfile, length,
                                     params.get("channel_id", [""])[0], params.get("title", [""])[0],
                                     params.get("description", [""])[0])
                    return self.send(result)
                if not 0 < length <= 65536:
                    raise ValueError("Ungültige Anfragegröße")
                body = json.loads(self.rfile.read(length))
                path = urlparse(self.path).path
                if DEVELOPMENT and path not in {"/api/settings", "/api/report", "/api/report-withdraw", "/api/rating", "/api/pause", "/api/skip"}:
                    require_live("Kontozugriff oder Automatik")
                if path == "/api/insights/refresh":
                    result = insights.request_refresh(channel_id=body.get("channel_id", ""),
                                                      period=body.get("period", "28"))
                    return self.send(result)
                elif path == "/api/analytics/connect":
                    from . import analytics_auth
                    channel_id = body.get("channel_id", "")
                    if channel_id not in {a["id"] for a in accounts.snapshot()["items"]}:
                        raise ValueError("Bitte einen bereits verbundenen YouTube-Kanal wählen.")
                    if not oauth_claim.acquire(blocking=False):
                        raise ValueError("Anmeldung läuft bereits im Browser.")
                    analytics_auth_state.update(error="", channel_id=channel_id)
                    analytics_running.set()
                    def analytics_connect():
                        try:
                            analytics_auth.connect(channel_id)
                            insights.request_refresh(channel_id=channel_id, period="28")
                            engine.store.log("Lesender YouTube-Analytics-Zugang verbunden.")
                        except Exception as exc:
                            from .youtube_analytics import safe_error
                            analytics_auth_state["error"] = str(safe_error(exc))
                            engine.store.log(analytics_auth_state["error"])
                        finally:
                            analytics_running.clear()
                            oauth_claim.release()
                    threading.Thread(target=analytics_connect, daemon=True).start()
                    return self.send({"ok": True})
                elif path == "/api/profiles/save":
                    if auth_running.is_set():
                        raise ValueError("Bitte die Google-Anmeldung zuerst abschließen.")
                    with engine.auth_lock:
                        channel_id = body.get("channel_id")
                        if any(j["status"] == "uploading" and j.get("target_channel_id") == channel_id for j in engine.store.rows()):
                            raise ValueError("Bitte den laufenden Upload dieses Kanals abschließen lassen.")
                        profiles.save(channel_id, {k:v for k,v in body.items() if k != "channel_id"})
                        engine.scan_requested.set()
                    return self.send({"ok": True})
                elif path == "/api/publishing-plan":
                    from . import publishing_plan
                    if engine.active.is_set():
                        raise ValueError("Bitte die Automatik vor einer neuen Planung pausieren.")
                    with engine.auth_lock:
                        cfg = profiles.config_for(body.get("channel_id", ""))
                        if not cfg:
                            raise ValueError("Bitte einen verbundenen Zielkanal wählen.")
                        result = publishing_plan.create(engine.store, cfg, body.get("entries"))
                    return self.send(result)
                elif path == "/api/publishing-plan/start":
                    with engine.auth_lock:
                        return self.send(engine.start_publishing_plan())
                elif path == "/api/jobs/schedule":
                    engine.store.schedule(body.get("id"), body.get("not_before"))
                    return self.send({"ok": True})
                elif path == "/api/accounts/activate":
                    if engine.active.is_set() or auth_running.is_set():
                        raise ValueError("Bitte die Automatik pausieren und laufende Anmeldung abschließen.")
                    with engine.auth_lock:
                        if any(j["status"] in {"uploading", "upload_unknown", "editing", "downloading"} for j in engine.store.rows()):
                            raise ValueError("Laufende Verarbeitung oder unklaren Upload zuerst abschließen lassen.")
                        engine.store.bind_unassigned(accounts.snapshot().get("active_id", ""))
                        accounts.activate(body.get("channel_id"))
                        engine.store.bind_unassigned(body.get("channel_id"))
                        engine.last_scan = 0
                    engine.store.log("Aktiver YouTube-Kanal gewechselt. Vorhandene Clips behalten ihren Zielkanal.")
                elif path == "/api/telegram/configure":
                    return self.send(telegram.configure(body.get("token")))
                elif path == "/api/tiktok/start":
                    tiktok.start("upload")
                elif path == "/api/tiktok/stop":
                    tiktok.stop()
                elif path == "/api/tiktok/check":
                    tiktok.start("check")
                elif path == "/api/tiktok/connect":
                    tiktok.start("connect")
                elif path == "/api/start":
                    engine.start()
                elif path == "/api/pause":
                    engine.pause()
                elif path == "/api/scan":
                    if not engine.active.is_set():
                        raise ValueError("Bitte zuerst die Automatik starten.")
                    engine.scan_requested.set()
                elif path == "/api/settings":
                    from .state import save_settings
                    if auth_running.is_set():
                        raise ValueError("Bitte die laufende Google-Anmeldung abschließen.")
                    saved = save_settings(body)
                    if saved.get("channel_id"):
                        profiles.save(saved["channel_id"], {k:saved[k] for k in body if k in profiles.FIELDS and k in saved})
                elif path == "/api/twitch":
                    if not body.get("client_id", "").strip() or not body.get("client_secret", "").strip():
                        raise ValueError("Client-ID und Client-Secret fehlen.")
                    atomic_json(RUNTIME / "credentials" / "twitch.json",
                                {"client_id": body["client_id"].strip(), "client_secret": body["client_secret"].strip()}, private=True)
                elif path == "/api/youtube-client":
                    if oauth_claim.locked():
                        raise ValueError("Anmeldung läuft bereits.")
                    publisher.save_client(body)
                elif path == "/api/youtube-connect":
                    if not oauth_claim.acquire(blocking=False):
                        raise ValueError("Anmeldung läuft bereits im Browser.")
                    engine.pause()
                    auth_error["message"] = ""
                    auth_running.set()
                    def auth():
                        try:
                            with engine.auth_lock:
                                title = publisher.connect()
                            engine.store.bind_unassigned(accounts.snapshot().get("active_id", ""))
                            engine.store.log(f"YouTube verbunden: {title}. Automatik bleibt zur Kontrolle pausiert.")
                        except Exception as exc:
                            auth_error["message"] = "Google-Anmeldung nicht abgeschlossen. Erneut verbinden oder Kontoeinrichtung prüfen."
                            engine.store.log(auth_error["message"])
                        finally:
                            auth_running.clear()
                            oauth_claim.release()
                    threading.Thread(target=auth, daemon=True).start()
                elif path == "/api/retry":
                    engine.retry(body["id"])
                elif path == "/api/skip":
                    engine.skip(body["id"])
                elif path == "/api/report":
                    report_id = engine.report_problem(body["id"], body.get("note"), body.get("position"))
                    return self.send({"ok": True, "report_id": report_id})
                elif path == "/api/report-withdraw":
                    engine.store.withdraw_report(body["report_id"])
                elif path == "/api/rating":
                    engine.store.rate(body["id"], body.get("value"))
                elif path == "/api/reconcile":
                    engine.reconcile(body["id"], body["video_id"])
                else:
                    return self.send({"error": "Nicht gefunden"}, 404)
                return self.send({"ok": True})
            except Exception as exc:
                return self.send({"error": str(exc)[:1000]}, 400)

    httpd = LocalHTTPServer(("127.0.0.1", port), Handler)
    sleep_guard = None
    if not DEVELOPMENT:
        sleep_guard = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        engine.launch()
        tiktok.launch()
        telegram.launch()
        insights.start()
    engine.store.log(f"ClipMac bereit: http://127.0.0.1:{port} – " +
                     ("gespeicherter Veröffentlichungsplan aktiv." if engine.active.is_set() else "Automatik ist pausiert."))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        insights.close()
        telegram.stop.set()
        tiktok.stop()
        tiktok.shutdown.set()
        engine.pause(persist=False)
        engine.shutdown.set()
        httpd.server_close()
        if sleep_guard:
            sleep_guard.terminate()


if __name__ == "__main__":
    serve()
