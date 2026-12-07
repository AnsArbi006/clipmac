import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from clipmac.daily_limit import ZONE, day_window
from clipmac.engine import Engine
from clipmac.scheduling import batch_job
from clipmac.state import DEFAULTS, Store, save_settings


A, B = "synthetic-channel-a", "synthetic-channel-b"


class DailyPublishLimitTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = time.time()
        self.cfg = {**DEFAULTS, "channel_id": A, "channel_title": "Synthetic", "enabled": True,
                    "streamers": ["papaplatte"], "lookback_hours": 720,
                    "daily_publish_limit": 10, "publish_batch_size": 1,
                    "telegram_approval_required": False, "require_split_facecam": False}
        for target in ("clipmac.state.RUNTIME", "clipmac.engine.RUNTIME"):
            self.patched(target, self.root)
        for target in ("clipmac.state.settings", "clipmac.engine.settings", "clipmac.telegram_review.settings"):
            self.patched(target, return_value=self.cfg)
        self.store = Store(self.root / "queue.sqlite")
        self.engine = Engine(self.store)
        self.engine.active.set()
        self.counter = 0

    def patched(self, target, *args, **kwargs):
        p = patch(target, *args, **kwargs)
        result = p.start()
        self.addCleanup(p.stop)
        return result

    def add(self, owner=A):
        self.counter += 1
        cid = "synthetic" + str(self.counter)
        clip = {"id": cid, "created_at": datetime.fromtimestamp(self.now - 60, ZONE).isoformat(),
                "streamer_login": "papaplatte", "broadcaster_name": "Synthetic", "view_count": 100,
                "duration": 20, "title": "Test"}
        self.store.add(clip, target_channel_id=owner)
        video = self.root / (cid + ".mp4")
        video.write_bytes(b"synthetic")
        self.store.update(cid, "ready", result={"file": str(video), "metadata": {"title": "Test"}})
        return cid

    def seed(self, count, owner=A, privacy="published", at=None):
        ids = []
        at = self.now - 1 if at is None else at
        for _ in range(count):
            cid = self.add(owner)
            self.store.update(cid, privacy, published=at, youtube_id="video-" + cid)
            ids.append(cid)
        return ids

    def claim(self, cid, cfg=None, now=None):
        with patch("clipmac.state.time.time", return_value=self.now if now is None else now):
            return self.store.transition(cid, "ready", "uploading", cfg=cfg or self.cfg)

    def test_nine_then_tenth_private_upload_blocks_eleventh(self):
        self.seed(9)
        tenth, eleventh = self.add(), self.add()
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["remaining"], 1)
        self.assertTrue(self.claim(tenth))
        status = self.store.daily_publish_status(self.cfg, self.now)
        self.assertEqual((status["published"], status["reserved"], status["remaining"]), (9, 1, 0))
        self.store.update(tenth, "uploaded_private", published=self.now, youtube_id="private-video")
        status = self.store.daily_publish_status(self.cfg, self.now)
        self.assertEqual((status["published"], status["reserved"], status["remaining"]), (10, 0, 0))
        self.assertFalse(self.claim(eleventh))
        self.assertIsNone(self.store.ready_to_publish(self.now, 0, self.cfg))
        self.assertEqual(self.store.next_publish(self.now, 0, self.cfg), status["reset_at"])

    def test_parallel_claims_cannot_consume_last_slot_twice(self):
        self.seed(9)
        clips = [self.add(), self.add()]
        barrier = threading.Barrier(2)

        def claim(cid):
            barrier.wait(timeout=5)
            return self.store.transition(cid, "ready", "uploading", cfg=self.cfg)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, clips))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["reserved"], 1)

    def test_additive_migration_keeps_already_over_limit_history(self):
        self.seed(12)
        # Simulate the old schema's populated jobs but no publication ledger.
        with self.store.db() as db:
            db.execute("DROP TABLE publication_ledger")
        reopened = Store(self.store.path)
        status = reopened.daily_publish_status(self.cfg, self.now)
        self.assertEqual((status["published"], status["remaining"]), (12, 0))
        self.assertTrue(status["blocked"])
        self.assertEqual(len(reopened.rows()), 12)

    def test_restart_and_gallery_deletion_cannot_reset_daily_count(self):
        ids = self.seed(10)
        self.store.remove_confirmed_deleted(ids[0], "video-" + ids[0])
        reopened = Store(self.store.path)
        self.assertIsNone(reopened.get(ids[0]))
        self.assertEqual(reopened.daily_publish_status(self.cfg, self.now)["published"], 10)
        self.assertFalse(self.claim(self.add()))

    def test_legacy_deleted_is_only_an_uncertain_reservation_on_deletion_day(self):
        with self.store.db() as db:
            db.execute("INSERT INTO deleted_clips VALUES (?,?,?,?)",
                       ("old-deleted", json.dumps({"id": "old-deleted"}), "old-youtube", self.now))
        reopened = Store(self.store.path)
        today = reopened.daily_publish_status(self.cfg, self.now)
        self.assertEqual((today["published"], today["reserved"], today["legacy_reserved"]), (0, 1, 1))
        tomorrow = reopened.daily_publish_status(self.cfg, today["reset_at"])
        self.assertEqual((tomorrow["published"], tomorrow["reserved"], tomorrow["remaining"]), (0, 0, 10))
        self.assertTrue(self.claim(self.add()))

    def test_calendar_midnight_and_dst_are_not_rolling_twenty_four_hours(self):
        for date, expected_hours in (("2026-03-29T12:00:00", 23), ("2026-10-25T12:00:00", 25),
                                     ("2026-12-06T12:00:00", 24)):
            with self.subTest(date=date):
                now = datetime.fromisoformat(date).replace(tzinfo=ZONE).timestamp()
                start, reset, label = day_window(now)
                self.assertEqual((reset - start) / 3600, expected_hours)
                self.assertEqual(label, date[:10])
        _, midnight, _ = day_window(self.now)
        self.seed(10, at=midnight - 1)
        self.assertTrue(self.store.daily_publish_status(self.cfg, midnight - 0.1)["blocked"])
        self.assertEqual(self.store.daily_publish_status(self.cfg, midnight)["remaining"], 10)
        self.assertTrue(self.claim(self.add(), now=midnight))

    def test_target_channels_have_separate_budgets_and_owner_guard(self):
        self.seed(10, owner=A)
        cfg_b = {**self.cfg, "channel_id": B}
        self.assertEqual(self.store.daily_publish_status(cfg_b, self.now)["remaining"], 10)
        ours, theirs = self.add(A), self.add(B)
        self.assertFalse(self.claim(ours, cfg_b))
        self.assertTrue(self.claim(theirs, cfg_b))
        self.assertTrue(self.store.daily_publish_status(self.cfg, self.now)["blocked"])

    def test_unknown_reservations_survive_midnight_restart_and_status_reset(self):
        cid, following = self.add(), self.add()
        self.assertTrue(self.claim(cid, now=self.now - 86400))
        self.store.update(cid, "upload_unknown")
        self.store = Store(self.store.path)
        self.store.recover()
        status = self.store.daily_publish_status(self.cfg, self.now)
        self.assertEqual((status["published"], status["reserved"], status["remaining"]), (0, 1, 9))
        self.assertFalse(self.claim(following))
        # A local state rewrite is not proof the remote upload failed.
        self.store.update(cid, "ready")
        self.assertFalse(self.claim(following))
        self.store.update(cid, "published", published=self.now, youtube_id="confirmed")
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["reserved"], 0)
        self.assertTrue(self.claim(following))

    def test_explicit_rejection_releases_only_a_live_claim(self):
        self.seed(9)
        first, next_clip = self.add(), self.add()
        self.assertTrue(self.claim(first))
        self.store.reject_upload(first, "Explicit quota rejection")
        self.assertEqual(self.store.get(first)["status"], "ready")
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["reserved"], 0)
        self.assertTrue(self.claim(next_clip))
        self.store.update(next_clip, "upload_unknown")
        self.store.reject_upload(next_clip, "Not a verified rejection")
        self.assertEqual(self.store.get(next_clip)["status"], "upload_unknown")
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["reserved"], 1)

    def test_new_batches_and_refills_cannot_pass_daily_cap(self):
        # Keep the synthetic earlier pack in the same calendar day even when
        # the test itself runs just after midnight.
        self.now = day_window(self.now)[0] + 12 * 3600
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": day_window(self.now)[0]}
        self.seed(9, at=self.now - 3601)
        for _ in range(3):
            self.add()
        chosen = batch_job(self.store, self.now, cfg)
        self.assertIsNotNone(chosen)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM publish_batch_items").fetchone()[0], 1)
        self.assertTrue(self.claim(chosen["id"], cfg))
        self.store.update(chosen["id"], "published", published=self.now, youtube_id="tenth")
        self.assertIsNone(batch_job(self.store, self.now + 1, cfg))
        self.assertIsNone(batch_job(self.store, self.now + 3600, cfg))

    def test_fresh_limit_after_oauth_prevents_upload(self):
        self.seed(9)
        cid = self.add()
        tighter = {**self.cfg, "daily_publish_limit": 9}
        with patch("clipmac.engine.profiles.config_for", return_value=tighter), \
             patch("clipmac.engine.publisher.service_for_channel") as auth, \
             patch("clipmac.engine.publisher.upload") as upload:
            self.engine.publish_one(cfg=self.cfg)
        auth.assert_called_once_with(A)
        upload.assert_not_called()
        self.assertEqual(self.store.get(cid)["status"], "ready")
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["reserved"], 0)

    def test_report_and_not_before_gates_still_apply_inside_claim(self):
        cid = self.add()
        self.store.schedule(cid, self.now + 60)
        self.assertFalse(self.claim(cid))
        self.store.schedule(cid, 0)
        report = self.store.add_report(cid, "The camera is missing", None, self.cfg)
        self.assertFalse(self.claim(cid))
        self.store.withdraw_report(report)
        self.assertTrue(self.claim(cid))

    def test_daily_reset_does_not_shorten_a_longer_batch_pause(self):
        self.now = datetime(2026, 12, 6, 23, 0, tzinfo=ZONE).timestamp()
        self.seed(10, at=self.now)
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_interval_minutes": 720}
        with self.store.db() as db:
            db.execute("INSERT INTO publish_batches(created,finished,target_channel_id) VALUES (?,?,?)",
                       (self.now, self.now, A))
        self.assertEqual(self.store.next_publish(self.now, 0, cfg), self.now + 12 * 3600)

    def test_settings_validate_strict_daily_limit(self):
        for value in (0, 101, True, 1.5, "10", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                save_settings({"daily_publish_limit": value})
        self.assertEqual(save_settings({"daily_publish_limit": 7})["daily_publish_limit"], 7)


if __name__ == "__main__":
    unittest.main()
