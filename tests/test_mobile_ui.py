"""Read-only mobile observer tests using synthetic DOM/data, never live accounts."""
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOM = r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let document;
class Element {
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this._text='';this.className='';this.parentElement=null;this.value='';this.disabled=false;this.hidden=false;this.events={};}
 set textContent(value){this._text=String(value??'');this.replaceChildren()}get textContent(){return this._text+this.children.map(c=>c.textContent).join('')}
 setAttribute(key,value){this.attributes[key]=String(value)}getAttribute(key){return this.attributes[key]??null}
 append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node)}}
 replaceChildren(...nodes){for(const child of this.children){if(child.contains(document?.activeElement))document.activeElement=document.body;child.parentElement=null}this.children=[];this.append(...nodes)}
 contains(node){return node===this||this.children.some(child=>child.contains(node))}
 matches(selector){if(selector.startsWith('#'))return this.id===selector.slice(1);if(selector.startsWith('.'))return this.className.split(' ').includes(selector.slice(1));if(selector.startsWith('[')){const [name,val]=selector.slice(1,-1).split('='),key=name.replace(/^data-/,'').replace(/-([a-z])/g,(_,x)=>x.toUpperCase());return val===undefined?this.dataset[key]!==undefined:String(this.dataset[key])===val.replace(/['"]/g,'')}return this.tagName===selector.toUpperCase()}
 querySelectorAll(selector){const result=[];for(const child of this.children){if(selector.split(',').some(s=>child.matches(s)))result.push(child);result.push(...child.querySelectorAll(selector))}return result}
 querySelector(selector){return this.querySelectorAll(selector)[0]||null}focus(){document.activeElement=this}addEventListener(key,fn){this.events[key]=fn}
}
document={body:new Element('body'),activeElement:null,hidden:true,events:{},createElement:tag=>new Element(tag),getElementById:id=>document.body.querySelector('#'+id),addEventListener(key,fn){this.events[key]=fn}};document.activeElement=document.body;
for(const id of ['refresh','connection','last-fetch','source-time','connection-error','channel-filter','streamer-filter','run-state','run-note','budget-label','budget-value','budget-progress','budget-note','next-slot','next-note','channel-views','channel-views-note','clip-views-label','clip-views','clip-views-note','notices','published-summary','published-list','more-videos','queue-summary','queue-list','more-queue']){const node=new Element(id.includes('filter')?'select':'div');node.id=id;document.body.append(node)}
const window={events:{},addEventListener(key,fn){this.events[key]=fn}},navigator={onLine:true},timers=new Map(),calls=[];let timerId=0,nowMs=1800000000000;
class TestDate extends Date {static now(){return nowMs}}
const context={document,window,navigator,URL,AbortController,Date:TestDate,setTimeout:(fn,delay)=>{const id=++timerId;timers.set(id,{fn,delay});return id},clearTimeout:id=>timers.delete(id),fetch:async(url,options)=>{calls.push({url,options});return {ok:true,headers:{get:()=> 'application/json'},json:async()=>fixture()}}};
vm.createContext(context);vm.runInContext(fs.readFileSync('clipmac/mobile.js','utf8'),context);
const run=code=>vm.runInContext(code,context),get=id=>document.getElementById(id),plain=value=>JSON.parse(JSON.stringify(value));
function upload(id='one',channel='A',source='p',views=100){return {id,title:'Clip '+id,channel_id:channel,channel_title:'Kanal '+channel,streamer_id:source,streamer:source==='p'?'Papaplatte':'ohnePixel',published_at:nowMs/1000-3600,youtube_url:'https://www.youtube.com/watch?v=abcdefghijk',thumbnail_url:'https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg',views,likes:views===null?null:0,observed_at:nowMs/1000-120,stale:false,visibility:'public'}}
function fixture(){return {version:1,available:true,stale:false,source_at:nowMs/1000,observed_at:nowMs/1000,active:true,budget:{limit:10,published:8,reserved:2,remaining:0},next_slot:{at:nowMs/1000+100,estimated:true},channels:[{id:'A',title:'Kanal A',active:true,stats:{views:99999,observed_at:nowMs/1000,stale:false},budget:{limit:10,published:8,reserved:2,remaining:0}},{id:'B',title:'Kanal B',active:false,stats:{views:null,observed_at:null,stale:true},budget:{limit:10,published:2,reserved:0,remaining:8}}],streamers:[{id:'p',title:'Papaplatte'},{id:'o',title:'ohnePixel'}],aggregates:[{channel_id:'A',streamer_id:'p',published:20,measured:19,views:5000,likes:30,stale:false},{channel_id:'A',streamer_id:'o',published:10,measured:10,views:2000,likes:0,stale:true},{channel_id:'B',streamer_id:'p',published:3,measured:0,views:null,likes:null,stale:true}],published:[upload(),upload('two','A','o',0),upload('third','B','p',null)],published_total:33,published_truncated:true,queue:[{id:'q',title:'Nächster Clip',channel_id:'A',channel_title:'Kanal A',streamer_id:'p',streamer:'Papaplatte',status:'ready',estimated_at:nowMs/1000+3600},{id:'bq',title:'Anderer Kanal',channel_id:'B',channel_title:'Kanal B',streamer_id:'p',streamer:'Papaplatte',status:'ready',estimated_at:nowMs/1000+100}],queue_truncated:false,notices:[]}}
function draw(data,initial=false){context.data=data;run('mobileSnapshot=data;mobileInitial='+initial+';mobileRender()')}
"""


class MobileHtmlTests(unittest.TestCase):
    def test_external_assets_no_inline_execution_or_mutating_controls(self):
        class Parser(HTMLParser):
            def handle_starttag(self, tag, attrs):
                values = dict(attrs)
                self.assert_safe(values)
                if tag == 'script':
                    self.scripts.append(values.get('src'))
                if tag == 'style':
                    self.styles += 1
            def assert_safe(self, attrs):
                self.unsafe.extend(key for key in attrs if key.startswith('on') or key == 'style')
        parser = Parser()
        parser.scripts, parser.styles, parser.unsafe = [], 0, []
        parser.feed((ROOT / 'clipmac/mobile.html').read_text())
        self.assertEqual(parser.scripts, ['/mobile.js'])
        self.assertEqual(parser.styles, 0)
        self.assertEqual(parser.unsafe, [])


@unittest.skipUnless(shutil.which('node'), 'Node.js required for synthetic mobile UI tests')
class MobileUiTests(unittest.TestCase):
    def run_js(self, checks):
        completed = subprocess.run(['node', '-e', DOM + '\n' + checks], cwd=ROOT,
                                   capture_output=True, text=True, timeout=20)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)

    def test_channel_totals_do_not_become_streamer_or_loaded_card_totals(self):
        self.run_js(r"""
const data=fixture();draw(data,true);assert.equal(get('channel-filter').value,'A');
assert.equal(get('channel-views').textContent,'99.999');assert.equal(get('clip-views').textContent,'7.000');
get('streamer-filter').value='p';get('streamer-filter').events.change();
assert.equal(get('channel-views').textContent,'99.999');assert.equal(get('clip-views').textContent,'5.000');
assert.equal(get('published-list').querySelectorAll('.video-card').length,1);
assert.ok(get('clip-views-note').textContent.includes('19 von 20'));
assert.ok(get('published-summary').textContent.includes('nicht vollständig'));
""")

    def test_missing_values_are_not_zero_and_real_zero_survives(self):
        self.run_js(r"""
for(const value of [null,undefined,'0',-1,NaN]){context.value=value;assert.equal(run('mobileNumber(value)'),'—')}
assert.equal(run('mobileNumber(0)'),'0');draw(fixture(),true);
get('channel-filter').value='B';get('channel-filter').events.change();
assert.equal(get('channel-views').textContent,'—');assert.equal(get('clip-views').textContent,'—');
assert.ok(get('published-list').textContent.includes('Aufrufmessung nicht verfügbar'));
get('channel-filter').value='A';get('channel-filter').events.change();get('streamer-filter').value='o';get('streamer-filter').events.change();
assert.equal(get('published-list').querySelector('.video-metrics').querySelector('strong').textContent,'0');
""")

    def test_budget_reservations_and_channel_specific_next_slot(self):
        self.run_js(r"""
const data=fixture();draw(data,true);
assert.equal(get('budget-value').textContent,'10 / 10');assert.equal(get('budget-progress').value,10);
assert.equal(get('next-slot').textContent,run('mobileTime(data.queue[0].estimated_at)'),'Global earliest slot belongs to a different channel');
get('channel-filter').value='B';get('channel-filter').events.change();
assert.equal(get('budget-value').textContent,'2 / 10');assert.ok(get('budget-label').textContent.includes('Kanal B'));
assert.equal(get('next-slot').textContent,run('mobileTime(data.queue[1].estimated_at)'));
data.channels[1].budget=null;draw(data);assert.equal(get('budget-value').textContent,'—');
""")

    def test_stale_snapshot_and_offline_never_present_automation_as_current(self):
        self.run_js(r"""
const data=fixture();data.source_at-=200;draw(data,true);
assert.equal(get('connection').textContent,'Mac-Stand veraltet');assert.equal(get('run-state').textContent,'Zuletzt aktiv');
data.source_at=nowMs/1000;draw(data);assert.equal(get('run-state').textContent,'Aktiv');
navigator.onLine=false;window.events.offline();assert.equal(get('run-state').textContent,'Zuletzt aktiv');
assert.equal(get('connection-error').hidden,false);assert.ok(get('connection-error').textContent.includes('offline'));
assert.equal(get('clip-views').textContent,'7.000');
""")

    def test_private_and_unknown_visibility_do_not_claim_publication(self):
        self.run_js(r"""
const data=fixture();data.published[0].visibility='not_public';data.published[1].visibility='unknown';draw(data,true);
const cards=get('published-list').querySelectorAll('.video-card');
assert.ok(cards[0].textContent.includes('Nicht öffentlich'));assert.ok(cards[0].textContent.includes('Hochgeladen'));
assert.ok(cards[1].textContent.includes('Sichtbarkeit nicht geprüft'));
""")

    def test_unsafe_images_links_and_untrusted_titles_remain_safe(self):
        self.run_js(r"""
for(const value of ['javascript:evil','http://i.ytimg.com/x','https://evil.test/image.jpg','https://user:pass@i.ytimg.com/x']){context.value=value;assert.equal(run('mobileThumbnail(value)'),null)}
for(const value of ['javascript:evil','https://youtube.com.evil.test/watch?v=abcdefghijk','https://www.youtube.com/watch?v=bad']){context.value=value;assert.equal(run('mobileYoutube(value)'),null)}
const data=fixture();data.published=[upload()];data.published[0].youtube_url='javascript:evil';data.published[0].thumbnail_url='https://evil.test/a.jpg';data.published[0].title='<img src=x onerror=alert(1)>';draw(data,true);
assert.equal(get('published-list').querySelector('img'),null);assert.equal(get('published-list').querySelector('a'),null);assert.ok(get('published-list').textContent.includes('<img src=x onerror=alert(1)>'));
""")

    def test_poll_only_when_visible_get_only_and_no_duplicate_request(self):
        self.run_js(r"""
(async()=>{
assert.equal(calls.length,0);await run('mobileFetch()');assert.equal(calls.length,0);
document.hidden=false;await run('mobileFetch()');
assert.equal(calls.length,1);assert.equal(calls[0].url,'/api/mobile');assert.equal(calls[0].options.method,'GET');
assert.ok([...timers.values()].some(timer=>timer.delay===20000));
document.hidden=true;document.events.visibilitychange();assert.equal([...timers.values()].filter(timer=>timer.delay===20000).length,0);
let release;context.fetch=async(url,options)=>{calls.push({url,options});await new Promise(resolve=>release=resolve);return {ok:true,headers:{get:()=> 'application/json'},json:async()=>fixture()}};
document.hidden=false;const pending=run('mobileFetch()');await run('mobileFetch()');assert.equal(calls.length,2);release();await pending;
})().catch(error=>{console.error(error);process.exitCode=1});
""")

    def test_api_failure_keeps_last_data_with_explicit_error_and_old_timestamp(self):
        self.run_js(r"""
(async()=>{
document.hidden=false;await run('mobileFetch()');const before=get('last-fetch').textContent;
nowMs+=60000;context.fetch=async()=>({ok:false,headers:{get:()=> 'application/json'},json:async()=>({available:false,error:{message:'Mac nicht erreichbar'}})});
await run('mobileFetch()');assert.equal(get('clip-views').textContent,'7.000');assert.equal(get('run-state').textContent,'Zuletzt aktiv');assert.equal(get('last-fetch').textContent,before);assert.equal(get('connection-error').textContent,'Mac nicht erreichbar');
context.fetch=async()=>({ok:true,headers:{get:()=> 'text/html'},json:async()=>{throw Error('must not parse')}});
await run('mobileFetch()');assert.ok(get('connection-error').textContent.includes('geschützte Ansicht'));
})().catch(error=>{console.error(error);process.exitCode=1});
""")

    def test_stable_poll_preserves_links_and_pagination_filters_reset(self):
        self.run_js(r"""
const data=fixture();data.published=Array.from({length:15},(_,index)=>upload(String(index)));draw(data,true);
assert.equal(get('published-list').querySelectorAll('.video-card').length,8);
const link=get('published-list').querySelector('a');link.focus();data.source_at+=1;draw(data);assert.equal(get('published-list').querySelector('a'),link);assert.equal(document.activeElement,link);
get('more-videos').events.click();assert.equal(get('published-list').querySelectorAll('.video-card').length,15);
get('streamer-filter').value='o';get('streamer-filter').events.change();assert.ok(get('published-list').querySelector('.empty'));
get('streamer-filter').value='';get('streamer-filter').events.change();assert.equal(get('published-list').querySelectorAll('.video-card').length,8);
""")
