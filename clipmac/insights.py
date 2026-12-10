"""Read-only YouTube observations, separate from publishing and feedback labels.

GET snapshots never make network calls. The collector revisits every known upload
(including old/private videos) every six hours. It writes only a private, atomic
cache: no upload settings, jobs, learning samples, or publication ledgers change.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import threading
import time
from zoneinfo import ZoneInfo

from .environment import DEVELOPMENT, RUNTIME
from .state import atomic_json

REFRESH_SECONDS = 6 * 3600
RETRY_SECONDS = 15 * 60
MANUAL_COOLDOWN = 60
PERIODS = frozenset({'7', '28', '90', 'all'})
PUBLISHED = frozenset({'published', 'uploaded_private'})
PACIFIC = ZoneInfo('America/Los_Angeles')
METRICS = ('views', 'likes', 'comments')
ERROR = 'YouTube-Zahlen konnten nicht aktualisiert werden. Gespeicherte Messwerte bleiben als veraltet sichtbar.'


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value) if str(value).isdigit() else None
    except (TypeError, ValueError, OverflowError):
        return None


def _epoch(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


def _empty_stats(availability='unmeasured'):
    return {**dict.fromkeys(METRICS), 'observed_at': None, 'availability': availability,
            'source': 'none', 'ownership_verified': False, 'stale': True, 'error': ''}


def _has_local_preview(job):
    """Match the video route's managed path, never probe an arbitrary result.file."""
    clip_id = job.get('id')
    if not job.get('result', {}).get('file') or not isinstance(clip_id, str):
        return False
    if not clip_id or clip_id in {'.', '..'} or '/' in clip_id or '\\' in clip_id:
        return False
    try:
        return (RUNTIME / 'clips' / clip_id / 'final.mp4').is_file()
    except OSError:
        return False


def _aggregate(videos):
    chosen = [video for video in videos if video['counts_toward_totals']]
    result = {'known_videos': len(chosen), 'published': len(chosen),
              'measured_videos': sum(video['stats']['views'] is not None for video in chosen),
              'coverage': {}}
    result['measured'] = result['measured_videos']
    for key in METRICS:
        values = [video['stats'][key] for video in chosen if video['stats'][key] is not None]
        result[key] = sum(values) if values else None
        result['coverage'][key] = {'measured': len(values), 'total': len(chosen)}
    result['stale_videos'] = sum(video['stats']['stale'] for video in chosen)
    result['legacy_videos'] = sum(video['stats']['source'] == 'legacy_sample' for video in chosen)
    return result


def _default_accounts():
    from .accounts import snapshot
    return snapshot()


def _default_service(channel_id):
    from .publisher import service_for_channel
    return service_for_channel(channel_id)


def _default_analytics_status(channel_id):
    from .analytics_auth import status
    return status(channel_id)


def _default_analytics_fetch(channel_id, video_ids, start_date, end_date):
    from .analytics_auth import service_for_channel
    from .youtube_analytics import fetch_reports
    return fetch_reports(service_for_channel(channel_id), channel_id, video_ids, start_date, end_date)


