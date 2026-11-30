"""Local daily operations summary; no external messages or analytics claims."""
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def daily_report(state, now=None):
    zone = ZoneInfo('Europe/Berlin')
    instant = datetime.fromtimestamp(now, zone) if now is not None else datetime.now(zone)
    start = instant.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    end = instant.timestamp()
    total = Counter(published=0, failed=0, ready=0, processing=0, blocked=0)
    channels, alerts = {}, []
    for job in state.get('jobs', []):
        owner = job.get('target_channel_id') or state.get('settings', {}).get('channel_id', '')
        count = channels.setdefault(owner, Counter(published=0, failed=0, ready=0, processing=0, blocked=0))
        key = None
        if job['status'] == 'published' and start <= (job.get('published') or 0) <= end:
            key = 'published'
        elif job['status'] == 'failed' and start <= job.get('updated',0) <= end:
            key = 'failed'
        elif job['status'] == 'ready':
            key = 'ready'
        elif job['status'] in {'editing','downloading','uploading'}:
            key = 'processing'
        elif job['status'] == 'upload_unknown':
            key = 'blocked'
            alerts.append({'kind':'upload_unknown','channel_id':owner,'message':'Unklarer YouTube-Empfang. Automatischer Abgleich läuft; kein erneuter Upload.'})
        if key:
            total[key] += 1;count[key] += 1
    for owner, message in state.get('channel_errors', {}).items():
        alerts.append({'kind':'channel_error','channel_id':owner,'message':str(message)[:300]})
    for worker in state.get('worker_errors', {}):
        alerts.append({'kind':'worker_error','message':worker+' ist unterbrochen; Wiederanlauf wird versucht.'})
    if not state.get('active'):
        alerts.append({'kind':'paused','message':'Automatik ist pausiert. Es werden keine neuen Uploads gestartet.'})
    return {'day':instant.date().isoformat(),'timezone':'Europe/Berlin','counts':dict(total),
            'channels':[{'channel_id':owner,**dict(count)} for owner,count in channels.items() if any(count.values())],
            'alerts':alerts[:20], 'note':'Veröffentlicht/fehlgeschlagen: heute. Bereit/in Arbeit/blockiert: aktueller Bestand.'}
