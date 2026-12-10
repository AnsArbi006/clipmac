"""Synthetic CM-021 performance UI checks. No platform, database or production access."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOM = r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let document;
class Element {
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this._text='';this.className='';this.parentElement=null;this.value='';this.disabled=false;this.hidden=false;this.style={};this.selectionStart=null;this.selectionEnd=null;}
 set textContent(v){this._text=String(v??'');this.replaceChildren()} get textContent(){return this._text+this.children.map(c=>c.textContent).join('')}
 setAttribute(k,v){this.attributes[k]=String(v)} getAttribute(k){return this.attributes[k]??null}
 append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node)}}
 replaceChildren(...nodes){for(const child of this.children){if(child.contains(document?.activeElement))document.activeElement=document.body;child.parentElement=null}this.children=[];this.append(...nodes)}
 contains(node){return this===node||this.children.some(c=>c.contains(node))}
 matches(selector){if(selector.startsWith('#'))return this.id===selector.slice(1);if(selector.startsWith('.'))return this.className.split(' ').includes(selector.slice(1));if(selector.startsWith('[')){const [name,val]=selector.slice(1,-1).split('='),key=name.replace(/^data-/,'').replace(/-([a-z])/g,(_,x)=>x.toUpperCase());return val===undefined?this.dataset[key]!==undefined:String(this.dataset[key])===val.replace(/['"]/g,'')}return this.tagName===selector.toUpperCase()}
 querySelectorAll(selector){const out=[];for(const child of this.children){if(selector.split(',').some(s=>child.matches(s)))out.push(child);out.push(...child.querySelectorAll(selector))}return out}
 querySelector(selector){return this.querySelectorAll(selector)[0]||null}
 focus(){document.activeElement=this} setSelectionRange(start,end){this.selectionStart=start;this.selectionEnd=end}
}
document={body:new Element('body'),activeElement:null,createElement:tag=>new Element(tag),createElementNS:(namespace,tag)=>{const node=new Element(tag);node.namespaceURI=namespace;return node},getElementById:id=>document.body.querySelector('#'+id)};document.activeElement=document.body;
for(const id of ['insights-dashboard','insights-streamers']){const node=new Element('div');node.id=id;document.body.append(node)}
const posts=[],previews=[],window={location:{hash:'#overview?range=all'}};
const context={document,window,URL,URLSearchParams,post:async(path,data)=>{posts.push({path,data});return {}},openPreview:job=>previews.push(job.id)};
vm.createContext(context);vm.runInContext(fs.readFileSync('clipmac/insights.js','utf8'),context);
const run=code=>vm.runInContext(code,context),plain=value=>JSON.parse(JSON.stringify(value));
const now=1800000000,day=86400;
function video(id,streamer='papaplatte',views=100,extra={}){return {id,youtube_id:'abc12345_'+id.padStart(2,'0'),channel_id:'channel-a',title:'Clip '+id,streamer_login:streamer,streamer,source_kind:'twitch',created_at:now-day,published_at:now-3600,status:'published',local_preview:true,counts_toward_totals:true,stats:{availability:'public',views,likes:views===null?null:4,comments:1,observed_at:now-120,stale:false,ownership_verified:true},analytics:{},...extra}}
function state(videos=[]){return {jobs:videos.map(v=>({id:v.id,clip:{title:v.title},result:{file:'/synthetic/'+v.id+'.mp4'}})),insights:{generated_at:now,refresh:{running:false,can_refresh:true},channels:[{id:'channel-a',title:'Kanal A',connected:true,stats:{views:999999,subscribers:5000,video_count:1000,observed_at:now},analytics:{connected:false,periods:{}}},{id:'channel-b',title:'Kanal B',connected:true,stats:{views:null,subscribers:null,video_count:null},analytics:{connected:false,periods:{}}}],streamers:[{id:'papaplatte',title:'Papaplatte'},{id:'ohnepixel',title:'ohnePixel'}],videos}}}
function report(daily=[],extras={}){return {start_date:'2026-12-01',end_date:'2026-12-03',timezone:'America/Los_Angeles',observed_at:now,summary:{views:900,likes:12,estimatedMinutesWatched:120,subscribersGained:4},daily,...extras}}
function model(s,changes={}){context.s=s;context.controls={channel:'',source:'',range:'all',mode:'current',...changes};return run('insightsModel(s,controls)')}
function draw(s,hash){if(hash)window.location.hash=hash;context.s=s;run('renderInsights(s)')}
const dashboard=()=>document.getElementById('insights-dashboard'),streamers=()=>document.getElementById('insights-streamers');
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js required for synthetic insights tests')
class InsightsUiTests(unittest.TestCase):
    def run_js(self, checks):
        completed = subprocess.run(['node', '-e', DOM + '\n' + checks], cwd=ROOT,
                                   capture_output=True, text=True, timeout=20)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)

    def test_missing_values_are_not_zero_and_real_zero_is_measured(self):
        self.run_js(r"""
