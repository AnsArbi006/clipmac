"""Synthetic browser regressions for the CM-020 library; no server or account access."""
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOM = r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let document;
class Element {
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this._text='';this.className='';this.parentElement=null;this.value='';this.open=false;this.disabled=false;this.hidden=false;this.events={};this.classList={add:(name)=>{this.className+=' '+name},remove:(name)=>{this.className=this.className.split(' ').filter(x=>x!==name).join('')},contains:(name)=>this.className.split(' ').includes(name)}}
 set textContent(value){this._text=String(value??'');this.replaceChildren()} get textContent(){return this._text+this.children.map(c=>c.textContent).join('')}
 set innerHTML(value){this._html=value;this.replaceChildren()} get innerHTML(){return this._html||''}
 setAttribute(key,value){this.attributes[key]=String(value);if(key==='class')this.className=String(value)}
 getAttribute(key){return this.attributes[key]??null} removeAttribute(key){delete this.attributes[key];delete this[key]}
 append(...nodes){for(const node of nodes)this.insertBefore(node,null)}
 insertBefore(node,reference){if(node.parentElement)node.remove();const index=reference?this.children.indexOf(reference):this.children.length;this.children.splice(index,0,node);node.parentElement=this;return node}
 remove(){if(!this.parentElement)return;if(this.contains(document.activeElement))document.activeElement=document.body;this.parentElement.children=this.parentElement.children.filter(n=>n!==this);this.parentElement=null}
 replaceChildren(...nodes){for(const child of [...this.children])child.remove();this.append(...nodes)}
 replaceWith(node){const parent=this.parentElement,index=parent.children.indexOf(this);this.remove();parent.insertBefore(node,parent.children[index]||null)}
 contains(node){return node===this||this.children.some(child=>child.contains(node))}
 get lastChild(){return this.children.at(-1)}
 matches(selector){
  if(selector.endsWith(':disabled'))return this.disabled&&this.matches(selector.slice(0,-9));
  if(selector.startsWith('#'))return this.id===selector.slice(1);
  if(selector.startsWith('.'))return this.className.split(' ').includes(selector.slice(1));
  if(selector.startsWith('[')){const parts=selector.slice(1,-1).split('=');const key=parts[0],value=key.startsWith('data-')?this.dataset[key.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]:this.attributes[key];return parts.length===1?value!==undefined:String(value)===parts[1].replace(/^['"]|['"]$/g,'')}
  return this.tagName===selector.toUpperCase();
 }
 querySelectorAll(selector){const result=[],parts=selector.split(',');for(const child of this.children){if(parts.some(part=>child.matches(part)))result.push(child);result.push(...child.querySelectorAll(selector))}return result}
 querySelector(selector){return this.querySelectorAll(selector)[0]||null}
 closest(selector){return this.matches(selector)?this:this.parentElement?.closest(selector)||null}
 focus(){document.activeElement=this} addEventListener(name,fn){this.events[name]=fn}
 showModal(){this.open=true} close(){this.open=false;this.events.close?.()}
 pause(){} load(){}
}
document={body:new Element('body'),activeElement:null,createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),querySelectorAll:selector=>document.body.querySelectorAll(selector),querySelector:selector=>document.body.querySelector(selector)};
document.activeElement=document.body;
const nodes=new Map();
for(const id of ['clip-search','creator-filter','clip-sort','load-more','open-settings','settings-dialog','close-settings','preview-close','preview-dialog','preview-video','preview-report','preview-review','preview-title','library-count','library-subtitle','visible-count','jobs']){const node=new Element(id.includes('dialog')?'dialog':'div');node.id=id;nodes.set(id,node);document.body.append(node)}
for(const id of ['preview-review','preview-title','preview-video','preview-close','preview-report'])nodes.get('preview-dialog').append(nodes.get(id));
for(const filter of ['all','unrated','ready','working','published','problems']){const button=new Element('button');button.dataset.filter=filter;document.body.append(button)}
const context={document,URL,Option:function(text,value){const option=new Element('option');option.textContent=text;option.value=value;return option},$:(id)=>nodes.get(id),el:(tag,text,cls)=>{const node=new Element(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node},previousJobsKey:'',labels:{ready:'Bereit',queued:'In Warteschlange',published:'Veröffentlicht',policy_blocked:'Durch Inhaltsfilter gesperrt'},post:async()=>{},show:()=>{},openReport:()=>{},renderReports:(row,job,reports)=>{for(const report of reports.filter(r=>r.clip_id===job.id)){const detail=new Element('details'),summary=new Element('summary');summary.textContent=report.note;detail.append(summary);row.append(detail)}},token:'synthetic',fetch:async()=>({ok:true,json:async()=>({})}),refresh:async()=>{},Date};
vm.createContext(context);
vm.runInContext(fs.readFileSync('clipmac/learning-ui.js','utf8'),context);
vm.runInContext(fs.readFileSync('clipmac/gallery.js','utf8'),context);
function job(id,status='ready',extras={}){return {id,status,created:1,clip:{title:'Clip '+id,broadcaster_name:'Papaplatte',streamer_login:'papaplatte',view_count:42,duration:31,thumbnail_url:'https://clips-media-assets2.twitch.tv/synthetic.jpg',url:'https://clips.twitch.tv/'+id},result:{file:'/synthetic/final.mp4'},...extras}}
function state(jobs){return {jobs,reports:[],learning:{ratings:[],performance:{}},settings:{streamers:['papaplatte','ohnepixel']}}}
function run(source){return vm.runInContext(source,context)}
function draw(value){context.testState=value;run('renderGallery(testState)')}
function card(id){return nodes.get('jobs').children.find(node=>node.dataset.clipId===id)}
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js required for synthetic gallery tests')
class GalleryReworkTests(unittest.TestCase):
    def run_js(self, checks):
        completed = subprocess.run(['node', '-e', DOM + '\n' + checks], cwd=ROOT,
                                   capture_output=True, text=True, timeout=20)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)

    def test_working_and_problem_filters_and_precise_status(self):
        self.run_js(r"""
const s=state(['queued','downloading','editing','uploading','ready','published','policy_blocked','failed','upload_unknown','skipped'].map(status=>job(status,status)));
draw(s);run("galleryFilter='working';invalidateGallery()");
assert.deepEqual(nodes.get('jobs').children.map(n=>n.dataset.clipId),['queued','downloading','editing','uploading']);
run("galleryFilter='problems';invalidateGallery()");assert.deepEqual(nodes.get('jobs').children.map(n=>n.dataset.clipId),['policy_blocked','failed','upload_unknown']);
assert.equal(card('policy_blocked').querySelector('.thumbnail-status').textContent,'Prüfung erforderlich');
run("galleryFilter='all';invalidateGallery()");assert.ok(card('skipped'),'All remains a complete inventory');
nodes.get('clip-search').value='PAPAPLATTE';nodes.get('clip-search').oninput();assert.equal(nodes.get('jobs').children.length,10);
""")

    def test_thumbnail_and_source_safety_with_explicit_demo_label(self):
        self.run_js(r"""
for(const value of ['javascript:alert(1)','data:image/svg+xml,test','http://example.test/a','/video/a','//example.test/a','https://user:secret@example.test/a']){context.value=value;assert.equal(run('galleryThumbnailUrl(value)'),null)}
assert.equal(run("galleryThumbnailUrl('/dev-thumbnail.svg')"),null);
assert.equal(run("galleryThumbnailUrl('/dev-thumbnail.svg',true)"),'/dev-thumbnail.svg');
assert.equal(run("gallerySourceUrl('https://twitch.tv.evil.test/clip')"),null);
const unsafe=job('unsafe');unsafe.result={};unsafe.clip.url='javascript:alert(1)';unsafe.clip.thumbnail_url='javascript:alert(2)';draw(state([unsafe]));
assert.equal(card('unsafe').querySelector('.video-thumbnail').tagName,'DIV');assert.equal(card('unsafe').querySelector('img'),null);
const demo=job('demo');demo.clip.thumbnail_url='/dev-thumbnail.svg';const s=state([demo]);s.development=true;draw(s);
assert.equal(card('demo').querySelector('img').src,'/dev-thumbnail.svg');assert.equal(card('demo').querySelector('.thumbnail-source').textContent,'Synthetische Demo');
""")

    def test_poll_retains_unchanged_card_and_focus_and_open_details(self):
        self.run_js(r"""
const s=state([job('a'),job('b')]);s.jobs[0].error='A useful diagnostic';s.jobs[1].clip.view_count=99;draw(s);
let a=card('a'),rating=a.querySelectorAll('[data-value]')[0],details=a.querySelector('details');details.open=true;rating.focus();
const poll=structuredClone(s);poll.learning.ratings.push({clip_id:'b',current_revision:true,value:'good'});draw(poll);
assert.equal(card('a'),a);assert.equal(document.activeElement,rating);assert.equal(details.open,true);
poll.jobs[0].error='Updated diagnostic';draw(poll);
assert.notEqual(card('a'),a);assert.equal(document.activeElement.dataset.value,'good');assert.equal(card('a').querySelector('details').open,true);
const b=card('b'),bButton=b.querySelectorAll('[data-value]')[0];bButton.focus();run("galleryControls.sort='views';invalidateGallery()");
assert.equal(nodes.get('jobs').children[0],b);assert.equal(document.activeElement,bButton,'Reordering a focused existing card must keep focus');
""")

    def test_preview_polling_does_not_replace_controls_or_reset_video(self):
        self.run_js(r"""
const s=state([job('a'),job('b')]);draw(s);run('openPreview(testState.jobs[0])');
const review=nodes.get('preview-review'),button=review.querySelectorAll('[data-value]')[0];button.focus();
const source=nodes.get('preview-video').src;const poll=structuredClone(s);poll.jobs[1].status='published';draw(poll);
assert.equal(review.querySelectorAll('[data-value]')[0],button);assert.equal(document.activeElement,button);assert.equal(nodes.get('preview-video').src,source);assert.equal(nodes.get('preview-dialog').open,true);
""")

    def test_rating_refresh_keeps_focus_inside_open_preview(self):
        self.run_js(r"""
(async()=>{
const s=state([job('a')]);draw(s);run('openPreview(testState.jobs[0])');
const review=nodes.get('preview-review').querySelector('.review-card');context.testReview=review;
context.refresh=async()=>{const next=structuredClone(s);next.learning.ratings=[{clip_id:'a',current_revision:true,value:'good'}];draw(next)};
await run("rateVideo(testState.jobs[0],'good',testReview)");
assert.ok(nodes.get('preview-dialog').contains(document.activeElement));assert.equal(document.activeElement.dataset.value,'good');assert.equal(document.activeElement.disabled,false);
})().catch(error=>{console.error(error);process.exitCode=1});
""")

    def test_load_more_search_and_removed_creator_selection(self):
        self.run_js(r"""
const s=state(Array.from({length:30},(_,index)=>job(String(index),index===29?'editing':'ready',{created:index})));draw(s);
assert.equal(nodes.get('jobs').children.length,24);assert.equal(nodes.get('load-more').hidden,false);
nodes.get('load-more').onclick();assert.equal(nodes.get('jobs').children.length,30);assert.equal(nodes.get('load-more').hidden,true);
nodes.get('creator-filter').value='Papaplatte';nodes.get('creator-filter').onchange();
const replacement=job('new');replacement.clip.broadcaster_name='ohnePixel';draw(state([replacement]));
assert.equal(nodes.get('creator-filter').value,'');assert.ok(card('new'));
nodes.get('clip-search').value='not matching';nodes.get('clip-search').oninput();assert.ok(nodes.get('jobs').querySelector('.gallery-empty'));
""")
