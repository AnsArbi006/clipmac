/* CM-021: read-only performance exploration. Only explicit buttons request refresh/OAuth. */
let insightsLastState = null;
const insightsControls = {channel:'', source:'', range:'28', mode:'current', metric:'views', comparison:'median', videoStatus:'all', videoSort:'views', query:'', limit:24};
const insightsRenderKeys = new Map();
const insightsAction = {busy:false, text:'', error:false};
let insightsMethodOpen = false;
let insightsDashboardDetailsOpen = false;
let insightsChartDataOpen = false;
const insightsChartMetrics = {
 views:{key:'views',label:'Aufrufe',unit:'Aufrufe',decimals:0,scale:1},
 watch_time:{key:'estimatedMinutesWatched',label:'Wiedergabezeit (Std.)',unit:'Stunden',decimals:1,scale:1/60},
 subscribers:{key:'subscribersGained',label:'Gewonnene Abos',unit:'gewonnene Abos',decimals:0,scale:1},
 likes:{key:'likes',label:'Likes',unit:'Likes',decimals:0,scale:1}
};
const insightsRanges = {'7':'Letzte 7 Tage', '28':'Letzte 28 Tage', '90':'Letzte 90 Tage', all:'Gesamter Bestand'};
const insightsStatuses = {queued:'In Warteschlange',downloading:'Download',editing:'Wird geschnitten',ready:'Schnitt fertig',uploading:'Wird hochgeladen',published:'Veröffentlicht',uploaded_private:'Hochgeladen · Sichtbarkeit prüfen',failed:'Fehlgeschlagen',policy_blocked:'Prüfung erforderlich',upload_unknown:'Upload unklar',skipped:'Übersprungen'};
function insightsNode(tag, text, cls) { const node=document.createElement(tag); if(text!==undefined)node.textContent=String(text); if(cls)node.className=cls; return node; }
function insightsValue(value) { return typeof value==='number' && Number.isFinite(value) && value>=0 ? value : null; }
function insightsNumber(value, decimals=0) { const n=insightsValue(value); return n===null?'—':n.toLocaleString('de-DE',{maximumFractionDigits:decimals}); }
function insightsSum(values) { const known=values.map(insightsValue).filter(v=>v!==null); return known.length?known.reduce((a,b)=>a+b,0):null; }
function insightsMedian(values) { const known=values.map(insightsValue).filter(v=>v!==null).sort((a,b)=>a-b),mid=Math.floor(known.length/2); return known.length?(known.length%2?known[mid]:(known[mid-1]+known[mid])/2):null; }
function insightsTime(value) { return insightsValue(value)!==null&&value>0?new Date(value*1000).toLocaleString('de-DE',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Berlin'}):'Nicht erfasst'; }
function insightsSource(video) { return video.streamer_login || (video.source_kind==='manual_import'?'__imports__':'__unknown__'); }
function insightsPublished(video) { return ['published','uploaded_private'].includes(video.status)&&(Boolean(video.youtube_id)||(insightsValue(video.published_at)!==null&&video.published_at>0)); }
function insightsMetric(video, key, controls) {
 const source=controls.mode==='analytics'?video.analytics?.[controls.range]:video.stats;
 if(controls.mode!=='analytics' && source && !['public','not_public','available'].includes(source.availability))return null;
 return insightsValue(source?.[key]);
}
function insightsCheckpoint(video) { const c=video.checkpoint_24h; return c&&['public','available'].includes(c.availability)?insightsValue(c.views):null; }
function insightsRoute() {
 const hash=typeof window!=='undefined'?window.location.hash:'#overview';
 const [view,query='']=(hash||'#overview').replace(/^#/,'').split('?');
 const p=new URLSearchParams(query);
 const channels=(insightsLastState?.insights?.channels||[]).filter(c=>c.id);
 const defaultChannel=channels.find(c=>c.active)?.id||channels.find(c=>c.id===insightsLastState?.settings?.channel_id)?.id||channels.find(c=>c.connected)?.id||channels[0]?.id||'';
 const channel=p.has('channel')?(p.get('channel')==='all'?'':p.get('channel')||''):defaultChannel;
 return {view,streamer:p.get('streamer')||'',channel,source:p.get('source')||'',range:Object.hasOwn(insightsRanges,p.get('range'))?p.get('range'):'28',mode:p.get('mode')==='analytics'?'analytics':'current'};
}
function insightsHref(view, changes={}) {
 const p=new URLSearchParams();
 const values={channel:insightsControls.channel,source:insightsControls.source,range:insightsControls.range,mode:insightsControls.mode,...changes};
 for(const [key,value] of Object.entries(values))if(value!==null&&value!==undefined&&(value!==''||key==='channel'))p.set(key,key==='channel'&&value===''?'all':String(value));
 return '#'+view+(p.size?'?'+p.toString():'');
}
function insightsNavigate(changes={}) {
 const route=insightsRoute(),view=['overview','streamers'].includes(route.view)?route.view:'overview';
 const href=insightsHref(view,{...(route.streamer?{streamer:route.streamer}:{}),...changes});
 insightsControls.limit=24;
 if(window.location.hash===href){insightsRenderKeys.clear();renderInsights(insightsLastState)}else window.location.hash=href;
}
function insightsModel(state, controls=insightsControls) {
 const data=state?.insights||{},videos=Array.isArray(data.videos)?data.videos:[],channels=Array.isArray(data.channels)?data.channels:[];
 const sourceNames=new Map((data.streamers||[]).map(s=>[s.id,s.title||s.id]));
 for(const video of videos){const id=insightsSource(video);if(!sourceNames.has(id))sourceNames.set(id,video.streamer||(id==='__imports__'?'Eigene Imports':id==='__unknown__'?'Unbekannte Quelle':id))}
 const all=videos.filter(v=>!controls.channel||v.channel_id===controls.channel);
 const sourceVideos=all.filter(v=>!controls.source||insightsSource(v)===controls.source);
 const now=insightsValue(data.generated_at)??Date.now()/1000,cutoff=controls.range==='all'?null:now-Number(controls.range)*86400;
 const cohort=sourceVideos.filter(v=>v.counts_toward_totals===true&&insightsPublished(v)&&(controls.mode==='analytics'||cutoff===null||(insightsValue(v.published_at)!==null&&v.published_at>=cutoff&&v.published_at<=now)));
 const selectedChannels=channels.filter(c=>!controls.channel||c.id===controls.channel);
 function summary(rows) {
  const values=rows.map(v=>insightsMetric(v,'views',controls)),known=values.filter(v=>v!==null),likes=rows.map(v=>insightsMetric(v,'likes',controls));
  const checkpoints=rows.map(insightsCheckpoint).filter(v=>v!==null);
  return {count:rows.length,measured:known.length,views:insightsSum(values),average:known.length?insightsSum(known)/known.length:null,median:insightsMedian(known),likes:insightsSum(likes),likesMeasured:likes.filter(v=>v!==null).length,subscribers:controls.mode==='analytics'?insightsSum(rows.map(v=>insightsMetric(v,'subscribersGained',controls))):null,subscribersLost:controls.mode==='analytics'?insightsSum(rows.map(v=>insightsMetric(v,'subscribersLost',controls))):null,subscriberMeasured:controls.mode==='analytics'?rows.filter(v=>insightsMetric(v,'subscribersGained',controls)!==null).length:0,checkpointMedian:insightsMedian(checkpoints),checkpointCount:checkpoints.length};
 }
 const ids=new Set([...all.map(insightsSource),...(!controls.channel?(data.streamers||[]).map(s=>s.id):[])]);
 const groups=[...ids].filter(id=>!controls.source||id===controls.source).map(id=>({id,title:sourceNames.get(id)||id,...summary(cohort.filter(v=>insightsSource(v)===id)),knownCount:all.filter(v=>insightsSource(v)===id).length}));
 groups.sort((a,b)=>(b.median??-1)-(a.median??-1)||b.measured-a.measured||a.title.localeCompare(b.title,'de'));
 const measured=cohort.filter(v=>insightsMetric(v,'views',controls)!==null);
 const observed=measured.map(v=>controls.mode==='analytics'?selectedChannels.find(c=>c.id===v.channel_id)?.analytics?.periods?.[controls.range]?.observed_at:v.stats?.observed_at).filter(t=>insightsValue(t)!==null&&t>0);
 const reports=selectedChannels.map(c=>({channel:c,report:c.analytics?.periods?.[controls.range]}));
 return {data,all,sourceVideos,cohort,groups,sourceNames,channels,selectedChannels,reports,...summary(cohort),oldest:observed.length?Math.min(...observed):null,newest:observed.length?Math.max(...observed):null,stale:measured.filter(v=>controls.mode==='analytics'?selectedChannels.find(c=>c.id===v.channel_id)?.analytics?.periods?.[controls.range]?.stale:v.stats?.stale).length,legacy:measured.filter(v=>v.stats?.ownership_verified===false&&controls.mode!=='analytics').length,unavailable:cohort.length-measured.length,unknownDates:sourceVideos.filter(v=>v.counts_toward_totals===true&&insightsPublished(v)&&!v.published_at).length};
}
function insightsFocus(node, key) { node.dataset.insightsFocus=key; return node; }
function insightsLink(text, href, cls='text-link', key) { const a=insightsNode('a',text,cls);a.href=href;if(key)insightsFocus(a,key);return a; }
function insightsButton(text, callback, key, cls='') { const b=insightsNode('button',text,cls);b.type='button';b.onclick=callback;if(key)insightsFocus(b,key);return b; }
function insightsHeading(title, description) { const h=insightsNode('div',undefined,'insights-panel-heading'),copy=insightsNode('div');copy.append(insightsNode('h2',title));if(description)copy.append(insightsNode('p',description));h.append(copy);return h; }
function insightsEmpty(title, description) { const e=insightsNode('div',undefined,'insights-empty');e.append(insightsNode('strong',title),insightsNode('p',description));return e; }
function insightsSelect(prefix,key,label,options,value,onchange) { const wrap=insightsNode('div',undefined,'insights-field'),lab=insightsNode('label',label),select=insightsNode('select');select.id=prefix+'-'+key;lab.htmlFor=select.id;insightsFocus(select,key);for(const [id,title] of options){const option=insightsNode('option',title);option.value=id;select.append(option)}select.value=value;select.onchange=()=>onchange(select.value);wrap.append(lab,select);return wrap; }
function insightsPeriodNote(model) {
 if(insightsControls.mode==='current')return `Videos veröffentlicht: ${insightsControls.range==='all'?'gesamter Bestand':'in den letzten '+insightsControls.range+' Tagen (rollierend)'}. Gezeigt werden die zuletzt erfassten Gesamtwerte dieser Videos seit Veröffentlichung, keine Aufrufe innerhalb dieses Zeitraums.`;
 const periods=[...new Set(model.reports.filter(r=>r.report).map(r=>`${r.report.start_date} bis ${r.report.end_date}`))];
 return `YouTube-Zeitraum: ${periods.length?periods.join(' · '):insightsRanges[insightsControls.range]}. Tagesberichte in America/Los_Angeles; ältere Videos können im Zeitraum Aufrufe erhalten. Fehlende oder verzögerte Berichtszeilen bleiben offen.`;
}
function insightsFilters(model,prefix,profile=false) {
 const area=insightsNode('div',undefined,'insights-filters');
 area.append(insightsSelect(prefix,'channel','YouTube-Kanal',[['','Alle Kanäle'],...model.channels.filter(c=>c.id).map(c=>[c.id,c.title||c.id])],insightsControls.channel,v=>insightsNavigate({channel:v})));
 if(!profile)area.append(insightsSelect(prefix,'source','Quelle',[['','Alle Quellen'],...[...model.sourceNames].filter(([id])=>!insightsControls.channel||model.all.some(v=>insightsSource(v)===id)||insightsControls.source===id).sort((a,b)=>a[1].localeCompare(b[1],'de'))],insightsControls.source,v=>insightsNavigate({source:v})));
 area.append(insightsSelect(prefix,'range',insightsControls.mode==='analytics'?'YouTube-Zeitraum':'Videos veröffentlicht',Object.entries(insightsRanges),insightsControls.range,v=>insightsNavigate({range:v})));
 area.append(insightsSelect(prefix,'mode','Messung',[['current','Aktuelle Videozahlen'],['analytics','YouTube-Zeitraum']],insightsControls.mode,v=>insightsNavigate({mode:v})));
 const refresh=insightsButton(insightsAction.busy||model.data.refresh?.running?'Wird aktualisiert …':'Zahlen aktualisieren',insightsRequestRefresh,'refresh','insights-refresh');
 refresh.disabled=insightsAction.busy||Boolean(model.data.refresh?.running)||model.data.refresh?.can_refresh===false;area.append(refresh);return area;
}
async function insightsRequestRefresh() {
 if(insightsAction.busy)return;insightsAction.busy=true;insightsAction.text='Aktualisierung wird angefragt …';insightsAction.error=false;renderInsights(insightsLastState);
 try{const result=await post('insights/refresh',{channel_id:insightsControls.channel,period:insightsControls.range});
  if(result?.accepted===false){const messages={running:'Eine Aktualisierung läuft bereits. Die neuen Werte erscheinen nach dem Abruf.',cooldown:'Die letzte Abfrage liegt noch zu kurz zurück.'+(result.retry_at?' Erneut möglich ab '+insightsTime(result.retry_at)+'.':''),no_accounts:'Für eine Aktualisierung muss zuerst ein YouTube-Kanal verbunden sein.',disabled:'Statistikabrufe sind in dieser Umgebung deaktiviert.'};insightsAction.text=messages[result.reason]||'Es wurde keine neue Aktualisierung gestartet.'}
  else insightsAction.text='Aktualisierung angefragt. Neue Messwerte erscheinen nach dem Abruf.'
 }catch(error){insightsAction.text=error.message||'Die Zahlen konnten nicht aktualisiert werden.';insightsAction.error=true}finally{insightsAction.busy=false;renderInsights(insightsLastState)}
}
async function insightsConnect(channelId) {
 if(insightsAction.busy||!channelId||insightsLastState?.analytics_auth?.running||insightsLastState?.auth_running)return;insightsAction.busy=true;insightsAction.error=false;insightsAction.text='Zusätzliche YouTube-Analytics-Freigabe wird geöffnet …';renderInsights(insightsLastState);
 try{await post('analytics/connect',{channel_id:channelId});insightsAction.text='Die Google-Freigabe wurde angefordert. Erst nach erfolgreicher Bestätigung können zusätzliche Messwerte erscheinen.'}catch(error){insightsAction.error=true;insightsAction.text=error.message||'Analytics konnte nicht verbunden werden.'}finally{insightsAction.busy=false;renderInsights(insightsLastState)}
}
function insightsActionMessage() { const auth=insightsLastState?.analytics_auth,visible=auth&&(!insightsControls.channel||!auth.channel_id||auth.channel_id===insightsControls.channel),text=visible&&auth.error?auth.error:visible&&auth.running?'Google-Anmeldung für Analytics läuft. Bitte schließe die Freigabe im geöffneten Fenster ab.':insightsAction.text;const note=insightsNode('p',text,'insights-action-status');note.setAttribute('role','status');note.setAttribute('aria-live','polite');note.dataset.error=String(Boolean(visible&&auth.error)||insightsAction.error);return note; }
function insightsKpis(model) {
 const row=insightsNode('div',undefined,'insights-kpis');
 const cards=[['YouTube-Aufrufe',model.views,`${model.measured} von ${model.count} Videos mit Messwert · Summe erfasster Clips`],['Median pro Video',model.median,`Ø ${insightsNumber(model.average,1)} Aufrufe · n = ${model.measured}`],['Likes',model.likes,`${model.likesMeasured} Videos mit Like-Messwert`],['Gewonnene Abos',model.subscribers,insightsControls.mode==='analytics'?`Direkt über diese Videos · ${model.subscriberMeasured} mit Wert · ${insightsNumber(model.subscribersLost)} verlorene Abos`:'Direkt über diese Videos. Dafür „YouTube-Zeitraum“ und Analytics verwenden.']];
 for(const [index,[label,value,note]] of cards.entries()){const card=insightsNode('article',undefined,'insights-kpi');card.append(insightsNode('span',label,'insights-kpi-label'),insightsNode('strong',insightsNumber(value,index===1?1:0),'insights-kpi-value'),insightsNode('small',note));if(index===3&&insightsControls.mode==='current')card.append(insightsLink('Zeitraumdaten ansehen →',insightsHref(insightsRoute().view==='streamers'?'streamers':'overview',{mode:'analytics',...(insightsRoute().streamer?{streamer:insightsRoute().streamer}:{})}),'text-link','analytics-mode'));row.append(card)}
 return row;
}
function insightsCoverage(model) {
 const panel=insightsNode('section',undefined,'insights-panel');panel.append(insightsHeading('Datenstand & Abdeckung','Fehlende Werte werden nicht als null Aufrufe gezählt.'));
 const area=insightsNode('div',undefined,'insights-coverage');
 for(const [label,value] of [['Videos mit Aufrufen',`${model.measured} / ${model.count}`],['Ohne Aufrufmessung',insightsNumber(model.unavailable)],['24h-Messpunkte',`${model.checkpointCount} / ${model.count}`]]){const line=insightsNode('div',undefined,'insights-coverage-stat');line.append(insightsNode('span',label),insightsNode('strong',value));area.append(line)}
 const progress=insightsNode('progress');progress.max=Math.max(1,model.count);progress.value=model.measured;progress.setAttribute('aria-label',`${model.measured} von ${model.count} Videos mit Aufrufmessung`);area.append(progress);panel.append(area);
 panel.append(insightsNode('p',model.newest?`Neuester Messwert: ${insightsTime(model.newest)} · Ältester Messwert: ${insightsTime(model.oldest)}.`:'Für diese Auswahl ist noch kein Messzeitpunkt verfügbar.','insights-note'));
 const warnings=[];
 if(model.measured<5)warnings.push('Kleine Stichprobe: Ein Vergleich ist noch wenig belastbar.');
 if(model.stale)warnings.push(`${model.stale} Messwerte sind als veraltet markiert.`);
 if(model.legacy)warnings.push(`${model.legacy} ältere Messungen haben noch keine erneut geprüfte Kanalzuordnung.`);
 if(model.unknownDates&&insightsControls.mode==='current'&&insightsControls.range!=='all')warnings.push(`${model.unknownDates} Videos ohne Veröffentlichungsdatum sind im Datumsfilter nicht enthalten.`);
 if(model.data.refresh?.error)warnings.push(model.data.refresh.error);
 if(model.data.refresh?.running)warnings.push('Messwerte werden gerade im Hintergrund aktualisiert.');
 if(model.data.refresh?.can_refresh===false&&!model.data.refresh?.running&&model.data.refresh?.next_check)warnings.push(`Nächste Aktualisierung frühestens ${insightsTime(model.data.refresh.next_check)}.`);
 if(warnings.length)panel.append(insightsNode('p',warnings.join(' '),'insights-notice'));
 return panel;
}
function insightsCompare(model) {
 const panel=insightsNode('section',undefined,'insights-panel'),heading=insightsHeading('Welche Quellen erreichen Zuschauer?',insightsControls.mode==='current'&&insightsControls.comparison==='24h'?'Nur tatsächlich erfasste Messpunkte rund um 24 Stunden.':'Median der erfassten Aufrufe pro Video. Große Ausreißer bestimmen diesen Wert weniger stark als den Durchschnitt.');
 if(insightsControls.mode==='current'){const toggle=insightsNode('div',undefined,'insights-segment');toggle.setAttribute('role','group');toggle.setAttribute('aria-label','Vergleichsmaß');for(const [key,label] of [['median','Aktueller Median'],['24h','Nach 24 Stunden']]){const button=insightsButton(label,()=>{insightsControls.comparison=key;renderInsights(insightsLastState)},'compare-'+key);button.setAttribute('aria-pressed',String(insightsControls.comparison===key));toggle.append(button)}heading.append(toggle)}panel.append(heading);
 const checkpoint=insightsControls.mode==='current'&&insightsControls.comparison==='24h',value=g=>checkpoint?g.checkpointMedian:g.median,count=g=>checkpoint?g.checkpointCount:g.measured;
 const groups=[...model.groups].filter(g=>value(g)!==null).sort((a,b)=>value(b)-value(a)).slice(0,8),max=Math.max(1,...groups.map(value));
 if(!groups.length)panel.append(insightsEmpty(checkpoint?'Noch keine passenden 24h-Messpunkte':'Noch keine vergleichbaren Aufrufzahlen',checkpoint?'Verpasste Zeitfenster werden nicht aus späteren Gesamtwerten rekonstruiert.':'Wähle einen größeren Zeitraum oder aktualisiere die Messwerte.'));
 else{const bars=insightsNode('div',undefined,'insights-bars');for(const group of groups){const row=insightsNode('div',undefined,'insights-bar-row');row.append(insightsLink(group.title,insightsHref('streamers',{streamer:group.id,source:''}),'insights-bar-label','bar-'+group.id));const track=insightsNode('div',undefined,'insights-bar-track');track.setAttribute('aria-hidden','true');const fill=insightsNode('span',undefined,'insights-bar-fill');fill.style.width=(100*value(group)/max)+'%';track.append(fill);const number=insightsNode('div',insightsNumber(value(group),1),'insights-bar-value');number.append(insightsNode('small',`n = ${count(group)}`));row.append(track,number);bars.append(row)}panel.append(bars)}
 panel.append(insightsNode('p',checkpoint?'24h-Messungen können innerhalb ihres Erfassungsfensters leicht unterschiedliche Videoalter haben. Kleine Gruppen, Themen und Kanalunterschiede bleiben Einschränkungen.':'Aktuelle Gesamtwerte haben unterschiedliche Videoalter. Dies ist ein beobachteter Vergleich, keine Bewertung der Schnittqualität oder Vorhersage des Algorithmus.','insights-method'));return panel;
}
function insightsRanking(model) {
 const panel=insightsNode('section',undefined,'insights-panel');panel.append(insightsHeading('Streamer im Vergleich','Öffne eine Quelle für ihre Videos und Messwerte. Historische Quellen bleiben sichtbar, auch wenn sie aktuell nicht mehr gesucht werden.'));
 if(!model.groups.length){panel.append(insightsEmpty('Noch keine Quellen vorhanden','Quellen erscheinen, sobald Clips im Bestand erfasst wurden.'));return panel}
 const wrap=insightsNode('div',undefined,'insights-table-scroll');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label','Quellenvergleich, horizontal scrollbar');insightsFocus(wrap,'ranking-scroll');
 const table=insightsNode('table',undefined,'insights-table');table.append(insightsNode('caption','YouTube-Kennzahlen der gewählten Videoauswahl','sr-only'));const head=insightsNode('thead'),header=insightsNode('tr');
 for(const title of ['Quelle','Videos / gemessen','Aufrufe','Median / Video','Likes',insightsControls.mode==='analytics'?'Abos gewonnen':'Median nach 24h']){const th=insightsNode('th',title);th.scope='col';header.append(th)}head.append(header);table.append(head);const body=insightsNode('tbody');
 for(const group of model.groups){const tr=insightsNode('tr'),name=insightsNode('td',undefined,'insights-source-cell');name.append(insightsLink(group.title+' →',insightsHref('streamers',{streamer:group.id,source:''}),'','source-'+group.id));name.append(insightsNode('span',`${group.knownCount} Clips im Bestand`,'insights-source-state'));tr.append(name,insightsNode('td',`${group.count} / ${group.measured}`),insightsNode('td',insightsNumber(group.views)));const median=insightsNode('td',insightsNumber(group.median,1));median.append(insightsNode('small',group.measured<5?'Kleine Stichprobe':`n = ${group.measured}`));tr.append(median,insightsNode('td',insightsNumber(group.likes)));const last=insightsNode('td',insightsNumber(insightsControls.mode==='analytics'?group.subscribers:group.checkpointMedian,1));last.append(insightsNode('small',`n = ${insightsControls.mode==='analytics'?group.subscriberMeasured:group.checkpointCount}`));tr.append(last);body.append(tr)}table.append(body);wrap.append(table);panel.append(wrap);return panel;
}
function insightsAnalyticsPanel(model) {
 const panel=insightsNode('section',undefined,'insights-panel');panel.append(insightsHeading('YouTube Analytics','Zusätzliche Lesefreigabe für Zeitraumwerte, Wiedergabedauer und Abos. Uploadrechte und Veröffentlichungsregeln bleiben davon unabhängig.'));
 if(!model.selectedChannels.length){panel.append(insightsEmpty('Noch kein YouTube-Kanal verbunden','Verbinde einen Kanal unter „Kanäle & Regeln“, bevor du Analytics aktivierst.'));return panel}
 const list=insightsNode('div',undefined,'insights-channel-grid');
 for(const {channel,report} of model.reports){const card=insightsNode('article',undefined,'insights-channel-card');card.append(insightsNode('h3',channel.title||channel.id));
  if(!channel.analytics?.connected){card.append(insightsNode('p',channel.analytics?.message||'Noch nicht verbunden. Google muss den zusätzlichen lesenden Analytics-Zugriff für diesen Kanal bestätigen.','insights-note'));const button=insightsButton('Analytics verbinden',()=>insightsConnect(channel.id),'connect-'+channel.id);button.disabled=insightsAction.busy||!channel.connected||Boolean(insightsLastState?.analytics_auth?.running||insightsLastState?.auth_running);card.append(button)}
  else if(!report){card.append(insightsNode('p','Analytics ist verbunden. Für den gewählten Zeitraum liegen noch keine Berichtsdaten vor.','insights-note'))}
  else{card.append(insightsNode('p',`${report.start_date} bis ${report.end_date} · ${report.timezone||'America/Los_Angeles'}`,'insights-note'));const summary=report.summary||{},values=insightsNode('div',undefined,'insights-channel-totals');for(const [key,label] of [['views','Kanalaufrufe'],['estimatedMinutesWatched','Wiedergabeminuten'],['subscribersGained','Kanalabos gewonnen']]){const cell=insightsNode('div');cell.append(insightsNode('strong',insightsNumber(summary[key])),insightsNode('span',label));values.append(cell)}card.append(values,insightsNode('small','Gesamter Kanal im Berichtszeitraum, unabhängig vom Quellenfilter. Die Video-Watchpage-Zuordnung deckt nicht alle Kanalabos ab.'));
   const cov=report.coverage||{};card.append(insightsNode('small',`Video-Berichtszeilen: ${insightsNumber(cov.returned_videos)} von ${insightsNumber(cov.requested_videos)} angefragt · Abruf: ${insightsTime(report.observed_at)}.`));if(cov.complete===false||cov.truncated)card.append(insightsNode('p','Die Videoabdeckung ist unvollständig. Fehlende Zeilen werden nicht als null interpretiert.','insights-notice'));if(report.stale||report.error)card.append(insightsNode('p',report.error||'Dieser Bericht ist als veraltet markiert.','insights-notice'));
  }
  if(channel.analytics?.errors?.[insightsControls.range])card.append(insightsNode('p',channel.analytics.errors[insightsControls.range],'insights-notice'));
  if(channel.analytics?.message&&channel.analytics?.connected)card.append(insightsNode('small',channel.analytics.message));
  const auth=insightsLastState?.analytics_auth;if(auth?.error&&auth.channel_id===channel.id)card.append(insightsNode('p',auth.error,'insights-notice'));list.append(card)
 }panel.append(list);return panel;
}
function insightsChannelTotals(model) {
 const panel=insightsNode('section',undefined,'insights-panel');panel.append(insightsHeading('Der gesamte YouTube-Kanal','Gesamtwerte seit Kanalstart, direkt von YouTube. Sie enthalten auch Videos außerhalb von ClipMac und folgen weder dem Quellen- noch dem Veröffentlichungsfilter.'));
 if(!model.selectedChannels.length){panel.append(insightsEmpty('Noch keine Kanalgesamtwerte','Nach einer erfolgreichen Verbindung und Statistikabfrage erscheinen hier die tatsächlichen Kanalwerte.'));return panel}
 const list=insightsNode('div',undefined,'insights-channel-grid');
 for(const channel of model.selectedChannels){const card=insightsNode('article',undefined,'insights-channel-card'),stats=channel.stats||{};card.append(insightsNode('h3',channel.title||channel.id));const metrics=insightsNode('div',undefined,'insights-channel-totals');for(const [key,label] of [['views','Kanalaufrufe'],['subscribers','Abonnenten'],['video_count','Videos']]){const cell=insightsNode('div');cell.append(insightsNode('strong',insightsNumber(stats[key])),insightsNode('span',label));metrics.append(cell)}card.append(metrics,insightsNode('small',`Stand: ${insightsTime(stats.observed_at)}. Abonnentenzahlen können von YouTube gerundet werden.`));if(stats.hidden_subscribers)card.append(insightsNode('small','Der Kanal blendet seine Abonnentenzahl aus.'));if(stats.error||stats.stale)card.append(insightsNode('p',stats.error||'Kanalgesamtwerte sind als veraltet markiert.','insights-notice'));if(stats.collection_error&&stats.collection_error!==stats.error)card.append(insightsNode('p',stats.collection_error,'insights-notice'));list.append(card)}panel.append(list);return panel;
}
function insightsDayNumber(day) {
 if(typeof day!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(day))return null;
 const date=new Date(day+'T00:00:00Z');
 return Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===day?Math.floor(date.getTime()/86400000):null;
}
function insightsReportBasis(model,controls=insightsControls) {
 const reports=model.selectedChannels.map(channel=>channel.analytics?.periods?.[controls.range]);
 if(!reports.length||reports.some(report=>!report))return {valid:false,state:'missing',reason:'Für die gewählten Kanäle liegt noch kein vollständiger Satz von Zeitraum-Berichten vor.',reports:[]};
 const first=reports[0],start=insightsDayNumber(first.start_date),end=insightsDayNumber(first.end_date);
 if(start===null||end===null||end<start||end-start>36600||!first.timezone)return {valid:false,state:'invalid',reason:'Der Zeitraum des Berichts ist nicht eindeutig. Bitte die Daten aktualisieren.',reports:[]};
 if(reports.some(report=>report.start_date!==first.start_date||report.end_date!==first.end_date||report.timezone!==first.timezone))return {valid:false,state:'incompatible',reason:'Die Kanäle haben unterschiedliche Berichtszeiträume oder Zeitzonen. Wähle einen einzelnen Kanal, um sie nicht falsch zusammenzurechnen.',reports:[]};
 return {valid:true,state:'ready',reports,start,end,startDate:first.start_date,endDate:first.end_date,timezone:first.timezone,stale:reports.some(r=>r.stale||r.error),observedAt:reports.every(r=>insightsValue(r.observed_at)!==null)?Math.min(...reports.map(r=>r.observed_at)):null};
}
function insightsDailySeries(model,metric='views',controls=insightsControls) {
 const definition=insightsChartMetrics[metric]||insightsChartMetrics.views;
 if(controls.mode!=='analytics')return {state:'current',points:[],reason:'Aktuelle Videozahlen sind Gesamtzähler, keine Tageswerte. Für den zeitlichen Verlauf auf „YouTube-Zeitraum“ wechseln.'};
 if(controls.source)return {state:'source',points:[],reason:'Für einzelne Streamer liegen keine Tagesreihen vor. Ihre Zeitraumwerte stehen oben und bei den Videos. Entferne den Quellenfilter für den Verlauf des ganzen Kanals.'};
 const basis=insightsReportBasis(model,controls);if(!basis.valid)return {...basis,points:[]};
 const maps=basis.reports.map(report=>{const values=new Map();for(const row of report.daily||[]){const day=insightsDayNumber(row.day);if(day===null||day<basis.start||day>basis.end)continue;values.set(day,values.has(day)?null:insightsValue(row[definition.key]))}return values});
 const points=[];
 for(let day=basis.start;day<=basis.end;day++){
  const values=maps.map(map=>map.get(day));
  const complete=values.every(value=>insightsValue(value)!==null);
  points.push({day:new Date(day*86400000).toISOString().slice(0,10),value:complete?values.reduce((sum,value)=>sum+value,0)*definition.scale:null});
 }
 const measured=points.filter(point=>point.value!==null).length;
 return {...basis,state:measured?'ready':'empty',points,measured,missing:points.length-measured,reason:measured?'':'Für diese Kennzahl sind noch keine Tageswerte verfügbar. Fehlende Tage werden nicht als null ergänzt.'};
}
function insightsOverviewMetrics(model,controls=insightsControls) {
 const basis=controls.mode==='analytics'?insightsReportBasis(model,controls):null;
 return Object.entries(insightsChartMetrics).map(([id,definition])=>{
  let value=null,note='';
  if(controls.mode!=='analytics'){
   value=id==='views'?model.views:id==='likes'?model.likes:null;
   note=id==='views'?`${model.measured} bekannte Videos gemessen`:id==='likes'?`${model.likesMeasured} bekannte Videos gemessen`:'Nur mit YouTube-Zeitraumdaten';
  }else if(!basis.valid){note='Zeitraumbericht nicht verfügbar'}
  else if(controls.source){
   const values=model.cohort.map(video=>insightsMetric(video,definition.key,controls)),known=values.filter(value=>value!==null);
   value=known.length?known.reduce((sum,item)=>sum+item,0)*definition.scale:null;
   note=`${known.length} von ${model.count} bekannten Videos`+(id==='subscribers'?' · direkt über diese Videos':'');
  }else{
   const values=basis.reports.map(report=>insightsValue(report.summary?.[definition.key]));
   value=values.every(item=>item!==null)?values.reduce((sum,item)=>sum+item,0)*definition.scale:null;
   note=model.selectedChannels.length===1?'Ganzer Kanal im Zeitraum':`${model.selectedChannels.length} ganze Kanäle im Zeitraum`;
  }
  return {id,...definition,value,note};
 });
}
function insightsChartGeometry(points) {
 const left=136,right=780,top=22,bottom=222;
 const known=points.filter(point=>insightsValue(point.value)!==null),maximum=Math.max(1,...known.map(point=>point.value));
 const positions=points.map((point,index)=>{const value=insightsValue(point.value);return {...point,value,x:points.length<2?(left+right)/2:left+index*(right-left)/(points.length-1),y:value===null?null:bottom-value/maximum*(bottom-top)}});
 const segments=[];let current=[];
 for(const point of positions){if(point.y===null){if(current.length)segments.push(current);current=[]}else current.push(point)}if(current.length)segments.push(current);
 const path=segments.map(segment=>segment.map((point,index)=>(index?'L':'M')+point.x.toFixed(2)+' '+point.y.toFixed(2)).join(' ')).join(' ');
 return {left,right,top,bottom,maximum,positions,segments,path};
}
function insightsSvg(tag,attributes={},text) {
 const node=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [key,value] of Object.entries(attributes))node.setAttribute(key,String(value));if(text!==undefined)node.textContent=String(text);return node;
}
function insightsChart(model,metric) {
 const series=insightsDailySeries(model,metric.id),area=insightsNode('div',undefined,'analytics-chart-area');
 const heading=insightsNode('div',undefined,'analytics-chart-heading');heading.append(insightsNode('h3',metric.label+' im Verlauf'));
 const scope=insightsControls.source?'Gefilterte Quelle':model.selectedChannels.length===1?(model.selectedChannels[0].title||'Ausgewählter Kanal'):`${model.selectedChannels.length} ausgewählte Kanäle`;
 heading.append(insightsNode('p',scope+' · '+(series.timezone?`${series.startDate} – ${series.endDate} · ${series.timezone}`:insightsControls.mode==='current'?'Aktuelle Gesamtzähler':insightsRanges[insightsControls.range]),'analytics-chart-scope'));area.append(heading);
 if(series.state!=='ready'){
  const empty=insightsEmpty(series.state==='source'?'Kein Tagesverlauf pro Streamer':series.state==='current'?'Hier erscheint dein zeitlicher Verlauf':series.state==='incompatible'?'Kanäle einzeln vergleichen':'Noch keine Tageswerte',series.reason);empty.className+=' analytics-chart-empty';
  if(series.state==='current')empty.append(insightsLink('YouTube-Zeitraum ansehen →',insightsHref('overview',{mode:'analytics'}),'text-link','chart-show-analytics'));
  else if(series.state==='source')empty.append(insightsLink('Gesamten Kanal ansehen →',insightsHref('overview',{source:''}),'text-link','chart-clear-source'));
  area.append(empty);return area;
 }
 const geometry=insightsChartGeometry(series.points),wrapper=insightsNode('div',undefined,'analytics-chart');
 const svg=insightsSvg('svg',{viewBox:'0 0 800 260',role:'img','aria-labelledby':'analytics-series-title analytics-series-description'});
 svg.append(insightsSvg('title',{id:'analytics-series-title'},`${metric.label} pro Tag für ${scope}`),insightsSvg('desc',{id:'analytics-series-description'},`${series.measured} von ${series.points.length} Tagen erfasst. ${series.missing} Tage ohne vollständige Messung; die Linie wird an diesen Stellen unterbrochen. Zeitzone ${series.timezone}.`));
 for(const proportion of [0,.5,1]){const value=geometry.maximum*proportion,y=geometry.bottom-proportion*(geometry.bottom-geometry.top),label=value.toLocaleString('de-DE',{notation:'compact',maximumFractionDigits:1});svg.append(insightsSvg('line',{x1:geometry.left,y1:y,x2:geometry.right,y2:y,class:'analytics-chart-axis'}),insightsSvg('text',{x:geometry.left-12,y:y+4,'text-anchor':'end',class:'analytics-chart-axis'},label))}
 const tickIndexes=[...new Set([0,Math.round((series.points.length-1)/3),Math.round(2*(series.points.length-1)/3),series.points.length-1])];
 for(const index of tickIndexes){const point=geometry.positions[index];svg.append(insightsSvg('text',{x:point.x,y:250,'text-anchor':index===0?'start':index===series.points.length-1?'end':'middle',class:'analytics-chart-axis'},point.day.slice(8,10)+'.'+point.day.slice(5,7)+'.'))}
 svg.append(insightsSvg('path',{d:geometry.path,fill:'none',class:'analytics-chart-line'}));
 // The connected path never bridges unavailable days. Isolated observations stay visible.
 for(const segment of geometry.segments)for(const point of (segment.length<2?segment:segment.length<=90?segment:[segment[0],segment[segment.length-1]])){const dot=insightsSvg('circle',{cx:point.x,cy:point.y,r:3,class:'analytics-chart-point'});dot.append(insightsSvg('title',{},`${point.day}: ${insightsNumber(point.value,metric.decimals)} ${metric.unit}`));svg.append(dot)}
 wrapper.append(svg);area.append(wrapper);
 const footnote=insightsNode('p',`${series.measured} von ${series.points.length} Tagen mit vollständigem Messwert${series.missing?' · '+series.missing+' Datenlücken':''}. Datenstand: ${insightsTime(series.observedAt)}. YouTube-Tagesberichte können verzögert sein.`,'analytics-chart-footnote');area.append(footnote);
 if(series.stale)area.append(insightsNode('p','Mindestens ein Bericht ist veraltet oder sein letzter Abruf ist fehlgeschlagen. Die Kurve zeigt den gespeicherten Stand.','insights-notice'));
 const details=insightsNode('details',undefined,'analytics-chart-data');details.open=insightsChartDataOpen;details.ontoggle=()=>{insightsChartDataOpen=details.open};details.append(insightsNode('summary','Tageswerte als Tabelle'));
 const scroll=insightsNode('div',undefined,'insights-table-scroll'),table=insightsNode('table',undefined,'analytics-daily-table'),head=insightsNode('thead'),row=insightsNode('tr');for(const text of ['Datum ('+series.timezone+')',metric.label]){const th=insightsNode('th',text);th.scope='col';row.append(th)}head.append(row);table.append(head);const body=insightsNode('tbody');for(const point of series.points){const tr=insightsNode('tr');tr.append(insightsNode('td',point.day),insightsNode('td',point.value===null?'Nicht verfügbar':insightsNumber(point.value,metric.decimals)));body.append(tr)}table.append(body);scroll.append(table);details.append(scroll);area.append(details);return area;
}
function insightsAnalyticsOverview(model) {
 const panel=insightsNode('section',undefined,'analytics-overview'),metrics=insightsOverviewMetrics(model),selected=metrics.find(m=>m.id===insightsControls.metric)||metrics[0];
 const scope=insightsControls.mode==='current'?'Erfasste Videos · Gesamtwerte':insightsControls.source?'Erfasste Videos dieser Quelle · Zeitraumwerte':'Kanalstatistiken · Zeitraumwerte';
 panel.append(insightsHeading(scope,insightsControls.mode==='current'?`${model.count} bestätigte Veröffentlichungen in der Auswahl. Gesamtzähler dieser Videos, keine Aufrufe innerhalb des Zeitraums.`:insightsControls.source?'Abos sind direkt den Video-Watchpages zugeordnet, nicht alle gewonnenen Kanalabos.':'Der ganze ausgewählte Kanal, einschließlich Videos außerhalb von ClipMac.'));
 const tabs=insightsNode('div',undefined,'analytics-metric-tabs');tabs.setAttribute('role','group');tabs.setAttribute('aria-label','Kennzahl für den Verlauf auswählen');
 for(const metric of metrics){const button=insightsButton('',()=>{insightsControls.metric=metric.id;renderInsights(insightsLastState)},'metric-'+metric.id,'analytics-metric-tab');button.setAttribute('aria-pressed',String(selected.id===metric.id));button.append(insightsNode('span',metric.label,'analytics-metric-label'),insightsNode('strong',insightsNumber(metric.value,metric.decimals),'analytics-metric-value insights-kpi-value'),insightsNode('small',metric.note,'analytics-metric-note'));tabs.append(button)}panel.append(tabs,insightsChart(model,selected));return panel;
}
function insightsTopVideos(model) {
 const panel=insightsNode('section',undefined,'insights-panel analytics-top-videos'),metric=insightsChartMetrics[insightsControls.metric]||insightsChartMetrics.views;
 const values=video=>{const raw=insightsMetric(video,metric.key,insightsControls);return raw===null?null:raw*metric.scale};
 const anyMetric=model.cohort.some(video=>values(video)!==null),sortValue=video=>anyMetric?values(video):insightsMetric(video,'views',insightsControls);
 const rows=[...model.cohort].sort((a,b)=>(sortValue(b)??-1)-(sortValue(a)??-1)||(b.published_at||0)-(a.published_at||0)).slice(0,10);
 const heading=insightsHeading('Deine Top-Videos',`Bekannte ClipMac-Videos in dieser Auswahl · sortiert nach ${anyMetric?metric.label:'Aufrufen'}${!anyMetric&&insightsControls.metric!=='views'?' (gewählte Kennzahl fehlt)':''}.`);heading.append(insightsLink('Alle Videos →',insightsControls.source?insightsHref('streamers',{streamer:insightsControls.source,source:''}):'#library','text-link','top-all-videos'));panel.append(heading);
 if(!rows.length){panel.append(insightsEmpty('Noch keine veröffentlichten Videos in dieser Auswahl','Wähle einen anderen Zeitraum oder Kanal. Unveröffentlichte Clips findest du in der Videobibliothek.'));return panel}
 const scroll=insightsNode('div',undefined,'insights-table-scroll');scroll.tabIndex=0;scroll.setAttribute('role','region');scroll.setAttribute('aria-label','Top-Videos mit Kennzahlen, horizontal scrollbar');insightsFocus(scroll,'top-videos-scroll');
 const table=insightsNode('table',undefined,'analytics-video-table');table.append(insightsNode('caption','Bekannte ClipMac-Videos mit individuellen YouTube-Kennzahlen','sr-only'));const head=insightsNode('thead'),header=insightsNode('tr');for(const label of ['#','Video',...Object.values(insightsChartMetrics).map(m=>m.label)]){const th=insightsNode('th',label);th.scope='col';header.append(th)}head.append(header);table.append(head);const body=insightsNode('tbody');
 for(const [index,video] of rows.entries()){
  const tr=insightsNode('tr');tr.dataset.videoId=video.id;tr.append(insightsNode('td',String(index+1),'analytics-video-rank'));
  const cell=insightsNode('td'),title=insightsNode('div',undefined,'analytics-video-title'),job=(insightsLastState?.jobs||[]).find(j=>j.id===video.id),canPreview=Boolean(video.local_preview&&job?.result?.file&&typeof openPreview==='function');
  const thumb=canPreview?insightsButton('',()=>openPreview(job),'top-preview-'+video.id,'analytics-video-thumb'):insightsNode('div',undefined,'analytics-video-thumb');if(canPreview)thumb.setAttribute('aria-label','Schnittvorschau: '+video.title);thumb.append(insightsNode('span',(video.streamer||video.title||'CM').slice(0,2).toUpperCase()));
  const image=insightsThumbnail(video.thumbnail_url,Boolean(insightsLastState?.development||insightsLastState?.studio_fixture));if(image){const img=insightsNode('img');img.src=image;img.alt='';img.loading='lazy';img.width=176;img.height=100;img.onerror=()=>{img.hidden=true};thumb.append(img)}
  const copy=insightsNode('div'),url=insightsYoutube(video);if(url){const link=insightsLink(video.title||'Clip ohne Titel',url,'analytics-video-name','top-youtube-'+video.id);link.target='_blank';link.rel='noopener noreferrer';copy.append(link)}else if(canPreview)copy.append(insightsButton(video.title||'Clip ohne Titel',()=>openPreview(job),'top-title-'+video.id,'analytics-video-name'));else copy.append(insightsNode('strong',video.title||'Clip ohne Titel','analytics-video-name'));
  copy.append(insightsLink(video.streamer||model.sourceNames.get(insightsSource(video))||'Unbekannte Quelle',insightsHref('streamers',{streamer:insightsSource(video),source:''}),'analytics-video-meta','top-source-'+video.id));
  if(video.stats?.availability==='not_public')copy.append(insightsNode('small','Nicht öffentlich'));title.append(thumb,copy);cell.append(title);tr.append(cell);
  for(const [id,definition] of Object.entries(insightsChartMetrics)){const raw=insightsMetric(video,definition.key,insightsControls),value=raw===null?null:raw*definition.scale;const td=insightsNode('td',insightsNumber(value,definition.decimals),'analytics-video-number');if(id===insightsControls.metric)td.dataset.selected='true';if(value===null)td.setAttribute('aria-label',definition.label+': Nicht verfügbar');tr.append(td)}body.append(tr);
 }table.append(body);scroll.append(table);panel.append(scroll,insightsNode('p',insightsControls.mode==='analytics'?'Einzelvideo-Abos stammen von den Video-Watchpages. Kanalgesamtwerte können weitere Videos und andere Aboquellen enthalten.':'Views und Likes sind die zuletzt erfassten Gesamtzähler dieser Videos. Wiedergabezeit und Abogewinne benötigen Analytics-Zeitraumdaten.','analytics-chart-footnote'));return panel;
}
function insightsCompactChannel(model) {
 const panel=insightsNode('section',undefined,'analytics-channel-summary');panel.append(insightsNode('h2','Kanalübersicht'));
 if(!model.selectedChannels.length){panel.append(insightsNode('p','Noch kein YouTube-Kanal verbunden.','insights-note'));return panel}
 for(const channel of model.selectedChannels){const section=insightsNode('div',undefined,'analytics-channel-entry');section.append(insightsNode('h3',channel.title||channel.id||'Nicht zugeordnet'));const stats=channel.stats||{};
  for(const [key,label] of [['subscribers','Abonnenten'],['views','Aufrufe seit Kanalstart'],['video_count','Videos im Kanal']]){const row=insightsNode('div',undefined,'analytics-channel-stat');row.append(insightsNode('span',label),insightsNode('strong',insightsNumber(stats[key])));section.append(row)}
  section.append(insightsNode('small',`Kanalgesamtwerte · ${insightsTime(stats.observed_at)}`));if(stats.hidden_subscribers)section.append(insightsNode('small','Abonnentenzahl ausgeblendet.'));else section.append(insightsNode('small','YouTube kann Abonnentenzahlen runden.'));
  if(stats.stale)section.append(insightsNode('small','Gespeicherter Stand ist veraltet.','insights-video-warning'));
  const analytics=channel.analytics||{},codes=analytics.error_codes||{},errors=analytics.errors||{};
  const disabledPeriod=Object.keys(codes).find(period=>codes[period]==='api_disabled');
  const errorPeriod=errors[insightsControls.range]?insightsControls.range:Object.keys(errors).find(period=>errors[period]);
  if(disabledPeriod||analytics.state==='api_disabled')section.append(insightsNode('p','Analytics-Verbindung gespeichert. Die YouTube Analytics API ist im Google-Projekt noch nicht aktiviert. Eine erneute Anmeldung behebt das nicht.','insights-notice'));
  else if(!analytics.connected){section.append(insightsNode('p',analytics.message||'Analytics-Lesezugriff für Tageswerte, Wiedergabezeit und Abos fehlt.','insights-note'));const button=insightsButton('Analytics verbinden',()=>insightsConnect(channel.id),'side-connect-'+channel.id);button.disabled=!channel.connected||insightsAction.busy||Boolean(insightsLastState?.analytics_auth?.running||insightsLastState?.auth_running);section.append(button)}
  else if(errorPeriod)section.append(insightsNode('p','Analytics-Verbindung gespeichert. Der letzte Berichtabruf ist fehlgeschlagen: '+errors[errorPeriod],'insights-notice'));
  else section.append(insightsNode('small',analytics.periods?.[insightsControls.range]?'Analytics verbunden · Tagesberichte können verzögert sein.':'Analytics-Verbindung gespeichert. Für diesen Zeitraum liegt noch kein Bericht vor.'));
  panel.append(section)
 }
 panel.append(insightsLink('Kanäle verwalten →','#channels','text-link','side-channels'));return panel;
}
function insightsDashboardErrors(model) {
 const errors=[...new Set([model.data.refresh?.error,...model.selectedChannels.flatMap(channel=>[channel.stats?.error,channel.stats?.collection_error,insightsControls.mode==='analytics'?channel.analytics?.errors?.[insightsControls.range]:null,insightsControls.mode==='analytics'?channel.analytics?.periods?.[insightsControls.range]?.error:null])].filter(Boolean))];
 if(!errors.length)return null;return insightsNode('p',errors.join(' '),'insights-notice analytics-errors');
}
function insightsDashboard(model) {
 const shell=insightsNode('div',undefined,'insights-shell analytics-dashboard');shell.append(insightsFilters(model,'insights-dashboard'),insightsActionMessage());const errors=insightsDashboardErrors(model);if(errors)shell.append(errors);
 const workspace=insightsNode('div',undefined,'analytics-workspace'),main=insightsNode('div',undefined,'analytics-main'),side=insightsNode('aside',undefined,'analytics-side');
 main.append(insightsAnalyticsOverview(model),insightsNode('p',insightsPeriodNote(model),'analytics-chart-footnote'),insightsTopVideos(model));side.append(insightsCompactChannel(model));
 const freshness=insightsNode('section',undefined,'analytics-data-status');freshness.append(insightsNode('h3','Erfasste Videos'),insightsNode('strong',`${model.measured} von ${model.count} mit Aufrufmessung`),insightsNode('p',model.newest?'Letzte Messung: '+insightsTime(model.newest):'Noch keine Messung für diese Auswahl.'));
 if(model.stale)freshness.append(insightsNode('small',`${model.stale} Video-Messwerte veraltet.`,'insights-video-warning'));side.append(freshness);workspace.append(main,side);shell.append(workspace);
 const details=insightsNode('details',undefined,'analytics-details');details.open=insightsDashboardDetailsOpen;details.ontoggle=()=>{insightsDashboardDetailsOpen=details.open};details.append(insightsNode('summary','Quellen vergleichen & Datengrundlage ansehen'));
 const grid=insightsNode('div',undefined,'insights-grid');grid.append(insightsCompare(model),insightsCoverage(model));details.append(grid,insightsRanking(model));if(insightsControls.mode==='analytics')details.append(insightsAnalyticsPanel(model));details.append(insightsChannelTotals(model));shell.append(details);return shell;
}
function insightsThumbnail(value,development) { if(development&&value==='/dev-thumbnail.svg')return value;try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null}catch{return null} }
function insightsYoutube(video) { return typeof video.youtube_id==='string'&&/^[A-Za-z0-9_-]{11}$/.test(video.youtube_id)?'https://www.youtube.com/watch?v='+video.youtube_id:null; }
function insightsVideoCard(video,state) {
 const card=insightsNode('article',undefined,'insights-video-card');card.dataset.videoId=video.id;
 const job=(state.jobs||[]).find(j=>j.id===video.id),canPreview=Boolean(video.local_preview&&job?.result?.file&&typeof openPreview==='function');
 const thumb=canPreview?insightsButton('',()=>openPreview(job),'preview-'+video.id,'insights-video-thumb'):insightsNode('div',undefined,'insights-video-thumb');
 if(canPreview)thumb.setAttribute('aria-label','Schnittvorschau: '+video.title);thumb.append(insightsNode('span',(video.streamer||video.title||'CM').slice(0,2).toUpperCase(),'insights-video-fallback'));
 const src=insightsThumbnail(video.thumbnail_url,Boolean(state.development||state.studio_fixture));if(src){const img=insightsNode('img');img.src=src;img.alt='';img.loading='lazy';img.width=480;img.height=270;img.onerror=()=>{img.hidden=true};thumb.append(img)}if(canPreview)thumb.append(insightsNode('span','▶ Schnitt ansehen','insights-video-play'));card.append(thumb);
 const body=insightsNode('div',undefined,'insights-video-body'),status=insightsNode('span',insightsStatuses[video.status]||video.status||'Status unbekannt','insights-video-status');status.dataset.status=video.status||'';body.append(status);if(video.stats?.availability==='not_public')body.append(insightsNode('span','Nicht öffentlich','insights-video-visibility'));body.append(insightsNode('h3',video.title||'Clip ohne Titel'),insightsNode('p',insightsPublished(video)&&video.published_at?'Veröffentlicht '+insightsTime(video.published_at):'Erstellt '+insightsTime(video.created_at),'insights-video-meta'));
 const views=insightsMetric(video,'views',insightsControls),metrics=insightsNode('div',undefined,'insights-video-metrics');metrics.append(insightsNode('strong',insightsNumber(views)),insightsNode('span',insightsControls.mode==='analytics'?'Aufrufe im YouTube-Zeitraum':'YouTube-Aufrufe gesamt'));body.append(metrics);
 if(views===null)body.append(insightsNode('small',insightsPublished(video)?'Messwert nicht verfügbar':video.status==='upload_unknown'?'Uploadstatus ungeklärt; Veröffentlichung noch nicht bestätigt.':'Noch nicht auf YouTube veröffentlicht.'));
 else body.append(insightsNode('small',`${insightsNumber(insightsMetric(video,'likes',insightsControls))} Likes${insightsControls.mode==='analytics'?' · '+insightsNumber(insightsMetric(video,'subscribersGained',insightsControls))+' Abos über Watchpage':' · Stand '+insightsTime(video.stats?.observed_at)}`));
 const observation=insightsControls.mode==='analytics'?state.insights?.channels?.find(c=>c.id===video.channel_id)?.analytics?.periods?.[insightsControls.range]:video.stats;if(observation?.error||observation?.stale)body.append(insightsNode('small',observation.error||'Messwert veraltet · Aktualisierung ausstehend','insights-video-warning'));
 const youtube=insightsYoutube(video);if(youtube&&!canPreview)body.append(insightsNode('small','Lokale Schnittvorschau nicht vorhanden. Öffne das Video auf YouTube.'));if(youtube){const link=insightsLink('Auf YouTube ansehen ↗',youtube,'text-link','youtube-'+video.id);link.target='_blank';link.rel='noopener noreferrer';body.append(link)}card.append(body);return card;
}
function insightsVideoList(model,state,streamer) {
 const section=insightsNode('section',undefined,'insights-panel');
 const known=model.all.filter(v=>insightsSource(v)===streamer);
 section.append(insightsHeading('Alle Videos dieser Quelle','Dieser Bestand enthält auch unveröffentlichte Clips und ältere Videos. Der Veröffentlichungszeitraum oben filtert die Kennzahlen, nicht diesen Bestand.'));
 const toolbar=insightsNode('div',undefined,'insights-video-toolbar'),searchWrap=insightsNode('div',undefined,'insights-field'),label=insightsNode('label','Video suchen'),search=insightsNode('input');search.id='insights-video-search';search.type='search';search.placeholder='Titel durchsuchen';search.value=insightsControls.query;label.htmlFor=search.id;insightsFocus(search,'video-search');search.oninput=()=>{insightsControls.query=search.value;insightsControls.limit=24;renderInsights(insightsLastState)};searchWrap.append(label,search);toolbar.append(searchWrap,insightsSelect('insights-video','status','Status',[['all','Alle Videos'],['published','Auf YouTube'],['unpublished','Unveröffentlicht'],['problems','Prüffälle']],insightsControls.videoStatus,v=>{insightsControls.videoStatus=v;insightsControls.limit=24;renderInsights(insightsLastState)}),insightsSelect('insights-video','sort','Sortierung',[['views','YouTube-Aufrufe'],['newest','Neueste zuerst']],insightsControls.videoSort,v=>{insightsControls.videoSort=v;renderInsights(insightsLastState)}));section.append(toolbar);
 const rows=known.filter(v=>(!insightsControls.query||(v.title||'').toLocaleLowerCase('de').includes(insightsControls.query.toLocaleLowerCase('de')))&&(insightsControls.videoStatus==='all'||insightsControls.videoStatus==='published'&&insightsPublished(v)||insightsControls.videoStatus==='unpublished'&&!insightsPublished(v)||insightsControls.videoStatus==='problems'&&['failed','policy_blocked','upload_unknown'].includes(v.status)));
 rows.sort((a,b)=>insightsControls.videoSort==='views'?((insightsMetric(b,'views',insightsControls)??-1)-(insightsMetric(a,'views',insightsControls)??-1))||((b.published_at||b.created_at||0)-(a.published_at||a.created_at||0)):((b.published_at||b.created_at||0)-(a.published_at||a.created_at||0)));
 const unconfirmed=known.filter(v=>v.status==='upload_unknown').length;
 section.append(insightsNode('p',`${rows.length} von ${known.length} Videos · ${known.filter(v=>!insightsPublished(v)&&v.status!=='upload_unknown').length} noch unveröffentlicht${unconfirmed?' · '+unconfirmed+' Upload'+(unconfirmed===1?'':'s')+' ungeklärt':''}`,'insights-video-count'));
 if(!rows.length)section.append(insightsEmpty('Keine Videos in dieser Auswahl','Ändere den Statusfilter oder deinen Suchbegriff.'));
 else{const grid=insightsNode('div',undefined,'insights-video-grid');for(const video of rows.slice(0,insightsControls.limit))grid.append(insightsVideoCard(video,state));section.append(grid);if(rows.length>insightsControls.limit)section.append(insightsButton('Weitere Videos anzeigen',()=>{insightsControls.limit+=24;renderInsights(insightsLastState)},'load-more','insights-video-more'))}return section;
}
function insightsStreamers(model,state,streamer) {
 if(!streamer){const shell=insightsNode('div',undefined,'insights-shell');shell.append(insightsFilters(model,'insights-streamers'),insightsNode('p',insightsPeriodNote(model),'insights-subtitle'),insightsActionMessage(),insightsRanking(model));return shell}
 const detail=insightsModel(state,{...insightsControls,source:streamer}),shell=insightsNode('div',undefined,'insights-shell'),name=model.sourceNames.get(streamer)||streamer;
 shell.append(insightsLink('← Alle Quellen',insightsHref('streamers',{streamer:null,source:''}),'insights-back','back-sources'));
 const heading=insightsNode('div',undefined,'insights-profile-header'),copy=insightsNode('div');copy.append(insightsNode('h2',name),insightsNode('p',`${detail.sourceVideos.length} bekannte Videos · ${detail.count} im Kennzahlenvergleich`));heading.append(insightsNode('div',name.slice(0,2).toUpperCase(),'insights-avatar'),copy);shell.append(heading,insightsFilters(detail,'insights-profile',true),insightsNode('p',insightsPeriodNote(detail),'insights-subtitle'),insightsActionMessage(),insightsKpis(detail));
 const errors=[...new Set([detail.data.refresh?.error,...detail.selectedChannels.flatMap(c=>[c.stats?.error,c.stats?.collection_error,insightsControls.mode==='analytics'?c.analytics?.errors?.[insightsControls.range]:null])].filter(Boolean))];if(errors.length)shell.append(insightsNode('p',errors.join(' '),'insights-notice'));
 shell.append(insightsVideoList(detail,state,streamer));
 const grid=insightsNode('div',undefined,'insights-grid');const context=insightsNode('section',undefined,'insights-panel');context.append(insightsHeading('Einordnung der Quelle','Aufrufe zeigen Resonanz, nicht automatisch die Qualität des Schnitts.'));
 context.append(insightsNode('p',`${insightsControls.mode==='analytics'?'Median im YouTube-Zeitraum':'Median aktuell'}: ${insightsNumber(detail.median,1)} Aufrufe bei ${detail.measured} gemessenen Videos. Median nach 24 Stunden: ${insightsNumber(detail.checkpointMedian,1)} bei ${detail.checkpointCount} passenden Messpunkten.`,'insights-note'));
 context.append(insightsNode('p','Vergleiche gleich alte Videos und ausreichende Stichproben. Unterschiede bei Thema, Veröffentlichungszeit, Ausspielung und Zielkanal können die Zahlen beeinflussen. Daraus wird keine automatische Gut-/Schlecht-Bewertung abgeleitet.','insights-method'));grid.append(context,insightsCoverage(detail));const details=insightsNode('details',undefined,'insights-method-details');details.open=insightsMethodOpen;details.ontoggle=()=>{insightsMethodOpen=details.open};details.append(insightsNode('summary',`Datenstand & Einordnung · ${detail.measured} von ${detail.count} Videos gemessen`),grid);shell.append(details);if(insightsControls.mode==='analytics')shell.append(insightsAnalyticsPanel(detail));return shell;
}
function insightsMount(id, key, build) {
 const mount=document.getElementById(id);if(!mount||insightsRenderKeys.get(id)===key)return;
 const active=document.activeElement,focus=mount.contains(active)?active.dataset?.insightsFocus:null,selection=focus&&typeof active.selectionStart==='number'?[active.selectionStart,active.selectionEnd]:null;
 mount.replaceChildren(build());insightsRenderKeys.set(id,key);
 if(focus){const next=[...mount.querySelectorAll('[data-insights-focus]')].find(n=>n.dataset.insightsFocus===focus);if(next&&!next.disabled){next.focus({preventScroll:true});if(selection&&typeof next.setSelectionRange==='function')next.setSelectionRange(...selection)}}
}
function renderInsights(state) {
 if(!state)return;insightsLastState=state;const route=insightsRoute();
 if(!['overview','streamers'].includes(route.view))return;
 for(const key of ['channel','source','range','mode'])insightsControls[key]=route[key];
 const model=insightsModel(state),key=JSON.stringify([model.data.channels,model.data.videos,model.data.streamers,model.data.refresh,model.cohort.map(v=>v.id),model.unknownDates,state.analytics_auth,state.auth_running,route,insightsControls,insightsAction,Boolean(state.development),state.jobs?.map(j=>[j.id,j.result?.file])]);
 if(route.view==='overview')insightsMount('insights-dashboard',key,()=>insightsDashboard(model));
 else insightsMount('insights-streamers',key,()=>insightsStreamers(model,state,route.streamer));
}
function setInsightsData(state) { renderInsights(state); }