for(const value of [null,undefined,'0',NaN,Infinity,-1]){context.value=value;assert.equal(run('insightsValue(value)'),null)}
assert.equal(run('insightsNumber(null)'),'—');assert.equal(run('insightsNumber(0)'),'0');
const s=state([video('a','papaplatte',0),video('b','papaplatte',null),video('c','papaplatte',200)]),m=model(s);
assert.equal(m.views,200);assert.equal(m.measured,2);assert.equal(m.unavailable,1);assert.equal(m.average,100);assert.equal(m.median,100);
const empty=model(state([video('a','papaplatte',null)]));assert.equal(empty.views,null);assert.equal(empty.median,null);
""")

    def test_deduplicated_and_channel_scoped_totals_never_use_channel_lifetime(self):
        self.run_js(r"""
const duplicate=video('duplicate','papaplatte',900,{counts_toward_totals:false});
const other=video('other','ohnepixel',800,{channel_id:'channel-b'});
const m=model(state([video('a','papaplatte',12),duplicate,other]),{channel:'channel-a'});
assert.equal(m.views,12);assert.equal(m.count,1);assert.equal(m.all.length,2);
assert.equal(m.selectedChannels[0].stats.views,999999);assert.notEqual(m.views,m.selectedChannels[0].stats.views);
""")

    def test_publication_cohort_differs_from_true_analytics_period(self):
        self.run_js(r"""
const old=video('old','papaplatte',500,{published_at:now-80*day,analytics:{'7':{views:37,likes:2,subscribersGained:3,subscribersLost:1}}});
const recent=video('recent','papaplatte',200,{analytics:{'7':{views:12,likes:0,subscribersGained:0,subscribersLost:0}}});
const s=state([old,recent]);
let m=model(s,{range:'7'});assert.equal(m.count,1);assert.equal(m.views,200);assert.equal(m.subscribers,null);
m=model(s,{range:'7',mode:'analytics'});assert.equal(m.count,2);assert.equal(m.views,49);assert.equal(m.subscribers,3);assert.equal(m.subscriberMeasured,2);
m=model(s,{range:'28',mode:'analytics'});assert.equal(m.views,null);assert.equal(m.subscribers,null);
""")

    def test_historical_streamers_and_unpublished_videos_remain_in_profile(self):
        self.run_js(r"""
const local=video('local','montanablack88',null,{youtube_id:'',status:'ready',published_at:null,counts_toward_totals:false});
const old=video('old','montanablack88',123,{published_at:now-80*day});
const s=state([old,local]);const m=model(s,{range:'7'});
assert.ok(m.groups.some(g=>g.id==='montanablack88'));assert.equal(m.count,0);
draw(s,'#streamers?streamer=montanablack88&range=7');
assert.equal(streamers().querySelectorAll('.insights-video-card').length,2);
assert.ok(streamers().textContent.includes('1 noch unveröffentlicht'));
assert.ok(streamers().textContent.includes('Messwert nicht verfügbar')||streamers().textContent.includes('Noch nicht auf YouTube veröffentlicht'));
assert.ok(streamers().textContent.includes('nicht diesen Bestand'));
""")

    def test_matched_24h_only_and_unavailable_samples_are_ignored(self):
        self.run_js(r"""
const a=video('a','papaplatte',1000,{checkpoint_24h:{views:25,age_seconds:86460,observed_at:now,availability:'public'}});
const b=video('b','papaplatte',2000,{checkpoint_24h:null});
const c=video('c','papaplatte',3000,{checkpoint_24h:{views:60,availability:'unavailable'}});
const m=model(state([a,b,c]));assert.equal(m.checkpointMedian,25);assert.equal(m.checkpointCount,1);
assert.notEqual(m.checkpointMedian,m.median);
""")

    def test_profile_links_preserve_channel_range_and_mode_without_mutation(self):
        self.run_js(r"""
