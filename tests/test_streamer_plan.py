"""Read-only plan estimates retain independent daily slots for each streamer."""
import unittest
import shutil
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from clipmac.studio import build_plan

BERLIN = ZoneInfo('Europe/Berlin')


def epoch(value):
    return datetime.fromisoformat(value).replace(tzinfo=BERLIN).timestamp()


class StreamerPlanTests(unittest.TestCase):
    def state(self, papaplatte=0, ohnepixel=0, count=10):
        now = epoch('2026-12-10T12:00:00')
        quotas = {'papaplatte': 5, 'ohnepixel': 5}
        counts = {'papaplatte': papaplatte, 'ohnepixel': ohnepixel}
        published = sum(counts.values())
        cfg = {'channel_id': 'A', 'publish_enabled': True, 'enabled': True,
               'connected': True, 'publish_batch_size': 3,
               'publish_batch_interval_minutes': 60, 'daily_publish_limit': 10,
               'streamer_daily_limits': quotas}
        jobs = []
        for login in quotas:
            for index in range(count):
                jobs.append({'id': f'{login}-{index}', 'created': now-100+len(jobs),
                             'status': 'ready', 'target_channel_id': 'A',
                             'clip': {'streamer_login': login, 'broadcaster_name': login,
                                      'view_count': 1000-len(jobs)}, 'result': {}})
        return {'settings': cfg, 'active': True, 'next_publish': now,
                'reports': [], 'channel_errors': {}, 'jobs': jobs,
                'daily_publish': {'limit': 10, 'published': published, 'reserved': 0,
                                  'remaining': max(0, 10-published), 'blocked': published >= 10,
                                  'reset_at': epoch('2026-12-11T00:00:00'),
                                  'streamers': {login: {'limit': 5, 'published': count,
                                                       'reserved': 0, 'used': count,
                                                       'remaining': max(0, 5-count),
                                                       'blocked': count >= 5}
                                               for login, count in counts.items()}}}

    def plan(self, state):
        with patch('clipmac.studio.rejection_reason', return_value=''):
            return build_plan(state, {'items': []}, epoch('2026-12-10T12:00:00'))

    def dated_counts(self, rows):
        return Counter((datetime.fromtimestamp(row['estimated_at'], BERLIN).date().isoformat(),
                        row['streamer']) for row in rows if row['estimated_at'] is not None)

    def test_equal_daily_slots_even_when_one_source_has_all_top_views(self):
        rows = self.plan(self.state())['items']
        self.assertEqual(self.dated_counts(rows), {
            ('2026-12-10', 'papaplatte'): 5, ('2026-12-10', 'ohnepixel'): 5,
            ('2026-12-11', 'papaplatte'): 5, ('2026-12-11', 'ohnepixel'): 5})
        self.assertTrue(all(count <= 3 for count in Counter(row['estimated_at'] for row in rows).values()))

    def test_exhausted_source_does_not_defer_the_other_source(self):
        rows = self.plan(self.state(papaplatte=5, count=5))['items']
        self.assertEqual(self.dated_counts(rows), {
            ('2026-12-11', 'papaplatte'): 5, ('2026-12-10', 'ohnepixel'): 5})
        self.assertTrue(all('Streamer-Tageslimit' in row['reason'] for row in rows if row['streamer'] == 'papaplatte'))

    def test_missing_source_does_not_transfer_its_slots(self):
        state = self.state()
        state['jobs'] = [j for j in state['jobs'] if j['clip']['streamer_login'] == 'papaplatte']
        rows = self.plan(state)['items']
        self.assertEqual(self.dated_counts(rows), {
            ('2026-12-10', 'papaplatte'): 5, ('2026-12-11', 'papaplatte'): 5})

    def test_previous_publications_and_total_day_budget_are_retained(self):
        rows = self.plan(self.state(papaplatte=4, count=6))['items']
        self.assertEqual(self.dated_counts(rows), {
            ('2026-12-10', 'papaplatte'): 1, ('2026-12-10', 'ohnepixel'): 5,
            ('2026-12-11', 'papaplatte'): 5, ('2026-12-11', 'ohnepixel'): 1})

    def test_past_ten_uploads_still_fill_today_after_quota_change(self):
        plan = self.plan(self.state(papaplatte=10, count=5))
        self.assertEqual(plan['next_window_at'], epoch('2026-12-11T00:00:00'))
        self.assertEqual(self.dated_counts(plan['items']), {
            ('2026-12-11', 'papaplatte'): 5, ('2026-12-11', 'ohnepixel'): 5})

    def test_explicit_future_job_does_not_block_other_source_today(self):
        state = self.state(count=1)
        state['jobs'][0]['not_before'] = epoch('2026-12-12T08:00:00')
        rows = self.plan(state)['items']
        self.assertEqual(rows[0]['estimated_at'], epoch('2026-12-12T08:00:00'))
        self.assertEqual(rows[1]['estimated_at'], epoch('2026-12-10T12:00:00'))

    def test_unlisted_source_is_not_scheduled(self):
        state = self.state(count=1)
        state['jobs'][0]['clip']['streamer_login'] = 'another_streamer'
        row = self.plan(state)['items'][0]
        self.assertIsNone(row['estimated_at'])
        self.assertIn('kein Tagesbudget', row['reason'])

    def test_partial_hour_and_existing_pack_usage_remain_limited(self):
        state = self.state(count=4)
        state['publish_batch'] = {'items': [{'id': 'already-posted', 'status': 'published'}]}
        state['jobs'][0]['not_before'] = epoch('2026-12-10T12:15:00')
        rows = self.plan(state)['items']
        anchor = epoch('2026-12-10T12:00:00')
        windows = Counter(int((row['estimated_at']-anchor)//3600) for row in rows)
        windows[0] += 1
        self.assertTrue(all(count <= 3 for count in windows.values()))

    def test_persistent_hourly_usage_survives_absent_gallery_and_batch_items(self):
        for balanced in (True, False):
            with self.subTest(balanced=balanced):
                state = self.state(papaplatte=2, count=2)
                start = epoch('2026-12-10T12:00:00')
                reset = epoch('2026-12-10T13:00:00')
                state['settings']['publish_batch_anchor'] = start
                if not balanced:
                    state['settings']['streamer_daily_limits'] = {}
                state['next_publish'] = start + 1800
                state['daily_publish']['hourly'] = {
                    'start_at': start, 'reset_at': reset, 'limit': 3,
                    'published': 2, 'reserved': 0, 'remaining': 1, 'blocked': False}
                # The two earlier uploads are no longer in the gallery/pack,
                # but only one of the four ready clips can use this window.
                rows = self.plan(state)['items']
                self.assertEqual(sum(row['estimated_at'] < reset for row in rows), 1)
                self.assertEqual(min(row['estimated_at'] for row in rows), start + 1800)

    def test_unknown_upload_keeps_every_estimate_blocked(self):
        state = self.state(count=2)
        state['jobs'][0]['status'] = 'upload_unknown'
        self.assertTrue(all(row['estimated_at'] is None for row in self.plan(state)['items']))

    @unittest.skipUnless(shutil.which('node'), 'Node.js required for the synthetic form test')
    def test_quota_editor_loads_validates_and_submits_with_streamers(self):
        # A minimal DOM double runs the real script and form handler. No browser,
        # accounts, HTTP requests or production state are used by this test.
        script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map(),posts=[];
class Element {
 constructor(tag='div'){this.tagName=tag;this.value='';this.checked=false;this.dataset={};this.children=[];this.attributes={};this.textContent='';}
 set id(value){this._id=value;nodes.set(value,this)} get id(){return this._id}
 append(...items){this.children.push(...items)}
 insertAdjacentElement(position,element){this.adjacent={position,element}}
 setAttribute(key,value){this.attributes[key]=value}
 addEventListener(){} setCustomValidity(){}
}
for(const match of fs.readFileSync('clipmac/ui.html','utf8').matchAll(/id="([^"]+)"/g))new Element().id=match[1];
const context={Intl,Date,Map,Set,Number,Boolean,String,Math,Error,Object,JSON,Infinity,
 document:{querySelectorAll:()=>[]},$:(id)=>nodes.get(id),el:(tag,text,cls)=>Object.assign(new Element(tag),{textContent:text,className:cls}),
 post:async(path,data)=>posts.push({path,data}),refresh:async()=>{},show:()=>{}};
vm.createContext(context);vm.runInContext(fs.readFileSync('clipmac/studio.js','utf8'),context);
const parse=(text,names)=>JSON.parse(JSON.stringify(context.studioParseStreamerLimits(text,names)));
assert.deepEqual(parse(' Papaplatte = 5, ohnepixel=5 ',['papaplatte','ohnepixel']),{papaplatte:5,ohnepixel:5});
assert.deepEqual(parse('', ['papaplatte']),{});
for(const text of ['papaplatte=0','papaplatte=101','papaplatte=2.5','papaplatte=-1','papaplatte=5,papaplatte=5','papaplatte=5,other=5'])assert.throws(()=>parse(text,['papaplatte']));
assert.throws(()=>parse('papaplatte=5',['papaplatte','ohnepixel']));
const input=nodes.get('profile-streamer-limits');assert.ok(input);assert.equal(input.attributes['aria-describedby'],'profile-streamer-limits-help');
assert.equal(nodes.get('profile-streamers').adjacent.position,'afterend');
nodes.get('profile-channel').value='synthetic';
vm.runInContext(`studioLatest={settings:{},studio:{profiles:[{channel_id:'synthetic',enabled:true,streamers:['papaplatte','ohnepixel'],streamer_daily_limits:{papaplatte:5,ohnepixel:5}}]}};loadStudioProfile()`,context);
assert.equal(input.value,'papaplatte=5, ohnepixel=5');
(async()=>{
 nodes.get('profile-streamers').value='papaplatte, another_streamer';input.value='papaplatte=5, another_streamer=5';
 await nodes.get('channel-profile-form').onsubmit({preventDefault(){}});
 assert.deepEqual(JSON.parse(JSON.stringify(posts[0].data.streamers)),['papaplatte','another_streamer']);
 assert.deepEqual(JSON.parse(JSON.stringify(posts[0].data.streamer_daily_limits)),{papaplatte:5,another_streamer:5});
 input.value='papaplatte=5';await nodes.get('channel-profile-form').onsubmit({preventDefault(){}});
 assert.equal(posts.length,1);assert.match(nodes.get('profile-feedback').textContent,/genau zu den ausgewählten/);
 input.value='';await nodes.get('channel-profile-form').onsubmit({preventDefault(){}});
 assert.equal(posts.length,2);assert.deepEqual(JSON.parse(JSON.stringify(posts[1].data.streamer_daily_limits)),{});
})().catch(error=>{console.error(error);process.exitCode=1});
"""
        result = subprocess.run(['node', '-e', script],
                                cwd=Path(__file__).resolve().parents[1],
                                text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
