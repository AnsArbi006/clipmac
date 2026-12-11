import json
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch, Mock

from clipmac import profiles, state
from clipmac.state import DEFAULTS, Store
from clipmac.engine import Engine

A = 'UC' + 'a' * 22
B = 'UC' + 'b' * 22


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg = {**DEFAULTS, 'channel_id': A, 'channel_title': 'Original', 'streamers':['papaplatte'],
                    'telegram_approval_required': False, 'lookback_hours':168}
        state.atomic_json(self.root/'settings.json', self.cfg)
        for target, value in [('clipmac.state.RUNTIME',self.root),('clipmac.profiles.RUNTIME',self.root),('clipmac.engine.RUNTIME',self.root)]:
            p=patch(target,value);p.start();self.addCleanup(p.stop)
        self.accounts=[{'id':A,'title':'Original','connected':True},{'id':B,'title':'Second','connected':True}]
        p=patch('clipmac.profiles.accounts.snapshot', side_effect=lambda:{'items':self.accounts,'active_id':A});p.start();self.addCleanup(p.stop)
        p=patch('clipmac.telegram_review.settings',return_value=self.cfg);p.start();self.addCleanup(p.stop)
        self.store=Store(self.root/'queue.sqlite')

    def add(self,cid,owner,status='ready',imported=False):
        clip={'id':cid,'streamer_login':'papaplatte','broadcaster_name':'Test','created_at':datetime.now(timezone.utc).isoformat(),'view_count':5}
        if imported:clip.update(source_kind='manual_import',streamer_login='import')
        self.store.add(clip,target_channel_id=owner)
        file=self.root/(cid+'.mp4');file.write_bytes(b'synthetic')
        self.store.update(cid,status,result={'file':str(file),'imported_final':imported,'metadata':{'title':'Test','description':'#clip','tags':['clip']}})
        return self.store.get(cid)

    def test_first_profile_preserves_current_rules_new_channel_disabled(self):
        rows=profiles.list_profiles()
        self.assertEqual(rows[0]['streamers'],['papaplatte']);self.assertTrue(rows[0]['enabled'])
        self.assertFalse(rows[1]['enabled']);self.assertEqual(rows[1]['streamers'],[])
        self.assertEqual([c['channel_id'] for c in profiles.configs()],[A])

    def test_profiles_independent_of_ui_selection(self):
        profiles.save(B,{'enabled':True,'streamers':['trymacs'],'publish_batch_size':2})
        state.atomic_json(self.root/'settings.json',{**self.cfg,'channel_id':B})
        configs={c['channel_id']:c for c in profiles.configs()}
        self.assertEqual(configs[A]['streamers'],['papaplatte'])
        self.assertEqual(configs[B]['streamers'],['trymacs'])
        self.assertEqual(configs[B]['publish_batch_size'],2)

    def test_new_channel_does_not_inherit_single_day_exception(self):
        bonus = {'date': '2026-12-10', 'extra': 2}
        state.atomic_json(self.root/'settings.json', {**self.cfg, 'daily_publish_exception': bonus})
        rows = {r['channel_id']: r for r in profiles.list_profiles()}
        self.assertEqual(rows[A]['daily_publish_exception'], bonus)
        self.assertEqual(rows[B]['daily_publish_exception'], {})

    def test_disabling_one_profile_keeps_other_enabled(self):
        profiles.save(B,{'enabled':True});profiles.save(A,{'enabled':False})
        self.assertEqual([c['channel_id'] for c in profiles.configs()],[B])

    def test_daily_limit_defaults_migrates_and_stays_channel_specific(self):
        state.atomic_json(self.root/'channel_profiles.json',
                          {'version':1,'profiles':{A:{'channel_id':A,'enabled':True,'streamers':['papaplatte']}}})
        self.assertEqual(profiles.config_for(A)['daily_publish_limit'],10)
        self.assertEqual(profiles.config_for(B)['daily_publish_limit'],10)
        profiles.save(A,{'daily_publish_limit':5})
        self.assertEqual(profiles.config_for(A)['daily_publish_limit'],5)
        self.assertEqual(profiles.config_for(B)['daily_publish_limit'],10)
        for value in (0,-1,101,True,10.5,'10',None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                profiles.save(A,{'daily_publish_limit':value})
        self.assertEqual(profiles.config_for(A)['daily_publish_limit'],5)

    def test_typed_validation_and_safe_description_templates(self):
        for changes in [{'top_per_streamer':True},{'lookback_hours':0},{'enabled':'true'},
                        {'token':'no'},{'streamers':['../../outside']},{'description_template':'{title.__class__}'},
                        {'made_for_kids':1},{'content_type':'unknown'}]:
            with self.assertRaises(ValueError):profiles.save(A,changes)
        profiles.save(B,{'content_type':'kids','made_for_kids':True,'description_template':'{title} {hashtags}'})
        self.assertTrue(profiles.config_for(B)['made_for_kids'])
        self.assertFalse(profiles.config_for(A)['made_for_kids'])

    def test_legacy_editor_updates_selected_profile_only(self):
        profiles.list_profiles();profiles.sync_selected({**self.cfg,'streamers':['zarbex']})
        self.assertEqual(profiles.config_for(A)['streamers'],['zarbex'])
        self.assertEqual(profiles.config_for(B)['streamers'],[])

    def test_unknown_upload_and_channel_limit_do_not_block_other_account(self):
        self.add('unknown',A,'upload_unknown');self.add('ready',B)
        cfg={**self.cfg,'channel_id':B}
        self.assertEqual(self.store.ready_to_publish(time.time(),0,cfg)['id'],'ready')
        self.store.defer_uploads(time.time()+3600,A)
        self.assertEqual(self.store.ready_to_publish(time.time(),0,cfg)['id'],'ready')
        self.store.defer_uploads(time.time()+3600)
        self.assertIsNone(self.store.ready_to_publish(time.time(),0,cfg))

    def test_schedule_survives_restart_and_claim_rechecks_time(self):
        self.add('later',A);deadline=time.time()+120
        self.store.schedule('later',deadline)
        reopened=Store(self.store.path)
        self.assertEqual(reopened.get('later')['not_before'],deadline)
        self.assertIsNone(reopened.ready_to_publish(time.time(),0,self.cfg))
        self.assertFalse(reopened.transition('later','ready','uploading'))
        reopened.schedule('later',0)
        self.assertEqual(reopened.ready_to_publish(time.time(),0,self.cfg)['id'],'later')
        reopened.update('later','published')
        with self.assertRaises(ValueError):reopened.schedule('later',0)
        for value in [True,-1,float('nan'),'tomorrow']:
            with self.assertRaises(ValueError):reopened.schedule('later',value)

    def test_scheduled_clip_does_not_reserve_batch_slot(self):
        self.add('future',A);self.add('now',A)
        self.store.schedule('future',time.time()+3600)
        cfg={**self.cfg,'publish_batch_size':3}
        self.assertEqual(self.store.ready_to_publish(time.time(),0,cfg)['id'],'now')

    def test_import_only_channel_can_form_batch_without_streamers(self):
        self.add('imported',B,imported=True)
        cfg={**self.cfg,'channel_id':B,'streamers':[],'publish_batch_size':3}
        self.assertEqual(self.store.ready_to_publish(time.time(),0,cfg)['id'],'imported')

    def test_bad_auth_on_one_account_does_not_skip_other_account(self):
        profiles.save(B,{'enabled':True});engine=Engine(self.store);engine.active.set()
        with patch.object(engine,'reconcile_unknown_uploads'), patch.object(engine,'publish_one',side_effect=[RuntimeError('offline'),None]) as publish:
            engine.publish_cycle()
        self.assertEqual(publish.call_count,2)
        self.assertIn(A+':upload',engine.channel_errors)

    def test_processing_visits_accounts_fairly_without_global_switch(self):
        profiles.save(B,{'enabled':True,'streamers':['papaplatte']});self.add('one',A,'queued');self.add('two',B,'queued')
        engine=Engine(self.store);engine.active.set();engine.scan_times={A:time.time(),B:time.time()}
        with patch.object(engine,'process_one') as process:
            engine.process_cycle();engine.process_cycle()
        self.assertEqual([c.args[1]['channel_id'] for c in process.call_args_list],[A,B])
        self.assertEqual(state.settings()['channel_id'],A)

    def test_explicit_profile_upload_uses_owner_not_selected_account(self):
        profiles.save(B,{'enabled':True,'streamers':['papaplatte'],'made_for_kids':True})
        self.add('second',B);engine=Engine(self.store);engine.active.set()
        with patch('clipmac.engine.publisher.service_for_channel') as auth, patch('clipmac.engine.publisher.upload',return_value={'id':'synthetic01','privacy':'public'}) as upload:
            engine.publish_one(profiles.config_for(B))
        auth.assert_called_once_with(B)
        self.assertEqual(self.store.get('second')['status'],'published')
        self.assertTrue(upload.call_args.args[1]['metadata']['made_for_kids'])
        self.assertEqual(state.settings()['channel_id'],A)

    def test_missing_import_file_fails_without_twitch_retry(self):
        job=self.add('importmissing',A,imported=True);Path(job['result']['file']).unlink()
        engine=Engine(self.store);engine.active.set()
        with patch('clipmac.engine.publisher.service_for_channel') as auth:
            engine.publish_one(self.cfg)
        auth.assert_not_called();self.assertEqual(self.store.get('importmissing')['status'],'failed')


    def test_retry_existing_import_validates_and_restores_ready_without_download(self):
        job = self.add('import-' + 'a'*32, A, 'failed', imported=True)
        managed = self.root/'clips'/job['id']/'final.mp4';managed.parent.mkdir(parents=True)
        Path(job['result']['file']).replace(managed)
        result = {**job['result'], 'file': str(managed)}
        self.store.update(job['id'],'failed',result=result)
        report = self.store.add_report(job['id'], 'Bitte Ausschnitt prüfen', None, self.cfg)
        info = {'streams':[{'codec_type':'video','width':1080,'height':1920}],
                'format':{'duration':'12','format_name':'mov,mp4'}}
        engine = Engine(self.store)
        with patch('clipmac.imports.probe_import',return_value=info) as probe, patch('clipmac.engine.media.download') as download:
            engine.retry(job['id'])
        probe.assert_called_once_with(managed);download.assert_not_called()
        self.assertEqual(self.store.get(job['id'])['status'],'ready')
        # Rechecking a file does not remove an existing review hold.
        self.assertIsNone(self.store.ready_to_publish(time.time(),0,self.cfg))
        self.assertEqual(self.store.report_rows()[0]['id'],report)

    def test_retry_missing_import_requires_reimport_and_stays_failed(self):
        job = self.add('import-' + 'b'*32, A, 'failed', imported=True)
        Path(job['result']['file']).unlink()
        engine = Engine(self.store)
        with patch('clipmac.imports.probe_import') as probe, self.assertRaisesRegex(ValueError, 'erneut importieren'):
            engine.retry(job['id'])
        probe.assert_not_called()
        self.assertEqual(self.store.get(job['id'])['status'],'failed')