draw(state([video('a')]),'#overview?channel=channel-a&range=7&mode=analytics');
const link=dashboard().querySelectorAll('a').find(a=>a.href.includes('streamer=papaplatte'));
assert.ok(link.href.startsWith('#streamers?'));assert.ok(link.href.includes('channel=channel-a'));assert.ok(link.href.includes('range=7'));assert.ok(link.href.includes('mode=analytics'));assert.ok(link.href.includes('streamer=papaplatte'));
draw(context.s,link.href);assert.ok(streamers().querySelector('.insights-back').href.includes('range=7'));
assert.equal(posts.length,0);
""")

    def test_unsafe_images_links_and_untrusted_titles_are_not_html(self):
        self.run_js(r"""
for(const value of ['javascript:alert(1)','data:image/svg+xml,test','http://example.test/a','https://user:pass@example.test/a','//example.test/a']){context.value=value;assert.equal(run('insightsThumbnail(value,false)'),null)}
assert.equal(run("insightsThumbnail('/dev-thumbnail.svg',false)"),null);assert.equal(run("insightsThumbnail('/dev-thumbnail.svg',true)"),'/dev-thumbnail.svg');
const bad=video('bad','papaplatte',3,{youtube_id:'javascript:evil',title:'<img src=x onerror=alert(1)>',thumbnail_url:'javascript:evil'});
draw(state([bad]),'#streamers?streamer=papaplatte&range=all');const card=streamers().querySelector('.insights-video-card');
assert.equal(card.querySelector('img'),null);assert.equal(card.querySelector('a'),null);assert.equal(card.querySelector('h3').textContent,bad.title);
""")

    def test_stable_poll_preserves_dom_and_changed_poll_restores_control_focus(self):
        self.run_js(r"""
const s=state([video('a')]);draw(s);const select=dashboard().querySelector('select');select.focus();
draw(structuredClone(s));assert.equal(dashboard().querySelector('select'),select);assert.equal(document.activeElement,select);
s.insights.videos[0].stats.views=400;draw(s);assert.notEqual(dashboard().querySelector('select'),select);assert.equal(document.activeElement.dataset.insightsFocus,'channel');
draw(s,'#streamers?streamer=papaplatte&range=all');const search=streamers().querySelector('input');search.value='Clip';search.selectionStart=2;search.selectionEnd=2;search.focus();search.oninput();
assert.equal(document.activeElement.dataset.insightsFocus,'video-search');assert.equal(document.activeElement.selectionStart,2);
streamers().querySelector('.insights-video-thumb').onclick();assert.deepEqual(previews,['a']);
""")

    def test_explicit_buttons_only_use_refresh_and_analytics_endpoints(self):
        self.run_js(r"""
(async()=>{
const s=state([video('a')]);draw(s,'#overview?channel=channel-a&range=7&mode=analytics');assert.equal(posts.length,0);
await dashboard().querySelector('.insights-refresh').onclick();
assert.deepEqual(plain(posts[0]),{path:'insights/refresh',data:{channel_id:'channel-a',period:'7'}});
const connect=dashboard().querySelectorAll('button').find(b=>b.textContent==='Analytics verbinden');await connect.onclick();
assert.deepEqual(plain(posts[1]),{path:'analytics/connect',data:{channel_id:'channel-a'}});
assert.equal(posts.length,2);
})().catch(error=>{console.error(error);process.exitCode=1});
""")

    def test_analytics_and_lifetime_scopes_and_coverage_are_visible(self):
        self.run_js(r"""
