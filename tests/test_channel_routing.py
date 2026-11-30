import tempfile,unittest,time
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
from clipmac.state import Store,DEFAULTS
from clipmac.scheduling import batch_job
class ChannelRoutingTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.cfg={**DEFAULTS,'channel_id':'A','streamers':['papaplatte'],'publish_batch_size':3}
  self.mock=patch('clipmac.state.settings',lambda:self.cfg);self.mock.start();self.addCleanup(self.mock.stop)
  self.store=Store(Path(self.temp.name)/'db')
 def add(self,id):
  self.store.add({'id':id,'streamer_login':'papaplatte','created_at':datetime.now(timezone.utc).isoformat(),'view_count':1})
  self.store.update(id,'ready')
 def test_channel_switch_does_not_retarget_existing_jobs(self):
  self.add('old');self.cfg['channel_id']='B';self.store.bind_unassigned('B');self.add('new')
  self.assertEqual(self.store.get('old')['target_channel_id'],'A')
  self.assertEqual(batch_job(self.store,time.time(),self.cfg)['id'],'new')
  self.cfg['channel_id']='A'
  self.assertEqual(batch_job(self.store,time.time(),self.cfg)['id'],'old')
 def test_binding_migrated_rows_is_idempotent(self):
  self.cfg['channel_id']='';self.add('legacy')
  self.store.bind_unassigned('A');self.store.bind_unassigned('B')
  self.assertEqual(self.store.get('legacy')['target_channel_id'],'A')
 def test_discovery_snapshot_target_survives_settings_change(self):
  self.cfg['channel_id']='B'
  self.store.add({'id':'captured-on-A'},target_channel_id='A')
  self.assertEqual(self.store.get('captured-on-A')['target_channel_id'],'A')
