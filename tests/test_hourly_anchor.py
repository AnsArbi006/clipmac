import unittest
from unittest.mock import patch
from clipmac.scheduling import _batch_due
class AnchorTests(unittest.TestCase):
 def test_immediate_pack_then_one_pm(self):
  cfg={'publish_batch_interval_minutes':60,'publish_batch_anchor':10000}
  with patch('clipmac.scheduling._latest',return_value=({'created':9000,'finished':9100},[])):
   self.assertEqual(_batch_due(None,cfg,now=9100),10000)
 def test_hourly_pack_stays_on_hour(self):
  cfg={'publish_batch_interval_minutes':60,'publish_batch_anchor':10000}
  with patch('clipmac.scheduling._latest',return_value=({'created':10020,'finished':10180},[])):
   self.assertEqual(_batch_due(None,cfg,now=10180),13600)
 def test_pending_pack_finishes_without_hour_wait(self):
  cfg={'publish_batch_interval_minutes':60,'publish_batch_anchor':10000}
  with patch('clipmac.scheduling._latest',return_value=({'created':9000,'finished':None},[{'status':'ready'}])):
   self.assertEqual(_batch_due(None,cfg,now=9200),0)