const s=state([video('a','papaplatte',100,{analytics:{'7':{views:7,likes:1,subscribersGained:2,subscribersLost:0}}})]);
s.insights.channels[0].analytics={connected:true,periods:{'7':{start_date:'2026-12-01',end_date:'2026-12-07',timezone:'America/Los_Angeles',summary:{views:900,subscribersGained:90},observed_at:now,coverage:{requested_videos:3,returned_videos:1,complete:false}}}};
draw(s,'#overview?channel=channel-a&range=7&mode=analytics');
const text=dashboard().textContent;assert.ok(text.includes('2026-12-01 bis 2026-12-07'));assert.ok(text.includes('America/Los_Angeles'));assert.ok(text.includes('Die Videoabdeckung ist unvollständig'));assert.ok(text.includes('Gesamtwerte seit Kanalstart'));assert.ok(text.includes('Watchpage-Zuordnung deckt nicht alle Kanalabos'));
assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'900'); // Whole-channel KPI matches whole-channel curve scope.
assert.equal(dashboard().querySelector('.analytics-video-number').textContent,'7'); // The individual clip remains separate.
""")

    def test_unknown_dates_and_unverified_legacy_values_are_explicit(self):
        self.run_js(r"""
const legacy=video('a','papaplatte',100);legacy.stats.ownership_verified=false;legacy.stats.stale=true;
const missingDate=video('b','papaplatte',20,{published_at:null});
draw(state([legacy,missingDate]),'#overview?range=7');const text=dashboard().textContent;
assert.ok(text.includes('ältere Messungen'));assert.ok(text.includes('veraltet'));assert.ok(text.includes('ohne Veröffentlichungsdatum'));
assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'100');
""")

    def test_empty_state_and_real_zero_remain_distinct(self):
        self.run_js(r"""
draw(state([]));assert.ok(dashboard().textContent.includes('Noch keine vergleichbaren Aufrufzahlen'));assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'—');
draw(state([video('zero','papaplatte',0)]));assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'0');assert.ok(dashboard().querySelector('.insights-bar-value').textContent.startsWith('0'));
""")

    def test_channel_filter_excludes_other_channels_sources(self):
        self.run_js(r"""
const s=state([video('a','papaplatte',10),video('b','historical_source',20,{channel_id:'channel-b'})]);
s.insights.streamers.push({id:'historical_source',title:'Historische Quelle'});
const m=model(s,{channel:'channel-a'});assert.deepEqual(plain(m.groups.map(g=>g.id)),['papaplatte']);
assert.ok(model(s).groups.some(g=>g.id==='historical_source'));
""")

    def test_cohort_boundary_rerenders_when_only_snapshot_time_changes(self):
        self.run_js(r"""
const s=state([video('a','papaplatte',100,{published_at:now-7*day+1})]);
draw(s,'#overview?range=7');assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'100');
s.insights.generated_at=now+2;draw(s);assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'—');
""")

    def test_upload_unknown_is_not_a_confirmed_publication(self):
        self.run_js(r"""
const unknown=video('unknown','papaplatte',100,{status:'upload_unknown'});
const s=state([unknown]);assert.equal(model(s).count,0);draw(s,'#streamers?streamer=papaplatte&range=all');
assert.ok(streamers().textContent.includes('1 Upload ungeklärt'));
const status=streamers().querySelectorAll('select').find(e=>e.id==='insights-video-status');status.value='published';status.onchange();
assert.equal(streamers().querySelectorAll('.insights-video-card').length,0);
""")

    def test_auth_state_and_collection_failures_remain_visible(self):
        self.run_js(r"""
const s=state([video('a')]);s.analytics_auth={running:true,channel_id:'channel-a',error:''};
draw(s,'#overview?channel=channel-a&range=7&mode=analytics');
assert.ok(dashboard().textContent.includes('Google-Anmeldung für Analytics läuft'));
assert.ok(dashboard().querySelectorAll('button').find(b=>b.textContent==='Analytics verbinden').disabled);
s.analytics_auth={running:false,channel_id:'channel-a',error:'Zugriff wurde abgelehnt.'};
s.insights.channels[0].analytics.errors={'7':'Bericht vorübergehend nicht verfügbar.'};s.insights.channels[0].stats.collection_error='Ein Videoabruf ist fehlgeschlagen.';draw(s);
assert.ok(dashboard().textContent.includes('Zugriff wurde abgelehnt.'));assert.ok(dashboard().textContent.includes('Bericht vorübergehend nicht verfügbar.'));assert.ok(dashboard().textContent.includes('Ein Videoabruf ist fehlgeschlagen.'));
s.analytics_auth.error='';s.auth_running=true;draw(s);assert.ok(dashboard().querySelectorAll('button').find(b=>b.textContent==='Analytics verbinden').disabled);
""")

    def test_refresh_rejection_is_not_reported_as_started(self):
        self.run_js(r"""
