"""One-day budget exceptions use synthetic receipts, never real uploads."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from clipmac.daily_limit import ZONE, day_window
from clipmac.state import DEFAULTS, Store


A, B = "synthetic-channel-a", "synthetic-channel-b"


class DailyPublishExceptionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = datetime(2026, 12, 10, 22, tzinfo=ZONE).timestamp()
        self.cfg = {**DEFAULTS, "channel_id": A, "daily_publish_limit": 10,
                    "streamer_daily_limits": {}, "publish_batch_size": 1,
                    "daily_publish_exception": {"date": "2026-12-10", "extra": 2}}
        for target, kwargs in (("clipmac.state.RUNTIME", {"new": self.root}),
                               ("clipmac.state.settings", {"return_value": self.cfg}),
                               ("clipmac.state.time.time", {"return_value": self.now})):
            p = patch(target, **kwargs)
            p.start()
            self.addCleanup(p.stop)
        self.store = Store(self.root / "queue.sqlite")
        self.number = 0

    def add(self, owner=A, login="papaplatte"):
        self.number += 1
        clip_id = f"synthetic-exception-{self.number}"
        self.store.add({"id": clip_id, "streamer_login": login}, target_channel_id=owner)
        self.store.update(clip_id, "ready")
        return clip_id

    def seed(self, count, owner=A, login="papaplatte", at=None):
        ids = []
        for _ in range(count):
            clip_id = self.add(owner, login)
            self.store.update(clip_id, "published", youtube_id="video-" + clip_id,
                              published=self.now - 3601 if at is None else at)
            ids.append(clip_id)
        return ids

    def status(self, cfg=None, now=None):
        return self.store.daily_publish_status(self.cfg if cfg is None else cfg,
                                              self.now if now is None else now)

    def claim(self, clip_id, cfg=None):
        return self.store.transition(clip_id, "ready", "uploading", cfg=self.cfg if cfg is None else cfg)

    def confirm(self, clip_id, private=False):
        self.store.update(clip_id, "uploaded_private" if private else "published",
                          youtube_id="video-" + clip_id, published=self.now)

    def test_exactly_two_additional_claims_without_resetting_ten_receipts(self):
        self.seed(10)
        initial = self.status()
        self.assertEqual((initial["base_limit"], initial["limit"], initial["exception_extra"],
                          initial["exception_date"], initial["published"], initial["remaining"]),
                         (10, 12, 2, "2026-12-10", 10, 2))
        for private in (False, True):
            clip_id = self.add()
            self.assertTrue(self.claim(clip_id))
            self.confirm(clip_id, private=private)
        final = self.status()
        self.assertEqual((final["published"], final["remaining"], final["blocked"]), (12, 0, True))
        self.assertFalse(self.claim(self.add()))

    def test_missing_exception_keeps_existing_limit_and_counters(self):
        self.seed(10)
        cfg = {key: value for key, value in self.cfg.items() if key != "daily_publish_exception"}
        result = self.status(cfg)
        self.assertEqual((result["limit"], result["base_limit"], result["exception_extra"],
                          result["exception_date"], result["published"], result["remaining"]),
                         (10, 10, 0, None, 10, 0))
        self.assertFalse(self.claim(self.add(), cfg))

    def test_exception_starts_and_expires_at_berlin_midnight_not_utc(self):
        for label in ("2026-12-10", "2026-06-10"):
            with self.subTest(date=label):
                now = datetime.fromisoformat(label + "T12:00:00").replace(tzinfo=ZONE).timestamp()
                start, reset, _ = day_window(now)
                cfg = {**self.cfg, "daily_publish_exception": {"date": label, "extra": 2}}
                for at, limit in ((start - 1, 10), (start, 12), (reset - 1, 12), (reset, 10)):
                    result = self.status(cfg, at)
                    self.assertEqual(result["limit"], limit)
                    self.assertEqual(result["exception_date"], label if limit == 12 else None)

    def test_malformed_future_or_expired_exception_never_grants_slots(self):
        self.seed(10)
        invalid = [None, {}, [], "2026-12-10", {"date": "2026-12-10"}, {"extra": 2},
                   {"date": "2026-12-10", "extra": 2, "repeat": True}]
        for date in (None, 20261210, "20261210", "2026-W50-4", "2026-12-10T00:00:00",
                     "2026-12-10 ", "2026-02-30", "0000-12-10", "2026-12-09", "2026-12-11"):
            invalid.append({"date": date, "extra": 2})
        for extra in (None, True, False, 2.0, "2", -1, 0, 11, float("nan"), float("inf")):
            invalid.append({"date": "2026-12-10", "extra": extra})
        for value in invalid:
            with self.subTest(value=value):
                cfg = {**self.cfg, "daily_publish_exception": value}
                result = self.status(cfg)
                self.assertEqual((result["limit"], result["exception_extra"],
                                  result["exception_date"], result["remaining"]), (10, 0, None, 0))

    def test_valid_bonus_is_bounded_by_absolute_one_hundred(self):
        for base, extra, limit, applied in ((10, 1, 11, 1), (10, 10, 20, 10),
                                          (99, 2, 100, 1), (100, 2, 100, 0)):
            with self.subTest(base=base, extra=extra):
                cfg = {**self.cfg, "daily_publish_limit": base,
                       "daily_publish_exception": {"date": "2026-12-10", "extra": extra}}
                result = self.status(cfg)
                self.assertEqual((result["base_limit"], result["limit"], result["exception_extra"]),
                                 (base, limit, applied))

    def test_restart_and_gallery_deletion_preserve_exception_usage(self):
        original = self.seed(10)
        eleventh = self.add()
        self.assertTrue(self.claim(eleventh))
        self.confirm(eleventh)
        self.store.remove_confirmed_deleted(original[0], "video-" + original[0])
        self.store.remove_confirmed_deleted(eleventh, "video-" + eleventh)
        self.store = Store(self.store.path)
        self.assertEqual((self.status()["published"], self.status()["remaining"]), (11, 1))
        twelfth = self.add()
        self.assertTrue(self.claim(twelfth))
        self.confirm(twelfth)
        self.store = Store(self.store.path)
        self.assertEqual((self.status()["published"], self.status()["remaining"]), (12, 0))
        self.assertFalse(self.claim(self.add()))

    def test_unknown_reservation_stays_shared_and_prevents_parallel_uploads(self):
        self.seed(10)
        first, second = self.add(), self.add()
        self.assertTrue(self.claim(first))
        self.store.update(first, "upload_unknown")
        self.store = Store(self.store.path)
        result = self.status()
        self.assertEqual((result["published"], result["reserved"], result["remaining"]), (10, 1, 1))
        self.assertFalse(self.claim(second))
        tomorrow = self.status(now=result["reset_at"])
        self.assertEqual((tomorrow["limit"], tomorrow["exception_extra"],
                          tomorrow["published"], tomorrow["reserved"]), (10, 0, 0, 1))

    def test_exception_does_not_change_other_channel_or_source_quotas(self):
        self.seed(10)
        self.seed(10, owner=B)
        cfg = {**self.cfg, "streamer_daily_limits": {"papaplatte": 5, "ohnepixel": 5}}
        self.assertFalse(self.claim(self.add(), cfg))
        for _ in range(2):
            clip_id = self.add(login="ohnepixel")
            self.assertTrue(self.claim(clip_id, cfg))
            self.confirm(clip_id)
        result = self.status(cfg)
        self.assertEqual((result["published"], result["remaining"]), (12, 0))
        self.assertEqual(result["streamers"]["papaplatte"]["remaining"], 0)
        self.assertEqual(result["streamers"]["ohnepixel"]["remaining"], 3)
        other = {**cfg, "channel_id": B, "daily_publish_exception": {}}
        self.assertEqual((self.status(other)["limit"], self.status(other)["published"]), (10, 10))
        self.assertFalse(self.claim(self.add(owner=B, login="ohnepixel"), other))

    def test_exception_never_bypasses_anchored_hourly_limit(self):
        self.seed(7)
        self.seed(3, at=self.now)
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now,
               "publish_batch_interval_minutes": 60}
        result = self.status(cfg)
        self.assertEqual(result["remaining"], 2)
        self.assertTrue(result["hourly"]["blocked"])
        self.assertFalse(self.claim(self.add(), cfg))


if __name__ == "__main__":
    unittest.main()
