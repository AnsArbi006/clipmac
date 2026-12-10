/* CM-023: standalone observer. This script issues GET /api/mobile only. */
'use strict';
const MOBILE_POLL_MS=20000, MOBILE_TIMEOUT_MS=12000, MOBILE_STALE_SECONDS=90;
let mobileSnapshot=null,mobileFetchedAt=null,mobileFailure='',mobileInFlight=false,mobileTimer=null,mobileController=null,mobileAbortReason='',mobileInitial=true;
const mobileFilters={channel:'',streamer:''},mobileLimits={videos:8,queue:6},mobileKeys=new Map();
const mobileStatuses={queued:'Geplant',downloading:'Wird geladen',editing:'Wird geschnitten',ready:'Schnitt fertig',uploading:'Wird hochgeladen',failed:'Prüfung erforderlich',policy_blocked:'Prüfung erforderlich',upload_unknown:'Upload wird geprüft'};
const mobileGet=id=>document.getElementById(id);
function mobileNode(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node}
function mobileValue(value){return typeof value==='number'&&Number.isFinite(value)&&value>=0?value:null}
function mobileNumber(value){const number=mobileValue(value);return number===null?'—':number.toLocaleString('de-DE')}
function mobileSum(values){const known=values.map(mobileValue).filter(value=>value!==null);return known.length?known.reduce((sum,value)=>sum+value,0):null}
function mobileTime(value){return mobileValue(value)!==null&&value>0?new Date(value*1000).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'short',timeZone:'Europe/Berlin'}):'Nicht erfasst'}
function mobileYoutube(value){try{const url=new URL(value);if(url.protocol!=='https:'||url.username||url.password)return null;const id=url.hostname==='youtu.be'?url.pathname.slice(1):['www.youtube.com','youtube.com'].includes(url.hostname)&&url.pathname==='/watch'?url.searchParams.get('v'):null;return /^[A-Za-z0-9_-]{11}$/.test(id||'')?'https://www.youtube.com/watch?v='+id:null}catch{return null}}
function mobileThumbnail(value){try{const url=new URL(value);return url.protocol==='https:'&&url.hostname==='i.ytimg.com'&&!url.username&&!url.password?url.href:null}catch{return null}}
function mobileModel(data,filters=mobileFilters){
  const channels=Array.isArray(data.channels)?data.channels:[],streamers=Array.isArray(data.streamers)?data.streamers:[];
  const matches=row=>(!filters.channel||row.channel_id===filters.channel)&&(!filters.streamer||row.streamer_id===filters.streamer);
  const videos=(data.published||[]).filter(matches).sort((a,b)=>(b.published_at||0)-(a.published_at||0));
  const queue=(data.queue||[]).filter(matches).sort((a,b)=>(mobileValue(a.estimated_at)??Infinity)-(mobileValue(b.estimated_at)??Infinity));
  const aggregates=(data.aggregates||[]).filter(matches),selectedChannels=channels.filter(channel=>!filters.channel||channel.id===filters.channel);
  const source=streamers.find(streamer=>streamer.id===filters.streamer);
  return {channels,streamers,selectedChannels,videos,queue,aggregates,source,clipViews:mobileSum(aggregates.map(row=>row.views)),
    published:mobileSum(aggregates.map(row=>row.published)),measured:mobileSum(aggregates.map(row=>row.measured)),
    channelViews:mobileSum(selectedChannels.map(channel=>channel.stats?.views)),channelMeasured:selectedChannels.filter(channel=>mobileValue(channel.stats?.views)!==null).length,
    metricsStale:aggregates.some(row=>row.stale),channelStale:selectedChannels.some(channel=>channel.stats?.stale)};
}
function mobileIsStale(data,now=Date.now()/1000){return Boolean(mobileFailure||!data||data.stale||data.available===false||mobileValue(data.source_at)===null||now-data.source_at>MOBILE_STALE_SECONDS)}
function mobileOptions(id,items,empty,value){const select=mobileGet(id),key=JSON.stringify(items.map(item=>[item.id,item.title]));if(select.dataset.options!==key){select.replaceChildren();const first=mobileNode('option',empty);first.value='';select.append(first);for(const item of items){if(!item.id)continue;const option=mobileNode('option',item.title||item.id);option.value=item.id;select.append(option)}select.dataset.options=key}select.value=value}
function mobileReplace(id,key,build){const root=mobileGet(id);if(mobileKeys.get(id)===key)return;const active=document.activeElement,focus=root.contains(active)?active.dataset.mobileFocus:null;root.replaceChildren(...build());mobileKeys.set(id,key);if(focus)[...root.querySelectorAll('[data-mobile-focus]')].find(node=>node.dataset.mobileFocus===focus)?.focus({preventScroll:true})}
function mobileLink(text,url,cls,key){const link=mobileNode('a',text,cls);link.href=url;link.target='_blank';link.rel='noopener noreferrer';if(key)link.dataset.mobileFocus=key;return link}
function mobileVideoCard(video){
  const article=mobileNode('article',undefined,'video-card'),url=mobileYoutube(video.youtube_url),image=mobileThumbnail(video.thumbnail_url);
  const thumb=url?mobileLink(undefined,url,'video-thumbnail','thumb-'+video.id):mobileNode('div',undefined,'video-thumbnail');
  if(url)thumb.setAttribute('aria-label','Auf YouTube ansehen: '+(video.title||'Video'));
  thumb.append(mobileNode('span','YouTube-Vorschau','video-placeholder'));
  if(image){const img=mobileNode('img');img.src=image;img.alt='';img.loading='lazy';img.decoding='async';img.width=640;img.height=360;img.onerror=()=>{img.hidden=true};thumb.append(img)}
  thumb.append(mobileNode('span',url?'YouTube ↗':'Kein bestätigter Link','thumbnail-label'));article.append(thumb);
  const body=mobileNode('div',undefined,'video-body'),source=mobileNode('div',undefined,'video-source');source.append(mobileNode('span',video.streamer||'Unbekannte Quelle'),mobileNode('span','·'),mobileNode('span',video.channel_title||'YouTube-Kanal'));body.append(source);
  const heading=mobileNode('h3');heading.append(url?mobileLink(video.title||'Video ohne Titel',url,'video-title','title-'+video.id):mobileNode('span',video.title||'Video ohne Titel','video-title'));body.append(heading,mobileNode('p',(video.visibility==='public'?'Veröffentlicht ':'Hochgeladen ')+mobileTime(video.published_at),'video-date'));
  if(video.visibility!=='public')body.append(mobileNode('p',video.visibility==='not_public'?'Nicht öffentlich':'Sichtbarkeit nicht geprüft','video-freshness'));
  const metrics=mobileNode('div',undefined,'video-metrics'),views=mobileNode('div');views.append(mobileNode('strong',mobileNumber(video.views)),mobileNode('span',' Aufrufe'));metrics.append(views,mobileNode('span',mobileNumber(video.likes)+' Likes'));body.append(metrics);
  const freshness=mobileNode('p',mobileValue(video.views)===null?'Aufrufmessung nicht verfügbar.':(video.stale?'Veralteter Messwert · ':'Stand ')+mobileTime(video.observed_at),'video-freshness');freshness.dataset.stale=String(Boolean(video.stale));body.append(freshness);article.append(body);return article;
}
function mobileQueueItem(video,index){const item=mobileNode('li',undefined,'queue-item'),body=mobileNode('div');item.append(mobileNode('span',String(index+1),'queue-number'));body.append(mobileNode('h3',video.title||'Clip ohne Titel'),mobileNode('p',(video.streamer||'Unbekannte Quelle')+' · '+(video.channel_title||'YouTube-Kanal')),mobileNode('span',mobileStatuses[video.status]||'Status wird geprüft','queue-status'),mobileNode('span',video.estimated_at?'Geschätzt '+mobileTime(video.estimated_at):'Noch keine Zeitschätzung','queue-time'));item.append(body);return item}
function mobileRender(){
  const data=mobileSnapshot,now=Date.now()/1000,offline=navigator.onLine===false,stale=mobileIsStale(data,now)||offline;
  const connection=mobileGet('connection');connection.dataset.state=offline||mobileFailure?'offline':!data?'loading':stale?'stale':'fresh';
  connection.textContent=offline?'Offline · letzter Stand':mobileFailure?'Verbindung unterbrochen':!data?'Wird verbunden …':stale?'Mac-Stand veraltet':'Mac erreichbar';
  mobileGet('last-fetch').textContent=mobileFetchedAt?'Letzter Abruf: '+mobileTime(mobileFetchedAt):'Noch kein erfolgreicher Abruf';
  mobileGet('source-time').textContent='Mac-Stand: '+mobileTime(data?.source_at);
  const error=mobileGet('connection-error');error.hidden=!mobileFailure&&!offline;error.textContent=offline?'Dein Gerät ist offline. Angezeigte Daten stammen vom letzten erfolgreichen Abruf.':mobileFailure;
  mobileGet('refresh').disabled=mobileInFlight;mobileGet('refresh').textContent=mobileInFlight?'Wird geladen …':'Aktualisieren';
  if(!data){if(mobileFailure||offline){mobileGet('published-list').textContent='Noch keine Daten verfügbar. Versuche die Ansicht später erneut zu aktualisieren.';mobileGet('published-list').setAttribute('aria-busy','false');mobileGet('queue-list').textContent='Warteschlange momentan nicht erreichbar.';mobileGet('queue-list').setAttribute('aria-busy','false')}return}
  if(mobileInitial){mobileFilters.channel=data.channels?.find(channel=>channel.active)?.id||'';mobileInitial=false}
  if(mobileFilters.channel&&!data.channels?.some(channel=>channel.id===mobileFilters.channel))mobileFilters.channel='';
  if(mobileFilters.streamer&&!data.streamers?.some(streamer=>streamer.id===mobileFilters.streamer))mobileFilters.streamer='';
  const model=mobileModel(data);mobileOptions('channel-filter',model.channels,'Alle Kanäle',mobileFilters.channel);mobileOptions('streamer-filter',model.streamers,'Alle Quellen',mobileFilters.streamer);
  mobileGet('run-state').textContent=data.active===true?(stale?'Zuletzt aktiv':'Aktiv'):data.active===false?(stale?'Zuletzt pausiert':'Pausiert'):'Unbekannt';
  mobileGet('run-note').textContent=stale?'Kein aktueller Betriebsnachweis. Der letzte gespeicherte Stand wird angezeigt.':data.active?(data.known_error?'Die Automatik ist eingeschaltet. Beachte die Hinweise vom Mac.':'Die Automatik ist auf deinem Mac eingeschaltet.'):data.active===false?'Die Automatik ist auf dem Mac pausiert.':'Der Betriebsstatus ist momentan nicht verifizierbar.';
  const activeChannel=model.channels.find(channel=>channel.active),selected=mobileFilters.channel?model.channels.find(channel=>channel.id===mobileFilters.channel):null;
  const budget=selected?.budget||((!selected||selected.id===activeChannel?.id)?data.budget:null),budgetChannel=selected||activeChannel;
  mobileGet('budget-label').textContent='Tageslimit'+(budgetChannel?.title?' · '+budgetChannel.title:'');
  const published=mobileValue(budget?.published),reserved=mobileValue(budget?.reserved),limit=mobileValue(budget?.limit),used=published===null||reserved===null?null:published+reserved;
  mobileGet('budget-value').textContent=used===null||limit===null?'—':mobileNumber(used)+' / '+mobileNumber(limit);
  const progress=mobileGet('budget-progress');progress.hidden=used===null||limit===null||limit===0;progress.max=limit||1;progress.value=Math.min(used||0,limit||1);
  mobileGet('budget-note').textContent=budget?`${mobileNumber(published)} veröffentlicht · ${mobileNumber(reserved)} reserviert · ${mobileNumber(budget.remaining)} frei. Kalendertag in Berlin${stale?' · letzter Stand':''}.`:'Für diesen Kanal liegt noch kein Tagesbudget vor.';
  const slot=selected?selected.next_slot:data.next_slot,queueSlot=model.queue.find(video=>mobileValue(video.estimated_at)!==null)?.estimated_at;
  const slotAt=mobileFilters.streamer?queueSlot:slot?.at??queueSlot;
  mobileGet('next-slot').textContent=slotAt?mobileTime(slotAt):'Noch kein Termin';
  mobileGet('next-note').textContent=(stale?'Letzte gespeicherte Schätzung. ':'Schätzung. ')+(selected?'Für '+selected.title+'. ':'')+'Abhängig vom laufenden Mac und geeigneten Clips.';
  mobileGet('channel-views').textContent=mobileNumber(model.channelViews);
  mobileGet('channel-views-note').textContent=`Seit Kanalstart · ${model.channelMeasured} von ${model.selectedChannels.length} Kanälen gemessen. Enthält auch Videos außerhalb von ClipMac; der Quellenfilter gilt hier nicht.${model.channelStale?' Messwerte teilweise veraltet.':''}`;
  mobileGet('clip-views-label').textContent=model.source?'Erfasste Clips von '+model.source.title:'Erfasste Clip-Aufrufe';mobileGet('clip-views').textContent=mobileNumber(model.clipViews);
  mobileGet('clip-views-note').textContent=`${mobileNumber(model.measured)} von ${mobileNumber(model.published)} bekannten Videos gemessen. Gesamtzähler für Kanal und Quelle dieser Auswahl, nicht nur die angezeigten Karten.${model.metricsStale?' Messwerte teilweise veraltet.':''}`;
  mobileReplace('notices',JSON.stringify(data.notices||[]),()=>(data.notices||[]).length?[mobileNode('p','Hinweise vom Mac · alle Kanäle','notices-heading'),...[...(data.notices||[])].slice(0,5).map(notice=>mobileNode('p',notice.message||'Bitte das lokale Studio prüfen.','notice'))]:[]);
  const shown=model.videos.slice(0,mobileLimits.videos);
  mobileGet('published-summary').textContent=`${model.videos.length} Videos in dieser Auswahl${data.published_truncated?' · Ältere Videos sind nicht vollständig in dieser Liste enthalten.':''}`;
  mobileReplace('published-list',JSON.stringify([shown,mobileFilters]),()=>shown.length?shown.map(mobileVideoCard):[mobileNode('p','Keine Veröffentlichungen in dieser Auswahl. Ändere Kanal oder Quelle.','empty')]);
  mobileGet('published-list').setAttribute('aria-busy','false');mobileGet('more-videos').hidden=model.videos.length<=mobileLimits.videos;
  const planned=model.queue.slice(0,mobileLimits.queue);mobileGet('queue-summary').textContent=model.queue.length+' Clips in deiner Auswahl'+(data.queue_truncated?' · Liste gekürzt':'');
  mobileReplace('queue-list',JSON.stringify([planned,mobileFilters]),()=>planned.length?planned.map(mobileQueueItem):[mobileNode('li','Keine geplanten Clips in dieser Auswahl.','empty')]);
  mobileGet('queue-list').setAttribute('aria-busy','false');mobileGet('more-queue').hidden=model.queue.length<=mobileLimits.queue;
}
function mobileSchedule(){if(mobileTimer!==null)clearTimeout(mobileTimer);mobileTimer=null;if(!document.hidden&&navigator.onLine!==false)mobileTimer=setTimeout(()=>{mobileTimer=null;mobileFetch()},MOBILE_POLL_MS)}
async function mobileFetch(){
  if(mobileInFlight||document.hidden)return;
  if(navigator.onLine===false){mobileRender();mobileSchedule();return}
  mobileInFlight=true;mobileAbortReason='';mobileController=new AbortController();const timeout=setTimeout(()=>{mobileAbortReason='timeout';mobileController?.abort()},MOBILE_TIMEOUT_MS);mobileRender();
  try{const response=await fetch('/api/mobile',{method:'GET',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:mobileController.signal});
    if(!response.headers.get('content-type')?.includes('application/json'))throw Error('Die geschützte Ansicht ist nicht erreichbar. Öffne diese Seite erneut und prüfe deinen Zugang.');
    const data=await response.json();if(!response.ok||data.available===false)throw Error(data.error?.message||'Der Mac ist momentan nicht erreichbar. Angezeigt bleibt der letzte erfolgreiche Stand.');
    if(data.version!==1||!Array.isArray(data.channels)||!Array.isArray(data.published)||!Array.isArray(data.queue))throw Error('Der Mac hat keine lesbaren Statusdaten geliefert.');
    mobileSnapshot=data;mobileFetchedAt=Date.now()/1000;mobileFailure='';
  }catch(error){if(!document.hidden&&mobileAbortReason!=='hidden')mobileFailure=error.name==='AbortError'&&mobileAbortReason==='timeout'?'Der Abruf hat zu lange gedauert. Der letzte Stand bleibt sichtbar.':error.message||'Die Verbindung zum Mac ist unterbrochen.'}
  finally{clearTimeout(timeout);mobileInFlight=false;mobileController=null;mobileRender();mobileSchedule()}
}
for(const [id,key] of [['channel-filter','channel'],['streamer-filter','streamer']])mobileGet(id).addEventListener('change',()=>{mobileFilters[key]=mobileGet(id).value;mobileLimits.videos=8;mobileLimits.queue=6;mobileRender()});
mobileGet('refresh').addEventListener('click',()=>mobileFetch());
mobileGet('more-videos').addEventListener('click',()=>{mobileLimits.videos+=8;mobileRender()});
mobileGet('more-queue').addEventListener('click',()=>{mobileLimits.queue+=6;mobileRender()});
document.addEventListener('visibilitychange',()=>{if(document.hidden){if(mobileTimer!==null)clearTimeout(mobileTimer);mobileTimer=null;mobileAbortReason='hidden';mobileController?.abort()}else mobileFetch()});
window.addEventListener('offline',()=>{mobileAbortReason='offline';mobileFailure='Die Verbindung wurde unterbrochen. Der letzte Stand bleibt sichtbar, bis ein neuer Abruf gelingt.';mobileController?.abort();mobileRender();mobileSchedule()});window.addEventListener('online',()=>{if(!document.hidden)mobileFetch()});
mobileFetch();