(async()=>{
draw(state([video('a')]));context.post=async()=>({accepted:false,reason:'cooldown',retry_at:now+60});
await run('insightsRequestRefresh()');assert.ok(dashboard().textContent.includes('Erneut möglich ab'));assert.ok(!dashboard().textContent.includes('Aktualisierung angefragt.'));
context.post=async()=>({accepted:false,reason:'running'});await run('insightsRequestRefresh()');assert.ok(dashboard().textContent.includes('Eine Aktualisierung läuft bereits.'));
context.post=async()=>({accepted:false,reason:'no_accounts'});await run('insightsRequestRefresh()');assert.ok(dashboard().textContent.includes('zuerst ein YouTube-Kanal verbunden'));
})().catch(error=>{console.error(error);process.exitCode=1});
""")

    def test_nonpublic_measurements_are_visible_without_claiming_private(self):
        self.run_js(r"""
const item=video('a','papaplatte',42,{status:'uploaded_private'});item.stats.availability='not_public';item.stats.stale=true;
const s=state([item]);assert.equal(model(s).views,42);draw(s,'#streamers?streamer=papaplatte&range=all');
const card=streamers().querySelector('.insights-video-card');assert.ok(card.textContent.includes('Nicht öffentlich'));assert.ok(card.textContent.includes('Sichtbarkeit prüfen'));assert.ok(card.textContent.includes('Messwert veraltet'));assert.ok(!card.textContent.includes('Privat hochgeladen'));
""")

    def test_unassigned_channel_has_no_duplicate_all_channels_option(self):
        self.run_js(r"""
const s=state([video('a')]);s.insights.channels.push({id:'',title:'Nicht zugeordnet',connected:false});draw(s);
const select=dashboard().querySelector('select');assert.equal(select.children.filter(c=>c.value==='').length,1);
""")

    def test_missing_local_file_keeps_youtube_link_without_broken_play_button(self):
        self.run_js(r"""
const item=video('a','papaplatte',42,{local_preview:false});draw(state([item]),'#streamers?streamer=papaplatte&range=all');
const card=streamers().querySelector('.insights-video-card');assert.ok(card.textContent.includes('Lokale Schnittvorschau nicht vorhanden'));assert.ok(card.textContent.includes('Auf YouTube ansehen'));assert.ok(!card.querySelector('.insights-video-play'));
""")

    def test_default_channel_is_active_but_explicit_all_survives_links(self):
        self.run_js(r"""
const s=state([video('a'),video('b','ohnepixel',500,{channel_id:'channel-b'})]);s.insights.channels[1].active=true;
draw(s,'#overview?range=all');assert.equal(run('insightsControls.channel'),'channel-b');assert.equal(run('insightsControls.mode'),'current');
assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'500');
draw(s,'#overview?channel=all&range=all');assert.equal(run('insightsControls.channel'),'');assert.equal(dashboard().querySelector('.insights-kpi-value').textContent,'600');
assert.ok(run("insightsHref('streamers',{streamer:'ohnepixel'})").includes('channel=all'));
assert.equal(posts.length,0);
""")

    def test_daily_series_preserves_real_zero_and_breaks_at_missing_days(self):
        self.run_js(r"""
const s=state([]);s.insights.channels[0].analytics={connected:true,periods:{'7':report([{day:'2026-12-01',views:0},{day:'2026-12-03',views:25}])}};
const m=model(s,{channel:'channel-a',range:'7',mode:'analytics'});context.m=m;
const series=run("insightsDailySeries(m,'views',controls)");assert.deepEqual(plain(series.points.map(p=>p.value)),[0,null,25]);assert.equal(series.measured,2);assert.equal(series.missing,1);
context.points=series.points;const geometry=run('insightsChartGeometry(points)');assert.equal(geometry.segments.length,2);assert.equal((geometry.path.match(/M/g)||[]).length,2);assert.ok(!geometry.path.includes('L'));assert.ok(!/NaN|Infinity/.test(geometry.path));
""")

    def test_all_channel_daily_aggregation_requires_every_channel_each_day(self):
        self.run_js(r"""
