"""Read-only plan estimates obey per-channel calendar-day budgets."""
import unittest
from collections import Counter
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from clipmac.studio import build_plan, snapshot

BERLIN = ZoneInfo('Europe/Berlin')


def epoch(value):
    return datetime.fromisoformat(value).replace(tzinfo=BERLIN).timestamp()


class DailyPlanTests(unittest.TestCase):
    def state(self, count=15, published=9, now=None):
        now = now or epoch('2026-12-06T12:00:00')
        cfg = {'channel_id': 'A', 'publish_enabled': True, 'enabled': True,
               'connected': True, 'publish_batch_size': 3,
               'publish_batch_interval_minutes': 60, 'daily_publish_limit': 10}
        return {'settings': cfg, 'active': True, 'next_publish': now,
                'reports': [], 'channel_errors': {},
                'daily_publish': {'limit': 10, 'published': published, 'reserved': 0,
                                  'remaining': max(0, 10-published), 'blocked': published >= 10,
                                  'reset_at': epoch('2026-12-07T00:00:00')},
                'jobs': [{'id': str(i), 'created': now-100, 'status': 'ready',
                          'target_channel_id': 'A', 'clip': {'view_count': 100-i},
                          'result': {}} for i in range(count)]}

    def plan(self, state, now=None):
        with patch('clipmac.studio.rejection_reason', return_value=''):
            return build_plan(state, {'items': []}, now or epoch('2026-12-06T12:00:00'))

    def test_tenth_today_then_respect_future_daily_and_pack_capacity(self):
        rows = self.plan(self.state())['items']
        dates = Counter(datetime.fromtimestamp(row['estimated_at'], BERLIN).date().isoformat() for row in rows)
        self.assertEqual(dates, {'2026-12-06': 1, '2026-12-07': 10, '2026-12-08': 4})
        self.assertTrue(all(count <= 3 for count in Counter(row['estimated_at'] for row in rows).values()))
        self.assertIn('Tageslimit', rows[1]['reason'])

    def test_reached_limit_moves_first_window_to_berlin_midnight(self):
        plan = self.plan(self.state(published=10))
        reset = epoch('2026-12-07T00:00:00')
        self.assertEqual(plan['next_window_at'], reset)
        self.assertTrue(all(row['estimated_at'] >= reset for row in plan['items']))

    def test_dated_exception_does_not_inflate_following_days(self):
        state = self.state(count=15, published=10)
        state['settings']['daily_publish_exception'] = {'date': '2026-12-06', 'extra': 2}
        state['daily_publish'].update(limit=12, base_limit=10, remaining=2, blocked=False)
        dates = Counter(datetime.fromtimestamp(row['estimated_at'], BERLIN).date().isoformat()
                        for row in self.plan(state)['items'])
        self.assertEqual(dates, {'2026-12-06': 2, '2026-12-07': 10, '2026-12-08': 3})

    def test_unchecked_quality_does_not_receive_a_publication_estimate(self):
        state = self.state(count=1, published=0)
        state['settings']['automatic_quality'] = True
        row = self.plan(state)['items'][0]
        self.assertIsNone(row['estimated_at'])
        self.assertIn('Schnittprüfung', row['reason'])

    def test_quota_delay_and_not_before_are_not_shortened(self):
        state = self.state(count=2, published=10)
        state['upload_blocked_until'] = epoch('2026-12-07T04:00:00')
        state['jobs'][0]['not_before'] = epoch('2026-12-08T08:00:00')
        rows = self.plan(state)['items']
        self.assertTrue(all(row['estimated_at'] >= epoch('2026-12-08T08:00:00') for row in rows))

    def test_auth_disabled_and_unknown_keep_no_estimate(self):
        for block in ('auth', 'disabled', 'unknown', 'reserved'):
            with self.subTest(block=block):
                state = self.state(published=10)
                if block == 'auth':
                    state['channel_errors']['A:upload'] = 'Google-Anmeldung erneuern'
                elif block == 'disabled':
                    state['settings']['enabled'] = False
                elif block == 'unknown':
                    state['jobs'][0]['status'] = 'upload_unknown'
                else:
                    state['daily_publish'].update(published=0, reserved=1, remaining=9, blocked=False)
                self.assertTrue(all(row['estimated_at'] is None for row in self.plan(state)['items']))

    def test_legacy_reservations_expire_after_their_observation_day(self):
        state = self.state(count=1, published=0)
        state['daily_publish'].update(reserved=10, legacy_reserved=10, remaining=0, blocked=True)
        self.assertEqual(self.plan(state)['items'][0]['estimated_at'], epoch('2026-12-07T00:00:00'))

    def test_dst_transition_uses_calendar_midnight_not_24_hours(self):
        now = epoch('2026-03-29T00:00:00')
        state = self.state(count=1, published=10, now=now)
        state['daily_publish']['reset_at'] = epoch('2026-03-30T00:00:00')
        result = self.plan(state, now)['items'][0]['estimated_at']
        self.assertEqual(result, epoch('2026-03-30T00:00:00'))
        self.assertEqual(result-now, 23*3600)

    def test_profile_budgets_are_independent_in_snapshot(self):
        now = epoch('2026-12-06T12:00:00')
        state = self.state(count=1, published=10)
        state['jobs'].append({**state['jobs'][0], 'id': 'second', 'target_channel_id': 'B'})
        profiles = [{**state['settings'], 'channel_id': channel} for channel in ('A', 'B')]
        status = {'A': state['daily_publish'], 'B': {**state['daily_publish'], 'published': 0, 'remaining': 10, 'blocked': False}}
        class Store:
            def daily_publish_status(self, cfg, now):
                return status[cfg['channel_id']]
            def upload_blocked_until(self, channel_id):
                return 0
            def next_publish(self, now, interval, cfg):
                return now
        with patch('clipmac.accounts.snapshot', return_value={'items': [{'id': x, 'title': x} for x in ('A', 'B')]}), \
             patch('clipmac.profiles.list_profiles', return_value=profiles), \
             patch('clipmac.scheduling.batch_snapshot', return_value=None), \
             patch('clipmac.reports.daily_report', return_value={}), \
             patch('clipmac.studio.time.time', return_value=now), \
             patch('clipmac.studio.rejection_reason', return_value=''):
            result = snapshot(state, Store())
        rows = {row['target_channel_id']: row for row in result['plan']['items']}
        self.assertEqual(rows['A']['estimated_at'], epoch('2026-12-07T00:00:00'))
        self.assertEqual(rows['B']['estimated_at'], now)
        self.assertEqual([p['daily_publish']['published'] for p in result['profiles']], [10, 0])
        profiles[1]['enabled'] = False
        with patch('clipmac.accounts.snapshot', return_value={'items': [{'id': x, 'title': x} for x in ('A', 'B')]}), \
             patch('clipmac.profiles.list_profiles', return_value=profiles), \
             patch('clipmac.scheduling.batch_snapshot', return_value=None), \
             patch('clipmac.reports.daily_report', return_value={}), \
             patch('clipmac.studio.time.time', return_value=now), \
             patch('clipmac.studio.rejection_reason', return_value=''):
            result = snapshot(state, Store())
        self.assertEqual(result['plan']['next_window_at'], epoch('2026-12-07T00:00:00'))
