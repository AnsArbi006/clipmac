"""Isolated observer tests: no production process, credential or database access."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from email.message import Message
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from clipmac import mobile

NOW = 1800000000


def fixture(count=2):
    videos, jobs = [], []
    for i in range(count):
        clip_id = f"clip-{i}"
        videos.append({"id": clip_id, "youtube_id": f"{i:011d}", "title": f"Video {i}",
                       "channel_id": "channel-a", "streamer_login": "papaplatte", "streamer": "Papaplatte",
                       "status": "published", "published_at": NOW-i, "counts_toward_totals": True,
                       "thumbnail_url": "https://untrusted.test/private?token=hidden",
                       "stats": {"availability": "public", "views": i*10, "likes": i,
                                 "observed_at": NOW-300, "stale": False}})
        jobs.append({"id": clip_id, "status": "published", "target_channel_id": "channel-a",
                     "clip": {"title": f"Video {i}", "streamer_login": "papaplatte"},
                     "result": {"file": "/" + "Users/private/final.mp4", "metadata": {"title": f"Video {i}"}}})
    return {"active": True, "jobs": jobs, "settings": {"client_secret": "DO-NOT-EXPOSE"},
            "events": [{"message": "RAW-LOG-SECRET"}], "reports": [{"note": "PRIVATE-REPORT"}],
            "daily_publish": {"date": "2026-12-10", "limit": 10, "published": 3, "reserved": 1,
                              "remaining": 6, "reset_at": NOW+1000, "raw": "INTERNAL"},
            "studio": {"accounts": {"active_id": "channel-a"}, "profiles": [], "plan": {"items": []}},
            "insights": {"generated_at": NOW-1, "channels": [{"id": "channel-a", "title": "Kanal A", "active": True,
                         "stats": {"views": 100000, "subscribers": 1234, "video_count": 999,
                                   "observed_at": NOW-600, "stale": False}, "analytics": {}}], "videos": videos}}


class MobileProjectionTests(unittest.TestCase):
    def test_explicit_contract_omits_raw_metadata_paths_and_credentials(self):
        state = fixture()
        state["pair_url"] = "PAIR-SECRET"
        state["insights"]["videos"][0]["analytics"] = {"secret": "ANALYTICS-SECRET"}
        state["insights"]["channels"][0]["credentials"] = "ACCOUNT-SECRET"
        original = deepcopy(state)
        data = mobile.project_snapshot(state, NOW)
        text = json.dumps(data)
        for forbidden in ["DO-NOT-EXPOSE", "RAW-LOG-SECRET", "PRIVATE-REPORT", "PAIR-SECRET", "ANALYTICS-SECRET", "ACCOUNT-SECRET", "/Users/", "untrusted.test", '"settings"', '"events"', '"reports"']:
            self.assertNotIn(forbidden, text)
        self.assertEqual(state, original)
        self.assertEqual(data["source_at"], NOW-1)
        self.assertEqual(data["observed_at"], NOW)
        self.assertEqual(data["channels"][0]["stats"]["views"], 100000)
        self.assertEqual(data["aggregates"][0]["views"], 10)
        self.assertEqual(data["aggregates"][0]["observed_at"], NOW-300)
        self.assertEqual(data["published"][0]["thumbnail_url"], "https://i.ytimg.com/vi/00000000000/hqdefault.jpg")

    def test_confirmed_deduplicated_rows_only_and_null_not_zero(self):
        state = fixture(5)
        state["insights"]["videos"][1]["youtube_id"] = state["insights"]["videos"][0]["youtube_id"]
        state["insights"]["videos"][2]["status"] = "upload_unknown"
        state["insights"]["videos"][3]["stats"]["availability"] = "wrong_channel"
        state["insights"]["videos"][4]["stats"]["views"] = None
        data = mobile.project_snapshot(state, NOW)
        self.assertEqual(data["published_total"], 2)
        self.assertEqual(data["aggregates"][0]["measured"], 1)
        self.assertEqual(data["aggregates"][0]["views"], 0)
        self.assertIsNone(data["published"][1]["views"])
        self.assertTrue(data["aggregates"][0]["stale"])
        state["insights"]["videos"][0]["stats"]["views"] = None
        self.assertIsNone(mobile.project_snapshot(state, NOW)["aggregates"][0]["views"])

    def test_aggregate_is_complete_even_when_recent_list_is_limited(self):
        data = mobile.project_snapshot(fixture(65), NOW)
        self.assertEqual(len(data["published"]), mobile.PUBLISHED_LIMIT)
        self.assertEqual(data["published_total"], 65)
        self.assertTrue(data["published_truncated"])
        self.assertEqual(data["aggregates"][0]["published"], 65)
        self.assertEqual(data["aggregates"][0]["views"], sum(i*10 for i in range(65)))
        self.assertEqual(data["streamers"][0]["published"], 65)

    def test_private_status_and_hidden_subscribers_do_not_claim_publicity(self):
        state = fixture(1)
        state["insights"]["videos"][0]["status"] = "uploaded_private"
        state["insights"]["videos"][0]["stats"]["availability"] = "not_public"
        state["insights"]["channels"][0]["stats"]["hidden_subscribers"] = True
        data = mobile.project_snapshot(state, NOW)
        self.assertEqual(data["published"][0]["visibility"], "not_public")
        self.assertEqual(data["published"][0]["views"], 0)
        self.assertIsNone(data["channels"][0]["stats"]["subscribers"])

    def test_queue_and_budget_use_estimates_without_exposing_reasons(self):
        state = fixture(0)
        state["jobs"] = [{"id": "ready", "status": "ready", "target_channel_id": "channel-a",
                          "clip": {"streamer_login": "ohnepixel", "broadcaster_name": "ohnePixel", "title": "Ready"},
                          "error": "RAW-ERROR", "result": {"file": "/" + "Users/private/final.mp4"}}]
        state["studio"]["plan"]["items"] = [{"id": "ready", "estimated_at": NOW+50, "reason": "PRIVATE REASON"}]
        data = mobile.project_snapshot(state, NOW)
        self.assertEqual(data["queue"][0]["estimated_at"], NOW+50)
        self.assertEqual(data["next_slot"], {"at": NOW+50, "estimated": True})
        self.assertIsNone(data["queue"][0]["thumbnail_url"])
        self.assertEqual(data["budget"]["remaining"], 6)
        self.assertNotIn("RAW-ERROR", json.dumps(data))
        self.assertNotIn("PRIVATE REASON", json.dumps(data))
        state["active"] = False
        self.assertIsNone(mobile.project_snapshot(state, NOW)["next_slot"]["at"])

    def test_queue_active_jobs_are_not_displaced_by_historical_errors(self):
        state = fixture(0)
        state["active"] = False
        state["jobs"] = [{"id": f"a-failed-{i}", "status": "failed", "created": NOW-1000} for i in range(120)]
        state["jobs"].append({"id": "z-ready", "status": "ready", "created": NOW})
        data = mobile.project_snapshot(state, NOW)
        self.assertEqual(data["queue"][0]["id"], "z-ready")
        self.assertEqual(len(data["queue"]), 1)
        self.assertEqual(data["queue_total"], 1)
        self.assertEqual(data["counts"]["issues"], 120)
        self.assertFalse(data["queue_truncated"])
        self.assertFalse(data["known_error"])

    def test_notice_messages_are_fixed_not_raw_exception_messages(self):
        state = fixture(0)
        state["worker_errors"] = {"encoder": "Bearer DONT-EXPOSE"}
        state["channel_errors"] = {"secret-channel": "/" + "Users/private/token.json"}
        state["insights"]["channels"][0]["analytics"]["errors"] = {"28": "SECRET API ERROR"}
        data = mobile.project_snapshot(state, NOW)
        self.assertTrue(data["known_error"])
        self.assertEqual({notice["code"] for notice in data["notices"]}, {"attention", "statistics"})
        for secret in ["DONT-EXPOSE", "token.json", "SECRET API ERROR"]:
            self.assertNotIn(secret, json.dumps(data))

    def test_malformed_and_sensitive_title_fields_do_not_escape(self):
        state = fixture(1)
        state["insights"]["videos"][0]["title"] = "refresh_token=do-not-expose"
        state["insights"]["channels"][0]["title"] = "/" + "Users/private/name"
        state["insights"]["videos"][0]["stats"]["views"] = float("nan")
        data = mobile.project_snapshot(state, NOW)
        self.assertEqual(data["published"][0]["title"], "Clip ohne Titel")
        self.assertEqual(data["channels"][0]["title"], "channel-a")
        self.assertIsNone(data["published"][0]["views"])
        json.dumps(data, allow_nan=False)
        for invalid in [None, [], {}, {"active": "yes", "jobs": [], "insights": {}}]:
            with self.assertRaises(mobile.SnapshotUnavailable):
                mobile.project_snapshot(invalid, NOW)

    def test_module_import_does_not_import_app_or_open_runtime(self):
        run = subprocess.run([sys.executable, "-c", "import sys; import clipmac.mobile; assert 'clipmac.engine' not in sys.modules; assert 'clipmac.state' not in sys.modules; assert 'clipmac.publisher' not in sys.modules"], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)


class MobileCacheTests(unittest.TestCase):
    def test_cache_max_five_seconds_and_failure_never_serves_old_success(self):
        clock, calls = [0.0], []
        def loader():
            calls.append(1)
            if len(calls) > 1:
                raise TimeoutError("credential=DO-NOT-EXPOSE")
            return fixture()
        cache = mobile.MobileSnapshotCache(loader, clock=lambda: clock[0], wall_clock=lambda: NOW)
        self.assertTrue(cache.get()["available"])
        clock[0] = 4.999
        self.assertTrue(cache.get()["available"])
        self.assertEqual(len(calls), 1)
        clock[0] = 5
        with self.assertRaisesRegex(mobile.SnapshotUnavailable, "vorübergehend"):
            cache.get()
        self.assertIsNone(cache.cached)
        self.assertEqual(len(calls), 2)
        with self.assertRaises(mobile.SnapshotUnavailable):
            cache.get()
        self.assertEqual(len(calls), 2)

    def test_parallel_reads_use_one_upstream_read(self):
        calls = []
        def loader():
            calls.append(1)
            time.sleep(.02)
            return fixture()
        cache = mobile.MobileSnapshotCache(loader)
        with ThreadPoolExecutor(max_workers=8) as pool:
            values = list(pool.map(lambda _: cache.get(), range(8)))
        self.assertEqual(len(calls), 1)
        self.assertTrue(all(value["available"] for value in values))

    def test_fetch_is_fixed_get_without_proxy_or_redirects(self):
        headers = Message()
        headers["Content-Type"] = "application/json"
        class Response:
            status = 200
            def __init__(self): self.headers = headers
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, limit): return json.dumps(fixture()).encode()
        class Opener:
            def open(self, request, timeout):
                self.request, self.timeout = request, timeout
                return Response()
        opener = Opener()
        with patch.object(mobile, "build_opener", return_value=opener) as factory:
            mobile.fetch_local_state()
        self.assertEqual(opener.request.full_url, "http://127.0.0.1:8768/api/state")
        self.assertEqual(opener.request.get_method(), "GET")
        self.assertEqual(opener.timeout, 4)
        self.assertEqual(factory.call_args.args[0].proxies, {})
        self.assertIsInstance(factory.call_args.args[1], mobile._NoRedirect)
        with self.assertRaises(Exception):
            mobile._NoRedirect().redirect_request(None, None, 302, "", {}, "https://external.test/")


class MobileHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        for name in ["mobile.html", "mobile.js", "mobile.css"]:
            (self.path/name).write_text("synthetic " + name)
        self.calls = []
        def loader():
            self.calls.append(1)
            return fixture()
        self.cache = mobile.MobileSnapshotCache(loader)
        self.server = mobile.make_server(0, cache=self.cache, data_dir=self.path, asset_dir=self.path)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, method="GET", path="/api/mobile", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        conn.request(method, path, headers=headers or {})
        response = conn.getresponse()
        value = (response.status, dict(response.getheaders()), response.read())
        conn.close()
        return value

    def test_get_only_route_allowlist_and_headers(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for path in ["/", "/mobile.js", "/mobile.css", "/health", "/api/mobile"]:
            status, headers, body = self.request(path=path)
            self.assertEqual(status, 200, path)
            self.assertIn("no-store", headers["Cache-Control"])
            self.assertEqual(headers["X-Frame-Options"], "DENY")
            self.assertEqual(headers["Referrer-Policy"], "no-referrer")
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            self.assertIn("https://i.ytimg.com", headers["Content-Security-Policy"])
            self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(len(self.calls), 1)
        for path in ["/api/state", "/api/studio", "/api/telegram/state", "/api/tiktok/state", "/api/learning/export", "/video/clip-0", "/feedback/a/source-0.jpg", "/../runtime/settings.json", "/%61pi/mobile"]:
            self.assertEqual(self.request(path=path)[0], 404, path)
        self.assertEqual(len(self.calls), 1)

    def test_mutation_and_unknown_methods_are_405_without_upstream_call(self):
        for method in ["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT", "HEAD", "BREW"]:
            status, headers, _ = self.request(method, "/api/mobile")
            self.assertEqual(status, 405, method)
            self.assertEqual(headers["Allow"], "GET")
        self.assertEqual(self.calls, [])

    def test_host_absolute_target_and_duplicate_host_rejected(self):
        for host in ["evil.test", f"evil.test:{self.port}", "127.0.0.1", f"127.0.0.1:{self.port}.evil", f"localhost:{self.port}@evil.test"]:
            self.assertEqual(self.request(headers={"Host": host})[0], 403)
        self.assertEqual(self.request(path="http://external.test/api/mobile", headers={"Host": f"127.0.0.1:{self.port}"})[0], 400)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        conn.putrequest("GET", "/api/mobile", skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{self.port}")
        conn.putheader("Host", "evil.test")
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 403)
        conn.close()
        self.assertEqual(self.calls, [])

    def test_source_failure_is_503_without_raw_error_or_stale_payload(self):
        self.cache.loader = lambda: (_ for _ in ()).throw(RuntimeError("RAW-SECRET /Users/private"))
        status, _, body = self.request()
        self.assertEqual(status, 503)
        data = json.loads(body)
        self.assertFalse(data["available"])
        self.assertTrue(data["stale"])
        self.assertNotIn("published", data)
        self.assertNotIn("RAW-SECRET", body.decode())
        self.assertNotIn("/Users", body.decode())

    def test_connection_redirect_is_strict_and_online_only(self):
        statusfile = self.path / "mobile-access.json"
        for url in ["http://safe.trycloudflare.com", "https://safe.trycloudflare.com.evil.test", "https://user:pass@safe.trycloudflare.com", "https://safe.trycloudflare.com:443", "https://safe.trycloudflare.com/path", "https://safe.trycloudflare.com/?token=secret", "https://safe.trycloudflare.com/#secret", "https://extra.safe.trycloudflare.com", "javascript:alert(1)"]:
            statusfile.write_text(json.dumps({"state": "online", "url": url}))
            self.assertEqual(self.request(path="/connection")[0], 503, url)
        statusfile.write_text(json.dumps({"state": "connecting", "url": "https://calm-green.trycloudflare.com"}))
        self.assertEqual(self.request(path="/connection")[0], 503)
        statusfile.write_text(json.dumps({"state": "online", "url": "https://calm-green.trycloudflare.com"}))
        status, headers, _ = self.request(path="/connection")
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "https://calm-green.trycloudflare.com/")
        self.assertEqual(self.calls, [])


class MobileLockTests(unittest.TestCase):
    def test_lock_prevents_duplicates_and_releases_without_other_files(self):
        with tempfile.TemporaryDirectory() as temp:
            with mobile.observer_lock(temp):
                with self.assertRaisesRegex(RuntimeError, "läuft bereits"):
                    with mobile.observer_lock(temp):
                        pass
            with mobile.observer_lock(temp):
                pass
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["mobile-observer.lock"])

    def test_connection_rejects_symlink_and_oversized_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root/"other.json"
            target.write_text(json.dumps({"state": "online", "url": "https://calm-green.trycloudflare.com"}))
            link = root/"mobile-access.json"
            link.symlink_to(target)
            self.assertIsNone(mobile.connection_url(root))
            link.unlink()
            link.write_text("x" * 8193)
            self.assertIsNone(mobile.connection_url(root))


if __name__ == "__main__":
    unittest.main()
