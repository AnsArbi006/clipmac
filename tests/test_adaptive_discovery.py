import json
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from clipmac import profiles
from clipmac.content_policy import discovery_windows, ranked_pool, rejection_reason
from clipmac.engine import Engine
from clipmac.state import DEFAULTS, Store, atomic_json


A = "UC" + "a" * 22
B = "UC" + "b" * 22


class AdaptiveDiscoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = datetime.now(timezone.utc)
        self.cfg = {**DEFAULTS, "channel_id": A, "channel_title": "Synthetic A", "enabled": True,
                    "streamers": ["papaplatte"], "lookback_hours": 7, "top_per_streamer": 2,
                    "selection_scope": "global", "auto_expand_lookback": True, "max_lookback_hours": 720,
                    "content_type": "clips", "require_split_facecam": False,
                    "telegram_approval_required": False, "publish_batch_size": 3}
        atomic_json(self.root / "settings.json", self.cfg)
        for target in ("clipmac.state.RUNTIME", "clipmac.engine.RUNTIME", "clipmac.profiles.RUNTIME"):
            self.patched(target, self.root)
        self.patched("clipmac.engine.settings", return_value=self.cfg)
        self.patched("clipmac.telegram_review.settings", return_value=self.cfg)
        self.patched("clipmac.profiles.accounts.snapshot", return_value={"items": [
            {"id": A, "title": "Synthetic A", "connected": True},
            {"id": B, "title": "Synthetic B", "connected": True}], "active_id": A})
        self.secrets = self.patched("clipmac.engine.secrets", return_value={"client_id": "synthetic", "client_secret": "synthetic"})
        self.client = Mock()
        self.api = self.patched("twitch_api.TwitchApiClient", return_value=self.client)
        self.client.resolve_broadcasters.side_effect = lambda logins: {login: login for login in logins}
        self.clips = []
        self.client.get_clips_for_broadcaster.side_effect = self.api_clips
        self.client._helix_get.return_value = {"data": []}
        self.store = Store(self.root / "queue.sqlite")
        self.engine = Engine(self.store)
        self.engine.active.set()

    def patched(self, target, *args, **kwargs):
        patcher = patch(target, *args, **kwargs)
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def clip(self, clip_id, hours=1, views=100, **changes):
        return {"id": clip_id, "created_at": (self.now - timedelta(hours=hours)).isoformat(),
                "streamer_login": "papaplatte", "broadcaster_name": "Synthetic", "title": "Test",
                "duration": 20, "video_id": "", "view_count": views, **changes}

    def api_clips(self, broadcaster, start, end):
        return [deepcopy(c) for c in self.clips if c["streamer_login"] == broadcaster
                and start <= datetime.fromisoformat(c["created_at"]) <= end]

    def known(self, clip, status="failed", owner=A):
        self.store.add(clip, target_channel_id=owner)
        self.store.update(clip["id"], status)

    def ready(self, clip):
        self.known(clip, "ready")
        video = self.root / "synthetic.mp4"
        video.write_bytes(b"synthetic")
        self.store.update(clip["id"], "ready", result={"file": str(video), "metadata": {"title": "Test"}})

    def test_known_states_tombstones_and_vod_overlap_do_not_spend_top_slots(self):
        known = [self.clip("known" + str(i), views=1000-i)
                 for i in range(5)]
        for clip, status in zip(known, ("failed", "skipped", "policy_blocked", "published", "uploaded_private")):
            self.known(clip, status)
        removed = self.clip("deleted", views=2000, video_id="vod", vod_offset=100)
        self.known(removed, "published")
        self.store.update("deleted", "published", youtube_id="synthetic-deleted")
        self.store.remove_confirmed_deleted("deleted", "synthetic-deleted")
        overlap = self.clip("overlap", views=1800, video_id="vod", vod_offset=105)
        too_short = self.clip("short", views=1700, duration=2)
        self.clips = known + [removed, overlap, too_short, self.clip("new_b", views=20),
                             self.clip("new_a", views=30), self.clip("new_c", views=10)]
        result = self.engine.discover(cfg=self.cfg)
        self.assertEqual(result["search_windows"], [7])
        self.assertEqual(result["added"], 2)
        self.assertEqual(result["channels"]["papaplatte"]["top_ids"], ["new_a", "new_b"])
        self.assertEqual({j["id"] for j in self.store.rows("queued")}, {"new_a", "new_b"})
        self.assertIsNone(self.store.get("overlap"))
        self.assertIsNone(self.store.get("deleted"))
        self.assertEqual(self.store.get("known0")["status"], "failed")
        self.assertEqual(self.store.get("known1")["status"], "skipped")
        self.assertEqual(self.store.get("known2")["status"], "policy_blocked")

    def test_shortest_window_with_unseen_clip_wins_over_older_higher_views(self):
        known = self.clip("known", views=1000)
        self.known(known)
        self.clips = [known, self.clip("yesterday", hours=12, views=20), self.clip("older", hours=48, views=10000)]
        result = self.engine.discover(cfg=self.cfg)
        self.assertEqual(result["search_windows"], [7, 24])
        self.assertEqual(result["search_horizon_hours"], 24)
        selected = self.store.get("yesterday")
        self.assertEqual(selected["clip"]["discovery_lookback_hours"], 24)
        self.assertFalse(rejection_reason(selected["clip"], self.cfg, self.now))
        self.assertIsNone(self.store.get("older"))
        self.assertEqual(self.client.get_clips_for_broadcaster.call_count, 2)

    def test_exact_cap_and_thirty_day_ceiling_exhaust_without_new_jobs(self):
        self.clips = [self.clip("outside", hours=31 * 24, views=10000)]
        result = self.engine.discover(cfg=self.cfg)
        self.assertEqual(result["search_windows"], [7, 24, 72, 168, 336, 720])
        self.assertEqual(result["reason"], "exhausted")
        self.assertEqual(result["added"], 0)
        self.assertEqual(self.store.rows(), [])
        self.assertEqual(discovery_windows({**self.cfg, "max_lookback_hours": 100}), [7, 24, 72, 100])
        self.assertEqual(discovery_windows({**self.cfg, "lookback_hours": 24, "max_lookback_hours": 24}), [24])
        for cap in (0, 6, 721, True):
            with self.assertRaises(ValueError):
                discovery_windows({**self.cfg, "max_lookback_hours": cap})

    def test_each_outstanding_status_blocks_before_credentials_or_network(self):
        for status in ("queued", "downloading", "editing", "ready", "uploading", "upload_unknown"):
            with self.subTest(status=status):
                clip = self.clip("backlog_" + status)
                self.known(clip, status)
                result = self.engine.discover(cfg=self.cfg)
                self.assertEqual(result["reason"], "backlog")
                self.assertEqual(result["search_windows"], [])
                self.secrets.assert_not_called()
                self.api.assert_not_called()
                self.store.update(clip["id"], "skipped")

    def test_backlog_is_per_channel_while_known_clip_dedup_remains_global(self):
        other = self.clip("other_channel", views=1000)
        self.known(other, "upload_unknown", owner=B)
        self.clips = [other, self.clip("ours")]
        result = self.engine.discover(cfg=self.cfg)
        self.assertEqual(result["added"], 1)
        self.assertEqual(self.store.get("ours")["target_channel_id"], A)
        self.assertEqual(self.store.get("other_channel")["status"], "upload_unknown")

    def test_per_streamer_limit_and_duplicate_response_ids(self):
        cfg = {**self.cfg, "streamers": ["papaplatte", "trymacs"], "selection_scope": "per_streamer", "top_per_streamer": 1}
        top = self.clip("top", views=1000)
        self.clips = [top, deepcopy(top), self.clip("lower", views=20),
                      self.clip("other", views=50, streamer_login="trymacs")]
        result = self.engine.discover(cfg=cfg)
        self.assertEqual(result["added"], 2)
        self.assertEqual({j["id"] for j in self.store.rows()}, {"top", "other"})

    def test_second_discovery_cannot_grow_an_outstanding_queue(self):
        self.clips = [self.clip("first", views=100), self.clip("second", views=90), self.clip("third", views=80)]
        self.engine.discover(cfg=self.cfg)
        calls = self.api.call_count
        result = self.engine.discover(cfg=self.cfg)
        self.assertEqual(result["reason"], "backlog")
        self.assertEqual(self.api.call_count, calls)
        self.assertIsNone(self.store.get("third"))

    def test_adaptive_marker_never_widens_discovery_ranking(self):
        old = self.clip("old", hours=20, discovery_lookback_hours=720)
        self.assertFalse(rejection_reason(old, self.cfg, self.now))
        self.assertEqual(ranked_pool([old], self.cfg, 10, self.now), [])
        for changes in ({"auto_expand_lookback": False}, {"max_lookback_hours": 12},
                        {"content_type": "kids"}):
            self.assertTrue(rejection_reason(old, {**self.cfg, **changes}, self.now))
        for horizon in (None, True, "720", 721, 0):
            self.assertTrue(rejection_reason({**old, "discovery_lookback_hours": horizon}, self.cfg, self.now))
        self.assertTrue(rejection_reason(self.clip("future", hours=-1, discovery_lookback_hours=720), self.cfg, self.now))

    def test_saved_horizon_still_bounds_later_publication(self):
        old = self.clip("old", hours=25, discovery_lookback_hours=24)
        self.assertTrue(rejection_reason(old, self.cfg, self.now))
        self.assertFalse(rejection_reason({**old, "discovery_lookback_hours": 72}, self.cfg, self.now))

    def test_process_fetches_tightened_profile_before_download(self):
        old = self.clip("old", hours=20, discovery_lookback_hours=24)
        self.known(old, "queued")
        tightened = {**self.cfg, "max_lookback_hours": 12}
        with patch("clipmac.engine.profiles.config_for", return_value=tightened), \
             patch("clipmac.engine.media.download") as download:
            self.engine.process_one(self.store.get("old"), cfg=self.cfg)
        download.assert_not_called()
        self.assertEqual(self.store.get("old")["status"], "policy_blocked")

    def test_publish_rechecks_current_cap_after_authentication(self):
        old = self.clip("old", hours=20, discovery_lookback_hours=24)
        self.ready(old)
        with patch("clipmac.engine.profiles.config_for", return_value={**self.cfg, "max_lookback_hours": 12}), \
             patch("clipmac.engine.publisher.service_for_channel") as auth, \
             patch("clipmac.engine.publisher.upload") as upload:
            self.engine.publish_one(cfg=self.cfg)
        auth.assert_called_once_with(A)
        upload.assert_not_called()
        self.assertEqual(self.store.get("old")["status"], "policy_blocked")

    def test_profiles_default_to_opt_out_and_validate_combined_settings(self):
        # Existing installations may have neither field in their stored profile.
        stored = {k: v for k, v in self.cfg.items() if k not in {"auto_expand_lookback", "max_lookback_hours"}}
        atomic_json(self.root / "channel_profiles.json", {"version": 1, "profiles": {A: stored}})
        items = {p["channel_id"]: p for p in profiles.list_profiles()}
        self.assertFalse(items[A]["auto_expand_lookback"])
        self.assertEqual(items[A]["max_lookback_hours"], 720)
        for changes in ({"auto_expand_lookback": 1}, {"max_lookback_hours": True},
                        {"max_lookback_hours": 721}, {"auto_expand_lookback": True, "max_lookback_hours": 6}):
            with self.assertRaises(ValueError):
                profiles.save(A, changes)
        profiles.save(A, {"auto_expand_lookback": True, "max_lookback_hours": 24})
        with self.assertRaises(ValueError):
            profiles.save(A, {"lookback_hours": 72})
        self.assertEqual(profiles.config_for(A)["lookback_hours"], 7)
        self.assertEqual(profiles.config_for(A)["max_lookback_hours"], 24)
        self.assertEqual(profiles.config_for(B)["max_lookback_hours"], 720)
        saved = json.loads((self.root / "channel_profiles.json").read_text())
        self.assertTrue(saved["profiles"][A]["auto_expand_lookback"])


if __name__ == "__main__":
    unittest.main()
