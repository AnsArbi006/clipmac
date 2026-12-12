import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from clipmac.state import Store
from clipmac.engine import Engine
class RecoveryTests(unittest.TestCase):
 def test_restarts_even_when_error_logging_fails(self):
  with tempfile.TemporaryDirectory() as d:
   e=Engine(Store(Path(d)/'db'));e.store.log=Mock(side_effect=OSError('disk'))
   e.shutdown=Mock();e.shutdown.is_set.side_effect=[False,False,True,True]
   work=Mock(side_effect=[OSError('disk'),None])
   e._supervise('upload',work)
   self.assertEqual(work.call_count,2);e.shutdown.wait.assert_called_once_with(15)
   self.assertEqual(e.worker_errors,{})

 def test_missing_video_requeues_before_network_upload(self):
  e=Engine.__new__(Engine);e.active=Mock();e.active.is_set.return_value=True
  e.store=Mock();e.hold_ineligible=Mock()
  e.store.ready_to_publish.return_value={'id':'missing','clip':{},'result':{'file':'/nonexistent/clipmac-test.mp4'}}
  with patch('clipmac.engine.settings',return_value={'publish_enabled':True,'channel_id':'test','publish_interval_minutes':30}), patch('clipmac.telegram_review.approved',return_value=True), patch('clipmac.publisher.service_for_channel') as auth, patch('clipmac.publishing_plan.installed',return_value=None):
   e.publish_one()
  auth.assert_not_called()
  e.store.transition.assert_called_once_with('missing','ready','queued')
  self.assertEqual(e.store.update.call_args.args[:2],('missing','queued'))
