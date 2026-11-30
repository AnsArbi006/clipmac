import unittest
from datetime import datetime,timezone
from clipmac.studio import build_plan
class PlanTests(unittest.TestCase):
 def state(self):
  now=10000
  jobs=[{'id':str(i),'created':9000,'status':'ready','target_channel_id':'A','clip':{'streamer_login':'papaplatte','created_at':datetime.fromtimestamp(9900,timezone.utc).isoformat(),'view_count':10-i},'result':{}} for i in range(4)]
  return {'active':True,'settings':{'channel_id':'A','publish_enabled':True,'publish_batch_size':3,'publish_batch_interval_minutes':60,'publish_batch_anchor':10000,'streamers':['papaplatte'],'lookback_hours':7},'jobs':jobs,'publish_batch':{'items':[{'id':'old','status':'published'},{'id':'old2','status':'published'}]},'next_publish':now}
 def test_remaining_slot_then_next_hour(self):
  # Policy checks use real time; explicitly mock only the freshness gate.
  from unittest.mock import patch
  with patch('clipmac.studio.rejection_reason',return_value=''):
   rows=build_plan(self.state(),{'items':[]},10000)['items']
  self.assertEqual([r['estimated_at'] for r in rows],[10000,13600,13600,13600])
 def test_paused_and_other_account_have_no_promised_time(self):
  s=self.state();s['active']=False;s['jobs'][0]['target_channel_id']='B'
  rows=build_plan(s,{'items':[]},10000)['items']
  self.assertTrue(all(r['estimated_at'] is None for r in rows))
  self.assertIn('Aktivierung',rows[0]['reason'])
 def test_unknown_upload_blocks_estimates(self):
  s=self.state();s['jobs'][0]['status']='upload_unknown'
  self.assertTrue(all(r['estimated_at'] is None for r in build_plan(s,{'items':[]},10000)['items']))

 def test_missing_channel_login_has_no_estimated_upload(self):
  s=self.state();s['settings']['connected']=False
  rows=build_plan(s,{'items':[]},10000)['items']
  self.assertTrue(all(r['estimated_at'] is None for r in rows))
  self.assertTrue(all('Anmeldung' in r['reason'] for r in rows))
