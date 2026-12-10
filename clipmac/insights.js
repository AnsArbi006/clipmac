/* CM-021: read-only performance exploration. Only explicit buttons request refresh/OAuth. */
let insightsLastState = null;
const insightsControls = {channel:'', source:'', range:'28', mode:'current', comparison:'median', videoStatus:'all', videoSort:'views', query:'', limit:24};
const insightsRenderKeys = new Map();
const insightsAction = {busy:false, text:'', error:false};
let insightsMethodOpen = false;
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
 return {view,streamer:p.get('streamer')||'',channel:p.get('channel')||'',source:p.get('source')||'',range:Object.hasOwn(insightsRanges,p.get('range'))?p.get('range'):'28',mode:p.get('mode')==='analytics'?'analytics':'current'};
}
function insightsHref(view, changes={}) {
 const p=new URLSearchParams();
 const values={channel:insightsControls.channel,source:insightsControls.source,range:insightsControls.range,mode:insightsControls.mode,...changes};
 for(const [key,value] of Object.entries(values))if(value!==''&&value!==null&&value!==undefined)p.set(key,String(value));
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
function insightsDashboard(model) {
 const shell=insightsNode('div',undefined,'insights-shell');shell.append(insightsFilters(model,'insights-dashboard'),insightsNode('p',insightsPeriodNote(model),'insights-subtitle'),insightsActionMessage(),insightsKpis(model));
 const grid=insightsNode('div',undefined,'insights-grid');grid.append(insightsCompare(model),insightsCoverage(model));shell.append(grid,insightsRanking(model));if(insightsControls.mode==='analytics')shell.append(insightsAnalyticsPanel(model));shell.append(insightsChannelTotals(model));return shell;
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
