"""Synthetic read-only Insights collection: no OAuth, network, uploads, or main-DB writes."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from clipmac.insights import InsightsService, REFRESH_SECONDS, RETRY_SECONDS


def job(clip_id='clip', video_id='video', channel='A', status='published', source='historical'):
    return {'id': clip_id, 'youtube_id': video_id, 'target_channel_id': channel, 'status': status,
            'created': 10, 'published': 20 if status in {'published', 'uploaded_private'} else None,
            'clip': {'title': clip_id, 'streamer_login': source, 'broadcaster_name': source.title(),
                     'thumbnail_url': 'https://example.test/thumbnail.jpg'},
            'result': {'file': '/synthetic/final.mp4', 'metadata': {'title': 'Finished ' + clip_id}}}


def sample(sample_id=1, clip_id='clip', video_id='video', views=100, observed_at=100, availability='public', age=86460):
    return {'id': sample_id, 'clip_id': clip_id, 'youtube_id': video_id, 'views': views,
            'likes': 5, 'comments': 0, 'observed_at': observed_at, 'availability': availability,
            'age_seconds': age}


def video(video_id='video', channel='A', views=25, public=True):
    return {'id': video_id, 'snippet': {'channelId': channel, 'publishedAt': '2020-01-01T12:00:00Z'},
            'statistics': {'viewCount': str(views), 'commentCount': '0'},
            'status': {'privacyStatus': 'public' if public else 'private'}}


class Store:
    def __init__(self, jobs=None, samples=None, checkpoints=None):
        self.jobs, self.samples, self.checkpoints = jobs or [], samples or [], checkpoints or []

    def rows(self):
        return deepcopy(self.jobs)

    def performance_rows(self):
        return deepcopy(self.samples)

    def checkpoint_rows(self):
        return deepcopy(self.checkpoints)


class Request:
    def __init__(self, action):
        self.action = action

    def execute(self, num_retries=0):
        assert num_retries == 0
        return self.action()


class DataService:
    def __init__(self, channel, items=None, hidden=False):
        self.channel = channel
        self.items = items or {}
        self.hidden = hidden
        self.batches = []
        self.channel_calls = 0
        self.fail = False
        self.fail_batch = None
        self.created = '2020-01-01T00:30:00Z'
        self.resource = ''

    def channels(self):
        self.resource = 'channels'
        return self

    def videos(self):
        self.resource = 'videos'
        return self

    def list(self, **args):
        resource = self.resource
        def execute():
            if self.fail:
                raise RuntimeError('Authorization Bearer SUPER_SECRET_TOKEN')
            if resource == 'channels':
                self.channel_calls += 1
                return {'items': [{'id': self.channel, 'snippet': {'publishedAt': self.created},
                                  'statistics': {'viewCount': '900000', 'subscriberCount': '123000',
                                                 'hiddenSubscriberCount': self.hidden, 'videoCount': '700'}}]}
            ids = args['id'].split(',')
            self.batches.append(ids)
            if len(self.batches) == self.fail_batch:
                raise RuntimeError('token=SUPER_SECRET_TOKEN')
            return {'items': [self.items[key] for key in ids if key in self.items]}
        return Request(execute)


class InsightsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = 1800000000.0
        self.store = Store([job()])
        self.accounts = {'items': [{'id': 'A', 'title': 'A title', 'connected': True, 'active': True},
                                   {'id': 'B', 'title': 'Disabled upload profile', 'connected': True, 'active': False}]}
        self.services = {'A': DataService('A', {'video': video()}), 'B': DataService('B')}
        self.factory_calls = []
        self.analytics_calls = []
        self.analytics_connected = False
        self.analytics_fail = False
        self.path = Path(self.temp.name) / 'insights.json'
        self.service = self.make_service()

    def make_service(self):
        def factory(channel):
            self.factory_calls.append(channel)
            return self.services[channel]
        def analytics(channel, ids, start, end):
            self.analytics_calls.append((channel, ids, start, end))
            if self.analytics_fail:
                raise RuntimeError('Bearer SUPER_SECRET_TOKEN')
            return {'channel_id': channel, 'start_date': start, 'end_date': end,
                    'timezone': 'America/Los_Angeles', 'observed_at': self.now,
                    'summary': {'views': 12, 'subscribersGained': 3, 'subscribersLost': 1},
                    'daily': [{'day': end, 'views': 12, 'subscribersGained': 3}],
                    'videos': {key: {'views': 12, 'subscribersGained': 2, 'subscribersLost': 0, 'averageViewPercentage': None} for key in ids},
                    'coverage': {'period_complete': False, 'requested_videos': len(ids), 'complete': True}}
        service = InsightsService(self.store, cache_path=self.path, service_factory=factory,
                                  account_provider=lambda: deepcopy(self.accounts), clock=lambda: self.now,
                                  analytics_status=lambda channel: {'connected': self.analytics_connected, 'state': 'connected' if self.analytics_connected else 'not_connected'},
                                  analytics_fetch=analytics)
        self.addCleanup(service.close)
        return service

    def refresh(self, channel='', period='28'):
        result = self.service.request_refresh(channel, period)
        if result['accepted']:
            self.service._worker.join(3)
            self.assertFalse(self.service._worker.is_alive())
        return result

    def snapshot(self):
        return self.service.snapshot({'jobs': deepcopy(self.store.jobs)}, self.accounts)

    def test_snapshot_is_cache_only_latest_unavailable_and_local_jobs_have_no_metrics(self):
        self.store.jobs += [job('local', 'local-id', status='ready')]
        self.store.samples = [sample(1, views=100), sample(2, views=None, observed_at=200, availability='unavailable'),
                              sample(3, 'local', 'local-id', views=999, observed_at=300)]
        result = self.snapshot()
        self.assertEqual(self.factory_calls, [])
        self.assertEqual(self.analytics_calls, [])
        self.assertIsNone(result['videos'][0]['stats']['views'])
        self.assertEqual(result['videos'][0]['stats']['availability'], 'unavailable')
        self.assertIsNone(result['videos'][1]['stats']['views'])
        self.assertEqual(result['videos'][1]['stats']['availability'], 'not_published')
        self.assertIsNone(result['summary']['views'])
        self.assertEqual(result['summary']['known_videos'], 1)

    def test_old_videos_all_batched_and_disabled_profile_refreshed(self):
        self.store.jobs = [job(str(index), str(index), status='uploaded_private' if index == 0 else 'published') for index in range(125)]
        self.store.jobs.append(job('b', 'b', 'B', source='old_streamer'))
        self.services['A'].items = {str(index): video(str(index), views=index, public=index != 0) for index in range(125)}
        self.services['B'].items = {'b': video('b', 'B', 7)}
        self.refresh()
        self.assertEqual(sorted(len(batch) for batch in self.services['A'].batches), [25, 50, 50])
        result = self.snapshot()
        self.assertEqual(result['summary']['known_videos'], 126)
        self.assertEqual(result['summary']['views'], sum(range(125)) + 7)
        self.assertIsNone(result['summary']['likes'], 'Missing likes are not zero')
        self.assertEqual(result['channels'][0]['stats']['views'], 900000)
        self.assertNotEqual(result['channels'][0]['stats']['views'], result['summary']['views'])
        self.assertEqual(result['videos'][0]['stats']['availability'], 'not_public')
        self.assertTrue(result['videos'][0]['stats']['ownership_verified'])
        self.assertIn('old_streamer', [source['id'] for source in result['streamers']])
        self.assertIn('B', self.factory_calls, 'Disabled upload profile still receives read-only stats')
        self.now += REFRESH_SECONDS + 1
        self.service._request('', '28', automatic=True)
        self.service._worker.join(3)
        self.assertEqual(len(self.services['A'].batches), 6, 'Age never removes videos from periodic collection')

    def test_video_ids_deduplicated_and_wrong_owner_is_never_counted(self):
        self.store.jobs = [job('first'), job('duplicate'), job('wrong', channel='B')]
        self.services['B'].items = {'video': video()}
        self.refresh()
        result = self.snapshot()
        self.assertEqual(result['summary']['known_videos'], 1)
        self.assertEqual(result['summary']['views'], 25)
        self.assertEqual(self.services['A'].batches, [['video']])
        wrong = next(row for row in result['videos'] if row['id'] == 'wrong')
        self.assertEqual(wrong['stats']['availability'], 'wrong_channel')
        self.assertFalse(wrong['counts_toward_totals'])
        self.assertIsNone(wrong['stats']['views'])
        self.store.samples = [sample(5, 'wrong', views=999, observed_at=self.now + 1)]
        self.assertIsNone(self.snapshot()['videos'][2]['stats']['views'])

    def test_legacy_provenance_checkpoint_and_duplicate_sum(self):
        self.store.jobs.append(job('duplicate'))
        self.store.samples = [sample(1, observed_at=self.now - 200), sample(2, views=150, observed_at=self.now - 100, age=90000)]
        self.store.checkpoints = [{'clip_id': 'clip', 'hour': 24, 'state': 'recorded', 'sample_id': 1}]
        result = self.snapshot()
        row = result['videos'][0]
        self.assertEqual(row['stats']['source'], 'legacy_sample')
        self.assertFalse(row['stats']['ownership_verified'])
        self.assertEqual(row['stats']['views'], 150)
        self.assertEqual(result['summary']['views'], 150)
        self.assertEqual(row['checkpoint_24h']['views'], 100)
        self.store.checkpoints[0]['state'] = 'missed'
        self.assertIsNone(self.snapshot()['videos'][0]['checkpoint_24h'])

    def test_new_unavailable_response_never_resurrects_old_success(self):
        self.store.samples = [sample(1, observed_at=self.now - 100)]
        self.services['A'].items = {}
        self.refresh('A')
        row = self.snapshot()['videos'][0]
        self.assertEqual(row['stats']['source'], 'youtube_video_statistics')
        self.assertEqual(row['stats']['availability'], 'unavailable')
        self.assertIsNone(row['stats']['views'])

    def test_error_retains_stale_values_safe_message_and_retries(self):
        self.refresh('A')
        self.now += 61
        self.services['A'].fail = True
        self.refresh('A')
        result = self.snapshot()
        self.assertEqual(result['videos'][0]['stats']['views'], 25)
        self.assertTrue(result['videos'][0]['stats']['stale'])
        self.assertTrue(result['channels'][0]['stats']['error'])
        self.assertNotIn('SUPER_SECRET', json.dumps(result))
        self.assertNotIn('SUPER_SECRET', self.path.read_text())
        self.assertEqual(result['channels'][0]['next_check'], self.now + RETRY_SECONDS)
        self.services['A'].fail = False
        self.now += RETRY_SECONDS + 1
        self.refresh('A')
        self.assertFalse(self.snapshot()['videos'][0]['stats']['stale'])
        self.assertEqual(self.snapshot()['channels'][0]['stats']['error'], '')

    def test_partial_batch_error_preserves_prior_values_and_marks_only_failed_batch(self):
        self.store.jobs = [job(str(index), str(index)) for index in range(51)]
        self.services['A'].items = {str(index): video(str(index)) for index in range(51)}
        self.refresh('A')
        self.now += 61
        self.services['A'].fail_batch = 3  # First batch of the second refresh fails.
        self.refresh('A')
        result = self.snapshot()
        self.assertEqual(result['summary']['stale_videos'], 50)
        self.assertEqual(result['summary']['views'], 51 * 25)
        self.assertTrue(result['channels'][0]['stats']['collection_error'])

    def test_hidden_subscribers_nullable_private_cache_and_restart(self):
        self.services['A'].hidden = True
        self.refresh('A')
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        result = self.snapshot()
        self.assertIsNone(result['channels'][0]['stats']['subscribers'])
        self.assertTrue(result['channels'][0]['stats']['hidden_subscribers'])
        restarted = self.make_service()
        calls = len(self.factory_calls)
        value = restarted.snapshot({'jobs': self.store.jobs}, self.accounts)
        self.assertEqual(value['videos'][0]['stats']['views'], 25)
        self.assertEqual(len(self.factory_calls), calls)

    def test_analytics_period_has_actual_pacific_dates_and_no_inferred_subscribers(self):
        self.analytics_connected = True
        self.now = datetime(2026, 12, 10, 0, 30, tzinfo=timezone.utc).timestamp()
        self.refresh('A', '7')
        self.assertEqual(self.analytics_calls[0][2:], ('2026-12-02', '2026-12-08'))
        result = self.snapshot()
        report = result['channels'][0]['analytics']['periods']['7']
        self.assertEqual(report['summary']['subscribersGained'], 3)
        self.assertEqual(result['videos'][0]['analytics']['7']['subscribersGained'], 2)
        self.assertIsNone(result['videos'][0]['analytics']['7']['averageViewPercentage'])
        self.assertEqual(result['cohort_timezone'], 'Europe/Berlin')
        self.assertEqual(report['timezone'], 'America/Los_Angeles')
        self.assertEqual(result['videos'][0]['stats']['views'], 25)
        self.assertEqual(report['summary']['views'], 12)
        self.refresh('A', 'all')
        self.assertEqual(self.analytics_calls[-1][2], '2019-12-31')
        self.assertEqual(self.services['A'].channel_calls, 1, 'Range change reuses fresh Data API totals')

    def test_analytics_failure_does_not_block_base_stats_and_old_report_stales(self):
        self.analytics_connected = True
        self.refresh('A')
        self.now += 61
        self.analytics_fail = True
        self.services['A'].items['video']['statistics']['viewCount'] = '40'
        self.refresh('A')
        result = self.snapshot()
        self.assertEqual(result['videos'][0]['stats']['views'], 40)
        report = result['channels'][0]['analytics']['periods']['28']
        self.assertEqual(report['summary']['views'], 12)
        self.assertTrue(report['stale'])
        self.assertTrue(report['error'])
        self.assertNotIn('SUPER_SECRET', json.dumps(result))

    def test_classified_analytics_error_is_actionable_without_raw_exception(self):
        from clipmac.youtube_analytics import AnalyticsError
        self.analytics_connected = True
        normal = self.service.analytics_fetch
        def revoked(*args):
            raise AnalyticsError('reauth_required', 'Bitte Analytics erneut verbinden.')
        self.service.analytics_fetch = revoked
        self.refresh('A')
        analytics = self.snapshot()['channels'][0]['analytics']
        self.assertFalse(analytics['connected'])
        self.assertTrue(analytics['local_connected'])
        self.assertEqual(analytics['state'], 'reauth_required')
        self.assertEqual(analytics['error_codes']['28'], 'reauth_required')
        self.assertEqual(analytics['errors']['28'], 'Bitte Analytics erneut verbinden.')
        self.now += 61
        self.service.analytics_fetch = normal
        self.refresh('A')
        self.assertTrue(self.snapshot()['channels'][0]['analytics']['connected'])

    def test_singleflight_cooldown_and_disconnected_accounts(self):
        entered, release = threading.Event(), threading.Event()
        original = self.service.service_factory
        def blocking_factory(channel):
            entered.set()
            self.assertTrue(release.wait(2))
            return original(channel)
        self.service.service_factory = blocking_factory
        self.assertTrue(self.service.request_refresh('A')['accepted'])
        self.assertTrue(entered.wait(2))
        self.assertEqual(self.service.request_refresh('A')['reason'], 'running')
        release.set()
        self.service._worker.join(3)
        self.assertEqual(self.refresh('A')['reason'], 'cooldown')
        self.accounts['items'][1]['connected'] = False
        self.assertEqual(self.refresh('B')['reason'], 'no_accounts')
        with self.assertRaises(ValueError):
            self.service.request_refresh('missing')
        with self.assertRaises(ValueError):
            self.service.request_refresh('A', 'bad-period')

    def test_first_analytics_connection_can_refresh_during_basic_cooldown(self):
        self.refresh('A')
        self.assertEqual(self.refresh('A')['reason'], 'cooldown')
        self.analytics_connected = True
        self.assertTrue(self.refresh('A')['accepted'])
        self.assertEqual(len(self.analytics_calls), 1)
        self.assertEqual(self.services['A'].channel_calls, 1)
        self.assertEqual(self.refresh('A')['reason'], 'cooldown')

    def test_channel_credentials_refresh_uses_shared_auth_lock(self):
        lock = threading.RLock()
        original = self.service.service_factory
        seen = []
        def checked_factory(channel):
            seen.append(lock._is_owned())
            return original(channel)
        self.service.auth_lock = lock
        self.service.service_factory = checked_factory
        self.refresh('A')
        self.assertEqual(seen, [True])

    def test_preview_requires_existing_managed_final_file_and_handles_access_errors(self):
        runtime = Path(self.temp.name) / 'managed-runtime'
        arbitrary = Path(self.temp.name) / 'arbitrary.mp4'
        arbitrary.write_bytes(b'synthetic')
        self.store.jobs[0]['result']['file'] = str(arbitrary)
        with patch('clipmac.insights.RUNTIME', runtime):
            self.assertFalse(self.snapshot()['videos'][0]['local_preview'],
                             'A result.file outside the managed clip path is not a preview')
            expected = runtime / 'clips' / 'clip' / 'final.mp4'
            expected.parent.mkdir(parents=True)
            expected.write_bytes(b'synthetic')
            self.assertTrue(self.snapshot()['videos'][0]['local_preview'])
            with patch.object(Path, 'is_file', side_effect=PermissionError('synthetic access error')):
                self.assertFalse(self.snapshot()['videos'][0]['local_preview'])
            self.store.jobs[0]['id'] = '../escape'
            self.assertFalse(self.snapshot()['videos'][0]['local_preview'])
            self.store.jobs[0]['id'] = 'clip'
            expected.unlink()
            self.assertFalse(self.snapshot()['videos'][0]['local_preview'])

    def test_corrupt_cache_is_safe_and_does_not_call_network(self):
        self.path.write_text('{"version":1,"channels":{"A":[]}}')
        recovered = self.make_service()
        result = recovered.snapshot({'jobs': self.store.jobs}, self.accounts)
        self.assertTrue(result['refresh']['error'])
        self.assertIsNone(result['videos'][0]['stats']['views'])
        self.assertEqual(self.factory_calls, [])


if __name__ == '__main__':
    unittest.main()
