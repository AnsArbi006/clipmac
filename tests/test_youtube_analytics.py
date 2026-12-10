"""Synthetic optional Analytics consent, identity, coverage and error boundaries."""
from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from clipmac import analytics_auth as auth, youtube_analytics as ya

CHANNEL = "UC" + "a" * 22
OTHER = "UC" + "b" * 22


def credentials_payload():
    return {"token": "mock-access", "refresh_token": "mock-refresh",
            "client_id": "mock-client", "client_secret": "mock-secret",
            "token_uri": "https://oauth2.googleapis.com/token", "scopes": list(auth.SCOPES),
            "clipmac_channel_id": CHANNEL, "clipmac_connected_at": 123}


def fake_credentials():
    return SimpleNamespace(scopes=list(auth.SCOPES), granted_scopes=None, valid=True, expired=False,
                           refresh_token="mock-refresh", refresh=Mock(),
                           to_json=lambda: json.dumps(credentials_payload()))


def table(rows, dimension=None):
    names = ([dimension] if dimension else []) + list(ya.METRICS)
    return {"columnHeaders": [{"name": n} for n in names], "rows": rows}


def values(views=100):
    return [views, 8, 2, 1, 25.5, 15.3, 70.0, 3, 1]


class AnalyticsAuthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for target, value in [("RUNTIME", self.root), ("require_live", Mock())]:
            p = patch.object(auth, target, value); p.start(); self.addCleanup(p.stop)
        p = patch.object(auth.accounts, "_read", return_value={"accounts": {CHANNEL: {"id": CHANNEL}}})
        p.start(); self.addCleanup(p.stop)
        client = self.root / "credentials" / "youtube_client.json"
        client.parent.mkdir()
        client.write_text(json.dumps({"installed": {"client_id": "synthetic", "client_secret": "synthetic",
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token"}}))
        self.upload = self.root / "credentials" / "youtube" / (CHANNEL + ".json")
        self.upload.parent.mkdir(); self.upload.write_text("synthetic upload token must stay unchanged")

    def save_token(self, **changes):
        path = auth.token_path(CHANNEL); path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**credentials_payload(), **changes})); return path

    def test_status_is_local_missing_scopes_not_connected_and_no_secret_output(self):
        self.assertEqual(auth.status(CHANNEL)["state"], "not_connected")
        self.save_token(scopes=[auth.SCOPES[0]])
        self.assertEqual(auth.status(CHANNEL)["state"], "missing_scope")
        self.save_token()
        with patch.object(auth, "_services", side_effect=AssertionError("No network in status")):
            state = auth.status(CHANNEL)
        self.assertTrue(state["connected"]); self.assertFalse(state["verified"])
        self.assertNotIn("mock-access", json.dumps(state))
        self.assertNotIn("mock-refresh", json.dumps(state))
        self.assertEqual(auth.status(OTHER)["state"], "unknown_channel")
        self.assertEqual(auth.status("../path")["state"], "invalid_channel")

    def test_new_consent_saves_separate_private_file_without_registry_or_upload_changes(self):
        flow = Mock(); flow.run_local_server.return_value = fake_credentials()
        with patch("google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file", return_value=flow) as factory, \
             patch.object(auth, "_services", return_value=(Mock(), Mock())) as services, \
             patch.object(auth.accounts, "register") as register, patch.object(auth.accounts, "activate") as activate:
            state = auth.connect(CHANNEL)
        self.assertTrue(state["connected"])
        self.assertEqual(factory.call_args.args[1], auth.SCOPES)
        self.assertEqual(flow.run_local_server.call_args.kwargs["timeout_seconds"], 180)
        self.assertEqual(flow.run_local_server.call_args.kwargs["include_granted_scopes"], "false")
        self.assertEqual(services.call_args.args[1], CHANNEL)
        self.assertEqual(auth.token_path(CHANNEL).stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.upload.read_text(), "synthetic upload token must stay unchanged")
        register.assert_not_called(); activate.assert_not_called()
        self.assertFalse((self.root / "settings.json").exists())
        self.assertFalse((self.root / "youtube_accounts.json").exists())

    def test_failed_identity_or_partial_consent_preserves_existing_analytics_token(self):
        path = self.save_token(); original = path.read_bytes()
        for partial in (True, False):
            creds = fake_credentials()
            if partial:
                creds.granted_scopes = [auth.SCOPES[0]]
            flow = Mock(); flow.run_local_server.return_value = creds
            with patch("google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file", return_value=flow), \
                 patch.object(auth, "_services", side_effect=ya.AnalyticsError("identity_mismatch", "Wrong synthetic channel")):
                with self.assertRaises(ya.AnalyticsError): auth.connect(CHANNEL)
            self.assertEqual(path.read_bytes(), original)

    def test_remote_channel_validation_never_falls_through_to_another_account(self):
        data = Mock(); data.channels.return_value.list.return_value.execute.return_value = {"items": [{"id": OTHER}]}
        with patch("googleapiclient.discovery.build", return_value=data) as build, patch.object(auth, "_transport", return_value=Mock()):
            with self.assertRaises(ya.AnalyticsError) as error: auth._services(fake_credentials(), CHANNEL)
        self.assertEqual(error.exception.code, "identity_mismatch")
        self.assertEqual(build.call_count, 1)

    def test_existing_combined_google_grant_is_explicitly_rejected_not_silently_saved(self):
        path = self.save_token(); original = path.read_bytes()
        creds = fake_credentials()
        creds.granted_scopes = [*auth.SCOPES, "https://www.googleapis.com/auth/youtube.upload"]
        flow = Mock(); flow.run_local_server.return_value = creds
        with patch("google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file", return_value=flow), \
             patch.object(auth, "_services") as services:
            with self.assertRaises(ya.AnalyticsError) as error: auth.connect(CHANNEL)
        self.assertEqual(error.exception.code, "unexpected_scopes")
        self.assertIn("zusätzliche Rechte", str(error.exception))
        self.assertEqual(path.read_bytes(), original)
        services.assert_not_called()

    def test_refresh_writes_only_after_remote_identity_verification(self):
        path = self.save_token(); before = path.read_bytes()
        creds = fake_credentials(); creds.expired = True
        with patch("google.oauth2.credentials.Credentials.from_authorized_user_info", return_value=creds) as loader, \
             patch.object(auth, "_transport", return_value=Mock()), \
             patch.object(auth, "_services", side_effect=ya.AnalyticsError("identity_mismatch", "Mismatch")):
            with self.assertRaises(ya.AnalyticsError): auth.service_for_channel(CHANNEL)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(loader.call_args.kwargs, {})  # No invented requested scopes.
        creds.refresh.assert_called_once()
        with patch("google.oauth2.credentials.Credentials.from_authorized_user_info", return_value=creds), \
             patch.object(auth, "_transport", return_value=Mock()), \
             patch.object(auth, "_services", return_value=("data", "analytics")):
            self.assertEqual(auth.service_for_channel(CHANNEL), "analytics")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.upload.read_text(), "synthetic upload token must stay unchanged")

    def test_development_guard_blocks_before_oauth_or_token_reads(self):
        with patch.object(auth, "require_live", side_effect=RuntimeError("Entwicklungsmodus")), \
             patch.object(auth, "_account") as account:
            for fn in (auth.connect, auth.service_for_channel, auth.data_service_for_channel):
                with self.assertRaisesRegex(RuntimeError, "Entwicklungsmodus"): fn(CHANNEL)
            account.assert_not_called()


