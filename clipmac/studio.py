"""Read-only studio view: saved publication windows and legacy estimates."""
import time
from .content_policy import rejection_reason, facecam_reason
from .daily_limit import day_window
from .quality_gate import rejection_reason as quality_reason


def saved_plan(state, account_state):
    """Present only the explicitly installed plan; never invent future slots."""
    plan = state.get('publishing_plan') or {}
    if not plan.get('exists'):
        return None
    owner = plan.get('channel_id', '')
    titles = {a['id']: a['title'] for a in account_state.get('items', [])}
    target_title = titles.get(owner, owner or 'Zielkanal fehlt')
    jobs = {job['id']: job for job in state.get('jobs', [])}
    rows = []
    for entry in plan.get('entries', []):
        job = jobs.get(entry['clip_id'], {})
        clip, result = job.get('clip', {}), job.get('result', {})
        rows.append({'id': entry['clip_id'],
                     'title': entry.get('title') or result.get('metadata', {}).get('title') or clip.get('title') or entry['clip_id'],
                     'streamer': entry.get('streamer') or clip.get('broadcaster_name', ''),
                     'thumbnail_url': entry.get('thumbnail') or clip.get('thumbnail_url', ''),
                     'status': entry['status'], 'processing_status': job.get('status', ''),
                     'reason': entry.get('reason', ''),
                     'target_channel_id': owner, 'target_channel_title': target_title,
                     'scheduled_at': entry['scheduled_at'], 'expires_at': entry['expires_at'],
                     'estimated_at': None, 'published_at': job.get('published') or None,
                     'youtube_id': entry.get('youtube_id', ''), 'fixed': True})
    rows.sort(key=lambda row: (row['scheduled_at'], row['id']))
    return {'id': plan.get('id'), 'fixed': True, 'estimated': False,
            'items': rows, 'target_channel_id': owner, 'target_channel_title': target_title,
            'status': plan.get('status', 'paused'), 'counts': plan.get('counts', {}),
            'paused': not plan.get('enabled', False), 'next_window_at': plan.get('next_at'),
            'timezone': 'Europe/Berlin'}


