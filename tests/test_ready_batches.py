import tempfile,time,unittest
from pathlib import Path
from datetime import datetime,timezone
from clipmac.state import Store,DEFAULTS
from clipmac.scheduling import batch_job, next_batch_time
class ReadyBatchTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.store=Store(Path(self.temp.name)/'queue.db')
  self.cfg={**DEFAULTS,'streamers':['papaplatte','trymacs'],'publish_batch_size':3,'publish_batch_interval_minutes':60}
 def add(self,name,status,streamer='papaplatte'):
  self.store.add({'id':name,'streamer_login':streamer,'created_at':datetime.now(timezone.utc).isoformat(),'view_count':100})
  self.store.update(name,status)
 def test_only_ready_clips_reserve_slots(self):
  self.add('unfinished','editing');self.add('finished','ready','trymacs')
  job=batch_job(self.store,time.time(),self.cfg)
  self.assertEqual(job['id'],'finished')
  with self.store.db() as d:self.assertEqual([r[0] for r in d.execute('select clip_id from publish_batch_items')],['finished'])
 def test_legacy_unfinished_member_does_not_block_ready_member(self):
  self.add('unfinished','editing');self.add('finished','ready','trymacs')
  with self.store.db() as d:
   bid=d.execute('insert into publish_batches(created) values (?)',(time.time(),)).lastrowid
   d.execute('insert into publish_batch_items values (?,?,?,?)',(bid,0,'unfinished','papaplatte'))
   d.execute('insert into publish_batch_items values (?,?,?,?)',(bid,1,'finished','trymacs'))
  self.assertEqual(batch_job(self.store,time.time(),self.cfg)['id'],'finished')
 def test_failed_slot_is_replaced_without_exceeding_three(self):
  now=time.time();self.cfg['publish_batch_anchor']=now-100
  for name,status in [('one','published'),('two','published'),('bad','failed'),('replacement','ready'),('extra','ready')]:self.add(name,status)
  with self.store.db() as d:
   bid=d.execute('insert into publish_batches(created) values (?)',(now-50,)).lastrowid
   for i,name in enumerate(['one','two','bad']):d.execute('insert into publish_batch_items values (?,?,?,?)',(bid,i,name,'papaplatte'))
  now=time.time()
  self.assertEqual(next_batch_time(self.store,self.cfg),0)
  job=batch_job(self.store,now,self.cfg)
  self.assertIn(job['id'],['replacement','extra'])
  self.store.update(job['id'],'published',published=now)
  self.assertIsNone(batch_job(self.store,now+1,self.cfg))
  with self.store.db() as d:self.assertEqual(d.execute('select count(*) from publish_batch_items where batch_id=?',(bid,)).fetchone()[0],3)
