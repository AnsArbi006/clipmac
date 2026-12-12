"""Finite local plans with real SQLite claims and synthetic files, no uploads."""
import copy
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from clipmac import publishing_plan as plan
from clipmac.engine import Engine
from clipmac.quality_gate import sha256_file
from clipmac.state import DEFAULTS, Store


class PublishingPlanTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = datetime(2026, 12, 12, 9, tzinfo=timezone.utc).timestamp()
        self.cfg = {**DEFAULTS, 'channel_id': 'synthetic-owner', 'channel_title': 'Synthetic',
                    'enabled': True, 'streamers': ['papaplatte', 'ohnepixel'], 'lookback_hours': 720,
                    'daily_publish_limit': 10, 'streamer_daily_limits': {'papaplatte': 5, 'ohnepixel': 5},
                    'publish_batch_size': 3, 'publish_batch_interval_minutes': 60,
                    'publish_batch_anchor': self.now, 'automatic_quality': True,
                    'telegram_approval_required': False, 'require_split_facecam': False}
        self.clock = self.patched('clipmac.publishing_plan.time.time', return_value=self.now)
        policy_clock = self.patched('clipmac.content_policy.datetime', wraps=datetime)
        policy_clock.now.side_effect = lambda tz: datetime.fromtimestamp(self.clock.return_value, tz)
        for name in ('clipmac.state.RUNTIME', 'clipmac.engine.RUNTIME'):
            self.patched(name, self.root)
        for name in ('clipmac.state.settings', 'clipmac.engine.settings', 'clipmac.telegram_review.settings'):
            self.patched(name, return_value=self.cfg)
        self.patched('clipmac.engine.profiles.config_for', side_effect=lambda owner: self.cfg if owner == self.cfg['channel_id'] else None)
        self.patched('clipmac.engine.profiles.configs', return_value=[self.cfg])
        self.patched('clipmac.engine.require_live')
        self.store = Store(self.root / 'queue.sqlite')
        self.engine = Engine(self.store)
        self.counter = 0

    def patched(self, target, *args, **kwargs):
        p = patch(target, *args, **kwargs); result = p.start(); self.addCleanup(p.stop); return result

    def add(self, source='papaplatte', owner=None, status='ready', good=True):
        self.counter += 1; cid = 'synthetic-' + str(self.counter)
        clip = {'id': cid, 'created_at': datetime.fromtimestamp(self.now - 3600, timezone.utc).isoformat(),
                'streamer_login': source, 'broadcaster_name': source, 'view_count': 100,
                'duration': 20, 'title': 'Synthetic source'}
        self.store.add(clip, target_channel_id=owner or self.cfg['channel_id'])
        file = self.root / (cid + '.mp4'); file.write_bytes(('synthetic bytes ' + cid).encode())
        proof = {'version': 1, 'clip_id': cid, 'state': 'passed', 'file_sha256': sha256_file(file),
                 'visual_samples': 2, 'decode_ok': True, 'captions_ok': True}
        result = {'file': str(file), 'metadata': {'title': 'Synthetic final', 'made_for_kids': False}}
        if good:
            result['automatic_quality'] = proof
        self.store.update(cid, status, result=result)
        return cid

    def entry(self, cid, at=None, **changes):
        at = self.now if at is None else at
        return {'clip_id': cid, 'scheduled_at': at, 'expires_at': at + 1800, **changes}

    def install(self, entries, enabled=True):
        result = plan.create(self.store, self.cfg, entries, self.now)
        if enabled:
            self.engine.start_publishing_plan()
        return result

    def claim(self, cid, cfg=None):
        return self.store.transition(cid, 'ready', 'uploading', cfg=cfg or self.cfg)

    def report(self, cid):
        with self.store.db() as db:
            db.execute('INSERT INTO reports(id,clip_id,created,note,snapshot) VALUES (?,?,?,?,?)',
                       ('report-' + cid, cid, self.now, 'Synthetic defect', '{}'))

    def publish_history(self, count):
        for i in range(count):
            cid = self.add('papaplatte' if i % 2 == 0 else 'ohnepixel')
            self.store.update(cid, 'published', youtube_id='old-' + cid, published=self.now - 1)

    def test_creation_paused_durable_and_does_not_change_jobs(self):
        cid = self.add(); before = copy.deepcopy(self.store.get(cid))
        result = self.install([self.entry(cid)], enabled=False)
        self.assertEqual(result['status'], 'paused'); self.assertFalse(result['enabled'])
        self.assertEqual(self.store.get(cid), before)
        reopened = Store(self.store.path)
        self.assertEqual(plan.snapshot(reopened)['id'], result['id'])
        self.assertEqual(plan.snapshot(reopened)['entries'][0]['status'], 'prepared')
        self.assertFalse(self.claim(cid))

    def test_constructor_does_not_resume_but_launch_does(self):
        self.install([self.entry(self.add())])
        offline = Engine(self.store); self.assertFalse(offline.active.is_set())
        with patch('clipmac.engine.DEVELOPMENT', False), patch('clipmac.engine.threading.Thread') as thread:
            offline.launch()
        self.assertTrue(offline.active.is_set()); self.assertEqual(thread.call_count, 4)

    def test_development_launch_never_restores_or_starts_workers(self):
        self.install([self.entry(self.add())]); offline = Engine(self.store)
        with patch('clipmac.engine.DEVELOPMENT', True), patch('clipmac.engine.threading.Thread') as thread:
            offline.launch()
        self.assertFalse(offline.active.is_set()); thread.assert_not_called()

    def test_explicit_pause_persists_but_shutdown_pause_does_not(self):
        self.install([self.entry(self.add())])
        self.engine.pause(persist=False)
        self.assertTrue(plan.installed(self.store)['enabled'])
        restarted = Engine(self.store); restarted.restore_publishing_plan()
        self.assertTrue(restarted.active.is_set())
        restarted.pause()
        again = Engine(self.store); again.restore_publishing_plan()
        self.assertFalse(again.active.is_set()); self.assertFalse(plan.installed(self.store)['enabled'])

    def test_legacy_start_resumes_only_existing_plan_without_twitch(self):
        cid = self.add(); self.install([self.entry(cid)], enabled=False)
        with patch('clipmac.engine.secrets', side_effect=AssertionError('No Twitch needed')):
            self.engine.start()
        self.assertTrue(self.engine.active.is_set()); self.assertFalse(self.engine.scan_requested.is_set())

    def test_only_selected_due_job_is_chosen_without_legacy_pack(self):
        other = self.add('ohnepixel'); selected = self.add()
        self.install([self.entry(selected)])
        with patch('clipmac.scheduling.batch_job', side_effect=AssertionError('No old pack')):
            self.assertEqual(self.store.ready_to_publish(self.now, 0, self.cfg)['id'], selected)
        self.assertFalse(self.claim(other)); self.assertTrue(self.claim(selected))

    def test_due_window_and_expiry_are_checked_in_atomic_claim(self):
        cid = self.add(); self.install([self.entry(cid, self.now + 600)])
        self.assertFalse(self.claim(cid))
        self.clock.return_value = self.now + 600
        self.assertEqual(self.store.ready_to_publish(self.now + 600, 0, self.cfg)['id'], cid)
        self.clock.return_value = self.now + 2400
        self.assertFalse(self.claim(cid))
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'missed')

    def test_overdue_slots_do_not_catch_up_and_complete_blocks_bulk(self):
        first, next_one, unrelated = self.add(), self.add('ohnepixel'), self.add()
        self.install([self.entry(first), self.entry(next_one, self.now + 86400)])
        self.clock.return_value = self.now + 86400
        self.assertEqual(self.store.ready_to_publish(self.clock.return_value, 0, self.cfg)['id'], next_one)
        self.assertFalse(self.claim(first)); self.assertFalse(self.claim(unrelated))
        self.clock.return_value = self.now + 90000
        self.engine.publish_cycle()
        self.assertEqual(plan.snapshot(self.store)['status'], 'complete')
        self.assertFalse(plan.installed(self.store)['enabled']); self.assertFalse(self.engine.active.is_set())
        with self.assertRaises(ValueError):
            self.engine.start()
        self.assertFalse(self.claim(unrelated))

    def test_report_added_after_selection_blocks_existing_atomic_claim(self):
        cid = self.add(); self.install([self.entry(cid)])
        self.assertEqual(self.store.ready_to_publish(self.now, 0, self.cfg)['id'], cid)
        self.report(cid)
        self.assertFalse(self.claim(cid))
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'held')

    def test_file_changed_after_selection_blocks_claim_without_reservation(self):
        cid = self.add(); self.install([self.entry(cid)])
        self.assertIsNotNone(self.store.ready_to_publish(self.now, 0, self.cfg))
        Path(self.store.get(cid)['result']['file']).write_bytes(b'changed')
        self.assertFalse(self.claim(cid))
        with self.store.db() as db:
            self.assertFalse(db.execute('SELECT 1 FROM publication_ledger WHERE clip_id=?', (cid,)).fetchone())
        plan.bind_ready(self.store, self.cfg)
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'held')

    def test_pause_between_selection_and_claim_prevents_upload(self):
        cid = self.add(); self.install([self.entry(cid)])
        self.assertIsNotNone(self.store.ready_to_publish(self.now, 0, self.cfg))
        plan.pause(self.store)
        self.assertFalse(self.claim(cid))

    def test_replacing_plan_after_selection_prevents_old_claim(self):
        first, second = self.add(), self.add('ohnepixel'); self.install([self.entry(first)])
        self.assertIsNotNone(self.store.ready_to_publish(self.now, 0, self.cfg))
        self.engine.pause(); self.install([self.entry(second)])
        self.assertFalse(self.claim(first)); self.assertTrue(self.claim(second))

    def test_changed_owner_or_source_cannot_use_plan_entry(self):
        cid = self.add(); self.install([self.entry(cid)])
        self.assertFalse(self.claim(cid, {**self.cfg, 'channel_id': 'wrong'}))
        self.assertFalse(self.claim(cid, {**self.cfg, 'enabled': False}))
        self.assertFalse(self.claim(cid, {**self.cfg, 'publish_enabled': False}))
        with self.store.db() as db:
            db.execute("UPDATE jobs SET target_channel_id='wrong' WHERE id=?", (cid,))
        self.assertFalse(self.claim(cid))
        with self.store.db() as db:
            row = self.store.get(cid); clip = {**row['clip'], 'streamer_login': 'ohnepixel'}
            db.execute('UPDATE jobs SET target_channel_id=?,clip=? WHERE id=?', (self.cfg['channel_id'], json.dumps(clip), cid))
        self.assertFalse(self.claim(cid))

    def test_quality_receipt_removed_or_modified_cannot_be_bypassed_by_plan(self):
        cid = self.add(); self.install([self.entry(cid)])
        result = self.store.get(cid)['result']; result['automatic_quality']['state'] = 'held'
        self.store.update(cid, 'ready', result=result)
        self.assertFalse(self.claim(cid))

    def test_unknown_upload_and_ledger_still_block(self):
        first, second = self.add(), self.add('ohnepixel'); self.install([self.entry(first), self.entry(second)])
        self.assertTrue(self.claim(first))
        restarted = Engine(self.store)
        self.assertEqual(self.store.get(first)['status'], 'upload_unknown')
        self.assertFalse(self.claim(second)); self.assertIsNone(self.store.ready_to_publish(self.now, 0, self.cfg))
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'upload_unknown')

    def test_parallel_claims_cannot_consume_last_daily_and_source_slot_twice(self):
        ids = [self.add('ohnepixel'), self.add('ohnepixel')]
        self.install([self.entry(cid) for cid in ids]); self.publish_history(9)
        barrier = threading.Barrier(2)
        def claim(cid):
            barrier.wait(timeout=5); return self.claim(cid)
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(claim, ids))
        self.assertEqual(sorted(result), [False, True])
        self.assertEqual(self.store.daily_publish_status(self.cfg)['reserved'], 1)

    def test_three_per_hour_survives_later_batch_size_change(self):
        ids = [self.add('papaplatte' if i % 2 == 0 else 'ohnepixel') for i in range(3)]
        self.install([self.entry(cid) for cid in ids])
        # External confirmed uploads after planning must still consume the hour.
        for i in range(3):
            cid = self.add('papaplatte' if i % 2 == 0 else 'ohnepixel')
            self.store.update(cid, 'published', youtube_id='older-' + cid, published=self.now)
        self.assertFalse(self.claim(ids[0], {**self.cfg, 'publish_batch_size': 1}))

    def test_preparation_only_allowlist_once_failed_does_not_starve_next(self):
        unrelated = self.add(status='queued', good=False)
        first = self.add(status='queued', good=False); second = self.add('ohnepixel', status='queued', good=False)
        self.install([self.entry(first, self.now + 3600), self.entry(second, self.now + 7200)])
        visited = []
        def process(job, cfg):
            visited.append(job['id']); self.store.update(job['id'], 'failed', error='Synthetic quality hold')
        with patch.object(self.engine, 'discover', side_effect=AssertionError('No discovery')), \
                patch.object(self.engine, 'process_one', side_effect=process):
            self.engine.process_cycle(); self.engine.process_cycle(); self.engine.process_cycle()
        self.assertEqual(visited, [first, second]); self.assertEqual(self.store.get(unrelated)['status'], 'queued')
        self.assertEqual(plan.snapshot(self.store)['counts'], {'held': 2})

    def test_existing_ready_missing_quality_is_prepared_once_and_bound_only_after_pass(self):
        cid = self.add(good=False); self.install([self.entry(cid, self.now + 3600)])
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'pending_quality')
        job = plan.prepare_one(self.store, self.cfg)
        self.assertEqual(job['id'], cid); self.assertEqual(self.store.get(cid)['status'], 'queued')
        self.assertIsNone(plan.prepare_one(self.store, self.cfg))
        result = self.store.get(cid)['result']; result['automatic_quality'] = {
            'version': 1, 'clip_id': cid, 'state': 'passed', 'file_sha256': sha256_file(result['file']),
            'visual_samples': 2, 'decode_ok': True, 'captions_ok': True}
        self.store.update(cid, 'ready', result=result); plan.bind_ready(self.store, self.cfg)
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'prepared')

    def test_interrupted_preparation_is_held_on_restore_not_retried_forever(self):
        cid = self.add(status='queued', good=False); self.install([self.entry(cid, self.now + 3600)])
        self.assertIsNotNone(plan.prepare_one(self.store, self.cfg))
        self.store.update(cid, 'editing')
        restarted = Engine(self.store); restarted.restore_publishing_plan()
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'held')
        self.assertIsNone(plan.prepare_one(self.store, self.cfg))

    def test_failed_to_start_preparation_has_a_visible_terminal_hold(self):
        cid = self.add(status='queued', good=False); self.install([self.entry(cid)])
        self.assertIsNotNone(plan.prepare_one(self.store, self.cfg))
        plan.finish_preparation(self.store, cid)
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['status'], 'held')

    def test_engine_publishes_only_plan_using_existing_upload_and_receipt_path(self):
        unrelated, cid = self.add('ohnepixel'), self.add(); self.install([self.entry(cid)])
        with patch('clipmac.engine.publisher.service_for_channel', return_value=Mock()), \
                patch('clipmac.engine.publisher.upload', return_value={'id': 'synthetic-id', 'privacy': 'public'}) as upload:
            self.engine.publish_cycle()
        self.assertEqual(upload.call_count, 1)
        self.assertEqual(self.store.get(cid)['status'], 'published')
        self.assertTrue((self.root / 'clips' / cid / 'youtube_receipt.json').exists())
        self.assertEqual(self.store.get(unrelated)['status'], 'ready')
        self.engine.publish_cycle()
        self.assertFalse(self.engine.active.is_set()); self.assertEqual(plan.snapshot(self.store)['status'], 'complete')

    def test_creation_rejects_bad_windows_duplicates_owner_and_existing_schedule(self):
        cid = self.add()
        bad = [[], [self.entry(cid), self.entry(cid)], [self.entry(cid, self.now - 1)],
               [self.entry(cid, expires_at=self.now + 60)], [self.entry(cid, self.now + 15 * 86400)],
               [self.entry(cid, scheduled_at=True)], [self.entry(cid, expected_sha256='wrong')]]
        for entries in bad:
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                plan.create(self.store, self.cfg, entries, self.now)
        other = self.add(owner='wrong')
        with self.assertRaises(ValueError):plan.create(self.store, self.cfg, [self.entry(other)], self.now)
        self.store.schedule(cid, self.now + 2000)
        with self.assertRaises(ValueError):plan.create(self.store, self.cfg, [self.entry(cid)], self.now)

    def test_creation_preserves_report_published_and_failed_holds(self):
        for kind in ('report', 'published', 'failed', 'policy_blocked', 'skipped'):
            cid = self.add()
            if kind == 'report':self.report(cid)
            elif kind == 'published':self.store.update(cid, kind, youtube_id='existing', published=self.now - 1)
            else:self.store.update(cid, kind)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                plan.create(self.store, self.cfg, [self.entry(cid)], self.now)

    def test_creation_validates_freshness_at_end_of_slot_without_expanding_age(self):
        cid = self.add(); job = self.store.get(cid); before = copy.deepcopy(job['clip'])
        with self.assertRaisesRegex(ValueError, 'Zeitfenster'):
            plan.create(self.store, {**self.cfg, 'lookback_hours': 7}, [self.entry(cid, self.now + 7 * 3600)], self.now)
        self.assertEqual(self.store.get(cid)['clip'], before)

    def test_creation_quotas_and_daily_reset(self):
        six = [self.add() for _ in range(6)]
        with self.assertRaisesRegex(ValueError, 'budget'):
            plan.create(self.store, self.cfg, [self.entry(cid, self.now + i * 3600) for i, cid in enumerate(six)], self.now)
        four = [self.add('papaplatte' if i % 2 == 0 else 'ohnepixel') for i in range(4)]
        with self.assertRaisesRegex(ValueError, 'budget'):
            plan.create(self.store, self.cfg, [self.entry(cid, self.now + i * 600) for i, cid in enumerate(four)], self.now)
        # Five from the same source on each of two distinct Berlin days is valid.
        ids = [self.add() for _ in range(10)]
        entries = [self.entry(cid, self.now + (i // 5) * 86400 + (i % 5) * 3600) for i, cid in enumerate(ids)]
        self.assertEqual(len(plan.create(self.store, self.cfg, entries, self.now)['entries']), 10)

    def test_existing_consumed_budget_is_reserved_at_plan_creation(self):
        self.publish_history(9); ids = [self.add('ohnepixel'), self.add('ohnepixel')]
        with self.assertRaisesRegex(ValueError, 'budget'):
            plan.create(self.store, self.cfg, [self.entry(cid, self.now + i * 3600) for i, cid in enumerate(ids)], self.now)

    def test_ready_expected_hash_must_match_real_proof_and_queued_cannot_pin_fiction(self):
        cid = self.add()
        with self.assertRaises(ValueError):plan.create(self.store, self.cfg, [self.entry(cid, expected_sha256='0' * 64)], self.now)
        queued = self.add(status='queued', good=False)
        with self.assertRaises(ValueError):plan.create(self.store, self.cfg, [self.entry(queued, expected_sha256='0' * 64)], self.now)

    def test_legacy_single_job_editor_cannot_change_fixed_plan(self):
        cid = self.add(); self.install([self.entry(cid)], enabled=False)
        with self.assertRaisesRegex(ValueError, 'Veröffentlichungsplan'):
            self.store.schedule(cid, self.now + 3600)

    def test_exhausted_source_does_not_starve_later_eligible_entry(self):
        papa, ohne = self.add(), self.add('ohnepixel')
        self.install([self.entry(papa), self.entry(ohne)])
        for _ in range(5):
            cid = self.add()
            self.store.update(cid, 'published', youtube_id='old-' + cid, published=self.now - 3601)
        chosen = self.store.ready_to_publish(self.now, 0, self.cfg)
        self.assertEqual(chosen['id'], ohne)
        snapshot = plan.snapshot(self.store)
        blocked = next(e for e in snapshot['entries'] if e['clip_id'] == papa)
        self.assertEqual(blocked['status'], 'prepared')
        self.assertIn('Tagesbudget', blocked['reason'])
        self.assertFalse(self.claim(papa)); self.assertTrue(self.claim(ohne))

    def test_source_mutation_is_visible_before_future_slot(self):
        cid = self.add(); self.install([self.entry(cid, self.now + 3600)])
        clip = {**self.store.get(cid)['clip'], 'streamer_login': 'ohnepixel'}
        with self.store.db() as db:
            db.execute('UPDATE jobs SET clip=? WHERE id=?', (json.dumps(clip), cid))
        plan.bind_ready(self.store, self.cfg)
        entry = plan.snapshot(self.store)['entries'][0]
        self.assertEqual(entry['status'], 'held'); self.assertIn('Streamer-Zuordnung', entry['reason'])

    def test_completed_plan_does_not_reopen_when_a_report_is_later_closed(self):
        cid = self.add(); self.install([self.entry(cid)])
        self.report(cid); plan.refresh(self.store)
        with self.store.db() as db:
            db.execute("UPDATE reports SET status='resolved' WHERE clip_id=?", (cid,))
        snapshot = plan.snapshot(self.store)
        self.assertEqual(snapshot['status'], 'complete'); self.assertIsNone(snapshot['next_at'])
        with self.assertRaises(ValueError):self.engine.start_publishing_plan()
        self.assertFalse(self.claim(cid))

    def test_active_plan_cannot_be_replaced_without_pause(self):
        first, other = self.add(), self.add('ohnepixel'); self.install([self.entry(first)])
        with self.assertRaises(ValueError):plan.create(self.store, self.cfg, [self.entry(other)], self.now)
        self.assertEqual(plan.snapshot(self.store)['entries'][0]['clip_id'], first)


if __name__ == '__main__':
    unittest.main()
