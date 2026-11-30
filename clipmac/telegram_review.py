"""Local Telegram review queue. No approval means no publication."""
import hashlib
import json
import re
import secrets
import threading
import time
from pathlib import Path

from .state import RUNTIME, Store, atomic_json, settings


def fingerprint(result):
    p = Path(result['file'])
    digest = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    digest.update(json.dumps(result['metadata'], sort_keys=True, ensure_ascii=False).encode())
    return digest.hexdigest()


def initialize(store):
    with store.db() as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS telegram_reviews (
          id TEXT PRIMARY KEY, clip_id TEXT NOT NULL, revision TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', message_id INTEGER,
          created REAL NOT NULL, note TEXT NOT NULL DEFAULT '', notified INTEGER DEFAULT 0,
          UNIQUE(clip_id,revision));''')


def approved(result, store=None):
    if not settings().get('telegram_approval_required', True):
        return True
    store = store or Store()
    try:
        revision = fingerprint(result)
        with store.db() as db:
            return db.execute("SELECT 1 FROM telegram_reviews WHERE revision=? AND status='approved'", (revision,)).fetchone() is not None
    except Exception:
        return False


def require_approval(result):
    if not approved(result):
        raise RuntimeError('Telegram-Freigabe für diese Videofassung fehlt.')


class TelegramReviews:
    def __init__(self, store):
        self.store = store
        initialize(store)
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.error = ''
        self.credentials = RUNTIME / 'credentials/telegram.json'
        self.progress = RUNTIME / 'telegram-progress.json'
        self.state = json.loads(self.progress.read_text()) if self.progress.exists() else {'offset': 0}
        self.config = json.loads(self.credentials.read_text()) if self.credentials.exists() else {}

    def save(self):
        atomic_json(self.progress, self.state, private=True)

    def api(self, method, data=None, files=None, token=None):
        import requests
        token = token or self.config.get('token')
        if not token:
            raise RuntimeError('Telegram noch nicht eingerichtet.')
        try:
            response = requests.post('https://api.telegram.org/bot' + token + '/' + method,
                                     data=data or {}, files=files, timeout=(10, 90 if files else 25), allow_redirects=False)
            value = response.json()
            if not response.ok or not value.get('ok'):
                raise ValueError()
            return value['result']
        except Exception:
            # Requests exceptions contain the secret URL. Never surface them.
            raise RuntimeError('Telegram-Anfrage fehlgeschlagen. Verbindung und Bot-Token prüfen.') from None

    def configure(self, token):
        if not isinstance(token, str) or not re.fullmatch(r'\d{5,}:[A-Za-z0-9_-]{25,}', token.strip()):
            raise ValueError('Bitte einen gültigen BotFather-Token eingeben.')
        with self.lock:
            if self.config.get('chat_id'):
                raise ValueError('Bereits verbunden. Kontowechsel erfordert eine lokale Neueinrichtung.')
            me = self.api('getMe', token=token.strip())
            if not me.get('is_bot'):
                raise ValueError('Kein Bot-Konto.')
            webhook = self.api('getWebhookInfo', token=token.strip())
            if webhook.get('url'):
                raise ValueError('Dieser Bot wird bereits per Webhook benutzt. Bitte einen eigenen MacClip-Bot erstellen.')
            self.config = {'token': token.strip(), 'username': me['username'],
                           'pair': secrets.token_urlsafe(24), 'expires': time.time()+1800}
            atomic_json(self.credentials, self.config, private=True)
            self.state = {'offset': 0}
            self.save()
            self.error = ''
        return self.snapshot()

    def snapshot(self):
        with self.store.db() as db:
            counts = dict(db.execute('SELECT status,COUNT(*) FROM telegram_reviews GROUP BY status').fetchall())
            recent = [dict(r) for r in db.execute('SELECT clip_id,status,note,created FROM telegram_reviews ORDER BY created DESC LIMIT 20')]
        cfg = self.config
        return {'configured': bool(cfg.get('token')), 'connected': bool(cfg.get('chat_id')),
                'username': cfg.get('username'), 'error': self.error, 'counts': counts,
                'pair_url': ('https://t.me/' + cfg['username'] + '?start=' + cfg['pair'])
                    if cfg.get('pair') and cfg.get('expires',0)>time.time() else None,
                'approval_required': settings().get('telegram_approval_required', True), 'recent': recent}

    def ack(self, data):
        # Telegram expires callback popups quickly. A failed popup must not
        # prevent durable decisions or block later updates.
        try:
            self.api('answerCallbackQuery', data)
        except RuntimeError:
            pass

    def authorized(self, message):
        return (message.get('chat', {}).get('type') == 'private'
                and message.get('chat', {}).get('id') == self.config.get('chat_id')
                and message.get('from', {}).get('id') == self.config.get('user_id'))

    def handle(self, update):
        msg = update.get('message')
        if msg:
            text = msg.get('text', '')
            if not self.config.get('chat_id'):
                expected = '/start ' + self.config.get('pair', '!')
                if (msg.get('chat', {}).get('type') == 'private' and text == expected
                        and self.config.get('expires', 0) > time.time() and not msg.get('from',{}).get('is_bot')):
                    self.config.update(chat_id=msg['chat']['id'], user_id=msg['from']['id'])
                    self.config.pop('pair', None)
                    atomic_json(self.credentials, self.config, private=True)
                    self.api('sendMessage', {'chat_id': self.config['chat_id'], 'text': 'MacClip verbunden. Nur deine Freigaben zählen. Vorschauen folgen automatisch; ohne Freigabe wird nichts gepostet.'})
                return
            if not self.authorized(msg):
                return
            review_id = self.state.get('feedback')
            if review_id and text and not text.startswith('/'):
                with self.store.db() as db:
                    db.execute("UPDATE telegram_reviews SET status='changes', note=? WHERE id=?", (text[:3000],review_id))
                self.state.pop('feedback',None)
                self.api('sendMessage', {'chat_id': self.config['chat_id'], 'text': 'Änderungswunsch gespeichert. Der Clip bleibt gesperrt. Die Korrektur erfolgt noch nicht automatisch.'})
            return
        callback = update.get('callback_query')
        if not callback:
            return
        envelope = {**callback.get('message', {}), 'from': callback.get('from',{})}
        if not self.authorized(envelope):
            return
        action, _, review_id = callback.get('data', '').partition(':')
        if action not in {'approve','reject','change'}:
            return
        with self.store.db() as db:
            row = db.execute('SELECT * FROM telegram_reviews WHERE id=?', (review_id,)).fetchone()
        if not row or row['message_id'] != envelope.get('message_id'):
            return
        job = self.store.get(row['clip_id'])
        if not job or job['status'] != 'ready' or fingerprint(job['result']) != row['revision']:
            self.ack( {'callback_query_id': callback['id'], 'text': 'Diese Fassung ist nicht mehr verfügbar oder bereits im Upload.'})
            return
        from .content_policy import rejection_reason, facecam_reason
        reason = rejection_reason(job['clip'], settings()) or facecam_reason(job['result'].get('render'),settings())
        if reason:
            self.ack( {'callback_query_id': callback['id'], 'text': 'Clip ist abgelaufen oder besteht die technischen Prüfungen nicht.'})
            return
        # Serialize with job reservation so a late rejection cannot silently race a queued upload.
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            status = db.execute('SELECT status FROM jobs WHERE id=?',(row['clip_id'],)).fetchone()
            if not status or status[0] != 'ready':
                return
            db.execute('UPDATE telegram_reviews SET status=? WHERE id=?',
                       ({'approve':'approved','reject':'rejected','change':'changes'}[action],review_id))
        if action == 'change':
            self.state['feedback'] = review_id
        self.save()
        answer = {'approve':'Freigegeben. Veröffentlichung nach Zeitplan, solange der Clip aktuell bleibt.',
                  'reject':'Abgelehnt. Dieser Clip wird nicht veröffentlicht.',
                  'change':'Bitte beschreibe jetzt in einer Textnachricht, was geändert werden soll. Clip bleibt gesperrt.'}[action]
        self.ack( {'callback_query_id':callback['id'],'text':'Gespeichert'})
        self.api('sendMessage', {'chat_id':self.config['chat_id'],'text':answer})

    def send_next(self):
        from .content_policy import rejection_reason, facecam_reason
        from .media import run, binary
        cfg = settings()
        held = {r['clip_id'] for r in self.store.report_rows() if r['status']=='open'}
        bad = {r['clip_id'] for r in self.store.rating_rows() if r.get('value')=='bad'}
        for job in self.store.rows('ready'):
            if job['id'] in held|bad or rejection_reason(job['clip'],cfg) or facecam_reason(job['result'].get('render'),cfg):
                continue
            revision = fingerprint(job['result'])
            with self.store.db() as db:
                existing = db.execute('SELECT id FROM telegram_reviews WHERE clip_id=? AND revision=?',(job['id'],revision)).fetchone()
            if existing:
                continue
            review_id = secrets.token_hex(12)
            folder = RUNTIME/'telegram-previews'
            folder.mkdir(exist_ok=True)
            preview = folder/(review_id+'.mp4')
            try:
                run([binary('ffmpeg'),'-v','error','-nostdin','-y','-i',job['result']['file'],
                     '-vf','scale=540:960','-c:v','libx264','-preset','veryfast','-crf','26',
                     '-maxrate','1200k','-bufsize','2400k','-c:a','aac','-b:a','96k','-movflags','+faststart',preview],timeout=180)
                if fingerprint(job['result']) != revision or preview.stat().st_size > 49_000_000:
                    raise RuntimeError('Vorschau geändert oder zu groß.')
                with self.store.db() as db:
                    db.execute('INSERT INTO telegram_reviews(id,clip_id,revision,status,created) VALUES (?,?,?,?,?)',
                               (review_id,job['id'],revision,'sending',time.time()))
                buttons={'inline_keyboard':[[{'text':'✅ Freigeben','callback_data':'approve:'+review_id},
                            {'text':'❌ Ablehnen','callback_data':'reject:'+review_id}],
                            [{'text':'✏️ Änderung melden','callback_data':'change:'+review_id}]]}
                meta=job['result']['metadata']
                caption=('Freigabe für YouTube + TikTok (sofern aktiviert)\n'+meta['title']+'\n\n'+meta['description']+'\n\nOhne Freigabe kein Upload. Aktuelle Clips verfallen nach 7 Stunden.')
                # Never silently truncate metadata the user is approving.
                if len(caption)>1000:
                    raise RuntimeError('Titel/Beschreibung zu lang für eine vollständige Telegram-Prüfvorschau.')
                with preview.open('rb') as f:
                    sent=self.api('sendVideo',{'chat_id':self.config['chat_id'],'caption':caption,
                              'supports_streaming':'true','reply_markup':json.dumps(buttons)},files={'video':('preview.mp4',f,'video/mp4')})
                with self.store.db() as db:
                    db.execute("UPDATE telegram_reviews SET status='pending',message_id=? WHERE id=?",(sent['message_id'],review_id))
            except Exception:
                with self.store.db() as db:
                    db.execute("UPDATE telegram_reviews SET status='delivery_unknown' WHERE id=?",(review_id,))
                raise
            finally:
                preview.unlink(missing_ok=True)
            break

    def notify_published(self):
        with self.store.db() as db:
            rows=db.execute("SELECT t.id,j.youtube_id FROM telegram_reviews t JOIN jobs j ON j.id=t.clip_id WHERE t.status='approved' AND t.notified=0 AND j.status='published'").fetchall()
        for row in rows:
            self.api('sendMessage',{'chat_id':self.config['chat_id'],'text':'Auf YouTube veröffentlicht: https://youtu.be/'+row['youtube_id']})
            with self.store.db() as db:
                db.execute('UPDATE telegram_reviews SET notified=1 WHERE id=?',(row['id'],))

    def loop(self):
        while not self.stop.wait(3):
            if not settings().get('telegram_approval_required', True) or not self.config.get('token'):
                continue
            try:
                with self.lock:
                    updates=self.api('getUpdates',{'offset':self.state.get('offset',0),'timeout':0,'allowed_updates':json.dumps(['message','callback_query'])})
                    for update in updates:
                        self.handle(update)
                        self.state['offset']=update['update_id']+1
                        self.save()
                    if self.config.get('chat_id'):
                        self.send_next()
                        self.notify_published()
                    self.error=''
            except Exception:
                self.error='Telegram konnte nicht verarbeitet werden. Keine automatische Freigabe; Verbindung prüfen. Unklare Vorschau-Zustellungen werden nicht automatisch wiederholt.'
                self.stop.wait(20)

    def launch(self):
        threading.Thread(target=self.loop,daemon=True,name='telegram-review').start()
