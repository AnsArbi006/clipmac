/* Studio uses the same local authenticated API as the existing dashboard. */
let studioLatest = null, studioPlanFilter = 'upcoming', studioAccountsKey = '', studioPlanKey = '';
const studioDateTime = value => new Intl.DateTimeFormat('de-DE', {timeZone:'Europe/Berlin',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(new Date(value*1000));
const studioStatus = {queued:'In Vorbereitung',downloading:'Wird geladen',editing:'Wird geschnitten',ready:'Bereit',uploading:'Upload läuft',published:'Veröffentlicht',uploaded_private:'Sichtbarkeit prüfen',upload_unknown:'Upload prüfen',failed:'Fehlgeschlagen',policy_blocked:'Filter prüfen',skipped:'Übersprungen'};
function studioNode(tag,text,cls){return el(tag,text,cls)}
function studioSafeImage(url,title){const img=studioNode('img');img.alt=title;img.width=120;img.height=68;img.loading='lazy';if(typeof url==='string'&&(url.startsWith('https://')||url==='/dev-thumbnail.svg'))img.src=url;else img.hidden=true;img.onerror=()=>{img.hidden=true};return img}
function studioFallbackPlan(s){return {paused:!s.active,per_batch:s.settings.publish_batch_size||1,interval_minutes:s.settings.publish_batch_interval_minutes||60,next_window_at:s.next_publish,timezone:'Europe/Berlin',items:s.jobs.map(j=>({id:j.id,title:j.result?.metadata?.title||j.clip.title,streamer:j.clip.broadcaster_name,thumbnail_url:j.clip.thumbnail_url,status:j.status,target_channel_id:j.target_channel_id||s.settings.channel_id,target_channel_title:j.target_channel_title||s.settings.channel_title,estimated_at:null,published_at:j.published,reason:j.error||''}))}}
function studioAccountData(s){return s.studio?.accounts||{items:s.settings.channel_id?[{id:s.settings.channel_id,title:s.settings.channel_title,active:true,connected:s.youtube_connected}]:[],active_id:s.settings.channel_id,oauth_client_configured:s.youtube_client}}
function renderStudio(s){
 studioLatest=s;
 $('studio-date').textContent=new Intl.DateTimeFormat('de-DE',{timeZone:'Europe/Berlin',weekday:'long',day:'numeric',month:'long'}).format(new Date());
 const hours=Number(s.settings.lookback_hours||0);$('lookback-display').textContent=hours>=24&&hours%24===0?`${hours/24} Tage`:`${hours} Stunden`;
 const accountData=studioAccountData(s), accounts=accountData.items||[];
 $('sidebar-accounts').textContent=accounts.length;$('accounts-total').textContent=accounts.length;
 const authBusy=Boolean(s.auth_running),inflight=s.jobs.some(j=>j.status==='uploading');
 $('studio-connect').disabled=authBusy||inflight;
 $('studio-connect').textContent=authBusy?'Anmeldung bei Google läuft …':'+ YouTube-Kanal verbinden';
 $('connect-help').textContent=authBusy?'Wähle im geöffneten Google-Fenster dein Konto und den gewünschten YouTube-Kanal.':inflight?'Ein Upload läuft. Verbinde einen weiteren Kanal, sobald er abgeschlossen ist.':accountData.oauth_client_configured?'Google-Anmeldung genügt. Die OAuth-App ist bereits eingerichtet; die Google-Konsole brauchst du dafür nicht erneut.':'Für den ersten Kanal muss die OAuth-App einmal eingerichtet werden. Danach kannst du weitere Kanäle direkt hier verbinden.';
 $('studio-google-setup').open=!accountData.oauth_client_configured;
 const key=JSON.stringify([accounts,accountData.active_id,s.active,authBusy,inflight]);
 if(key!==studioAccountsKey){studioAccountsKey=key;const list=$('channel-list');list.replaceChildren();
  if(!accounts.length){const empty=studioNode('div',undefined,'channel-empty');empty.append(studioNode('strong','Dein erster Kanal wartet.'),studioNode('p','Verbinde YouTube und lege fest, wohin neue Clips veröffentlicht werden.'));list.append(empty)}
  for(const account of accounts){const active=account.active||account.id===accountData.active_id;const card=studioNode('article',undefined,'channel-card'+(active?' active':''));const identity=studioNode('div',undefined,'channel-identity');identity.append(studioNode('span',(account.title||'Y').slice(0,1).toUpperCase(),'channel-avatar'));const text=studioNode('div');text.append(studioNode('strong',account.title||account.id),studioNode('span',account.connected===false?'Anmeldung fehlt':active?'Aktives Veröffentlichungsziel':'Verbunden · inaktiv','channel-state'));identity.append(text);card.append(identity);
   if(active){card.append(studioNode('span','Aktiv','channel-badge'))}else{const button=studioNode('button','Als Ziel wählen');button.type='button';button.disabled=s.active||authBusy||inflight;button.title=s.active?'Zum Kanalwechsel zuerst die Automatik pausieren.':'';button.onclick=async()=>{button.disabled=true;try{await post('accounts/activate',{channel_id:account.id});$('account-feedback').textContent='Aktives Ziel geändert. Bestehende Clips behalten ihren Zielkanal.'}catch(e){$('account-feedback').textContent=e.message;show(e.message)}finally{await refresh().catch(()=>{})}};card.append(button)}
   list.append(card)
  }
 }
 renderStudioPlan(s);
}
function renderStudioPlan(s){
 const plan=s.studio?.plan||studioFallbackPlan(s),items=[...(plan.items||[])];
 const present=new Set(items.map(j=>j.id));
 const names=new Map((studioAccountData(s).items||[]).map(a=>[a.id,a.title]));
 for(const job of s.jobs){if(present.has(job.id)||!['published','uploaded_private','policy_blocked'].includes(job.status))continue;items.push({id:job.id,title:job.result?.metadata?.title||job.clip.title,streamer:job.clip.broadcaster_name,thumbnail_url:job.clip.thumbnail_url,status:job.status,target_channel_id:job.target_channel_id,target_channel_title:names.get(job.target_channel_id)||job.target_channel_id||'Ziel nicht erfasst',published_at:job.published,reason:job.error||''})}
 if(studioPlanFilter==='published')items.sort((a,b)=>(b.published_at||b.published||0)-(a.published_at||a.published||0));
 $('plan-timezone').textContent=plan.timezone||'Europe/Berlin';
 const blocked=s.publish_stage||Object.keys(s.worker_errors||{}).join(', ');
 const next=plan.next_window_at||s.next_publish;
 $('plan-next').textContent=plan.paused?'Automatik pausiert':blocked?blocked:next&&next*1000>Date.now()?`Nächstes Fenster · ${studioDateTime(next)}`:'Nächstes Fenster · sobald Clips bereit sind';
 $('plan-explainer').textContent=plan.paused?'Deine Warteschlange bleibt gespeichert. Starte die Automatik, wenn es weitergehen soll.':`Bis zu ${plan.per_batch||s.settings.publish_batch_size||1} Videos je ${plan.interval_minutes||s.settings.publish_batch_interval_minutes||60} Minuten · nacheinander hochgeladen`;
 const statusGroups={upcoming:['queued','downloading','editing','ready','uploading'],published:['published','uploaded_private'],blocked:['failed','upload_unknown','policy_blocked']};
 const selected=items.filter(j=>statusGroups[studioPlanFilter].includes(j.status)).slice(0,12);
 const itemCount=items.filter(j=>statusGroups[studioPlanFilter].includes(j.status)).length;$('plan-count').textContent=`${itemCount} ${itemCount===1?'Video':'Videos'}`;
 for(const button of document.querySelectorAll('[data-plan-filter]'))button.setAttribute('aria-pressed',String(button.dataset.planFilter===studioPlanFilter));
 const key=JSON.stringify([selected,studioPlanFilter]);if(key===studioPlanKey)return;studioPlanKey=key;
 const container=$('plan-items');container.replaceChildren();
 if(!selected.length){const empty=studioNode('div',undefined,'plan-empty');empty.append(studioNode('span',studioPlanFilter==='upcoming'?'Keine offenen Uploads':studioPlanFilter==='blocked'?'Keine Probleme in dieser Auswahl':'Noch keine Veröffentlichungen','empty-title'),studioNode('p',studioPlanFilter==='upcoming'?'Neue passende Clips erscheinen hier nach der Suche.':'Sobald sich der Status ändert, erscheint das Video hier.'));container.append(empty);return}
 for(const item of selected){const row=studioNode('article',undefined,'plan-item');const time=studioNode('div',undefined,'plan-time');const when=item.published_at||item.published||item.estimated_at;time.append(studioNode('strong',when?studioDateTime(when):item.status==='uploading'?'Jetzt':'Noch offen'),studioNode('span',item.status==='published'?'Veröffentlicht':item.status==='uploaded_private'?'Hochgeladen':item.estimated_at?'Geschätzt':'Abhängig vom Status'));row.append(time);
  const imageBox=studioNode('div',undefined,'plan-thumbnail');imageBox.append(studioSafeImage(item.thumbnail_url,item.title||'Clip-Vorschau'));imageBox.append(studioNode('span',(item.streamer||'Clip').slice(0,1),'plan-thumbnail-fallback'));row.append(imageBox);
  const info=studioNode('div',undefined,'plan-info');info.append(studioNode('strong',item.title||'Clip ohne Titel'),studioNode('span',`${item.streamer||'Streamer'} → ${item.target_channel_title||item.target_channel_id||'Ziel noch nicht zugeordnet'}`));if(item.reason){const reason=studioNode('p',item.reason,'plan-reason');info.append(reason)}row.append(info);row.append(studioNode('span',studioStatus[item.status]||item.status,'plan-status status-'+item.status));
  const job=s.jobs.find(j=>j.id===item.id);if(job?.result?.file){const preview=studioNode('button','Vorschau','plan-preview');preview.type='button';preview.onclick=()=>openPreview(job);row.append(preview)}
  container.append(row)
 }
}
$('studio-connect').onclick=async()=>{const button=$('studio-connect');button.disabled=true;try{if(!studioAccountData(studioLatest).oauth_client_configured){$('settings-dialog').showModal();$('oauth-advanced').open=true;return}await post('youtube-connect');$('account-feedback').textContent='Google-Anmeldung geöffnet. Die Automatik pausiert für die Kontoverbindung.'}catch(e){$('account-feedback').textContent=e.message;show(e.message)}finally{await refresh().catch(()=>{})}};
$('sidebar-settings').onclick=()=>$('settings-dialog').showModal();
$('studio-open-oauth').onclick=()=>{$('settings-dialog').showModal();$('oauth-advanced').open=true;$('oauth-advanced').scrollIntoView({block:'nearest'})};
for(const button of document.querySelectorAll('[data-plan-filter]'))button.onclick=()=>{studioPlanFilter=button.dataset.planFilter;studioPlanKey='';if(studioLatest)renderStudioPlan(studioLatest)};
for(const link of document.querySelectorAll('.studio-sidebar nav a'))link.onclick=()=>{for(const l of document.querySelectorAll('.studio-sidebar nav a'))l.classList.toggle('selected',l===link)};