const s=state([]);
s.insights.channels[0].analytics={connected:true,periods:{'7':report([{day:'2026-12-01',views:10},{day:'2026-12-02',views:20},{day:'2026-12-03',views:0}])}};
s.insights.channels[1].analytics={connected:true,periods:{'7':report([{day:'2026-12-01',views:5},{day:'2026-12-03',views:0}],{summary:{views:100}})}};
context.m=model(s,{range:'7',mode:'analytics'});const series=run("insightsDailySeries(m,'views',controls)");assert.deepEqual(plain(series.points.map(p=>p.value)),[15,null,0]);
assert.equal(run("insightsOverviewMetrics(m,controls).find(m=>m.id==='views').value"),1000);
assert.equal(run("insightsOverviewMetrics(m,controls).find(m=>m.id==='likes').value"),null);
""")

    def test_incompatible_or_missing_reports_never_create_partial_channel_totals(self):
        self.run_js(r"""
const s=state([]);s.insights.channels[0].analytics={connected:true,periods:{all:report([{day:'2026-12-01',views:10}])}};
s.insights.channels[1].analytics={connected:true,periods:{all:report([{day:'2026-12-01',views:99}],{start_date:'2026-11-01'})}};
context.m=model(s,{range:'all',mode:'analytics'});assert.equal(run("insightsDailySeries(m,'views',controls).state"),'incompatible');assert.equal(run('insightsOverviewMetrics(m,controls)[0].value'),null);
s.insights.channels[1].analytics.periods.all=report([],{timezone:'Europe/Berlin'});context.m=model(s,{range:'all',mode:'analytics'});assert.equal(run("insightsDailySeries(m,'views',controls).state"),'incompatible');
delete s.insights.channels[1].analytics.periods.all;context.m=model(s,{range:'all',mode:'analytics'});assert.equal(run("insightsDailySeries(m,'views',controls).state"),'missing');assert.equal(run('insightsOverviewMetrics(m,controls)[0].value'),null);
""")

    def test_source_filter_and_current_counts_cannot_produce_daily_channel_curve(self):
        self.run_js(r"""
const s=state([video('a','papaplatte',123,{analytics:{'7':{views:13,likes:1,subscribersGained:2,estimatedMinutesWatched:30}}})]);s.insights.channels[0].analytics={connected:true,periods:{'7':report([{day:'2026-12-01',views:900}])}};
context.m=model(s,{channel:'channel-a',range:'7',source:'papaplatte',mode:'analytics'});
assert.equal(run("insightsDailySeries(m,'views',controls).state"),'source');assert.equal(run('insightsOverviewMetrics(m,controls)[0].value'),13);
assert.equal(run("insightsOverviewMetrics(m,controls).find(m=>m.id==='watch_time').value"),.5);
context.m=model(s,{channel:'channel-a',range:'7',mode:'current'});assert.equal(run("insightsDailySeries(m,'views',controls).state"),'current');assert.equal(run('insightsOverviewMetrics(m,controls)[0].value'),123);
draw(s,'#overview?channel=channel-a&source=papaplatte&range=7&mode=analytics');assert.equal(dashboard().querySelector('svg'),null);assert.ok(dashboard().textContent.includes('Kein Tagesverlauf pro Streamer'));
""")

    def test_channel_summary_matches_curve_scope_and_video_rows_stay_individual(self):
        self.run_js(r"""
const s=state([video('a','papaplatte',90,{thumbnail_url:'https://example.test/clip.jpg',analytics:{'7':{views:7,likes:1,estimatedMinutesWatched:30,subscribersGained:1}}})]);s.insights.channels[0].analytics={connected:true,periods:{'7':report([{day:'2026-12-01',views:900,estimatedMinutesWatched:120,subscribersGained:4,likes:12}])}};
draw(s,'#overview?channel=channel-a&range=7&mode=analytics');assert.equal(dashboard().querySelector('.analytics-metric-value').textContent,'900');
const table=dashboard().querySelector('.analytics-video-table');assert.equal(table.querySelectorAll('.analytics-video-number')[0].textContent,'7');assert.ok(table.querySelector('img'));
dashboard().querySelectorAll('button').find(b=>b.dataset.insightsFocus==='metric-watch_time').onclick();
assert.equal(dashboard().querySelectorAll('.analytics-metric-value')[1].textContent,'2');assert.ok(dashboard().querySelector('svg').textContent.includes('Wiedergabezeit'));
assert.equal(dashboard().querySelectorAll('.analytics-video-number')[1].textContent,'0,5');assert.equal(posts.length,0);
""")

    def test_svg_accessibility_and_stale_error_state_do_not_claim_realtime(self):
        self.run_js(r"""
