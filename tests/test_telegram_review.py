import json
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from clipmac.state import Store, DEFAULTS
from clipmac import telegram_review as tr

class TelegramReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.patch=patch.object(tr,'RUNTIME',self.root);self.patch.start()
        self.cfg={**DEFAULTS,'telegram_approval_required':True,'required_game_id':'','require_split_facecam':False}
        self.settings=patch.object(tr,'settings',return_value=self.cfg);self.settings.start()
        self.store=Store(self.root/'queue.db');self.worker=tr.TelegramReviews(self.store)
        self.worker.config={'chat_id':42,'user_id':42,'token':'unused'};self.worker.api=Mock(return_value={})
        self.video=self.root/'test.mp4';self.video.write_bytes(b'synthetic video')
        self.result={'file':str(self.video),'metadata':{'title':'Test','description':'#test','tags':[]}}
        self.store.add({'id':'clip','title':'test','streamer_login':'papaplatte','created_at':datetime.now(timezone.utc).isoformat()});self.store.update('clip','ready',result=self.result)
        with self.store.db() as db:
            db.execute('INSERT INTO telegram_reviews(id,clip_id,revision,status,message_id,created) VALUES (?,?,?,?,?,?)',('review','clip',tr.fingerprint(self.result),'pending',7,0))
    def tearDown(self):
        self.settings.stop();self.patch.stop();self.temp.cleanup()
    def callback(self,action='approve',user=42,chat=42):
        return {'callback_query':{'id':'cb','from':{'id':user},'message':{'message_id':7,'chat':{'type':'private','id':chat}},'data':action+':review'}}
    def test_expired_callback_popup_does_not_block_saved_approval(self):
        def api(method,*args,**kwargs):
            if method=='answerCallbackQuery':raise RuntimeError('expired callback')
            return {}
        self.worker.api.side_effect=api
        self.worker.handle(self.callback())
        self.assertTrue(tr.approved(self.result,self.store))

    def test_default_denies_and_owner_can_approve(self):
        self.assertFalse(tr.approved(self.result,self.store))
        self.worker.handle(self.callback());self.assertTrue(tr.approved(self.result,self.store))
    def test_other_user_or_chat_cannot_approve(self):
        self.worker.handle(self.callback(user=9));self.worker.handle(self.callback(chat=9))
        self.assertFalse(tr.approved(self.result,self.store))
    def test_modified_video_invalidates(self):
        self.worker.handle(self.callback());self.video.write_bytes(b'new edit')
        self.assertFalse(tr.approved(self.result,self.store))
    def test_modified_metadata_invalidates(self):
        self.worker.handle(self.callback());self.result['metadata']['title']='changed'
        self.assertFalse(tr.approved(self.result,self.store))
    def test_reject_revokes_approval(self):
        self.worker.handle(self.callback());self.worker.handle(self.callback('reject'))
        self.assertFalse(tr.approved(self.result,self.store))
    def test_feedback_records_and_blocks(self):
        self.worker.handle(self.callback('change'))
        self.worker.handle({'message':{'chat':{'type':'private','id':42},'from':{'id':42},'text':'Facecam fehlt'}})
        with self.store.db() as db:r=db.execute('SELECT status,note FROM telegram_reviews').fetchone()
        self.assertEqual(tuple(r),('changes','Facecam fehlt'));self.assertFalse(tr.approved(self.result,self.store))
    def test_missing_file_blocks(self):
        self.worker.handle(self.callback());self.video.unlink();self.assertFalse(tr.approved(self.result,self.store))
    def test_pairing_requires_secret_and_private_chat(self):
        self.worker.config={'pair':'secret','expires':9999999999}
        def msg(text):return {'message':{'chat':{'type':'private','id':42},'from':{'id':42},'text':text}}
        self.worker.handle(msg('/start wrong'));self.assertNotIn('chat_id',self.worker.config)
        self.worker.handle(msg('/start secret'));self.assertEqual(self.worker.config['chat_id'],42)
        self.assertEqual(self.worker.credentials.stat().st_mode & 0o777,0o600)
    def test_queue_does_not_publish_pending(self):
        with patch('clipmac.state.settings',return_value=self.cfg):
            self.assertIsNone(self.store.ready_to_publish(9999999999,0,self.cfg))
            self.worker.handle(self.callback())
            self.assertEqual(self.store.ready_to_publish(9999999999,0,self.cfg)['id'],'clip')
    def test_lower_youtube_gate_blocks_before_api(self):
        from clipmac.publisher import upload
        with patch.object(tr,'Store',return_value=self.store):
            with self.assertRaisesRegex(RuntimeError,'Freigabe'):upload(Mock(),self.result)
    def test_upload_in_progress_cannot_be_approved(self):
        self.store.update('clip','uploading')
        self.worker.handle(self.callback());self.assertFalse(tr.approved(self.result,self.store))

    def test_preview_sent_once_and_pending_survives_restart(self):
        with self.store.db() as db:db.execute('DELETE FROM telegram_reviews')
        def encode(args, **kwargs):Path(args[-1]).write_bytes(b'preview')
        self.worker.api.return_value={'message_id':99}
        with patch('clipmac.media.run',side_effect=encode),patch('clipmac.media.binary',return_value='ffmpeg'):
            self.worker.send_next();self.worker.send_next()
        self.assertEqual(self.worker.api.call_count,1)
        self.assertFalse(tr.approved(self.result,self.store))
        with self.store.db() as db:
            r=db.execute('SELECT status,message_id FROM telegram_reviews').fetchone()
        self.assertEqual(tuple(r),('pending',99))
        tr.TelegramReviews(self.store)
        self.assertFalse(tr.approved(self.result,self.store))
    def test_unknown_delivery_not_retried(self):
        with self.store.db() as db:db.execute('DELETE FROM telegram_reviews')
        def encode(args,**kwargs):Path(args[-1]).write_bytes(b'preview')
        self.worker.api.side_effect=RuntimeError('network')
        with patch('clipmac.media.run',side_effect=encode),patch('clipmac.media.binary',return_value='ffmpeg'):
            with self.assertRaises(RuntimeError):self.worker.send_next()
            self.worker.send_next()
        self.assertEqual(self.worker.api.call_count,1)
        self.assertFalse(tr.approved(self.result,self.store))
    def test_expired_clip_cannot_be_approved(self):
        with patch('clipmac.content_policy.rejection_reason',return_value='expired'):
            self.worker.handle(self.callback())
        self.assertFalse(tr.approved(self.result,self.store))

if __name__=='__main__':unittest.main()