class InsightsService:
    def __init__(self, store, *, cache_path=None, service_factory=None, account_provider=None,
                 analytics_fetch=None, analytics_status=None, clock=time.time, auth_lock=None):
        self.store = store
        self.path = Path(cache_path) if cache_path is not None else RUNTIME / 'insights-cache.json'
        self.service_factory = service_factory or _default_service
        self.account_provider = account_provider or _default_accounts
        self.analytics_fetch = analytics_fetch or _default_analytics_fetch
        self.analytics_status = analytics_status or _default_analytics_status
        self.clock = clock
        self.auth_lock = auth_lock if auth_lock is not None else threading.RLock()
        self._network_allowed = not DEVELOPMENT or service_factory is not None
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._worker = None
        self._scheduler = None
        self._running = False
        self._cache_error = ''
        self._cache = {'version': 1, 'channels': {}, 'last_started': None, 'last_finished': None}
        try:
            if self.path.is_file():
                cache = json.loads(self.path.read_text())
                if cache.get('version') != 1 or not isinstance(cache.get('channels'), dict):
                    raise ValueError('unsupported cache')
                for channel in cache['channels'].values():
                    if not isinstance(channel, dict):
                        raise ValueError('invalid channel cache')
                    for key in ('stats', 'videos', 'analytics', 'period_attempts', 'analytics_errors', 'analytics_error_codes', 'analytics_attempts'):
                        if key in channel and not isinstance(channel[key], dict):
                            raise ValueError('invalid cache section')
                    if any(not isinstance(value, dict) for value in channel.get('videos', {}).values()):
                        raise ValueError('invalid cached observation')
                    for report in channel.get('analytics', {}).values():
                        if not isinstance(report, dict) or not isinstance(report.get('videos', {}), dict):
                            raise ValueError('invalid cached report')
                self._cache.update(cache)
        except (OSError, ValueError, TypeError, AttributeError):
            self._cache_error = 'Der Statistik-Cache ist nicht lesbar. Neue Messungen werden separat aufgebaut.'

    def start(self):
        """Start a single read-only scheduler; no worker is created by snapshot()."""
        with self._lock:
            if self._scheduler or self._stop.is_set() or not self._network_allowed:
                return
            self._scheduler = threading.Thread(target=self._schedule, name='clipmac-insights-schedule', daemon=True)
            self._scheduler.start()

    def close(self, timeout=2):
        self._stop.set()
        deadline = time.monotonic() + max(0, timeout)
        for thread in (self._scheduler, self._worker):
            if thread and thread is not threading.current_thread():
                thread.join(max(0, deadline - time.monotonic()))

    def _schedule(self):
        while not self._stop.is_set():
            try:
                self._request('', '28', automatic=True)
            except Exception:
                # Never expose credentials/transport exceptions through status or logs.
                with self._lock:
                    self._cache_error = ERROR
            self._stop.wait(30)

    def request_refresh(self, channel_id='', period='28'):
        """Queue a single background refresh. Repeated clicks cannot create workers."""
        return self._request(channel_id, period, automatic=False)

    def _request(self, channel_id, period, automatic):
        if period not in PERIODS:
            raise ValueError('Bitte 7, 28, 90 oder all als Statistikzeitraum wählen.')
        if not isinstance(channel_id, str):
            raise ValueError('Ungültiger Statistikkanal.')
        with self._lock:
            if self._stop.is_set() or not self._network_allowed:
                return {'accepted': False, 'running': self._running, 'reason': 'disabled', 'retry_at': None}
            if self._running:
                return {'accepted': False, 'running': True, 'reason': 'running', 'retry_at': None}
        accounts = self.account_provider().get('items', [])
        if channel_id and not any(item.get('id') == channel_id for item in accounts):
            raise ValueError('Diesen Statistikkanal bitte zuerst verbinden.')
        items = [item for item in accounts if item.get('connected') and (not channel_id or item['id'] == channel_id)]
        now = self.clock()
        with self._lock:
            if self._running:
                return {'accepted': False, 'running': True, 'reason': 'running', 'retry_at': None}
            due, retry = [], []
            for item in items:
                cached = self._cache['channels'].get(item['id'], {})
                allowed = cached.get('next_check', 0) if automatic else cached.get('period_attempts', {}).get(period, 0) + MANUAL_COOLDOWN
                # Newly granted read access must not wait behind a recent basic-only refresh.
                analytics_new = False
                if not automatic:
                    try:
                        auth = self.analytics_status(item['id'])
                        attempted = cached.get('analytics_attempts', {}).get(period)
                        analytics_new = bool(auth.get('connected')) and (attempted is None or (auth.get('connected_at') or 0) > attempted)
                    except Exception:
                        pass
                if not cached or allowed <= now or analytics_new:
                    due.append(item)
                else:
                    retry.append(allowed)
            if not due:
                return {'accepted': False, 'running': False, 'reason': 'cooldown' if items else 'no_accounts',
                        'retry_at': min(retry) if retry else None}
            self._running = True
            self._cache['last_started'] = now
            self._worker = threading.Thread(target=self._refresh, args=(due, period),
                                            name='clipmac-insights-refresh', daemon=True)
            self._worker.start()
            return {'accepted': True, 'running': True, 'reason': 'started', 'retry_at': None}

    def _refresh(self, accounts, period):
        try:
            jobs = self.store.rows()
            for account in accounts:
                if self._stop.is_set():
                    break
                self._refresh_channel(account, jobs, period)
        except Exception:
            with self._lock:
                self._cache_error = ERROR
        finally:
            with self._lock:
                self._cache['last_finished'] = self.clock()
                try:
                    atomic_json(self.path, self._cache, private=True)
                except OSError:
                    self._cache_error = 'Statistikdaten konnten lokal nicht gespeichert werden. Bitte Dateizugriff prüfen.'
                self._running = False

    def _refresh_channel(self, account, jobs, period):
        channel_id, now = account['id'], self.clock()
        with self._lock:
            cached = deepcopy(self._cache['channels'].get(channel_id, {}))
        cached.setdefault('videos', {})
        cached.setdefault('analytics', {})
        cached.setdefault('analytics_errors', {})
        cached.setdefault('analytics_error_codes', {})
        cached.setdefault('period_attempts', {})[period] = now
        cached['last_attempt'] = now
        video_ids = sorted({job['youtube_id'] for job in jobs if job.get('target_channel_id') == channel_id
                            and job.get('status') in PUBLISHED and job.get('youtube_id')})
        failed = bool(cached.get('error'))
        # An Analytics range change within a minute reuses fresh Data API totals.
        needs_base = not cached.get('stats') or now - cached.get('base_attempt', 0) >= MANUAL_COOLDOWN
        if needs_base:
            cached['base_attempt'] = now
            try:
                with self.auth_lock:
                    service = self.service_factory(channel_id)
                response = service.channels().list(part='snippet,statistics', id=channel_id).execute(num_retries=0)
                item = next((item for item in response.get('items', []) if item.get('id') == channel_id), None)
                if not item:
                    raise ValueError('channel ownership unavailable')
                stats = item.get('statistics', {})
                hidden = stats.get('hiddenSubscriberCount') is True
                cached['stats'] = {'views': _number(stats.get('viewCount')),
                                   'subscribers': None if hidden else _number(stats.get('subscriberCount')),
                                   'video_count': _number(stats.get('videoCount')),
                                   'hidden_subscribers': hidden, 'subscriber_count_rounded': True,
                                   'created_at': _epoch(item.get('snippet', {}).get('publishedAt')),
                                   'availability': 'available', 'observed_at': now,
                                   'source': 'youtube_channel_statistics', 'error': ''}
                cached['error'] = ''
                failed = False
                for start in range(0, len(video_ids), 50):
                    if self._stop.is_set():
                        failed = True
                        break
                    batch = video_ids[start:start + 50]
                    try:
                        response = service.videos().list(part='snippet,statistics,status', id=','.join(batch)).execute(num_retries=0)
                        items = {item.get('id'): item for item in response.get('items', [])}
                        for video_id in batch:
                            item = items.get(video_id)
                            values = _empty_stats('unavailable')
                            values.update(source='youtube_video_statistics', observed_at=now, stale=False)
                            if item and item.get('snippet', {}).get('channelId') == channel_id:
                                raw = item.get('statistics', {})
                                values.update(availability='public' if item.get('status', {}).get('privacyStatus') == 'public' else 'not_public',
                                              views=_number(raw.get('viewCount')), likes=_number(raw.get('likeCount')),
                                              comments=_number(raw.get('commentCount')), ownership_verified=True,
                                              published_at=_epoch(item.get('snippet', {}).get('publishedAt')))
                            elif item:
                                values['availability'] = 'wrong_channel'
                            cached['videos'][video_id] = values
                    except Exception:
                        failed = True
                        for video_id in batch:
                            values = cached['videos'].setdefault(video_id, _empty_stats())
                            values.update(error=ERROR, stale=True)
                        cached['error'] = ERROR
            except Exception:
                failed = True
                cached['error'] = ERROR
                if cached.get('stats'):
                    cached['stats']['error'] = ERROR
                for values in cached['videos'].values():
                    values.update(error=ERROR, stale=True)
        try:
            analytics_status = self.analytics_status(channel_id)
        except Exception:
            analytics_status = {'connected': False, 'state': 'unavailable', 'message': 'Analytics-Verbindung nicht lesbar.'}
        if analytics_status.get('connected'):
            cached.setdefault('analytics_attempts', {})[period] = now
            try:
                start_date, end_date = self._period_dates(period, cached, now)
                report = self.analytics_fetch(channel_id, video_ids, start_date, end_date)
                if report.get('channel_id') != channel_id:
                    raise ValueError('analytics ownership mismatch')
                cached['analytics'][period] = deepcopy(report)
                cached['analytics_errors'].pop(period, None)
                cached['analytics_error_codes'].pop(period, None)
                cached.pop('analytics_connection_error', None)
            except Exception as exc:
                from .youtube_analytics import AnalyticsError
                failed = True
                message = str(exc) if isinstance(exc, AnalyticsError) else 'YouTube Analytics konnte diesen Zeitraum nicht aktualisieren. Vorhandene Berichte bleiben als veraltet markiert.'
                code = exc.code if isinstance(exc, AnalyticsError) else 'request_failed'
                cached['analytics_errors'][period] = message
                cached['analytics_error_codes'][period] = code
                if code in {'reauth_required', 'missing_scope', 'identity_mismatch', 'invalid_credentials', 'unexpected_scopes'}:
                    cached['analytics_connection_error'] = {'code': code, 'message': message, 'observed_at': now}
        cached['next_check'] = now + (RETRY_SECONDS if failed else REFRESH_SECONDS)
        with self._lock:
            self._cache['channels'][channel_id] = cached
            self._cache_error = ''
            try:
                atomic_json(self.path, self._cache, private=True)
            except OSError:
                self._cache_error = 'Statistikdaten konnten lokal nicht gespeichert werden. Bitte Dateizugriff prüfen.'

    @staticmethod
    def _period_dates(period, cached, now):
        # Analytics days are Pacific, not the Berlin publication-cohort calendar.
        end = datetime.fromtimestamp(now, PACIFIC).date() - timedelta(days=1)
        if period == 'all':
            created = cached.get('stats', {}).get('created_at')
            if created is None:
                raise ValueError('channel creation date unavailable')
            start = datetime.fromtimestamp(created, PACIFIC).date()
        else:
            start = end - timedelta(days=int(period) - 1)
        if start > end:
            raise ValueError('no completed reporting day')
        return start.isoformat(), end.isoformat()

    def snapshot(self, state, account_state):
        """Return only cached observations plus local jobs. Never initiate OAuth/API I/O."""
        now = self.clock()
        with self._lock:
            cache, running, cache_error = deepcopy(self._cache), self._running, self._cache_error
        jobs = state.get('jobs', [])
        samples = self.store.performance_rows()
        samples_by_id = {sample['id']: sample for sample in samples}
        jobs_by_id = {job['id']: job for job in jobs}
        owners = {}
        for job in jobs:
            if job.get('youtube_id') and job.get('status') in PUBLISHED:
                owners.setdefault(job['youtube_id'], set()).add(job.get('target_channel_id') or '')
        legacy = {}
        for sample in samples:
            job = jobs_by_id.get(sample.get('clip_id'))
            if not job or not job.get('youtube_id') or sample.get('youtube_id') != job['youtube_id']:
                continue
            key = (job.get('target_channel_id') or '', job['youtube_id'])
            if key not in legacy or (sample.get('observed_at', 0), sample.get('id', 0)) > (legacy[key].get('observed_at', 0), legacy[key].get('id', 0)):
                legacy[key] = sample
        checkpoints = {row['clip_id']: row for row in self.store.checkpoint_rows() if row.get('hour') == 24}
        accounts = {item['id']: item for item in account_state.get('items', [])}
        channels, videos, source_names = {}, [], {}
        for channel_id in dict.fromkeys([*accounts, *(job.get('target_channel_id') or '' for job in jobs)]):
            local = cache['channels'].get(channel_id, {})
            stats = deepcopy(local.get('stats') or {'views': None, 'subscribers': None, 'video_count': None,
                             'hidden_subscribers': None, 'availability': 'unmeasured', 'observed_at': None,
                             'source': 'none', 'error': local.get('error', '')})
            stats['stale'] = bool(stats.get('error')) or stats.get('observed_at') is None or now - stats['observed_at'] >= REFRESH_SECONDS
            stats['collection_error'] = local.get('error', '')
            try:
                auth = self.analytics_status(channel_id) if channel_id else {'connected': False, 'state': 'not_connected'}
            except Exception:
                auth = {'connected': False, 'state': 'unavailable'}
            connection_error = local.get('analytics_connection_error')
            if connection_error:
                auth = {**auth, 'local_connected': bool(auth.get('connected')), 'connected': False,
                        'state': connection_error['code'], 'message': connection_error['message']}
            periods = deepcopy(local.get('analytics', {}))
            for period, report in periods.items():
                report['error'] = local.get('analytics_errors', {}).get(period, '')
                report['stale'] = bool(report['error']) or not auth.get('connected') or now - report.get('observed_at', 0) >= REFRESH_SECONDS
            account = accounts.get(channel_id, {})
            channels[channel_id] = {'id': channel_id, 'title': account.get('title') or channel_id or 'Nicht zugeordnet',
                                    'active': account.get('active', False), 'connected': account.get('connected', False),
                                    'stats': stats, 'next_check': local.get('next_check'),
                                    'analytics': {**auth, 'periods': periods, 'errors': local.get('analytics_errors', {}),
                                                  'error_codes': local.get('analytics_error_codes', {})}}
        for job in jobs:
            channel_id = job.get('target_channel_id') or ''
            clip, result = job.get('clip', {}), job.get('result', {})
            video_id = job.get('youtube_id') or ''
            source = clip.get('streamer_login') or clip.get('broadcaster_name') or 'unknown'
            source_names[source] = clip.get('broadcaster_name') or source
            values = _empty_stats('not_published')
            is_published = job.get('status') in PUBLISHED and bool(video_id)
            if is_published:
                values = _empty_stats()
                candidate = deepcopy(cache['channels'].get(channel_id, {}).get('videos', {}).get(video_id))
                sample = legacy.get((channel_id, video_id))
                # Latest missing/unavailable observation wins too; never resurrect older success.
                if sample and (candidate is None or (candidate.get('availability') != 'wrong_channel' and sample.get('observed_at', 0) > (candidate.get('observed_at') or 0))):
                    usable = sample.get('availability') in {'public', 'not_public'} and len(owners.get(video_id, [])) == 1
                    candidate = {**{key: _number(sample.get(key)) if usable else None for key in METRICS},
                                 'observed_at': sample.get('observed_at'), 'availability': sample.get('availability', 'unavailable') if usable else 'unavailable',
                                 'source': 'legacy_sample', 'ownership_verified': False, 'error': ''}
                if candidate:
                    values.update(candidate)
                values['stale'] = bool(values.get('error')) or values.get('observed_at') is None or now - values['observed_at'] >= REFRESH_SECONDS
            checkpoint = checkpoints.get(job['id'], {})
            at_24h = samples_by_id.get(checkpoint.get('sample_id')) if checkpoint.get('state') == 'recorded' else None
            if at_24h and (at_24h.get('youtube_id') != video_id or at_24h.get('clip_id') != job['id'] or not is_published
                           or at_24h.get('availability') != 'public' or _number(at_24h.get('views')) is None
                           or not 86400 <= (at_24h.get('age_seconds') or 0) <= 87300):
                at_24h = None
            periods = channels[channel_id]['analytics']['periods']
            video_analytics = {period: deepcopy(report.get('videos', {}).get(video_id)) for period, report in periods.items()
                               if is_published and video_id in report.get('videos', {})}
            videos.append({'id': job['id'], 'youtube_id': video_id, 'channel_id': channel_id,
                           'title': result.get('metadata', {}).get('title') or clip.get('title') or job['id'],
                           'streamer_login': source, 'streamer': source_names[source],
                           'source_kind': clip.get('source_kind') or 'twitch', 'thumbnail_url': clip.get('thumbnail_url') or '',
                           'created_at': job.get('created'), 'published_at': job.get('published'), 'status': job.get('status'),
                           'local_preview': _has_local_preview(job), 'stats': values, 'analytics': video_analytics,
                           'counts_toward_totals': False, 'aggregate_key': video_id or None,
                           'checkpoint_24h': {key: at_24h.get(key) for key in ('views', 'observed_at', 'age_seconds', 'availability')} if at_24h else None})
        # A video can be represented by several local jobs. Count it once globally,
        # favoring an explicitly verified owner over a conflicting legacy record.
        canonical = {}
        for video in videos:
            if not video['youtube_id'] or video['status'] not in PUBLISHED or video['stats']['availability'] == 'wrong_channel':
                continue
            key = video['youtube_id']
            rank = (video['stats']['ownership_verified'], video['stats']['observed_at'] or 0)
            previous = canonical.get(key)
            if previous is None or rank > (previous['stats']['ownership_verified'], previous['stats']['observed_at'] or 0):
                canonical[key] = video
        for video in canonical.values():
            video['counts_toward_totals'] = True
        for channel in channels.values():
            channel['known_videos'] = _aggregate([video for video in videos if video['channel_id'] == channel['id']])
        next_checks = [local['next_check'] for local in cache['channels'].values() if local.get('next_check')]
        return {'version': 1, 'generated_at': now, 'cohort_timezone': 'Europe/Berlin',
                'refresh': {'running': running, 'last_started': cache.get('last_started'), 'last_finished': cache.get('last_finished'),
                            'next_check': min(next_checks) if next_checks else None,
                            'can_refresh': self._network_allowed and not self._stop.is_set() and any(item.get('connected') for item in accounts.values()),
                            'error': cache_error},
                'channels': list(channels.values()), 'videos': videos,
                'streamers': [{'id': key, 'title': value} for key, value in sorted(source_names.items(), key=lambda item: item[1].casefold())],
                'summary': _aggregate(videos)}
