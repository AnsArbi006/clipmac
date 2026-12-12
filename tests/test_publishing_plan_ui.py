"""Saved-plan presentation preserves real slots without promising publications."""
import shutil
import subprocess
import unittest
from unittest.mock import patch

from clipmac.studio import build_plan, snapshot
from test_studio_rework import ROOT, VM_SETUP


def state():
    return {
        'settings': {'channel_id': 'B'}, 'active': False, 'reports': [],
        'jobs': [{'id': 'selected', 'status': 'queued', 'target_channel_id': 'A',
                  'clip': {'title': 'Source title', 'thumbnail_url': 'https://example.test/clip.jpg'},
                  'result': {}, 'published': 0},
                 {'id': 'not-selected', 'status': 'ready', 'target_channel_id': 'A',
                  'clip': {'title': 'Unselected library video'}, 'result': {}}],
        'publishing_plan': {'exists': True, 'id': 'plan-1', 'channel_id': 'A',
                            'enabled': False, 'status': 'paused', 'created': 50,
                            'next_at': 100, 'counts': {'pending_quality': 1},
                            'entries': [{'clip_id': 'selected', 'title': 'Selected clip',
                                         'streamer': 'papaplatte', 'scheduled_at': 100,
                                         'expires_at': 1900, 'status': 'pending_quality',
                                         'reason': 'Prüfung steht aus', 'youtube_id': ''}]} }


class SavedPlanPresentationTests(unittest.TestCase):
    def test_fixed_slots_survive_pause_and_do_not_include_other_library_jobs(self):
        supplied = state()
        with patch('clipmac.studio.rejection_reason', side_effect=AssertionError('No estimate simulation')):
            plan = build_plan(supplied, {'items': [{'id': 'A', 'title': 'Bound channel'}]}, now=999999)
        self.assertTrue(plan['fixed'])
        self.assertFalse(plan['estimated'])
        self.assertTrue(plan['paused'])
        self.assertEqual(plan['target_channel_title'], 'Bound channel')
        self.assertEqual([row['id'] for row in plan['items']], ['selected'])
        row = plan['items'][0]
        self.assertEqual(row['target_channel_id'], 'A')
        self.assertEqual((row['scheduled_at'], row['expires_at']), (100, 1900))
        self.assertIsNone(row['estimated_at'])
        self.assertEqual(row['status'], 'pending_quality')
        self.assertEqual(row['thumbnail_url'], 'https://example.test/clip.jpg')
        self.assertEqual(supplied['publishing_plan']['entries'][0]['scheduled_at'], 100)

    def test_snapshot_does_not_duplicate_plan_per_profile_or_simulate_legacy_batches(self):
        class Store:
            def daily_publish_status(self, cfg, now):
                return {'published': 1 if cfg['channel_id'] == 'A' else 2}
            def next_publish(self, *args):
                raise AssertionError('Do not invent estimates for installed plans')
            def upload_blocked_until(self, *args):
                raise AssertionError('Saved plan already includes its own reasons')
        with patch('clipmac.accounts.snapshot', return_value={'items': [{'id': 'A', 'title': 'Channel A'}]}), \
             patch('clipmac.profiles.list_profiles', return_value=[{'channel_id': 'A'}, {'channel_id': 'B'}]), \
             patch('clipmac.reports.daily_report', return_value={}):
            view = snapshot(state(), Store())
        self.assertEqual(len(view['plan']['items']), 1)
        self.assertEqual([p['daily_publish']['published'] for p in view['profiles']], [1, 2])

    def test_published_time_is_not_fabricated_from_slot(self):
        supplied = state()
        supplied['publishing_plan']['entries'][0].update(status='published', youtube_id='example-id')
        row = build_plan(supplied, {'items': []})['items'][0]
        self.assertIsNone(row['published_at'])
        self.assertEqual(row['scheduled_at'], 100)
        supplied['jobs'][0]['published'] = 120
        self.assertEqual(build_plan(supplied, {'items': []})['items'][0]['published_at'], 120)


PLAN_VM = r'''
function scheduled(){
 const s=base();s.active=false;
 s.jobs=[job('selected','queued'),job('held','failed'),job('missed','ready'),job('done','published'),job('unrelated','ready')];
 s.jobs[0].clip.thumbnail_url='https://example.test/thumb.jpg';
 s.publishing_plan={exists:true,id:'plan-1',channel_id:'demo-a',enabled:false,status:'paused',created:1,next_at:100,
  counts:{pending_quality:1,held:1,missed:1,published:1},entries:[
   {clip_id:'selected',title:'Real selected title',streamer:'papaplatte',scheduled_at:100,expires_at:1900,status:'pending_quality',reason:'Still checking'},
   {clip_id:'held',title:'Held clip',streamer:'ohnepixel',scheduled_at:200,expires_at:2000,status:'held',reason:'Camera uncertain'},
   {clip_id:'missed',title:'Missed clip',streamer:'papaplatte',scheduled_at:300,expires_at:2100,status:'missed',reason:'Time window ended'},
   {clip_id:'done',title:'Posted clip',streamer:'ohnepixel',scheduled_at:400,expires_at:2200,status:'published',youtube_id:'video-id'}]};
 return s;
}
function text(node){return [node.textContent||'',...node.children.map(text)].join(' ')}
function findTag(node,tag){if(node.tagName===tag)return node;for(const child of node.children){const found=findTag(child,tag);if(found)return found}return null}
'''


