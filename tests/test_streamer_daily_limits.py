"""Synthetic source budgets: no credentials, network or real video content."""
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from clipmac.daily_limit import ZONE, configured_streamer_limits, day_window, streamer_available
from clipmac.scheduling import batch_job
from clipmac.state import DEFAULTS, Store, save_settings


A, B = "synthetic-channel-a", "synthetic-channel-b"
P, O = "papaplatte", "ohnepixel"


class StreamerDailyLimitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = datetime(2026, 12, 10, 12, tzinfo=ZONE).timestamp()
        self.cfg = {**DEFAULTS, "channel_id": A, "streamers": [P, O],
                    "lookback_hours": 720, "streamer_daily_limits": {P: 5, O: 5},
                    "daily_publish_limit": 10, "publish_batch_size": 1,
                    "telegram_approval_required": False}
        for target, kwargs in (("clipmac.state.RUNTIME", {"new": self.root}),
                               ("clipmac.state.settings", {"return_value": self.cfg}),
                               ("clipmac.telegram_review.settings", {"return_value": self.cfg}),
                               ("clipmac.state.time.time", {"return_value": self.now})):
            p = patch(target, **kwargs)
            p.start()
            self.addCleanup(p.stop)
        self.store = Store(self.root / "queue.sqlite")
        self.number = 0

    def add(self, login=P, owner=A, views=100):
        self.number += 1
        cid = "synthetic-clip-" + str(self.number)
        self.store.add({"id": cid, "streamer_login": login, "view_count": views,
                        "created_at": datetime.fromtimestamp(self.now - 60, ZONE).isoformat()},
                       target_channel_id=owner)
        self.store.update(cid, "ready")
        return cid

    def seed(self, login, count, owner=A, at=None):
        ids = []
        for _ in range(count):
            cid = self.add(login, owner)
            self.store.update(cid, "published", published=self.now - 3601 if at is None else at,
                              youtube_id="video-" + cid)
            ids.append(cid)
        return ids

    def claim(self, cid, cfg=None, now=None):
        with patch("clipmac.state.time.time", return_value=self.now if now is None else now):
            return self.store.transition(cid, "ready", "uploading", cfg=cfg or self.cfg)

    def confirm(self, cid, now=None, private=False):
        self.store.update(cid, "uploaded_private" if private else "published",
                          published=self.now if now is None else now, youtube_id="video-" + cid)

    def pack(self, ids, cfg=None):
        cfg = cfg or self.cfg
        with self.store.db() as db:
            bid = db.execute("INSERT INTO publish_batches(created,target_channel_id) VALUES (?,?)",
                             (self.now, cfg["channel_id"])).lastrowid
            for position, cid in enumerate(ids):
                login = self.store.get(cid)["clip"]["streamer_login"]
                db.execute("INSERT INTO publish_batch_items VALUES (?,?,?,?)", (bid, position, cid, login))
        return bid

    def test_five_each_and_private_uploads_consume_same_quota(self):
        for login in (P, O):
            for n in range(5):
                cid = self.add(login)
                self.assertTrue(self.claim(cid))
                self.confirm(cid, private=n == 0)
            self.assertFalse(self.claim(self.add(login)))
        status = self.store.daily_publish_status(self.cfg, self.now)
        self.assertEqual((status["published"], status["remaining"]), (10, 0))
        for login in (P, O):
            self.assertEqual(status["streamers"][login],
                             {"limit": 5, "published": 5, "reserved": 0, "used": 5,
                              "remaining": 0, "blocked": True})

    def test_single_queue_skips_exhausted_source_and_prefers_underrepresented(self):
        self.seed(P, 4)
        older = self.add(P, views=99999)
        newer = self.add(O, views=1)
        self.assertEqual(self.store.ready_to_publish(self.now, 0, self.cfg)["id"], newer)
        self.assertTrue(self.claim(older))
        self.confirm(older)
        blocked = self.add(P)
        self.assertEqual(self.store.ready_to_publish(self.now, 0, self.cfg)["id"], newer)
        self.assertFalse(self.claim(blocked))
        self.assertTrue(self.claim(newer))

    def test_packs_balance_across_hours_without_exceeding_three(self):
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        for login in (P, O):
            for n in range(8):
                self.add(login, views=1000 - n if login == P else 1)
        posted = []
        for hour in range(4):
            now = self.now + 3600 * hour
            expected = 3 if hour < 3 else 1
            for _ in range(expected):
                job = self.store.ready_to_publish(now, 0, cfg)
                self.assertIsNotNone(job)
                self.assertTrue(self.claim(job["id"], cfg, now))
                self.confirm(job["id"], now)
                posted.append(job["clip"]["streamer_login"])
            self.assertIsNone(self.store.ready_to_publish(now + 1, 0, cfg))
        self.assertEqual(posted.count(P), 5)
        self.assertEqual(posted.count(O), 5)
        self.assertEqual(posted[:6], [P, O, P, O, P, O])

    def test_missing_other_source_never_lends_its_five_slots(self):
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        for _ in range(12):
            self.add(P)
        for hour, count in ((0, 3), (1, 2)):
            now = self.now + hour * 3600
            for _ in range(count):
                job = self.store.ready_to_publish(now, 0, cfg)
                self.assertTrue(self.claim(job["id"], cfg, now))
                self.confirm(job["id"], now)
            self.assertIsNone(batch_job(self.store, now + 1, cfg))
        self.assertIsNone(batch_job(self.store, self.now + 7200, cfg))
        daily = self.store.daily_publish_status(cfg, self.now + 7200)
        self.assertEqual((daily["streamers"][P]["remaining"], daily["streamers"][O]["remaining"]), (0, 5))

    def test_delayed_old_pack_cannot_add_a_second_pack_in_same_hour(self):
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        old = [self.add(P), self.add(O), self.add(P)]
        bid = self.pack(old)
        with self.store.db() as db:
            db.execute("UPDATE publish_batches SET created=? WHERE id=?", (self.now - 3600, bid))
        for login in (O, P, O):
            self.add(login)
        uploaded = []
        for seconds in range(3):
            now = self.now + seconds
            job = self.store.ready_to_publish(now, 0, cfg)
            self.assertIsNotNone(job)
            self.assertTrue(self.claim(job["id"], cfg, now))
            self.confirm(job["id"], now)
            uploaded.append(job["id"])
        self.assertIsNone(self.store.ready_to_publish(self.now + 3, 0, cfg))
        self.assertIsNone(batch_job(self.store, self.now + 3599, cfg))
        # A restart or removal of gallery entries must not reopen that hour.
        self.store.remove_confirmed_deleted(uploaded[0], "video-" + uploaded[0])
        self.store = Store(self.store.path)
        daily = self.store.daily_publish_status(cfg, self.now + 3)
        self.assertEqual((daily["hourly"]["published"], daily["hourly"]["remaining"]), (3, 0))
        self.assertEqual(self.store.next_publish(self.now + 3, 0, cfg), self.now + 3600)
        self.assertIsNotNone(self.store.ready_to_publish(self.now + 3600, 0, cfg))

    def test_atomic_claim_checks_hourly_budget_without_scheduler(self):
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        self.seed(P, 2, at=self.now)
        third, fourth = self.add(O), self.add(O)
        self.assertTrue(self.claim(third, cfg, self.now + 1))
        hourly = self.store.daily_publish_status(cfg, self.now + 1)["hourly"]
        self.assertEqual((hourly["published"], hourly["reserved"], hourly["remaining"]), (2, 1, 0))
        self.confirm(third, self.now + 1)
        self.assertFalse(self.claim(fourth, cfg, self.now + 2))
        self.assertTrue(self.claim(fourth, cfg, self.now + 3600))

    def test_parallel_claims_cannot_consume_last_hourly_slot_twice(self):
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        self.seed(P, 2, at=self.now)
        ids = [self.add(P), self.add(O)]
        barrier = threading.Barrier(2)

        def claim(cid):
            barrier.wait(timeout=5)
            return self.store.transition(cid, "ready", "uploading", cfg=cfg)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, ids))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.store.daily_publish_status(cfg, self.now)["hourly"]["remaining"], 0)

    def test_old_exhausted_members_are_replaced_without_resetting_jobs(self):
        self.seed(P, 5)
        cfg = {**self.cfg, "publish_batch_size": 3}
        blocked = [self.add(P), self.add(P)]
        other = self.add(O)
        self.pack(blocked + [other])
        replacement = self.add(O)
        job = batch_job(self.store, self.now, cfg)
        self.assertIn(job["id"], [other, replacement])
        self.assertEqual(job["clip"]["streamer_login"], O)
        for cid in blocked:
            self.assertEqual(self.store.get(cid)["status"], "ready")
            self.assertFalse(self.claim(cid, cfg))

    def test_exhausted_closed_pack_members_are_selectable_after_midnight(self):
        self.seed(P, 5)
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        blocked = [self.add(P), self.add(P)]
        self.pack(blocked)
        self.assertIsNone(batch_job(self.store, self.now, cfg))
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM publish_batch_items").fetchone()[0], 0)
        tomorrow = day_window(self.now)[1]
        job = batch_job(Store(self.store.path), tomorrow, cfg)
        self.assertIn(job["id"], blocked)
        self.assertTrue(self.claim(job["id"], cfg, tomorrow))

    def test_detaching_quota_blocked_slot_preserves_published_member_on_refill(self):
        published = self.seed(P, 5)
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        deferred = self.add(P)
        bid = self.pack([deferred, published[0]])
        self.assertIsNone(batch_job(self.store, self.now, cfg))
        new = self.add(O)
        self.assertEqual(batch_job(self.store, self.now + 1, cfg)["id"], new)
        with self.store.db() as db:
            ids = [r[0] for r in db.execute("SELECT clip_id FROM publish_batch_items WHERE batch_id=?", (bid,))]
        self.assertIn(published[0], ids)
        self.assertIn(new, ids)

    def test_refill_seals_no_more_than_remaining_per_source(self):
        self.seed(P, 4)
        self.seed(O, 4)
        cfg = {**self.cfg, "publish_batch_size": 3, "publish_batch_anchor": self.now}
        failed = self.add(P)
        bid = self.pack([failed])
        self.store.update(failed, "failed")
        for login in (P, O):
            for _ in range(4):
                self.add(login)
        self.assertIsNotNone(batch_job(self.store, self.now, cfg))
        with self.store.db() as db:
            members = [r[0] for r in db.execute("SELECT streamer FROM publish_batch_items WHERE batch_id=?", (bid,))]
        self.assertCountEqual(members, [P, O])

    def test_additive_migration_backfills_jobs_and_tombstones_idempotently(self):
        ids = self.seed(P, 5)
        self.store.remove_confirmed_deleted(ids[0], "video-" + ids[0])
        with self.store.db() as db:
            db.execute("ALTER TABLE publication_ledger RENAME TO old_ledger")
            db.execute("""CREATE TABLE publication_ledger (
                clip_id TEXT PRIMARY KEY,target_channel_id TEXT NOT NULL DEFAULT '',
                state TEXT NOT NULL,observed_at REAL NOT NULL,published_at REAL,
                youtube_id TEXT NOT NULL DEFAULT '')""")
            db.execute("""INSERT INTO publication_ledger SELECT clip_id,target_channel_id,state,
                observed_at,published_at,youtube_id FROM old_ledger""")
            db.execute("DROP TABLE old_ledger")
        for _ in range(2):
            reopened = Store(self.store.path)
            daily = reopened.daily_publish_status(self.cfg, self.now)
            self.assertEqual(daily["streamers"][P]["published"], 5)
            self.assertEqual(daily["streamers"][P]["remaining"], 0)
            self.assertIsNone(reopened.get(ids[0]))
        with reopened.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM publication_ledger WHERE streamer_login=?", (P,)).fetchone()[0], 5)

    def test_confirmed_ledger_source_cannot_be_reassigned_by_later_job_edit(self):
        ids = self.seed(P, 5)
        with self.store.db() as db:
            clip = self.store.get(ids[0])["clip"]
            clip["streamer_login"] = O
            db.execute("UPDATE jobs SET clip=? WHERE id=?", (json.dumps(clip), ids[0]))
        daily = Store(self.store.path).daily_publish_status(self.cfg, self.now)
        self.assertEqual(daily["streamers"][P]["published"], 5)
        self.assertEqual(daily["streamers"][O]["published"], 0)

    def test_unknown_reservation_keeps_source_across_restart_and_midnight(self):
        cid = self.add(P)
        self.assertTrue(self.claim(cid))
        self.store.update(cid, "upload_unknown")
        reopened = Store(self.store.path)
        tomorrow = day_window(self.now)[1]
        daily = reopened.daily_publish_status(self.cfg, tomorrow)
        self.assertEqual(daily["streamers"][P]["reserved"], 1)
        self.assertEqual(daily["streamers"][O]["reserved"], 0)
        # Neither changing local status nor resetting the date proves failure.
        reopened.update(cid, "ready")
        self.assertFalse(self.claim(self.add(O), now=tomorrow))

    def test_explicit_rejection_releases_reservation_but_unknown_does_not(self):
        self.seed(P, 4)
        first = self.add(P)
        self.assertTrue(self.claim(first))
        self.store.reject_upload(first, "Explicit rejection")
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["streamers"][P]["remaining"], 1)
        self.assertTrue(self.claim(first))
        self.store.update(first, "upload_unknown")
        self.store.reject_upload(first, "Unverified")
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["streamers"][P]["remaining"], 0)

    def test_parallel_claims_cannot_take_last_source_slot_twice(self):
        self.seed(P, 4)
        ids = [self.add(P), self.add(P)]
        barrier = threading.Barrier(2)

        def claim(cid):
            barrier.wait(timeout=5)
            return self.store.transition(cid, "ready", "uploading", cfg=self.cfg)

        with ThreadPoolExecutor(max_workers=2) as pool:
            claimed = list(pool.map(claim, ids))
        self.assertEqual(sorted(claimed), [False, True])
        self.confirm(ids[claimed.index(True)])
        self.assertFalse(self.claim(ids[claimed.index(False)]))
        self.assertTrue(self.claim(self.add(O)))

    def test_budgets_are_channel_scoped_and_unlisted_sources_cannot_bypass(self):
        self.seed(P, 5)
        cfg_b = {**self.cfg, "channel_id": B}
        theirs = self.add(P, owner=B)
        self.assertFalse(self.claim(theirs))
        self.assertTrue(self.claim(theirs, cfg_b))
        self.assertFalse(self.claim(self.add("otherstreamer")))
        self.assertFalse(self.claim(self.add("")))
        self.assertEqual(self.store.daily_publish_status(self.cfg, self.now)["streamers"][P]["published"], 5)

    def test_unknown_legacy_source_is_conservative_not_invented_confirmed_stream(self):
        self.seed("", 5)
        daily = self.store.daily_publish_status(self.cfg, self.now)
        self.assertEqual((daily["published"], daily["unattributed"], daily["remaining"]), (5, 5, 0))
        for login in (P, O):
            self.assertEqual((daily["streamers"][login]["published"], daily["streamers"][login]["reserved"]), (0, 5))
        self.assertFalse(self.claim(self.add(P)))

    def test_legacy_tombstone_source_only_reserves_observation_day(self):
        with self.store.db() as db:
            db.execute("INSERT INTO deleted_clips VALUES (?,?,?,?)",
                       ("legacy", json.dumps({"streamer_login": P}), "legacy-video", self.now))
        reopened = Store(self.store.path)
        daily = reopened.daily_publish_status(self.cfg, self.now)
        self.assertEqual((daily["streamers"][P]["published"], daily["streamers"][P]["reserved"]), (0, 1))
        self.assertEqual(daily["streamers"][O]["reserved"], 0)
        self.assertEqual(reopened.daily_publish_status(self.cfg, daily["reset_at"])["streamers"][P]["remaining"], 5)

    def test_midnight_and_dst_reset_each_source_without_carryover(self):
        for stamp in ("2026-03-29T23:59:59", "2026-10-25T23:59:59"):
            at = datetime.fromisoformat(stamp).replace(tzinfo=ZONE).timestamp()
            self.seed(P, 5, at=at)
            before = self.store.daily_publish_status(self.cfg, at)
            after = self.store.daily_publish_status(self.cfg, day_window(at)[1])
            self.assertEqual(before["streamers"][P]["remaining"], 0)
            self.assertEqual(after["streamers"][P]["remaining"], 5)
            self.assertEqual(after["streamers"][O]["remaining"], 5)

    def test_current_quota_overrides_a_previously_sealed_pack(self):
        self.seed(P, 4)
        cfg = {**self.cfg, "publish_batch_size": 3}
        pap, ohne = self.add(P), self.add(O)
        self.pack([pap, ohne])
        tighter = {**cfg, "streamer_daily_limits": {P: 4, O: 5}}
        self.assertFalse(self.claim(pap, tighter))
        self.assertEqual(batch_job(self.store, self.now, tighter)["id"], ohne)
        self.assertTrue(self.claim(ohne, tighter))

    def test_empty_quotas_preserve_existing_channel_only_limit(self):
        cfg = {**self.cfg, "streamer_daily_limits": {}}
        self.seed(P, 7)
        daily = self.store.daily_publish_status(cfg, self.now)
        self.assertEqual((daily["streamers"], daily["remaining"]), ({}, 3))
        self.assertTrue(self.claim(self.add(P), cfg))

    def test_strict_validation_and_subset_discovery_contract(self):
        for value in (None, [], {P: True}, {P: 5.0}, {P: "5"}, {P: 0}, {P: 101}, {"Bad Name": 5}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                configured_streamer_limits({"streamer_daily_limits": value})
        self.assertEqual(configured_streamer_limits({**self.cfg, "streamers": [P]}), {P: 5, O: 5})
        with self.assertRaises(ValueError):
            save_settings({"streamers": [P]})
        self.assertEqual(save_settings({"streamers": [P], "streamer_daily_limits": {P: 5}})["streamer_daily_limits"], {P: 5})
        daily = self.store.daily_publish_status(self.cfg, self.now)
        self.assertFalse(streamer_available(daily, "unknown"))


if __name__ == "__main__":
    unittest.main()
