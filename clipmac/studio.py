"""Read-only studio view. All future times are estimates, never reservations."""
import time
from .content_policy import rejection_reason, facecam_reason


def build_plan(state, account_state, now=None):
    now = time.time() if now is None else now
    cfg = state['settings']
    active = cfg.get('channel_id', '')
    titles = {a['id']: a['title'] for a in account_state.get('items', [])}
    batch = state.get('publish_batch') or {}
    per_batch = max(1, int(cfg.get('publish_batch_size', 1)))
    gap = max(1, int(cfg.get('publish_batch_interval_minutes', 60) if per_batch > 1 else cfg.get('publish_interval_minutes', 0)) * 60)
    next_at = max(now, state.get('next_publish') or now, state.get('upload_blocked_until') or 0)
    unknown = any(j['status'] in {'upload_unknown', 'uploading'} for j in state['jobs'])
    reports = {r['clip_id'] for r in state.get('reports', []) if r['status'] == 'open'}
    sealed = {item['id']: index for index, item in enumerate(batch.get('items', []))}
    jobs = [j for j in state['jobs'] if j['status'] in {'queued','downloading','editing','ready','uploading','upload_unknown','failed'}]
    jobs.sort(key=lambda j: (sealed.get(j['id'], 10000), -j['clip'].get('view_count',0),j['created']))
    used = sum(i['status'] in {'published','uploaded_private'} for i in batch.get('items', [])) if next_at <= now + 1 else 0
    capacity = max(0, per_batch - used)
    anchor = cfg.get('publish_batch_anchor', 0)
    following = (anchor + (int((now-anchor)//gap)+1)*gap) if anchor and anchor <= now else (next_at+gap)
    rows, ready_index = [], 0
    for job in jobs[:100]:
        target = job.get('target_channel_id') or active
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
        elif not state.get('active') or not cfg.get('publish_enabled'):
            reason = 'Automatik pausiert'
        elif unknown:
            reason = 'Wartet auf Abschluss oder Abgleich eines Uploads'
        elif not active:
            reason = 'Zuerst einen YouTube-Kanal verbinden'
        elif rejection_reason(job['clip'],cfg):
            reason = rejection_reason(job['clip'],cfg)
        elif job['status'] != 'ready':
            reason = 'Zeit folgt nach erfolgreichem Schnitt und Prüfung'
        elif facecam_reason(job['result'].get('render'),cfg):
            reason = 'Facecam-Prüfung erforderlich'
        else:
            estimate = next_at if ready_index < capacity else following + ((ready_index-capacity) // per_batch)*gap
            ready_index += 1
            reason = 'Voraussichtlich · abhängig von Verbindung, Prüfung und Uploaddauer'
        rows.append({'id':job['id'],'title':job['result'].get('metadata',{}).get('title') or job['clip'].get('title') or job['id'],
                     'streamer':job['clip'].get('broadcaster_name',''), 'thumbnail_url':job['clip'].get('thumbnail_url',''),
                     'status':job['status'],'target_channel_id':target,'target_channel_title':titles.get(target,cfg.get('channel_title') if target==active else target),
                     'estimated_at':estimate,'reason':reason})
    return {'items':rows,'next_window_at':next_at,'timezone':'Europe/Berlin','paused':not state.get('active'),
            'per_batch':per_batch,'interval_minutes':gap//60,'estimated':True}


def snapshot(state):
    from . import accounts
    account_state = accounts.snapshot()
    return {'accounts':account_state, 'plan':build_plan(state,account_state)}