@unittest.skipUnless(shutil.which('node'), 'Node.js required for synthetic UI tests')
class SavedPlanUiTests(unittest.TestCase):
    def run_js(self, assertions):
        result = subprocess.run([shutil.which('node'), '-e', VM_SETUP + PLAN_VM + assertions],
                                cwd=ROOT, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fixed_rows_show_real_windows_and_only_selected_ids(self):
        self.run_js(r'''
const s=scheduled();vm.runInContext("studioPlanFilter='all'",context);context.renderStudioPlan(s);
const rows=nodes.get('plan-items').children;assert.equal(rows.length,4);
const rendered=text(nodes.get('plan-items'));
assert.ok(rendered.includes('Real selected title'));assert.ok(!rendered.includes('unrelated'));
assert.ok(rendered.includes('Geplant · Berlin'));assert.ok(!rendered.includes('Geschätzt'));
assert.ok(rendered.includes('Fenster bis'));assert.ok(rendered.includes('Prüfung steht aus'));
assert.ok(rendered.includes('Zurückgehalten'));assert.ok(rendered.includes('Termin verpasst'));
assert.ok(!findTag(rows[0],'details'),'Legacy timestamp editor must not mutate fixed plan slots');
assert.equal(findTag(rows[0],'img').src,'https://example.test/thumb.jpg');
assert.equal(nodes.get('plan-controls').hidden,false);
assert.equal(nodes.get('plan-start').disabled,false);assert.equal(nodes.get('plan-pause').disabled,true);
assert.ok(nodes.get('plan-explainer').textContent.includes('Demo A'));
assert.ok(nodes.get('plan-footnote').textContent.includes('nicht gesammelt nachgeholt'));
''')

    def test_preparation_badge_refreshes_when_job_begins_processing(self):
        self.run_js(r'''
const s=scheduled();context.renderStudioPlan(s);
assert.ok(text(nodes.get('plan-items')).includes('Prüfung steht aus'));
s.jobs[0].status='editing';context.renderStudioPlan(s);
assert.ok(text(nodes.get('plan-items')).includes('Prüfung läuft'));
s.publishing_plan.entries[0].status='prepared';context.renderStudioPlan(s);
assert.ok(text(nodes.get('plan-items')).includes('Bereit'));
''')

    def test_completed_and_other_channel_views_do_not_promise_automatic_discovery(self):
        self.run_js(r'''
const s=scheduled();let view=context.studioOverviewModel(s,'demo-a');
assert.ok(view.title.includes('Plan')||view.title.includes('plan'));
assert.ok(view.title.includes('pausiert'));
view=context.studioOverviewModel(s,'demo-b');assert.ok(view.title.includes('nicht zum gespeicherten Plan'));
assert.ok(view.detail.includes('Demo A'));assert.equal(view.upcoming.length,0);
s.publishing_plan.status='complete';context.renderStudioPlan(s);
assert.equal(nodes.get('plan-start').disabled,true);assert.equal(nodes.get('plan-pause').disabled,true);
assert.equal(nodes.get('plan-next').textContent,'Plan abgeschlossen');
view=context.studioOverviewModel(s,'demo-a');assert.ok(view.title.includes('abgeschlossen'));
s.publishing_plan.status='active';s.publishing_plan.enabled=true;s.active=true;
view=context.studioOverviewModel(s,'demo-a');assert.ok(view.title.includes('Plantermin'));
assert.ok(!view.title.includes('voraussichtlich'));assert.equal(view.processing,1);assert.equal(view.ready,0);
''')

    def test_controls_use_plan_endpoint_and_persistent_pause(self):
        self.run_js(r'''
const s=scheduled();context.currentState=s;vm.runInContext('studioLatest=currentState',context);
(async()=>{
 await nodes.get('plan-start').onclick();assert.equal(posts[0].path,'publishing-plan/start');
 await nodes.get('plan-pause').onclick();assert.equal(posts[1].path,'pause');
 assert.ok(!posts.some(p=>p.path==='start'||p.path==='jobs/schedule'));
 context.post=async()=>{throw Error('Connection failed')};await context.studioPlanAction('start');
 assert.equal(nodes.get('plan-feedback').textContent,'Connection failed');
 assert.equal(nodes.get('plan-start').disabled,false);
})().catch(error=>{console.error(error);process.exitCode=1});
''')

    def test_operations_start_button_resumes_installed_plan_not_bulk_automation(self):
        self.run_js(r'''
context.document.getElementById=(id)=>nodes.get(id);
context.document.createElement=(tag)=>new Element(tag);
const inline=html.match(/<script>([\s\S]*?)<\/script>/)[1];vm.runInContext(inline,context);
context.post=async(path)=>posts.push({path});
const s=scheduled();context.currentState=s;vm.runInContext('studioLatest=currentState',context);
(async()=>{
 await nodes.get('start').onclick();assert.equal(posts[0].path,'publishing-plan/start');
 s.publishing_plan.exists=false;await nodes.get('start').onclick();assert.equal(posts[1].path,'start');
})().catch(error=>{console.error(error);process.exitCode=1});
''')

    def test_plan_input_text_is_inserted_as_text_not_html(self):
        self.run_js(r'''
const s=scheduled();s.publishing_plan.entries[0].title='<img src=x onerror=alert(1)>';
s.publishing_plan.entries[0].thumbnail='javascript:alert(1)';context.renderStudioPlan(s);
const row=nodes.get('plan-items').children[0];assert.ok(text(row).includes('<img src=x onerror=alert(1)>'));
assert.equal(findTag(row,'img').hidden,true);
assert.equal(context.studioRoute('#plan?filter=all').filter,'all');
''')


if __name__ == '__main__':
    unittest.main()
