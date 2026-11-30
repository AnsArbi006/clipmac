import unittest
from copy import deepcopy
from clipmac.publisher import unique_upload_match
class ReconciliationTests(unittest.TestCase):
 def setUp(self):
  self.expected={'title':'test','description':'#test'}
  self.video={'id':'remote','snippet':{**self.expected,'publishedAt':'2026-11-28T12:00:00Z'},'status':{'uploadStatus':'processed','privacyStatus':'public'},'fileDetails':{'fileSize':'123'}}
  from datetime import datetime
  self.at=datetime.fromisoformat('2026-11-28T12:00:30+00:00').timestamp()
 def match(self,items,size=123,at=None):return unique_upload_match(items,self.expected,size,self.at if at is None else at)
 def test_unique_matching_receipt(self):self.assertEqual(self.match([self.video])['id'],'remote')
 def test_duplicate_metadata_is_ambiguous(self):self.assertIsNone(self.match([self.video,deepcopy(self.video)]))
 def test_size_mismatch_not_accepted(self):self.assertIsNone(self.match([self.video],124))
 def test_old_video_not_accepted(self):self.assertIsNone(self.match([self.video],at=self.at+9000))
 def test_failed_upload_not_accepted(self):
  self.video['status']['uploadStatus']='failed';self.assertIsNone(self.match([self.video]))
 def test_missing_owner_details_not_accepted(self):
  self.video.pop('fileDetails');self.assertIsNone(self.match([self.video]))