const s=state([]);s.insights.channels[0].analytics={connected:true,periods:{'7':report([{day:'2026-12-01',views:10},{day:'2026-12-03',views:20}],{stale:true,error:'Letzter Abruf fehlgeschlagen.'})}};
draw(s,'#overview?channel=channel-a&range=7&mode=analytics');const svg=dashboard().querySelector('svg');assert.ok(svg);assert.equal(svg.namespaceURI,'http://www.w3.org/2000/svg');assert.equal(svg.getAttribute('role'),'img');assert.equal(svg.getAttribute('viewBox'),'0 0 800 260');assert.ok(svg.querySelector('title'));assert.ok(svg.querySelector('desc').textContent.includes('1 Tage ohne vollständige Messung'));
assert.ok(dashboard().textContent.includes('gespeicherten Stand'));assert.ok(dashboard().textContent.includes('Letzter Abruf fehlgeschlagen'));assert.ok(dashboard().textContent.includes('America/Los_Angeles'));assert.ok(!dashboard().textContent.includes('Echtzeit'));assert.ok(dashboard().querySelector('.analytics-daily-table').textContent.includes('Nicht verfügbar'));
""")

    def test_single_zero_point_and_invalid_daily_entries_have_safe_geometry(self):
        self.run_js(r"""
context.points=[{day:'2026-12-01',value:0}];let geometry=run('insightsChartGeometry(points)');assert.ok(!/NaN|Infinity/.test(geometry.path));assert.equal(geometry.positions[0].x,458);assert.equal(geometry.positions[0].y,222);
context.points=[{day:'2026-12-01',value:undefined}];geometry=run('insightsChartGeometry(points)');assert.equal(geometry.path,'');
const s=state([]);s.insights.channels[0].analytics={connected:true,periods:{'7':report([{day:'invalid',views:100},{day:'2026-11-30',views:90},{day:'2026-12-01',views:1},{day:'2026-12-01',views:2},{day:'2026-12-02',views:null},{day:'2026-12-03',views:0}])}};
context.m=model(s,{channel:'channel-a',range:'7',mode:'analytics'});assert.deepEqual(plain(run("insightsDailySeries(m,'views',controls).points.map(p=>p.value)")),[null,null,0]);
""")

    def test_connected_but_disabled_analytics_is_not_mislabeled_as_normal_delay(self):
        self.run_js(r"""
const s=state([video('a')]);s.insights.channels[0].analytics={connected:true,periods:{},errors:{'28':'API nicht aktiviert.'},error_codes:{'28':'api_disabled'}};
draw(s,'#overview?channel=channel-a&range=7');const side=dashboard().querySelector('.analytics-channel-summary');
assert.ok(side.textContent.includes('API ist im Google-Projekt noch nicht aktiviert'));assert.ok(side.textContent.includes('Eine erneute Anmeldung behebt das nicht'));assert.ok(!side.textContent.includes('Tagesberichte können verzögert sein'));assert.equal(side.querySelector('button'),null);assert.equal(posts.length,0);
s.insights.channels[0].analytics={connected:true,periods:{},errors:{'28':'Bericht vorübergehend nicht verfügbar.'},error_codes:{'28':'request_failed'}};draw(s);assert.ok(dashboard().querySelector('.analytics-channel-summary').textContent.includes('letzte Berichtabruf ist fehlgeschlagen'));
""")

    def test_metric_switch_preserves_focus_and_does_not_change_api_scope(self):
        self.run_js(r"""
const s=state([video('a')]);draw(s,'#overview?channel=channel-a&range=7');
const button=dashboard().querySelectorAll('button').find(b=>b.dataset.insightsFocus==='metric-subscribers');button.focus();button.onclick();
assert.equal(document.activeElement.dataset.insightsFocus,'metric-subscribers');assert.equal(document.activeElement.getAttribute('aria-pressed'),'true');assert.equal(window.location.hash,'#overview?channel=channel-a&range=7');assert.equal(posts.length,0);
assert.equal(dashboard().querySelectorAll('.analytics-metric-value')[2].textContent,'—');assert.equal(dashboard().querySelector('svg'),null);
""")


if __name__ == '__main__':
    unittest.main()
