/* Studio uses the same local authenticated API as the existing dashboard. */
let studioLatest = null, studioPlanFilter = 'upcoming', studioAccountsKey = '', studioPlanKey = '', studioPlanChannel = '', studioPlanLimit = 24;
const studioDateTime = value => new Intl.DateTimeFormat('de-DE', {timeZone:'Europe/Berlin',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(new Date(value*1000));
const studioStatus = {queued:'In Vorbereitung',downloading:'Wird geladen',editing:'Wird geschnitten',ready:'Bereit',uploading:'Upload läuft',published:'Veröffentlicht',uploaded_private:'Sichtbarkeit prüfen',upload_unknown:'Upload prüfen',failed:'Fehlgeschlagen',policy_blocked:'Prüfung erforderlich',skipped:'Übersprungen',pending_quality:'Prüfung steht aus',prepared:'Bereit',held:'Zurückgehalten',missed:'Termin verpasst'};
function studioNode(tag,text,cls){return el(tag,text,cls)}
function studioSafeImage(url,title){const img=studioNode('img');img.alt=title;img.width=120;img.height=68;img.loading='lazy';if(typeof url==='string'&&(url.startsWith('https://')||url==='/dev-thumbnail.svg'))img.src=url;else img.hidden=true;img.onerror=()=>{img.hidden=true};return img}
function studioFallbackPlan(s){return {paused:!s.active,per_batch:s.settings.publish_batch_size||1,interval_minutes:s.settings.publish_batch_interval_minutes||60,next_window_at:s.next_publish,timezone:'Europe/Berlin',items:s.jobs.map(j=>({id:j.id,title:j.result?.metadata?.title||j.clip.title,streamer:j.clip.broadcaster_name,thumbnail_url:j.clip.thumbnail_url,status:j.status,target_channel_id:j.target_channel_id||s.settings.channel_id,target_channel_title:j.target_channel_title||s.settings.channel_title,estimated_at:null,published_at:j.published,reason:j.error||''}))}}
function studioAccountData(s){return s.studio?.accounts||{items:s.settings.channel_id?[{id:s.settings.channel_id,title:s.settings.channel_title,active:true,connected:s.youtube_connected}]:[],active_id:s.settings.channel_id,oauth_client_configured:s.youtube_client}}
function studioStreamerName(login){return ({papaplatte:'Papaplatte',ohnepixel:'ohnePixel'})[login]||login}
function studioStreamerBudget(cfg){return Object.entries(cfg?.streamer_daily_limits||{}).map(([login,limit])=>`${limit} ${studioStreamerName(login)}`).join(' + ')}
function studioParseStreamerLimits(value,streamers){
 if(!value.trim())return {};
 const limits={};for(const entry of value.split(',')){const match=entry.trim().toLowerCase().match(/^([a-z0-9_]{3,25})\s*=\s*(\d{1,3})$/);if(!match||Number(match[2])<1||Number(match[2])>100)throw Error('Tagesanteile bitte als papaplatte=5, ohnepixel=5 eingeben. Erlaubt sind ganze Zahlen von 1 bis 100.');if(Object.hasOwn(limits,match[1]))throw Error('Jeden Streamer bei den Tagesanteilen nur einmal eintragen.');limits[match[1]]=Number(match[2])}
 const names=new Set(streamers);if(names.size!==Object.keys(limits).length||Object.keys(limits).some(login=>!names.has(login)))throw Error('Tagesanteile müssen genau zu den ausgewählten Twitch-Kanälen passen. Passe beide Felder an oder leere die Tagesanteile.');
 return limits;
}
function renderStudio(s){
 if($('automation-state')){$('automation-state').textContent=s.publishing_plan?.exists?(s.publishing_plan.status==='complete'?'Plan abgeschlossen':s.publishing_plan.enabled?'Veröffentlichungsplan aktiv':'Veröffentlichungsplan pausiert'):(s.active?'Automatik aktiv':'Automatik pausiert');$('automation-state').dataset.active=String(Boolean(s.active));}
 $('start').textContent=s.publishing_plan?.exists?'Veröffentlichungsplan starten':'Automatik starten';
 $('start').disabled=Boolean(s.active||s.publishing_plan?.exists&&s.publishing_plan.status==='complete');
 if(s.publishing_plan?.exists){const plan=s.publishing_plan;
  $('status').textContent=plan.status==='complete'?'Veröffentlichungsplan abgeschlossen':plan.enabled?'Veröffentlichungsplan aktiv · '+(s.publish_stage||s.stage||'Wartet auf den nächsten Termin'):'Veröffentlichungsplan pausiert · Termine bleiben gespeichert';
  $('spacing').textContent='Gespeicherte Zeitfenster';$('batch-status').hidden=true;$('scan').disabled=true;
  $('count').textContent=plan.counts?.pending_quality||0;$('ready').textContent=plan.counts?.prepared||0;
 }
 studioLatest=s;
 $('studio-date').textContent=new Intl.DateTimeFormat('de-DE',{timeZone:'Europe/Berlin',weekday:'long',day:'numeric',month:'long'}).format(new Date());
 const hours=Number(s.settings.lookback_hours||0);$('lookback-display').textContent=hours>=24&&hours%24===0?`${hours/24} Tage`:`${hours} Stunden`;
 const accountData=studioAccountData(s), accounts=accountData.items||[];
 $('sidebar-accounts').textContent=accounts.length;$('accounts-total').textContent=accounts.length;
 const authBusy=Boolean(s.auth_running),inflight=s.jobs.some(j=>j.status==='uploading'),switchBlocked=s.jobs.some(j=>['uploading','editing','downloading','upload_unknown'].includes(j.status));
 $('studio-connect').disabled=authBusy||inflight;
 $('studio-connect').textContent=authBusy?'Anmeldung bei Google läuft …':'+ YouTube-Kanal verbinden';
 $('connect-help').textContent=authBusy?'Wähle im geöffneten Google-Fenster dein Konto und den gewünschten YouTube-Kanal.':inflight?'Ein Upload läuft. Verbinde einen weiteren Kanal, sobald er abgeschlossen ist.':accountData.oauth_client_configured?'Google-Anmeldung genügt. Die OAuth-App ist bereits eingerichtet; die Google-Konsole brauchst du dafür nicht erneut.':'Für den ersten Kanal muss die OAuth-App einmal eingerichtet werden. Danach kannst du weitere Kanäle direkt hier verbinden.';
 $('studio-google-setup').open=!accountData.oauth_client_configured;
 const key=JSON.stringify([accounts,accountData.active_id,s.active,authBusy,inflight,switchBlocked,s.studio?.profiles]);
 if(key!==studioAccountsKey){studioAccountsKey=key;const list=$('channel-list');list.replaceChildren();
  if(!accounts.length){const empty=studioNode('div',undefined,'channel-empty');empty.append(studioNode('strong','Dein erster Kanal wartet.'),studioNode('p','Verbinde YouTube und lege fest, wohin neue Clips veröffentlicht werden.'));list.append(empty)}
  for(const account of accounts){const active=account.active||account.id===accountData.active_id;const card=studioNode('article',undefined,'channel-card'+(active?' active':''));const identity=studioNode('div',undefined,'channel-identity');identity.append(studioNode('span',(account.title||'Y').slice(0,1).toUpperCase(),'channel-avatar'));const text=studioNode('div');text.append(studioNode('strong',account.title||account.id),studioNode('span',account.connected===false?'Anmeldung fehlt':studioProfiles(s).find(p=>p.channel_id===account.id)?.enabled?'Profil aktiviert':'Profil deaktiviert','channel-state'));identity.append(text);card.append(identity);
   if(active){card.append(studioNode('span','Standard','channel-badge'))}else{const button=studioNode('button','Als Standard');button.type='button';button.disabled=s.active||authBusy||switchBlocked;button.title=s.active?'Zum Kanalwechsel zuerst die Automatik pausieren.':switchBlocked?'Laufende Verarbeitung oder ungeklärten Upload zuerst abschließen.':'';button.onclick=async()=>{button.disabled=true;try{await post('accounts/activate',{channel_id:account.id});$('account-feedback').textContent='Standardkanal geändert. Bestehende Clips behalten ihren Zielkanal.'}catch(e){$('account-feedback').textContent=e.message;show(e.message)}finally{await refresh().catch(()=>{})}};card.append(button)}
   list.append(card)
  }
 }
 renderStudioPlan(s);renderStudioProfiles(s);renderStudioReport(s);renderStudioOverview(s);if(typeof renderInsights==='function')renderInsights(s);
}
function studioDisplayPlan(s){
 const stored=s.publishing_plan;
 if(!stored?.exists)return s.studio?.plan||studioFallbackPlan(s);
 const owner=stored.channel_id,names=new Map((studioAccountData(s).items||[]).map(a=>[a.id,a.title])),jobs=new Map((s.jobs||[]).map(j=>[j.id,j]));
 return {id:stored.id,fixed:true,estimated:false,paused:!stored.enabled,status:stored.status,
  target_channel_id:owner,target_channel_title:names.get(owner)||owner||'Zielkanal fehlt',
  timezone:'Europe/Berlin',counts:stored.counts||{},next_window_at:stored.next_at,
  items:(stored.entries||[]).map(entry=>{const job=jobs.get(entry.clip_id)||{};return {
   id:entry.clip_id,title:entry.title||job.result?.metadata?.title||job.clip?.title||entry.clip_id,
   streamer:studioStreamerName(entry.streamer||job.clip?.broadcaster_name||''),thumbnail_url:entry.thumbnail||job.clip?.thumbnail_url,
   status:entry.status,processing_status:job.status||'',reason:entry.reason||'',scheduled_at:entry.scheduled_at,expires_at:entry.expires_at,
   target_channel_id:owner,target_channel_title:names.get(owner)||owner||'Zielkanal fehlt',
   estimated_at:null,published_at:job.published||null,youtube_id:entry.youtube_id,fixed:true
  }}).sort((a,b)=>a.scheduled_at-b.scheduled_at||a.id.localeCompare(b.id))};
}
function studioPlanStatus(item,s){
 if(item.status==='pending_quality'){
  const job=s.jobs.find(j=>j.id===item.id);
  return ['editing','downloading'].includes(job?.status)?'Prüfung läuft':'Prüfung steht aus';
 }
 return studioStatus[item.status]||item.status;
}
let studioPlanBusy=false;
async function studioPlanAction(action){
 if(studioPlanBusy)return;
 studioPlanBusy=true;$('plan-feedback').textContent='';
 for(const id of ['plan-start','plan-pause'])$(id).disabled=true;
 try{await post(action==='start'?'publishing-plan/start':'pause',{});await refresh();}
 catch(error){$('plan-feedback').textContent=error.message;show(error.message);}
 finally{studioPlanBusy=false;if(studioLatest)renderStudioPlan(studioLatest);}
}
function renderStudioPlan(s){
 const plan=studioDisplayPlan(s),items=[...(plan.items||[])],fixed=Boolean(plan.fixed);
 const names=new Map((studioAccountData(s).items||[]).map(a=>[a.id,a.title]));
 if(!fixed){
  const present=new Set(items.map(j=>j.id));
  for(const job of s.jobs){if(present.has(job.id)||!['queued','downloading','editing','ready','uploading','failed','upload_unknown','published','uploaded_private','policy_blocked'].includes(job.status))continue;items.push({id:job.id,title:job.result?.metadata?.title||job.clip.title,streamer:job.clip.broadcaster_name,thumbnail_url:job.clip.thumbnail_url,status:job.status,target_channel_id:job.target_channel_id,target_channel_title:names.get(job.target_channel_id)||job.target_channel_id||'Ziel nicht erfasst',published_at:job.published,reason:job.error||(['published','uploaded_private'].includes(job.status)?'':'Noch keine Schätzung verfügbar')})}
 }
 if(studioPlanFilter==='published')items.sort((a,b)=>(b.published_at||b.published||b.scheduled_at||0)-(a.published_at||a.published||a.scheduled_at||0));
 else if(fixed)items.sort((a,b)=>a.scheduled_at-b.scheduled_at);
 else if(studioPlanFilter==='upcoming'&&studioProfiles(s).some(p=>Object.keys(p.streamer_daily_limits||{}).length))items.sort((a,b)=>(a.estimated_at||Infinity)-(b.estimated_at||Infinity));
 $('plan-timezone').textContent=plan.timezone||'Europe/Berlin';
 $('plan-title').textContent=fixed?'Dein gespeicherter Veröffentlichungsplan':'Deine Upload-Warteschlange';
 $('plan-controls').hidden=!fixed;
 $('plan-start').disabled=studioPlanBusy||!plan.paused||plan.status==='complete';
 $('plan-pause').disabled=studioPlanBusy||plan.paused||plan.status==='complete';
 const blocked=s.publish_stage||Object.keys(s.worker_errors||{}).join(', ');
 const next=fixed?plan.next_window_at:plan.next_window_at||s.next_publish;
 if(fixed){
  $('plan-next').textContent=plan.status==='complete'?'Plan abgeschlossen':plan.paused?'Veröffentlichungsplan pausiert':blocked?blocked:next?`Plan aktiv · nächster Termin ${studioDateTime(next)}`:'Plan aktiv · keine weiteren Termine';
  const counts=plan.counts||{};
  $('plan-explainer').textContent=`${plan.target_channel_title} · ${items.length} gespeicherte Termine · ${counts.prepared||0} bereit · ${counts.pending_quality||0} Prüfung offen · ${counts.published||0} veröffentlicht · ${counts.held||0} zurückgehalten · ${counts.missed||0} verpasst. Der Plan bleibt nach einem Neustart gespeichert.`;
  $('plan-footnote').textContent='Gespeicherte Zeitfenster in Berlin, keine Veröffentlichungsgarantie: Nur erfolgreich geprüfte Clips werden innerhalb ihres Fensters hochgeladen. Verpasste Termine werden nicht gesammelt nachgeholt. Der Mac muss laufen und online sein.';
 }else{
  $('plan-next').textContent=plan.paused?'Automatik pausiert':blocked?blocked:next&&next*1000>Date.now()?`Nächstes Fenster · ${studioDateTime(next)}`:'Nächstes Fenster · sobald Clips bereit sind';
  $('plan-explainer').textContent=plan.paused?'Deine Warteschlange bleibt gespeichert. Starte die Automatik, wenn es weitergehen soll.':s.studio?.profiles?'Aktivierte Kanäle veröffentlichen nach ihren eigenen Profilregeln · Uploads nacheinander':`Bis zu ${plan.per_batch||s.settings.publish_batch_size||1} Videos je ${plan.interval_minutes||s.settings.publish_batch_interval_minutes||60} Minuten · nacheinander hochgeladen`;
  const split=studioStreamerBudget(s.settings);if(split)$('plan-explainer').textContent+=` · Tagesaufteilung dieses Profils: ${split}. Freie Plätze werden nicht auf den anderen Streamer übertragen.`;
  $('plan-footnote').textContent='Zeiten sind Schätzungen. Verarbeitung, Freigaben, Plattformlimits und ein schlafender Mac können sie verschieben.';
 }
 const statusGroups={upcoming:['queued','downloading','editing','ready','uploading','pending_quality','prepared'],published:['published','uploaded_private'],blocked:['failed','upload_unknown','policy_blocked','held','missed']};
 const openReports=new Set((s.reports||[]).filter(r=>r.status==='open').map(r=>r.clip_id));
 const filtered=items.filter(j=>(!studioPlanChannel||j.target_channel_id===studioPlanChannel)&&(studioPlanFilter==='all'||statusGroups[studioPlanFilter].includes(j.status)||studioPlanFilter==='blocked'&&openReports.has(j.id)));
 const selected=filtered.slice(0,studioPlanLimit);$('plan-more').hidden=filtered.length<=studioPlanLimit;
 const itemCount=filtered.length;$('plan-count').textContent=`${itemCount} ${itemCount===1?'Video':'Videos'}`;
 for(const button of document.querySelectorAll('[data-plan-filter]'))button.setAttribute('aria-pressed',String(button.dataset.planFilter===studioPlanFilter));
 const key=JSON.stringify([selected,studioPlanFilter,studioPlanChannel,fixed]);if(key===studioPlanKey)return;studioPlanKey=key;
 const container=$('plan-items');if(container.contains(document.activeElement)){studioPlanKey='';return}container.replaceChildren();
 if(!selected.length){const empty=studioNode('div',undefined,'plan-empty');empty.append(studioNode('span',studioPlanFilter==='upcoming'?'Keine offenen Uploads':studioPlanFilter==='blocked'?'Keine Probleme in dieser Auswahl':'Keine Videos in dieser Auswahl','empty-title'),studioNode('p',fixed?'Alle gespeicherten Termine findest du unter „Alle Termine“. Andere Bibliotheksvideos gehören nicht automatisch zu diesem Plan.':studioPlanFilter==='upcoming'?'Neue passende Clips erscheinen hier nach der Suche.':'Sobald sich der Status ändert, erscheint das Video hier.'));container.append(empty);return}
 for(const item of selected){const row=studioNode('article',undefined,'plan-item');const time=studioNode('div',undefined,'plan-time');const when=item.published_at||item.published||item.scheduled_at||item.estimated_at;time.append(studioNode('strong',when?studioDateTime(when):item.status==='uploading'?'Jetzt':'Noch offen'),studioNode('span',item.published_at&&item.status==='published'?'Veröffentlicht':item.status==='uploaded_private'?'Hochgeladen':fixed?'Geplant · Berlin':item.estimated_at?'Geschätzt':'Abhängig vom Status'));if(fixed&&item.expires_at)time.append(studioNode('small',`Fenster bis ${studioDateTime(item.expires_at)}`));row.append(time);
  const imageBox=studioNode('div',undefined,'plan-thumbnail');imageBox.append(studioSafeImage(item.thumbnail_url,item.title||'Clip-Vorschau'));imageBox.append(studioNode('span',(item.streamer||'Clip').slice(0,1),'plan-thumbnail-fallback'));row.append(imageBox);
  const info=studioNode('div',undefined,'plan-info');info.append(studioNode('strong',item.title||'Clip ohne Titel'),studioNode('span',`${item.streamer||'Streamer'} → ${item.target_channel_title||item.target_channel_id||'Ziel noch nicht zugeordnet'}`));if(item.reason){const reason=studioNode('p',item.reason,'plan-reason');info.append(reason)}row.append(info);row.append(studioNode('span',studioPlanStatus(item,s),'plan-status status-'+item.status));
  const job=s.jobs.find(j=>j.id===item.id);if(job?.result?.file){const preview=studioNode('button','Vorschau','plan-preview');preview.type='button';preview.onclick=()=>openPreview(job);row.append(preview)}
  if(!fixed&&job&&['queued','ready','failed'].includes(job.status)){const details=studioNode('details',undefined,'plan-schedule');details.open=studioScheduleOpen.has(job.id);details.append(studioNode('summary','Termin anpassen'),studioScheduleControl(job));details.ontoggle=()=>{if(details.open)studioScheduleOpen.add(job.id);else studioScheduleOpen.delete(job.id)};row.append(details)}
  container.append(row)
 }
}
$('plan-start').onclick=()=>studioPlanAction('start');
$('plan-pause').onclick=()=>studioPlanAction('pause');
$('studio-connect').onclick=async()=>{const button=$('studio-connect');button.disabled=true;try{if(!studioAccountData(studioLatest).oauth_client_configured){openStudioSettings();$('oauth-advanced').open=true;return}await post('youtube-connect');$('account-feedback').textContent='Google-Anmeldung geöffnet. Die Automatik pausiert für die Kontoverbindung.'}catch(e){$('account-feedback').textContent=e.message;show(e.message)}finally{await refresh().catch(()=>{})}};
$('sidebar-settings').onclick=()=>openStudioSettings();
$('studio-open-oauth').onclick=()=>{openStudioSettings();$('oauth-advanced').open=true;$('oauth-advanced').scrollIntoView({block:'nearest'})};
for(const button of document.querySelectorAll('[data-plan-filter]'))button.onclick=()=>{studioPlanFilter=button.dataset.planFilter;studioPlanLimit=24;studioPlanKey='';if(typeof window!=='undefined')window.history.replaceState(null,'','#plan?filter='+studioPlanFilter);if(studioLatest)renderStudioPlan(studioLatest)};


const studioScheduleDrafts=new Map(),studioScheduleOpen=new Set();
function localDateTimeInput(seconds){if(!seconds)return '';const d=new Date(seconds*1000);const pad=v=>String(v).padStart(2,'0');return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`}
function studioScheduleControl(job){
 const form=studioNode('form',undefined,'schedule-control'), label=studioNode('label','Frühestens · Gerätezeit');const input=studioNode('input');input.type='datetime-local';input.id='schedule-'+job.id;label.htmlFor=input.id;input.value=studioScheduleDrafts.has(job.id)?studioScheduleDrafts.get(job.id):localDateTimeInput(job.not_before);
 input.oninput=()=>studioScheduleDrafts.set(job.id,input.value);
 const save=studioNode('button','Termin speichern');save.type='submit';const reset=studioNode('button','Automatisch');reset.type='button';const msg=studioNode('span',undefined,'schedule-message');msg.setAttribute('role','status');
 async function send(timestamp){save.disabled=true;reset.disabled=true;input.blur();try{await post('jobs/schedule',{id:job.id,not_before:timestamp});studioScheduleDrafts.delete(job.id);studioPlanKey='';await refresh();}catch(e){msg.textContent=e.message;show(e.message)}finally{save.disabled=false;reset.disabled=false}}
 form.onsubmit=e=>{e.preventDefault();const timestamp=new Date(input.value).getTime()/1000;if(!input.value||!Number.isFinite(timestamp)){msg.textContent='Bitte Datum und Uhrzeit wählen.';return}if(timestamp<Date.now()/1000-60){msg.textContent='Bitte einen Zeitpunkt in der Zukunft wählen.';return}send(timestamp)};
 reset.onclick=()=>send(0);form.append(label,input,save,reset,msg);return form;
}
let profileLoadedChannel='',profileDirty=false,profileSaving=false,importFile=null,importBusy=false,studioSelectKey='';
function ensureStudioQuotaField(){
 if($('profile-streamer-limits'))return;
 const box=studioNode('div'),label=studioNode('label','Tagesanteile pro Streamer · optional'),input=studioNode('input'),help=studioNode('p','Zum Beispiel papaplatte=5, ohnepixel=5. Für jeden ausgewählten Streamer einen Anteil eintragen. Leer bedeutet: nur das gemeinsame Tageslimit gilt.','form-hint');
 input.id='profile-streamer-limits';input.type='text';input.placeholder='papaplatte=5, ohnepixel=5';input.autocomplete='off';input.spellcheck=false;input.setAttribute('aria-describedby','profile-streamer-limits-help');label.htmlFor=input.id;help.id='profile-streamer-limits-help';box.append(label,input,help);$('profile-streamers').insertAdjacentElement('afterend',box);
}
ensureStudioQuotaField();
function studioProfiles(s){const profiles=s?.studio?.profiles;return Array.isArray(profiles)?profiles:profiles&&Array.isArray(profiles.items)?profiles.items:[]}
function renderStudioProfiles(s){
 const accounts=studioAccountData(s).items||[], key=JSON.stringify(accounts.map(a=>[a.id,a.title]));
 if(key!==studioSelectKey){studioSelectKey=key;for(const id of ['profile-channel','import-channel']){const select=$(id),old=select.value;select.replaceChildren();if(!accounts.length)select.append(new Option('Zuerst einen YouTube-Kanal verbinden',''));for(const account of accounts)select.append(new Option(account.title||account.id,account.id));select.value=accounts.some(a=>a.id===old)?old:(studioAccountData(s).active_id||accounts[0]?.id||'');if(!select.value&&accounts.length)select.value=accounts[0].id;select.disabled=!accounts.length||importBusy&&id==='import-channel'}}
 $('profile-fields').disabled=!accounts.length||profileSaving;
 $('profile-save').disabled=!accounts.length||profileSaving;
 $('import-submit').disabled=!accounts.length||importBusy;
 if(!profileDirty&&(!profileLoadedChannel||profileLoadedChannel!==$('profile-channel').value))loadStudioProfile();
 renderStudioDailyLimit();updateImportNote();
}
function renderStudioDailyLimit(){
 const channel=$('profile-channel').value,profile=studioProfiles(studioLatest).find(p=>p.channel_id===channel);
 const daily=profile?.daily_publish||(channel===studioLatest?.settings?.channel_id?studioLatest?.daily_publish:null),box=$('profile-daily-status');
 box.hidden=!channel;
 if(!channel)return;
 if(!daily){$('profile-daily-count').textContent='Tagesstand noch nicht verfügbar';$('profile-daily-note').textContent='Das gespeicherte Limit gilt pro Kanal und Berliner Kalendertag.';box.dataset.blocked='false';return}
 $('profile-daily-count').textContent=`Heute ${daily.published} / ${daily.limit} hochgeladen`;
 box.dataset.blocked=String(Boolean(daily.blocked));
 const reserved=Number(daily.reserved)||0,legacy=Number(daily.legacy_reserved)||0;
 const held=reserved?` ${reserved} ${reserved===1?'Platz vorsorglich belegt':'Plätze vorsorglich belegt'}${legacy?' · davon '+legacy+' ältere Uploads ohne belegten Zeitpunkt':''}.`:'';
 const split=studioStreamerBudget(profile||studioLatest?.settings);
 const sourceCounts=Object.entries(daily.streamers||{}).map(([login,item])=>`${studioStreamerName(login)}: ${item.published}/${item.limit} hochgeladen${item.reserved?' + '+item.reserved+' belegt':''}${item.blocked?' · Tageslimit belegt':''}`).join(' · ');
 $('profile-daily-note').textContent=(daily.blocked?`${reserved?'Tagesbudget belegt':'Tageslimit erreicht'} · frühestens ${daily.reset_at?studioDateTime(daily.reset_at):'am nächsten Tag um 00:00'} Uhr (Berlin) weiter. Weitere Sperren und Paketabstände gelten weiterhin.`:`${daily.remaining} heute noch möglich. Neuer Kalendertag ab 00:00 Uhr (Berlin).`)+held+(reserved>legacy?' Laufende oder ungeklärte Uploads müssen zuerst abgeschlossen oder abgeglichen werden.':'')+(split?` Tagesaufteilung: ${split}.${sourceCounts?' '+sourceCounts+'.':''} Freie Plätze bleiben beim jeweiligen Streamer.`:'');
}
function loadStudioProfile(){
 if(!studioLatest)return;const channel=$('profile-channel').value,profile=studioProfiles(studioLatest).find(p=>p.channel_id===channel)||{};profileLoadedChannel=channel;profileDirty=false;
 $('profile-content').value=profile.content_type||'clips';$('profile-enabled').checked=Boolean(profile.enabled);$('profile-streamers').value=(profile.streamers||[]).join(', ');$('profile-lookback').value=profile.lookback_hours??168;$('profile-expand').checked=Boolean(profile.auto_expand_lookback);$('profile-max-days').value=(profile.max_lookback_hours??720)/24;$('profile-top').value=profile.top_per_streamer??10;$('profile-batch').value=profile.publish_batch_size??3;$('profile-gap').value=profile.publish_batch_interval_minutes??60;$('profile-daily-limit').value=profile.daily_publish_limit??10;$('profile-kids').checked=Boolean(profile.made_for_kids);updateProfileKind();renderStudioDailyLimit();
 $('profile-streamer-limits').value=Object.entries(profile.streamer_daily_limits||{}).map(([login,limit])=>`${login}=${limit}`).join(', ');
}
function updateProfileKind(){const kind=$('profile-content').value;$('profile-twitch-fields').hidden=kind!=='clips';$('profile-kind-hint').textContent=kind==='clips'?'Dieses Profil sucht Twitch-Clips nach den Regeln unten.':kind==='kids'?'Für fertig importierte Kinder-Videos. Diese Vorlage erzeugt keine Videos. Die YouTube-Kennzeichnung ist vorausgewählt.':'Für fertig importierte Black-Stories-Videos. Diese Vorlage erzeugt keine Geschichten oder Videos.';updateProfileDiscovery()}
function updateProfileDiscovery(){
 const expand=$('profile-expand').checked,isClips=$('profile-content').value==='clips',base=Number($('profile-lookback').value),days=Number($('profile-max-days').value),cap=Math.round(days*24);
 const duration=hours=>hours>=24&&hours%24===0?`${hours/24} ${hours===24?'Tag':'Tage'}`:`${hours} ${hours===1?'Stunde':'Stunden'}`;
 $('profile-expand-limit').hidden=!expand;$('profile-max-days').disabled=!expand||!isClips;
 $('profile-max-days').setCustomValidity(expand&&isClips&&cap<base?'Die Obergrenze muss mindestens dem Zeitfenster entsprechen.':'');
 $('profile-discovery-hint').textContent=expand&&Number.isFinite(base)&&base>0&&Number.isFinite(cap)&&cap>=base?`${duration(base)} → höchstens ${duration(cap)}. Bei leerer Warteschlange wird schrittweise weiter zurückgesucht, bis neue Clips gefunden werden. Die Prüfung vor dem Upload bleibt bestehen.`:expand?'Wähle eine Obergrenze von höchstens 30 Tagen, die mindestens deinem Zeitfenster entspricht.':`Es bleibt beim gewählten Zeitfenster${base>0?' von '+duration(base):''}.`;
}
$('profile-expand').onchange=updateProfileDiscovery;
$('profile-lookback').addEventListener('input',updateProfileDiscovery);
$('profile-max-days').addEventListener('input',updateProfileDiscovery);
$('profile-channel').onchange=()=>{loadStudioProfile();$('profile-feedback').textContent=''};
$('channel-profile-form').addEventListener('input',()=>{profileDirty=true});
$('profile-content').onchange=()=>{profileDirty=true;$('profile-kids').checked=$('profile-content').value==='kids';updateProfileKind()};
$('channel-profile-form').onsubmit=async e=>{
 e.preventDefault();if(profileSaving||!$('profile-channel').value)return;profileSaving=true;$('profile-save').disabled=true;$('profile-save').textContent='Wird gespeichert …';
 const data={channel_id:$('profile-channel').value,content_type:$('profile-content').value,enabled:$('profile-enabled').checked,streamers:$('profile-streamers').value.split(',').map(v=>v.trim().toLowerCase()).filter(Boolean),lookback_hours:Number($('profile-lookback').value),auto_expand_lookback:$('profile-expand').checked,max_lookback_hours:Math.round(Number($('profile-max-days').value)*24),top_per_streamer:Number($('profile-top').value),publish_batch_size:Number($('profile-batch').value),publish_batch_interval_minutes:Number($('profile-gap').value),daily_publish_limit:Number($('profile-daily-limit').value),made_for_kids:$('profile-kids').checked};
 try{data.streamer_daily_limits=studioParseStreamerLimits($('profile-streamer-limits').value,data.streamers);await post('profiles/save',data);if(typeof loaded!=='undefined')loaded=false;profileDirty=false;profileLoadedChannel='';await refresh();$('profile-feedback').textContent='Kanalprofil gespeichert. Änderungen gelten für diesen Kanal.'}catch(err){$('profile-feedback').textContent=err.message;show(err.message)}finally{profileSaving=false;$('profile-fields').disabled=false;$('profile-save').disabled=false;$('profile-save').textContent='Kanalprofil speichern'}
};
function updateImportNote(){const profile=studioProfiles(studioLatest).find(p=>p.channel_id===$('import-channel').value);$('import-publish-note').textContent=studioLatest?.publishing_plan?.exists?'Der Import wird in der Bibliothek gespeichert. Er wird nicht automatisch in den bestehenden Veröffentlichungsplan aufgenommen.':profile?.enabled&&studioLatest?.active?'Dieses Kanalprofil und die Automatik sind aktiv. Nach erfolgreicher Prüfung kann dein importiertes Video automatisch veröffentlicht werden.':'Der Import landet in der Warteschlange. Veröffentlicht wird erst, wenn dieses Kanalprofil und die Automatik aktiviert sind.'}
function setImportFile(file){if(importBusy)return;importFile=null;if(!file)return;if(!/\.mp4$/i.test(file.name)){$('import-feedback').textContent='Bitte eine MP4-Datei wählen.';return}if(file.size>500*1024*1024){$('import-feedback').textContent='Die Datei ist größer als 500 MiB.';return}if(!file.size){$('import-feedback').textContent='Die ausgewählte Datei ist leer.';return}importFile=file;$('import-file-label').textContent=`${file.name} · ${(file.size/1024/1024).toFixed(1)} MiB`;$('import-feedback').textContent='';if(!$('import-title-input').value)$('import-title-input').value=file.name.replace(/\.mp4$/i,'').slice(0,100)}
$('import-file').onchange=()=>setImportFile($('import-file').files[0]);$('import-channel').onchange=updateImportNote;
for(const event of ['dragenter','dragover'])$('import-drop').addEventListener(event,e=>{e.preventDefault();$('import-drop').classList.add('dragging')});
for(const event of ['dragleave','drop'])$('import-drop').addEventListener(event,e=>{e.preventDefault();$('import-drop').classList.remove('dragging');if(event==='drop')setImportFile(e.dataTransfer?.files[0])});
$('video-import-form').onsubmit=async e=>{
 e.preventDefault();if(importBusy)return;if(!importFile){$('import-feedback').textContent='Bitte zuerst ein Video auswählen.';return}const channel=$('import-channel').value,title=$('import-title-input').value.trim();if(!channel||!title){$('import-feedback').textContent='Bitte Zielkanal und Titel angeben.';return}
 importBusy=true;$('import-submit').disabled=true;$('import-submit').textContent='Import läuft …';$('import-channel').disabled=true;$('import-file').disabled=true;$('import-progress-area').hidden=false;$('import-progress').value=0;$('import-progress-number').textContent='0 %';$('import-progress-label').textContent='Datei wird übertragen …';$('import-feedback').textContent='';
 try{await new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest(),params=new URLSearchParams({channel_id:channel,title,description:$('import-description').value});xhr.open('POST','/api/import?'+params);xhr.setRequestHeader('X-ClipMac-Token',token);xhr.setRequestHeader('Content-Type',importFile.type||'application/octet-stream');xhr.timeout=20*60*1000;xhr.upload.onprogress=ev=>{if(ev.lengthComputable){const percent=Math.round(ev.loaded/ev.total*100);$('import-progress').value=percent;$('import-progress-number').textContent=percent+' %';if(percent===100)$('import-progress-label').textContent='Übertragen · Video wird geprüft …'}};xhr.onerror=()=>reject(Error('Verbindung unterbrochen. Prüfe die Warteschlange, bevor du denselben Import wiederholst.'));xhr.ontimeout=()=>reject(Error('Die Antwort dauert zu lange. Prüfe die Warteschlange, bevor du erneut importierst.'));xhr.onload=()=>{let result;try{result=JSON.parse(xhr.responseText)}catch{reject(Error('Die Antwort konnte nicht gelesen werden. Bitte die Warteschlange prüfen.'));return}xhr.status>=200&&xhr.status<300?resolve(result):reject(Error(result.error||'Import fehlgeschlagen.'))};xhr.send(importFile)});$('import-progress').value=100;$('import-progress-number').textContent='100 %';$('import-progress-label').textContent='Import abgeschlossen';$('import-feedback').textContent='Video geprüft und in die Warteschlange aufgenommen.';importFile=null;$('import-file').value='';$('import-file-label').textContent='Video hier ablegen oder auswählen';await refresh()}catch(err){$('import-feedback').textContent=err.message;$('import-progress-label').textContent='Import prüfen';}finally{importBusy=false;$('import-submit').disabled=!$('import-channel').value;$('import-submit').textContent='Video importieren';$('import-channel').disabled=false;$('import-file').disabled=false}
};
function renderStudioReport(s){const report=s.studio?.report;if(!report){$('studio-report').hidden=true;return}$('studio-report').hidden=false;$('report-day').textContent=report.day||'Heute';const counts=report.counts||{};$('daily-counts').replaceChildren();for(const [key,title] of [['published','Veröffentlicht'],['ready','Bereit'],['processing','In Arbeit'],['failed','Fehlgeschlagen'],['blocked','Upload unklar']]){const card=studioNode('div',undefined,'daily-count');card.append(studioNode('strong',String(counts[key]||0)),studioNode('span',title));$('daily-counts').append(card)}const alerts=$('daily-alerts');alerts.replaceChildren();for(const alert of (report.alerts||[]).slice(0,5)){const line=studioNode('p',alert.message,'daily-alert');line.dataset.kind=alert.kind||'info';alerts.append(line)}if(!report.alerts?.length)alerts.append(studioNode('p','Keine aktuellen Betriebshinweise.','daily-clear'))}

/* Workspace navigation is presentation-only: it never changes the active account. */
const studioViews = {
 overview: ['Kanalanalysen', 'Verstehe deine Reichweite und finde heraus, welche Videos funktionieren.'],
 streamers: ['Streamer', 'Vergleiche deine Quellen und sieh alle Videos eines Streamers.'],
 operations: ['Betrieb', 'Automatik, Verarbeitung und Tagesbudget an einem Ort.'],
 plan: ['Warteschlange', 'Sieh, welcher Clip wohin geht, wann er frühestens erscheint und worauf er wartet.'],
 library: ['Videobibliothek', 'Vorschauen ansehen, Schnitte bewerten und konkrete Probleme melden.'],
 channels: ['Kanäle & Regeln', 'Verbinde deine Konten und verwalte jeden Kanal unabhängig.'],
 import: ['Video importieren', 'Übergib einen fertigen Short an den passenden YouTube-Kanal.'],
 integrations: ['Integrationen', 'TikTok-Uploads und deine optionale Telegram-Verbindung.'],
 activity: ['Aktivität', 'Aktuelle Verarbeitung, Betriebshinweise und letzte Ereignisse.']
};
let studioView = 'overview', studioOverviewChannel = '', studioOverviewKey = '';
const studioScrollPositions = new Map();
function studioRoute(hash) {
 const [name, query=''] = (hash || '#overview').slice(1).split('?');
 const aliases = {'publishing-plan':'plan','video-library':'library','channel-hub':'channels','studio-create':'channels','studio-integrations':'integrations','studio-main':'overview'};
 const view=aliases[name] || name;
 return {view:Object.hasOwn(studioViews,view)?view:'overview',filter:new URLSearchParams(query).get('filter')};
}
function showStudioView(focus=true) {
 const route=studioRoute(window.location.hash), changed=route.view!==studioView;
 studioScrollPositions.set(studioView,window.scrollY);
 studioView=route.view;
 for(const panel of document.querySelectorAll('.studio-view'))panel.hidden=panel.id!=='view-'+studioView;
 for(const link of document.querySelectorAll('[data-view]')){
  const selected=link.dataset.view===studioView;link.classList.toggle('selected',selected);
  if(selected)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');
 }
 document.querySelector('.studio-sidebar').dataset.menuOpen='false';$('mobile-nav-toggle').setAttribute('aria-expanded','false');$('mobile-nav-toggle').textContent='Menü öffnen';
 const [title,description]=studioViews[studioView];
 $('page-title').textContent=title;$('page-description').textContent=description;$('breadcrumb-page').textContent=title;
 document.title=title+' · ClipMac Studio';
 if(studioView==='plan'&&['all','upcoming','published','blocked'].includes(route.filter)){
  studioPlanFilter=route.filter;studioPlanKey='';if(studioLatest)renderStudioPlan(studioLatest);
 }
 if(studioLatest&&typeof renderInsights==='function')renderInsights(studioLatest);
 if(studioView!=='library'&&studioView!=='streamers'&&studioView!=='overview'&&typeof gallerySuspendPreview==='function')gallerySuspendPreview();
 if(focus){$('page-title').focus({preventScroll:true});window.scrollTo({top:changed?studioScrollPositions.get(studioView)||0:0,behavior:'instant'})}
}
function studioOverviewModel(s,channelId) {
 const cfg=s.settings||{}, profiles=studioProfiles(s), accounts=studioAccountData(s).items||[];
 const profile=profiles.find(p=>p.channel_id===channelId)||cfg;
 const account=accounts.find(a=>a.id===channelId);
 const jobs=(s.jobs||[]).filter(j=>(j.target_channel_id||cfg.channel_id)===channelId);
 const reports=new Set((s.reports||[]).filter(r=>r.status==='open').map(r=>r.clip_id));
 const problems=jobs.filter(j=>['failed','upload_unknown','policy_blocked'].includes(j.status)||reports.has(j.id));
 const daily=profile.daily_publish||(channelId===cfg.channel_id?s.daily_publish:null);
 const displayedPlan=studioDisplayPlan(s),storedPlan=s.publishing_plan?.exists?s.publishing_plan:null;
 const items=(displayedPlan.items||[]).filter(j=>j.target_channel_id===channelId);
 const upcoming=items.filter(j=>['queued','downloading','editing','ready','uploading','pending_quality','prepared'].includes(j.status)).sort((a,b)=>(a.status==='uploading'?-1:b.status==='uploading'?1:0)||(a.scheduled_at||a.estimated_at||Infinity)-(b.scheduled_at||b.estimated_at||Infinity));
 const workerErrors=Object.values(s.worker_errors||{}).filter(Boolean);
 const channelErrors=Object.entries(s.channel_errors||{}).filter(([key])=>key===channelId||key.startsWith(channelId+':')).map(([,value])=>value);
 const alerts=[...workerErrors.map(String),...channelErrors.map(String)];
 if(s.auth_error)alerts.push(String(s.auth_error));
 const unknown=jobs.filter(j=>j.status==='upload_unknown');
 let title='Bereit für die nächsten Clips',detail='Die Automatik sucht und verarbeitet nach deinen Kanalregeln.',kind='active';
 if(!account){title='Verbinde deinen ersten Kanal';detail='Unter „Kanäle & Regeln“ meldest du dich bei YouTube an und legst den Ablauf fest.';kind='paused'}
 else if(workerErrors.length||channelErrors.length){title='Veröffentlichung braucht Aufmerksamkeit';detail=String(channelErrors[0]||workerErrors[0]);kind='warning'}
 else if(s.auth_running){title='Google-Anmeldung läuft';detail='Schließe die Anmeldung im geöffneten Google-Fenster ab.';kind='paused'}
 else if(storedPlan&&storedPlan.channel_id!==channelId){title='Dieser Kanal gehört nicht zum gespeicherten Plan';detail=`Der aktuelle Veröffentlichungsplan ist an ${displayedPlan.target_channel_title} gebunden. Die Kanalauswahl ändert dieses Ziel nicht.`;kind='paused'}
 else if(storedPlan?.status==='complete'){title='Veröffentlichungsplan abgeschlossen';detail='Alle gespeicherten Termine sind abgeschlossen, zurückgehalten oder verpasst. Es werden keine weiteren Bibliotheksvideos angehängt.';kind='waiting'}
 else if(storedPlan&&!storedPlan.enabled){title='Veröffentlichungsplan pausiert';detail='Die Termine bleiben gespeichert. Unter „Warteschlange“ kannst du den Plan fortsetzen; verpasste Zeitfenster werden nicht nachgeholt.';kind='paused'}
 else if(!s.active){title='Automatik ist pausiert';detail='Deine Warteschlange bleibt gespeichert. Mit „Automatik starten“ setzt du die Verarbeitung fort.';kind='paused'}
 else if(profile.enabled===false){title='Dieses Kanalprofil ist deaktiviert';detail='Andere aktivierte Kanäle können weiterlaufen. Die Regeln dieses Kanals findest du unter „Kanäle & Regeln“.';kind='paused'}
 else if(account.connected===false){title='YouTube-Anmeldung fehlt';detail='Verbinde diesen Kanal erneut, bevor seine Videos veröffentlicht werden können.';kind='warning'}
 else if(unknown.length){title='Ein Upload muss geprüft werden';detail='YouTube hat den Empfang noch nicht eindeutig bestätigt. Der Clip wird nicht erneut hochgeladen.';kind='warning'}
 else if(channelId===cfg.channel_id&&s.upload_blocked_until*1000>Date.now()){
  title='YouTube nimmt gerade keine weiteren Uploads an';detail='Nächster Versuch frühestens '+studioDateTime(s.upload_blocked_until)+' Uhr (Berlin).';kind='waiting';
 }
 else if(daily?.blocked){title=daily.reserved?'Tagesbudget ist belegt':'Tageslimit erreicht';detail=`${daily.published} von ${daily.limit} heute hochgeladen${daily.reserved?' · '+daily.reserved+' weitere Plätze reserviert':''}. Weiter frühestens ${daily.reset_at?studioDateTime(daily.reset_at)+' Uhr (Berlin)':'am nächsten Berliner Kalendertag'}; weitere Prüfungen gelten.`;kind='waiting'}
 else if(profile.publish_enabled===false){title='Veröffentlichung ist ausgeschaltet';detail='Clips können vorbereitet werden. Öffentliche Uploads sind für diesen Kanal ausgeschaltet.';kind='paused'}
 else if(jobs.some(j=>j.status==='uploading')){title='Ein Video wird hochgeladen';detail='Der nächste Clip wartet, bis der laufende Upload abgeschlossen ist.'}
 else if(storedPlan){
  const next=storedPlan.next_at;title=next?'Nächster Plantermin '+studioDateTime(next):'Veröffentlichungsplan aktiv';detail='Gespeicherte Zeitfenster in Berlin. Nur geprüfte Clips werden veröffentlicht; Fehler bei einem Clip stoppen nicht die übrigen Termine.';
 }
 else if(upcoming.length){
  const next=upcoming.find(j=>j.estimated_at);
  title=next?'Nächster Upload voraussichtlich '+studioDateTime(next.estimated_at):'Clips werden vorbereitet';
  detail=next?'Uhrzeit in Berlin · Verarbeitung, Verbindung und Prüfungen können den Termin verschieben.':upcoming[0].reason||'Ein Zeitpunkt folgt nach erfolgreichem Schnitt und Prüfung.';
 }
 else {title='Wartet auf passende Clips';detail='Die Automatik prüft deine Quellen nach den gespeicherten Suchregeln.'}
 if(unknown.length)alerts.push(`${unknown.length} Upload${unknown.length===1?'':'s'} ohne eindeutige Empfangsbestätigung. Vor einem erneuten Upload abgleichen.`);
 return {jobs,profile,account,daily,upcoming,problems:storedPlan?items.filter(j=>['held','missed','upload_unknown'].includes(j.status)):problems,alerts,title,detail,kind,
  ready:storedPlan?items.filter(j=>j.status==='prepared').length:jobs.filter(j=>j.status==='ready').length,
  processing:storedPlan?items.filter(j=>j.status==='pending_quality').length:jobs.filter(j=>['queued','downloading','editing'].includes(j.status)).length};
}
function openStudioSettings(){if(studioLatest&&typeof loadAdvancedSettings==='function')loadAdvancedSettings(studioLatest);$('settings-dialog').showModal()}
function studioCadence(cfg){const size=Number(cfg.publish_batch_size)||1;if(size>1)return `Bis zu ${size} Videos je ${Number(cfg.publish_batch_interval_minutes)||60} Minuten.`;const gap=Number(cfg.publish_interval_minutes)||0;return gap?`Einzeluploads mit mindestens ${gap} Minuten Abstand.`:'Einzeluploads ohne zusätzlichen Mindestabstand.'}
function studioFillChannelSelect(id,accounts,value,emptyLabel) {
 const select=$(id),key=JSON.stringify(accounts.map(a=>[a.id,a.title]));
 if(select.dataset.items!==key){select.replaceChildren();if(emptyLabel)select.append(new Option(emptyLabel,''));for(const a of accounts)select.append(new Option(a.title||a.id,a.id));select.dataset.items=key}
 select.value=value;
}
function renderStudioOverview(s) {
 const accounts=studioAccountData(s).items||[];
 if(!accounts.some(a=>a.id===studioOverviewChannel))studioOverviewChannel=studioAccountData(s).active_id||accounts[0]?.id||'';
 studioFillChannelSelect('overview-channel',accounts,studioOverviewChannel,accounts.length?null:'Kein Kanal verbunden');
 studioFillChannelSelect('plan-channel',accounts,studioPlanChannel,'Alle Kanäle');
 const model=studioOverviewModel(s,studioOverviewChannel),daily=model.daily;
 $('overview-run-heading').textContent=model.title;$('overview-run-detail').textContent=model.detail;$('overview-run').dataset.kind=model.kind;
 $('overview-published').textContent=daily?`${daily.published} / ${daily.limit}`:'—';
 $('overview-ready').textContent=model.ready;$('overview-processing').textContent=model.processing;$('overview-problems').textContent=model.problems.length;
 $('overview-budget-total').textContent=daily?`${daily.remaining} Plätze frei`:'Noch kein Tagesstand';
 $('overview-budget-note').textContent=daily?`Maximal ${daily.limit} pro Berliner Kalendertag${daily.reserved?' · '+daily.reserved+' reserviert':''}. ${studioCadence({...s.settings,...model.profile})}`:'Verbinde einen Kanal, um seine Regeln und das Tagesbudget zu sehen.';
 const sourceKey=JSON.stringify(daily?.streamers||{});
 if($('overview-sources').dataset.key!==sourceKey){
  $('overview-sources').dataset.key=sourceKey;$('overview-sources').replaceChildren();
  for(const [login,budget] of Object.entries(daily?.streamers||{})){
   const row=studioNode('div',undefined,'budget-source');const label=studioNode('div',undefined,'budget-source-label');label.append(studioNode('strong',studioStreamerName(login)),studioNode('span',`${budget.published} / ${budget.limit}`));
   const progress=studioNode('progress');progress.max=Math.max(1,budget.limit);progress.value=Math.min(budget.limit,budget.used??budget.published+(budget.reserved||0));progress.setAttribute('aria-label',`${studioStreamerName(login)}: ${budget.published} hochgeladen, ${budget.reserved||0} reserviert, Limit ${budget.limit}`);
   row.append(label,progress,studioNode('small',budget.blocked?'Tagesanteil belegt':`${budget.remaining} Plätze im Quellenanteil frei`));$('overview-sources').append(row);
  }
 }
 const upcoming=model.upcoming.slice(0,4),key=JSON.stringify(upcoming);
 if(key!==studioOverviewKey){studioOverviewKey=key;const list=$('overview-upcoming');list.replaceChildren();
  if(!upcoming.length){const empty=studioNode('div',undefined,'plan-empty');empty.append(studioNode('strong','Hier erscheinen deine nächsten Shorts.'),studioNode('p',s.publishing_plan?.exists?'In dieser Auswahl stehen keine weiteren Plantermine an. Alle Termine und Prüffälle findest du in der Warteschlange.':'Passende Clips werden nach der Suche vorbereitet. Fertige Videos kannst du auch importieren.'));list.append(empty)}
  for(const item of upcoming){const row=studioNode('article',undefined,'overview-clip'),thumb=studioNode('div',undefined,'plan-thumbnail');thumb.append(studioSafeImage(item.thumbnail_url,''));
   const info=studioNode('div',undefined,'overview-clip-info');info.append(studioNode('strong',item.title||'Clip ohne Titel'),studioNode('span',`${item.streamer||'Import'} · ${item.scheduled_at?studioDateTime(item.scheduled_at)+' · geplant':item.estimated_at?studioDateTime(item.estimated_at)+' · geschätzt':studioPlanStatus(item,s)}`));
   if((item.fixed||!item.estimated_at)&&item.reason)info.append(studioNode('small',item.reason));row.append(thumb,info);
   const job=model.jobs.find(j=>j.id===item.id);if(job?.result?.file){const button=studioNode('button','Vorschau');button.type='button';button.setAttribute('aria-label','Vorschau: '+(item.title||'Clip'));button.onclick=()=>openPreview(job);row.append(button)}else row.append(studioNode('span',studioStatus[item.status]||item.status,'plan-status status-'+item.status));list.append(row);
  }
 }
 $('overview-attention').hidden=!model.alerts.length;
 const alertKey=JSON.stringify(model.alerts);if($('overview-alerts').dataset.key!==alertKey){$('overview-alerts').dataset.key=alertKey;$('overview-alerts').replaceChildren();for(const line of model.alerts.slice(0,4))$('overview-alerts').append(studioNode('p',line,'daily-alert'))}
}
function studioConnection(ok) {
 const state=$('connection-state');if(!state)return;
 state.textContent=ok?'Live verbunden':'Verbindung unterbrochen';state.dataset.online=String(ok);$('connection-warning').hidden=ok;
 if(ok)state.title='Zuletzt aktualisiert: '+new Intl.DateTimeFormat('de-DE',{timeZone:'Europe/Berlin',hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(new Date());
}
function initializeStudioNavigation() {
 window.addEventListener('hashchange',()=>showStudioView());
 $('mobile-nav-toggle').onclick=()=>{const open=$('mobile-nav-toggle').getAttribute('aria-expanded')!=='true';$('mobile-nav-toggle').setAttribute('aria-expanded',String(open));$('mobile-nav-toggle').textContent=open?'Menü schließen':'Menü öffnen';document.querySelector('.studio-sidebar').dataset.menuOpen=String(open)};
 $('overview-channel').onchange=()=>{studioOverviewChannel=$('overview-channel').value;studioOverviewKey='';if(studioLatest)renderStudioOverview(studioLatest)};
 $('plan-channel').onchange=()=>{studioPlanChannel=$('plan-channel').value;studioPlanLimit=24;studioPlanKey='';if(studioLatest)renderStudioPlan(studioLatest)};
 $('plan-more').onclick=()=>{studioPlanLimit+=24;studioPlanKey='';if(studioLatest)renderStudioPlan(studioLatest)};
 showStudioView(false);
}
if(typeof window!=='undefined')initializeStudioNavigation();