class YouTubeReportsTests(unittest.TestCase):
    def setUp(self):
        p = patch.object(ya, "require_live"); p.start(); self.addCleanup(p.stop)

    def service(self, handler):
        service = Mock()
        service.reports.return_value.query.side_effect = lambda **kwargs: Mock(execute=Mock(return_value=handler(kwargs)))
        return service

    def test_channel_totals_are_not_local_sums_hidden_and_missing_are_nullable(self):
        service = Mock()
        service.channels.return_value.list.return_value.execute.return_value = {"items": [{"id": CHANNEL,
            "snippet": {"publishedAt": "2020-01-02T03:00:00Z"},
            "statistics": {"viewCount": "10000", "subscriberCount": "1200", "hiddenSubscriberCount": True}}]}
        result = ya.fetch_channel_totals(service, CHANNEL, now=123)
        self.assertEqual(result["views"], 10000); self.assertIsNone(result["subscriber_count"])
        self.assertIsNone(result["video_count"]); self.assertTrue(result["subscriber_count_rounded"])
        self.assertEqual(result["channel_created_date"], "2020-01-01")
        self.assertEqual(result["observed_at"], 123)

    def test_more_than_200_video_ids_are_all_queried_without_channel_top_n(self):
        ids = [f"video{i:06}" for i in range(401)]
        calls = []
        def respond(q):
            calls.append(q)
            if q.get("dimensions") == "day": return table([["2026-12-01", *values(9000)]], "day")
            if "filters" not in q: return table([values(9000)])
            batch = q["filters"].split("==")[1].split(",")
            return table([[vid, *values(10)] for vid in batch], "video") if len(batch)>1 else table([values(10)])
        result = ya.fetch_reports(self.service(respond), CHANNEL, ids, "2026-12-01", "2026-12-07")
        self.assertEqual(len(result["videos"]), 401)
        self.assertEqual([len(q["filters"].split(",")) for q in calls if "filters" in q], [200,200,1])
        self.assertEqual(result["summary"]["views"], 9000)
        self.assertEqual(result["coverage"]["queried_videos"], 401)
        self.assertFalse(result["coverage"]["truncated"])
        self.assertFalse(result["coverage"]["period_complete"])
        self.assertEqual(result["timezone"], "America/Los_Angeles")

    def test_missing_rows_and_metrics_never_become_zero(self):
        def respond(q):
            if q.get("dimensions") == "day": return {"columnHeaders": [{"name":"day"},{"name":"views"}]}
            if "filters" in q: return table([])
            return {"columnHeaders":[{"name":"views"}], "rows":[[0]]}
        result = ya.fetch_reports(self.service(respond), CHANNEL, ["video000001"], "2026-12-01", "2026-12-07")
        self.assertEqual(result["summary"]["views"], 0)
        self.assertIsNone(result["summary"]["subscribersGained"])
        self.assertEqual(result["daily"], []); self.assertEqual(result["videos"], {})
        self.assertEqual(result["coverage"]["missing_video_ids"], ["video000001"])
        self.assertFalse(result["coverage"]["complete"])

    def test_daily_results_are_paginated_and_dates_not_filled(self):
        days = [(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(201)]
        indices = []
        def respond(q):
            if q.get("dimensions") != "day": return table([values()])
            indices.append(q["startIndex"]); offset=q["startIndex"]-1
            return table([[day,*values()] for day in days[offset:offset+200]], "day")
        result = ya.fetch_reports(self.service(respond), CHANNEL, [], "2026-01-01", "2026-08-01")
        self.assertEqual(indices, [1,201]); self.assertEqual(len(result["daily"]), 201)
        self.assertEqual(result["coverage"]["last_reported_day"], days[-1])

    def test_bad_period_ids_and_unexpected_api_identity_are_rejected(self):
        service = Mock()
        for ids, start, end in [(["../secret"], "2026-01-01", "2026-01-02"), ([], "2026-02-02", "2026-01-01")]:
            with self.assertRaises(ya.AnalyticsError): ya.fetch_reports(service, CHANNEL, ids, start, end)
        service.reports.assert_not_called()
        def respond(q):
            if q.get("dimensions") == "day": return table([], "day")
            if "filters" in q: return table([["wrong000001",*values()]], "video")
            return table([values()])
        with self.assertRaises(ya.AnalyticsError):
            ya.fetch_reports(self.service(respond), CHANNEL, ["video000001","video000002"], "2026-01-01", "2026-01-02")

    def test_raw_http_errors_are_classified_without_sensitive_payload(self):
        for code, reason, expected in [(403,"insufficientPermissions","missing_scope"),(403,"accessNotConfigured","api_disabled"),
                                        (403,"quotaExceeded","quota"),(401,"badToken","reauth_required"),(400,"badRequest","unsupported_query")]:
            error = RuntimeError("access_token=mock-secret")
            error.resp = SimpleNamespace(status=code)
            error.content = json.dumps({"error":{"message":"token=mock-secret","errors":[{"reason":reason}]}})
            result = ya.safe_error(error)
            self.assertEqual(result.code, expected)
            self.assertNotIn("mock-secret", str(result))
        self.assertIsNone(ya._number(float("nan")))
        self.assertIsNone(ya._number("inf"))
        self.assertIsNone(ya._number(-1))


if __name__ == "__main__":
    unittest.main()
