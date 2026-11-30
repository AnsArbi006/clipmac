import unittest
from datetime import datetime
from clipmac.reports import daily_report
class ReportTests(unittest.TestCase):
 def test_today_and_current_backlog_are_distinct(self):
  now=datetime.fromisoformat('2026-11-30T12:00:00+01:00').timestamp()
  s={'active':True,'settings':{'channel_id':'A'},'jobs':[{'status':'published','published':now-100,'target_channel_id':'A'},{'status':'published','published':now-90000,'target_channel_id':'A'},{'status':'ready','updated':now-90000,'target_channel_id':'B'}]}
  r=daily_report(s,now);self.assertEqual(r['counts']['published'],1);self.assertEqual(r['counts']['ready'],1)
  self.assertEqual(r['day'],'2026-11-30')
 def test_unclear_receipt_is_visible(self):
  r=daily_report({'active':True,'jobs':[{'status':'upload_unknown','target_channel_id':'A'}]})
  self.assertEqual(r['counts']['blocked'],1);self.assertEqual(r['alerts'][0]['kind'],'upload_unknown')
