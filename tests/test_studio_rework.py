"""Synthetic CM-020 presentation checks; no server or external service is started."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parent.parent


class StudioFixtureTests(unittest.TestCase):
    def execute(self, code, directory):
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, text=True,
                              capture_output=True, timeout=30,
                              env={**os.environ, "CLIPMAC_DEV": "1", "CLIPMAC_DATA_DIR": str(directory)})

    def test_existing_default_fixture_stays_three_records(self):
        with tempfile.TemporaryDirectory() as temp:
            run = self.execute("from clipmac.dev import seed; from clipmac.state import Store; "
                               "seed(); seed(); print(len(Store().rows()))", temp)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), "3")

    def test_rich_fixture_is_idempotent_channel_scoped_and_credential_free(self):
        code = '''
import json
from clipmac.dev import seed_studio, studio_fixture_snapshot
from clipmac.state import Store, settings, RUNTIME
seed_studio(); store = Store()
before = [(j['id'], j['status'], j['published']) for j in store.rows()]
seed_studio()
assert before == [(j['id'], j['status'], j['published']) for j in store.rows()]
assert len(store.report_rows()) == 1
state = {'settings':settings(), 'active':False, 'jobs':store.rows(), 'reports':store.report_rows()}
view = studio_fixture_snapshot(state, store)
assert len(state['jobs']) == 12
assert {'ready','editing','queued','failed','policy_blocked','upload_unknown','published','uploaded_private'} <= {j['status'] for j in state['jobs']}
assert all(j['result']['synthetic'] and not j['clip']['url'] and not j['youtube_id'] for j in state['jobs'])
assert all(not a['connected'] and a['synthetic'] and a['id'].startswith('demo-') for a in view['accounts']['items'])
assert all(row['estimated_at'] is None for row in view['plan']['items'])
a, b = [p['daily_publish'] for p in view['profiles']]
assert (a['published'], a['reserved'], a['remaining']) == (2,1,7)
assert (b['published'], b['reserved'], b['remaining']) == (1,0,9)
assert a['streamers']['demo_nova']['reserved'] == 1
for name in ['credentials','youtube_accounts.json','channel_profiles.json']:
    assert not (RUNTIME/name).exists(), name
assert settings()['channel_id'] == '' and settings()['publish_enabled'] is False
print('isolated')
'''
        with tempfile.TemporaryDirectory() as temp:
            run = self.execute(code, temp)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), "isolated")

    def test_presentation_wrapper_cannot_enable_real_accounts_or_uploads(self):
        code = '''
from clipmac.dev import seed_studio, install_studio_fixture
from clipmac import studio, accounts, publisher
from clipmac.engine import Engine
from clipmac.state import Store, settings, RUNTIME
seed_studio(); install_studio_fixture(); first = Engine.snapshot
install_studio_fixture(); assert Engine.snapshot is first
engine = Engine(Store()); state = engine.snapshot()
view = studio.snapshot(state, engine.store)
assert state['studio_fixture'] and not state['active'] and not state['youtube_connected']
assert state['settings']['channel_id'] == 'demo-studio-clips'
assert next(j for j in state['jobs'] if j['id']=='studio-synthetic-03')['status'] == 'editing'
assert engine.store.get('studio-synthetic-03')['status'] == 'queued'
assert len(view['profiles']) == 2
assert accounts.snapshot()['items'] == []
assert settings()['channel_id'] == '' and settings()['publish_enabled'] is False
for call in [engine.start, engine.discover, publisher.connect,
             lambda: publisher.service_for_channel('demo-studio-clips'),
             lambda: accounts.activate('demo-studio-clips')]:
    try: call()
    except RuntimeError as error: assert 'Entwicklungsmodus' in str(error)
    else: raise AssertionError('The fixture bypassed a development guard')
assert not (RUNTIME/'credentials').exists()
assert not (RUNTIME/'youtube_accounts.json').exists()
assert not (RUNTIME/'channel_profiles.json').exists()
'''
        with tempfile.TemporaryDirectory() as temp:
            run = self.execute(code, temp)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_cli_studio_seed_only_does_not_install_a_server(self):
        with tempfile.TemporaryDirectory() as temp:
            run = subprocess.run([sys.executable, "-m", "clipmac.dev", "--data-dir", temp,
                                  "--studio-fixture", "--seed-only"], cwd=ROOT,
                                 text=True, capture_output=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("Uploads gesperrt", run.stdout)
            self.assertNotIn("Dashboard:", run.stdout)
            self.assertFalse((Path(temp)/"credentials").exists())


# Load the real script in an isolated JS VM. The DOM double only supplies nodes;
# assertions exercise real routing, model semantics and action handlers.
VM_SETUP = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map(),posts=[];
class Element {
 constructor(tag='div'){this.tagName=tag;this.value='';this.checked=false;this.dataset={};this.children=[];this.attributes={};this.textContent='';this.hidden=false;this.classList={toggle(){},add(){},remove(){}};}
 set id(value){this._id=value;nodes.set(value,this)} get id(){return this._id}
 append(...items){this.children.push(...items)} replaceChildren(...items){this.children=[...items]}
 insertAdjacentElement(position,element){this.adjacent={position,element}}
 setAttribute(key,value){this.attributes[key]=value} removeAttribute(key){delete this.attributes[key]}
 getAttribute(key){return this.attributes[key]}
 contains(node){return this===node||this.children.some(child=>child?.contains?.(node))}
 addEventListener(){} setCustomValidity(){} focus(){this.focused=true} blur(){}
 showModal(){this.open=true}
}
const html=fs.readFileSync('clipmac/ui.html','utf8');
for(const match of html.matchAll(/id="([^"]+)"/g))new Element().id=match[1];
const panels=['overview','streamers','operations','plan','library','channels','import','integrations','activity'].map(v=>nodes.get('view-'+v));
const links=panels.map(p=>{const e=new Element('a');e.dataset.view=p.id.slice(5);return e});
const sidebar=new Element('aside');
const context={Intl,Date,Map,Set,Number,Boolean,String,Math,Error,Object,JSON,Infinity,URLSearchParams,
 document:{querySelectorAll:(selector)=>selector==='.studio-view'?panels:selector==='[data-view]'?links:[],
           querySelector:(selector)=>selector==='.studio-sidebar'?sidebar:null},
 $:(id)=>nodes.get(id),el:(tag,text,cls)=>Object.assign(new Element(tag),{textContent:text,className:cls}),
 post:async(path,data)=>posts.push({path,data}),refresh:async()=>{},show:()=>{}};
vm.createContext(context);vm.runInContext(fs.readFileSync('clipmac/studio.js','utf8'),context);
const plain=value=>JSON.parse(JSON.stringify(value));
const base=()=>({settings:{channel_id:'demo-a',publish_enabled:true,publish_batch_size:3,publish_batch_interval_minutes:60},
 active:true,reports:[],jobs:[],worker_errors:{},channel_errors:{},
 daily_publish:{limit:10,published:9,reserved:0,remaining:1,blocked:false,reset_at:1800000000},
 studio:{accounts:{items:[{id:'demo-a',title:'Demo A',connected:true},{id:'demo-b',title:'Demo B',connected:true}],active_id:'demo-a'},
 profiles:[{channel_id:'demo-a',enabled:true,publish_enabled:true},{channel_id:'demo-b',enabled:false,publish_enabled:true,daily_publish:{limit:5,published:2,reserved:1,remaining:2,blocked:false}}],plan:{items:[]}}});
const job=(id,status,owner='demo-a')=>({id,status,target_channel_id:owner,created:1,clip:{title:id},result:{}});
'''


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the synthetic UI tests")
class StudioPresentationTests(unittest.TestCase):
    def run_js(self, assertions):
        run = subprocess.run([shutil.which("node"), "-e", VM_SETUP + assertions], cwd=ROOT,
                             text=True, capture_output=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_routes_and_legacy_links_resolve_without_account_changes(self):
        self.run_js(r'''
for(const view of ['overview','streamers','operations','plan','library','channels','import','integrations','activity'])assert.equal(context.studioRoute('#'+view).view,view);
for(const [old,current] of Object.entries({'publishing-plan':'plan','video-library':'library','channel-hub':'channels','studio-create':'channels','studio-integrations':'integrations','studio-main':'overview'}))assert.equal(context.studioRoute('#'+old).view,current);
assert.deepEqual(plain(context.studioRoute('#plan?filter=blocked')),{view:'plan',filter:'blocked'});
assert.equal(context.studioRoute('#untrusted-route').view,'overview');
assert.equal(context.studioRoute('').view,'overview');
context.window={location:{hash:'#library'},scrollY:40,scrollTo(){}};
context.showStudioView();
assert.deepEqual(panels.filter(p=>!p.hidden).map(p=>p.id),['view-library']);
assert.equal(links.find(l=>l.dataset.view==='library').attributes['aria-current'],'page');
assert.ok(nodes.get('page-title').focused);
context.window.location.hash='#plan?filter=blocked';context.showStudioView();
assert.deepEqual(panels.filter(p=>!p.hidden).map(p=>p.id),['view-plan']);
assert.equal(links.find(l=>l.dataset.view==='library').attributes['aria-current'],undefined);
assert.equal(posts.length,0); // Route changes are read-only, not account activation.
''')

    def test_channel_counts_distinguish_finished_processing_and_problems(self):
        self.run_js(r'''
const s=base();
s.jobs=[job('ready','ready'),job('report','ready'),job('editing','editing'),job('queued','queued'),job('downloading','downloading'),job('failed','failed'),job('policy','policy_blocked'),job('unknown','upload_unknown'),job('published','published'),job('other-ready','ready','demo-b'),job('other-failed','failed','demo-b')];
s.reports=[{clip_id:'report',status:'open'},{clip_id:'failed',status:'open'},{clip_id:'ready',status:'withdrawn'}];
const result=context.studioOverviewModel(s,'demo-a');
assert.equal(result.ready,2); // Finished files are not promises of eligibility.
assert.equal(result.processing,3);
assert.equal(result.problems.length,4); // One job with both report+failure counts once.
assert.deepEqual(result.problems.map(j=>j.id),['report','failed','policy','unknown']);
assert.equal(result.daily.published,9); // Ledger, not number of visible gallery cards.
assert.equal(result.daily.remaining,1);
assert.ok(result.title.includes('Upload muss geprüft'));
assert.ok(result.alerts.some(a=>a.includes('Empfangsbestätigung')));
const other=context.studioOverviewModel(s,'demo-b');
assert.equal(other.ready,1);assert.equal(other.problems.length,1);
assert.equal(other.daily.published,2);assert.equal(other.daily.reserved,1);
assert.ok(other.title.includes('deaktiviert'));
''')

    def test_pause_connection_errors_and_budget_are_distinct_states(self):
        self.run_js(r'''
let s=base();s.active=false;
assert.ok(context.studioOverviewModel(s,'demo-a').title.includes('pausiert'));
s=base();s.studio.accounts.items[0].connected=false;
assert.ok(context.studioOverviewModel(s,'demo-a').title.includes('Anmeldung fehlt'));
s=base();s.daily_publish={limit:10,published:10,reserved:0,remaining:0,blocked:true,reset_at:1800000000};
let model=context.studioOverviewModel(s,'demo-a');assert.ok(model.title.includes('Tageslimit'));assert.equal(model.kind,'waiting');
s.daily_publish={...s.daily_publish,published:9,reserved:1};
assert.ok(context.studioOverviewModel(s,'demo-a').title.includes('belegt'));
s=base();s.channel_errors={'demo-b:upload':'Other channel failed'};
assert.ok(!context.studioOverviewModel(s,'demo-a').alerts.includes('Other channel failed'));
s.channel_errors['demo-a:upload']='Demo authentication expired';
model=context.studioOverviewModel(s,'demo-a');assert.equal(model.kind,'warning');assert.equal(model.detail,'Demo authentication expired');
s=base();s.worker_errors={encoding:'Synthetic worker error'};
assert.ok(context.studioOverviewModel(s,'demo-a').alerts.includes('Synthetic worker error'));
s=base();s.auth_error='Synthetic OAuth failure';
assert.ok(context.studioOverviewModel(s,'demo-a').alerts.includes('Synthetic OAuth failure'));
s=base();assert.ok(context.studioOverviewModel(s,'unconnected').title.includes('Verbinde'));
''')

    def test_upcoming_clips_keep_channel_scope_and_estimates(self):
        self.run_js(r'''
const s=base();s.studio.plan.items=[
 {id:'later',status:'ready',target_channel_id:'demo-a',estimated_at:200},
 {id:'earlier',status:'ready',target_channel_id:'demo-a',estimated_at:100},
 {id:'processing',status:'editing',target_channel_id:'demo-a',estimated_at:null},
 {id:'blocked',status:'policy_blocked',target_channel_id:'demo-a',estimated_at:null},
 {id:'other',status:'ready',target_channel_id:'demo-b',estimated_at:1}];
const model=context.studioOverviewModel(s,'demo-a');
assert.deepEqual(model.upcoming.map(j=>j.id),['earlier','later','processing']);
assert.equal(model.upcoming[2].estimated_at,null);
assert.ok(model.title.includes('voraussichtlich'));
''')

    def test_single_upload_cadence_uses_individual_spacing(self):
        self.run_js(r'''
assert.equal(context.studioCadence({publish_batch_size:1,publish_interval_minutes:15,publish_batch_interval_minutes:60}),
 'Einzeluploads mit mindestens 15 Minuten Abstand.');
assert.equal(context.studioCadence({publish_batch_size:1,publish_interval_minutes:0,publish_batch_interval_minutes:60}),
 'Einzeluploads ohne zusätzlichen Mindestabstand.');
assert.equal(context.studioCadence({publish_batch_size:3,publish_interval_minutes:15,publish_batch_interval_minutes:60}),
 'Bis zu 3 Videos je 60 Minuten.');
''')

    def test_plan_refresh_preserves_focused_buttons_and_summary_until_blur(self):
        self.run_js(r'''
const s=base();s.jobs=[job('scheduled','ready')];
s.studio.plan.items=[{id:'scheduled',status:'ready',target_channel_id:'demo-a',estimated_at:100,title:'Synthetic'}];
const container=nodes.get('plan-items');
function findTag(node,tag){if(node.tagName===tag)return node;for(const child of node.children){const found=findTag(child,tag);if(found)return found}return null}
for(const tag of ['button','summary','input']){
 context.document.activeElement=null;context.renderStudioPlan(s);
 const row=container.children[0], control=findTag(row,tag);assert.ok(control,tag);
 context.document.activeElement=control;
 s.studio.plan.items[0].estimated_at+=100;
 context.renderStudioPlan(s);
 assert.equal(container.children[0],row,'Focused '+tag+' must retain its DOM node during polling');
 assert.ok(container.contains(context.document.activeElement));
 context.document.activeElement=null;context.renderStudioPlan(s);
 assert.notEqual(container.children[0],row,'New estimate should render after focus leaves');
}
''')

    def test_advanced_settings_follow_target_changes_and_current_profile_on_open(self):
        self.run_js(r'''
// Execute the actual inline refresh/settings script with a fake response source.
context.document.getElementById=(id)=>nodes.get(id);
context.document.createElement=(tag)=>new Element(tag);
const inline=html.match(/<script>([\s\S]*?)<\/script>/)[1];vm.runInContext(inline,context);
let state=base();state.events=[];
state.settings={...state.settings,streamers:['demo_old'],top_per_streamer:5,selection_scope:'per_streamer',
 publish_interval_minutes:0,facecam:true,facecam_share:1/3};
context.fetch=async()=>({ok:true,json:async()=>state});
context.renderGallery=()=>{};
context.renderStudio=(s)=>{context.incoming=s;vm.runInContext('studioLatest=incoming',context)};
(async()=>{
 await context.refreshState();assert.equal(nodes.get('streamers').value,'demo_old');
 state={...state,settings:{...state.settings,channel_id:'demo-b',streamers:['demo_new'],publish_interval_minutes:15}};
 await context.refreshState();
 assert.equal(nodes.get('streamers').value,'demo_new','Changing the default target must replace old form values');
 assert.equal(nodes.get('interval').value,15);
 // A profile update in the same channel must also appear when the dialog opens.
 state={...state,settings:{...state.settings,streamers:['demo_latest'],publish_interval_minutes:30}};
 await context.refreshState();context.openStudioSettings();
 assert.equal(nodes.get('streamers').value,'demo_latest');assert.equal(nodes.get('interval').value,30);
 assert.equal(nodes.get('settings-dialog').open,true);
 assert.equal(posts.length,0);
})().catch(error=>{console.error(error);process.exitCode=1});
''')

    def test_overview_uses_persistent_blocked_budget_after_gallery_removal(self):
        code = '''
import json
from clipmac.state import Store
store = Store()
cfg = {'channel_id':'demo-a', 'daily_publish_limit':10,
       'streamer_daily_limits':{'demo_luna':5,'demo_nova':5}}
import time
for i in range(10):
    clip = {'id':f'synthetic-budget-{i}', 'streamer_login':'demo_luna' if i < 5 else 'demo_nova'}
    store.add(clip, target_channel_id='demo-a')
    store.update(clip['id'], 'published', published=time.time(), youtube_id='')
    store.remove_confirmed_deleted(clip['id'], '')
assert not store.rows()
print(json.dumps(store.daily_publish_status(cfg)))
'''
        with tempfile.TemporaryDirectory() as temp:
            run = subprocess.run([sys.executable, "-c", code], cwd=ROOT, text=True,
                                 capture_output=True, timeout=30,
                                 env={**os.environ, "CLIPMAC_DEV": "1", "CLIPMAC_DATA_DIR": temp})
            self.assertEqual(run.returncode, 0, run.stderr)
            daily = json.loads(run.stdout)
        self.run_js("const s=base();s.daily_publish=" + json.dumps(daily) + r''';
const model=context.studioOverviewModel(s,'demo-a');
assert.equal(model.jobs.length,0);
assert.equal(model.daily.published,10);assert.equal(model.daily.remaining,0);
assert.equal(model.daily.streamers.demo_luna.remaining,0);
assert.equal(model.daily.streamers.demo_nova.remaining,0);
assert.equal(model.kind,'waiting');assert.ok(model.title.includes('Tageslimit'));
''')


class StudioMarkupTests(unittest.TestCase):
    def test_unique_dom_hooks_views_and_existing_actions_are_preserved(self):
        class Markup(HTMLParser):
            def __init__(self):
                super().__init__(); self.elements = []
            def handle_starttag(self, tag, attrs):
                self.elements.append((tag, dict(attrs)))
        markup = Markup(); markup.feed((ROOT/"clipmac/ui.html").read_text())
        ids = [attrs["id"] for _, attrs in markup.elements if "id" in attrs]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate IDs break existing action handlers")
        required = {"start", "pause", "scan", "settings", "settings-dialog", "open-settings",
                    "studio-connect", "profile-channel", "channel-profile-form", "profile-save",
                    "video-import-form", "import-file", "import-channel", "import-submit",
                    "plan-items", "plan-more", "preview-dialog", "preview-video", "preview-report",
                    "report-dialog", "report-form", "report-note", "report-position", "report-save",
                    "tiktok-start", "tiktok-stop", "telegram-pair", "youtube-connect"}
        self.assertFalse(required - set(ids), required - set(ids))
        views = {attrs["id"]: attrs for _, attrs in markup.elements
                 if "studio-view" in attrs.get("class", "").split()}
        self.assertEqual(set(views), {"view-"+v for v in
                                     ("overview", "streamers", "operations", "plan", "library", "channels", "import", "integrations", "activity")})
        self.assertNotIn("hidden", views["view-overview"])
        self.assertTrue(all("hidden" in attrs for key, attrs in views.items() if key != "view-overview"))
        for tag, attrs in markup.elements:
            if "data-view" in attrs:
                self.assertEqual(tag, "a")
                self.assertEqual(attrs.get("href"), "#"+attrs["data-view"])
                self.assertIn("view-"+attrs["data-view"], views)


if __name__ == "__main__":
    unittest.main()