def build_plan(state, account_state, now=None):
    stored = saved_plan(state, account_state)
    if stored is not None:
        return stored
    now = time.time() if now is None else now
    cfg = state['settings']
    active = cfg.get('channel_id', '')
    titles = {a['id']: a['title'] for a in account_state.get('items', [])}
    batch = state.get('publish_batch') or {}
    per_batch = max(1, int(cfg.get('publish_batch_size', 1)))
    gap = max(1, int(cfg.get('publish_batch_interval_minutes', 60) if per_batch > 1 else cfg.get('publish_interval_minutes', 0)) * 60)
    next_at = max(now, state.get('next_publish') or now, state.get('upload_blocked_until') or 0)
    daily = state.get('daily_publish') or {}
    daily_limit = daily.get('limit')
    streamer_limits = cfg.get('streamer_daily_limits') or {}
    streamer_daily = daily.get('streamers') or {}
    reserved = daily.get('reserved', 0)
    ongoing_reserved = max(0, reserved - daily.get('legacy_reserved', 0))
    if daily.get('blocked') and ongoing_reserved < (daily_limit or 1):
        next_at = max(next_at, daily.get('reset_at') or day_window(now)[1])
    unknown = any(j['status'] in {'upload_unknown', 'uploading'} for j in state['jobs'])
    reports = {r['clip_id'] for r in state.get('reports', []) if r['status'] == 'open'}
    sealed = {item['id']: index for index, item in enumerate(batch.get('items', []))}
    jobs = [j for j in state['jobs'] if j['status'] in {'queued','downloading','editing','ready','uploading','upload_unknown','failed'}]
    jobs.sort(key=lambda j: (sealed.get(j['id'], 10000), -j['clip'].get('view_count',0),j['created']))
    used = sum(i['status'] in {'published','uploaded_private'} for i in batch.get('items', [])) if next_at <= now + 1 else 0
    hourly = daily.get('hourly') or {}
    if hourly.get('start_at', 0) <= next_at < hourly.get('reset_at', 0):
        # A previous pack or a removed gallery job can already have used slots
        # in this window. The persistent ledger is the authoritative count.
        used = hourly.get('published', 0) + hourly.get('reserved', 0)
    capacity = max(0, per_batch - used)
    anchor = cfg.get('publish_batch_anchor', 0)
    following = (anchor + (int((next_at-anchor)//gap)+1)*gap) if anchor and anchor <= next_at else (next_at+gap)
    slot_anchor = anchor or next_at
    window_counts = {int((next_at-slot_anchor)//gap): used}
    day_counts = {day_window(now)[2]: daily.get('published', 0) + reserved}
    source_counts = {day_window(now)[2]: {
        login: values.get('used', values.get('published', 0) + values.get('reserved', 0))
        for login, values in streamer_daily.items()}}
    last_estimate = next_at
    rows, ready_index = [], 0
    for job in jobs[:100]:
        target = job.get('target_channel_id') or active
        login = str(job['clip'].get('streamer_login') or '').strip().lower()
        reason, estimate = '', None
        if target != active:
            reason = 'Wartet auf Aktivierung des zugeordneten Kanals'
        elif job['id'] in reports:
            reason = 'Problembericht offen'
        elif job['status'] == 'upload_unknown':
            reason = 'YouTube-Empfang wird abgeglichen; kein erneuter Upload'
        elif job['status'] == 'failed':
            reason = job.get('error') or 'Verarbeitung fehlgeschlagen'
        elif job['status'] == 'uploading':
            reason = 'Upload läuft'
        elif cfg.get('connected') is False:
            reason = 'Google-Anmeldung für diesen Kanal fehlt'
        elif cfg.get('enabled') is False:
            reason = 'Kanalprofil deaktiviert'
        elif state.get('channel_errors', {}).get(active + ':upload'):
            reason = state['channel_errors'][active + ':upload']
        elif not state.get('active') or not cfg.get('publish_enabled'):
            reason = 'Automatik pausiert'
        elif unknown:
            reason = 'Wartet auf Abschluss oder Abgleich eines Uploads'
        elif ongoing_reserved > 0:
            reason = 'Uploadreservierungen müssen zuerst abgeschlossen oder abgeglichen werden'
        elif not active:
            reason = 'Zuerst einen YouTube-Kanal verbinden'
        elif streamer_limits and login not in streamer_limits:
            reason = 'Für diese Quelle ist kein Tagesbudget konfiguriert'
        elif rejection_reason(job['clip'],cfg):
            reason = rejection_reason(job['clip'],cfg)
        elif job['status'] != 'ready':
            reason = 'Zeit folgt nach erfolgreichem Schnitt und Prüfung'
        elif not (job['clip'].get('source_kind') == 'manual_import' and job['result'].get('imported_final') is True) and facecam_reason(job['result'].get('render'),cfg):
            reason = 'Facecam-Prüfung erforderlich'
        elif quality_reason(job['clip'],job['result'],cfg):
            reason = 'Automatische Schnittprüfung steht noch aus oder hält diesen Clip zurück'
        else:
            # Each source can use the current window independently. An exhausted
            # source must not push another source's free slots into tomorrow.
            if streamer_limits:
                estimate = max(next_at, job.get('not_before') or 0)
            else:
                estimate = next_at if ready_index < capacity else following + ((ready_index-capacity) // per_batch)*gap
                estimate = max(estimate, job.get('not_before') or 0, last_estimate)
            daily_delayed = bool(daily.get('blocked'))
            source_delayed = False
            if daily_limit or streamer_limits:
                # Simulate both the daily budget and pack capacity after midnight.
                # A deferred clip must not pull the following pack back into today.
                while True:
                    _, reset_at, day = day_window(estimate)
                    from .daily_limit import active_exception
                    effective_daily = daily_limit
                    if daily_limit and day != day_window(now)[2]:
                        effective_daily = min(100,daily.get('base_limit',daily_limit)+active_exception(cfg,day)[0])
                    if effective_daily and day_counts.get(day, ongoing_reserved) >= effective_daily:
                        estimate = reset_at
                        daily_delayed = True
                        continue
                    if streamer_limits and source_counts.get(day, {}).get(login, 0) >= streamer_limits[login]:
                        estimate = reset_at
                        source_delayed = True
                        continue
                    window = int((estimate-slot_anchor)//gap)
                    if window_counts.get(window, 0) >= per_batch:
                        estimate = slot_anchor + (window+1)*gap
                        continue
                    day_counts[day] = day_counts.get(day, ongoing_reserved) + 1
                    if streamer_limits:
                        counts = source_counts.setdefault(day, {})
                        counts[login] = counts.get(login, 0) + 1
                    window_counts[window] = window_counts.get(window, 0) + 1
                    break
            last_estimate = estimate
            ready_index += 1
            prefix = 'Streamer-Tageslimit berücksichtigt · ' if source_delayed else 'Tageslimit berücksichtigt · ' if daily_delayed else 'Voraussichtlich · '
            reason = prefix + 'abhängig von Verbindung, Prüfung und Uploaddauer'
        rows.append({'id':job['id'],'title':job['result'].get('metadata',{}).get('title') or job['clip'].get('title') or job['id'],
                     'streamer':job['clip'].get('broadcaster_name',''), 'thumbnail_url':job['clip'].get('thumbnail_url',''),
                     'status':job['status'],'target_channel_id':target,'target_channel_title':titles.get(target,cfg.get('channel_title') if target==active else target),
                     'estimated_at':estimate,'not_before':job.get('not_before',0),'reason':reason})
    return {'items':rows,'next_window_at':next_at,'timezone':'Europe/Berlin','paused':not state.get('active') or not cfg.get('publish_enabled') or cfg.get('enabled') is False,
            'per_batch':per_batch,'interval_minutes':gap//60,'daily_publish':daily,'estimated':True}


def snapshot(state, store=None):
    from . import accounts, profiles
    from .reports import daily_report
    account_state = accounts.snapshot()
    channel_profiles = profiles.list_profiles()
    stored = saved_plan(state, account_state)
    if stored is not None:
        if store:
            for profile in channel_profiles:
                cfg = {**state['settings'], **profile, 'channel_id': profile['channel_id']}
                profile['daily_publish'] = store.daily_publish_status(cfg, time.time())
        plan = stored
    elif not store or not channel_profiles:
        plan = build_plan(state, account_state)
    else:
        from .scheduling import batch_snapshot
        plans = []
        now = time.time()
        for profile in channel_profiles:
            cfg = {**state['settings'], **profile, 'channel_id':profile['channel_id']}
            cfg['channel_title'] = next((a['title'] for a in account_state['items'] if a['id']==cfg['channel_id']), cfg['channel_id'])
            profile['daily_publish'] = store.daily_publish_status(cfg, now)
            subset = {**state, 'settings':cfg,
                      'active':state['active'] and profile.get('enabled',False) and profile.get('connected',False),
                      'jobs':[j for j in state['jobs'] if (j.get('target_channel_id') or state['settings'].get('channel_id'))==cfg['channel_id']],
                      'publish_batch':batch_snapshot(store,cfg),
                      'daily_publish':profile['daily_publish'],
                      'upload_blocked_until':store.upload_blocked_until(cfg['channel_id']),
                      'next_publish':store.next_publish(now,cfg.get('publish_interval_minutes',0),cfg)}
            plans.append(build_plan(subset,account_state,now))
        plan = {'items':[row for p in plans for row in p['items']],
                'next_window_at':min((p['next_window_at'] for p in plans if not p['paused']),default=None),
                'timezone':'Europe/Berlin','paused':not state['active'],'estimated':True,
                'per_batch':state['settings'].get('publish_batch_size',1),
                'interval_minutes':state['settings'].get('publish_batch_interval_minutes',60)}
    return {'accounts':account_state, 'profiles':channel_profiles, 'plan':plan, 'report':daily_report(state)}
