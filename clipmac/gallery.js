let galleryState=null, galleryFilter='all', galleryLimit=24, previewClipId=null, previewReviewKey='';
const galleryControls={query:'',creator:'',sort:'recent'};
const galleryCards=new Map();
const galleryWorkingStatuses=new Set(['queued','downloading','editing','uploading']);
const galleryProblemStatuses=new Set(['failed','upload_unknown','policy_blocked']);
const playSvg='<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m9 5 11 7-11 7V5Z" fill="currentColor"/></svg>';
function hasOpenReport(s,id){return (s.reports||[]).some(r=>r.clip_id===id&&r.status==='open')}
function currentRating(s,id){return (s.learning?.ratings||[]).find(r=>r.clip_id===id&&r.current_revision)?.value}
function galleryStatusLabel(job,s){
  if(hasOpenReport(s,job.id)&&['queued','downloading','editing','ready','failed'].includes(job.status))return 'Problem gemeldet';
  if(job.status==='policy_blocked')return 'Prüfung erforderlich';
  return labels[job.status]||job.status;
}
function galleryMatches(job,s){
  const text=[job.result?.metadata?.title,job.clip.title,job.clip.broadcaster_name,job.clip.streamer_login].join(' ').toLocaleLowerCase('de');
  if(galleryControls.query&&!text.includes(galleryControls.query.toLocaleLowerCase('de')))return false;
  if(galleryControls.creator&&job.clip.broadcaster_name!==galleryControls.creator)return false;
  if(galleryFilter==='unrated')return Boolean(job.result?.file)&&!currentRating(s,job.id)&&job.status!=='skipped';
  if(galleryFilter==='ready')return job.status==='ready';
  if(galleryFilter==='working')return galleryWorkingStatuses.has(job.status);
  if(galleryFilter==='published')return ['published','uploaded_private'].includes(job.status);
  if(galleryFilter==='problems')return hasOpenReport(s,job.id)||galleryProblemStatuses.has(job.status);
  return true;
}
function galleryThumbnailUrl(value,development=false){
  // The synthetic image is an existing development-only route, never a production fallback.
  if(development&&value==='/dev-thumbnail.svg')return value;
  try{const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password?url.href:null}catch{return null}
}
function gallerySourceUrl(value){
  try{const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password&&(url.hostname==='twitch.tv'||url.hostname.endsWith('.twitch.tv'))?url.href:null}catch{return null}
}
function galleryReviewKey(job,s){
  return JSON.stringify([job.status,job.result?.file,(s.learning?.ratings||[]).filter(r=>r.clip_id===job.id),s.learning?.performance?.[job.id]]);
}
function galleryCardKey(job,s){
  return JSON.stringify([job,(s.reports||[]).filter(r=>r.clip_id===job.id),galleryReviewKey(job,s),Boolean(s.development)]);
}
function markGalleryControls(container){
  for(const [index,control] of [...container.querySelectorAll('button,a,summary')].entries()){
    if(!control.dataset.galleryFocus)control.dataset.galleryFocus=control.dataset.value?'rating-'+control.dataset.value:(control.tagName+':'+(control.getAttribute('aria-label')||control.textContent.trim()||index));
  }
}
function galleryInteractionSnapshot(container){
  const active=document.activeElement;
  return {focus:container.contains(active)?active.dataset.galleryFocus:null,details:[...container.querySelectorAll('details')].map(d=>({label:d.querySelector('summary')?.textContent,open:d.open}))};
}
function restoreGalleryInteraction(container,snapshot){
  for(const details of container.querySelectorAll('details')){
    const prior=snapshot.details.find(d=>d.label===details.querySelector('summary')?.textContent);
    if(prior)details.open=prior.open;
  }
  if(snapshot.focus)[...container.querySelectorAll('[data-gallery-focus]')].find(control=>control.dataset.galleryFocus===snapshot.focus)?.focus({preventScroll:true});
}
function invalidateGallery(){previousJobsKey='';galleryLimit=24;if(galleryState)renderGallery(galleryState)}
for(const button of document.querySelectorAll('[data-filter]'))button.onclick=()=>{galleryFilter=button.dataset.filter;invalidateGallery()};
$('clip-search').oninput=()=>{galleryControls.query=$('clip-search').value.trim();invalidateGallery()};
$('creator-filter').onchange=()=>{galleryControls.creator=$('creator-filter').value;invalidateGallery()};
$('clip-sort').onchange=()=>{galleryControls.sort=$('clip-sort').value;invalidateGallery()};
$('load-more').onclick=()=>{galleryLimit+=24;previousJobsKey='';if(galleryState)renderGallery(galleryState)};
$('open-settings').onclick=()=>typeof openStudioSettings==='function'?openStudioSettings():$('settings-dialog').showModal();
$('close-settings').onclick=()=>$('settings-dialog').close();
$('preview-close').onclick=()=>$('preview-dialog').close();
$('preview-dialog').addEventListener('close',()=>{$('preview-video').pause();$('preview-video').removeAttribute('src');$('preview-video').load();previewClipId=null;previewReviewKey=''});
$('preview-report').onclick=()=>{const job=galleryState?.jobs.find(j=>j.id===previewClipId);$('preview-dialog').close();if(job)openReport(job)};
function updatePreviewReview(){
  if(!previewClipId)return;
  const job=galleryState.jobs.find(j=>j.id===previewClipId);if(!job)return;
  const review=$('preview-review'), key=galleryReviewKey(job,galleryState);
  if(key===previewReviewKey&&!review.querySelector('button:disabled'))return;
  const interaction=galleryInteractionSnapshot(review);
  review.replaceChildren();renderLearning(review,job,galleryState.learning||{});markGalleryControls(review);
  previewReviewKey=key;restoreGalleryInteraction(review,interaction);
}
function openPreview(job){
  previewClipId=job.id;previewReviewKey='';$('preview-title').textContent=job.result?.metadata?.title||job.clip.title||job.id;
  $('preview-video').src='/video/'+encodeURIComponent(job.id);updatePreviewReview();$('preview-dialog').showModal();$('preview-close').focus({preventScroll:true});$('preview-dialog').scrollTop=0;
}
function renderGallery(s){
  galleryState=s;
  const names=[...new Set(s.jobs.map(j=>j.clip.broadcaster_name).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
  const selector=$('creator-filter');
  if(selector.dataset.names!==JSON.stringify(names)){
    if(galleryControls.creator&&!names.includes(galleryControls.creator))galleryControls.creator='';
    selector.replaceChildren(new Option('Alle Streamer',''),...names.map(n=>new Option(n,n)));selector.value=galleryControls.creator;selector.dataset.names=JSON.stringify(names);
  }
  const jobsKey=JSON.stringify([s.jobs,s.reports,s.learning,galleryFilter,galleryControls,galleryLimit,Boolean(s.development)]);
  if(jobsKey===previousJobsKey)return;previousJobsKey=jobsKey;
  const all=s.jobs.filter(j=>galleryMatches(j,s)).sort(galleryControls.sort==='views'?(a,b)=>(b.clip.view_count||0)-(a.clip.view_count||0):(a,b)=>b.created-a.created);
  const visible=all.slice(0,galleryLimit), visibleIds=new Set(visible.map(job=>job.id));
  $('library-count').textContent=s.jobs.length;
  const finished=s.jobs.filter(j=>Boolean(j.result?.file)).length, working=s.jobs.filter(j=>galleryWorkingStatuses.has(j.status)).length;
  $('library-subtitle').textContent=`${finished} fertige Schnitte · ${working} in Arbeit · Vorschau öffnen und Schnitt bewerten.`;
  for(const button of document.querySelectorAll('[data-filter]'))button.setAttribute('aria-pressed',String(button.dataset.filter===galleryFilter));
  const jobs=$('jobs');
  for(const [id,card] of galleryCards)if(!visibleIds.has(id)){card.node.remove();galleryCards.delete(id)}
  jobs.querySelector('.gallery-empty')?.remove();
  if(!all.length){const empty=el('div',undefined,'empty gallery-empty');empty.append(el('b','Keine Clips in dieser Auswahl.'),el('p',s.jobs.length?'Wähle einen anderen Filter oder ändere deinen Suchbegriff.':'Neue Clips erscheinen hier nach der nächsten Suche.'));jobs.append(empty)}
  for(const [index,job] of visible.entries()){
    const key=galleryCardKey(job,s), prior=galleryCards.get(job.id);
    let node=prior?.node, interaction=null;
    if(!prior||prior.key!==key||node.querySelector('.rating-button:disabled')){
      if(node)interaction=galleryInteractionSnapshot(node);
      const next=videoCard(job,s);
      if(node)node.replaceWith(next);node=next;
      galleryCards.set(job.id,{key,node});
    }
    // Do not detach unchanged cards: polling must retain keyboard focus and open details.
    if(jobs.children[index]!==node){
      if(!interaction)interaction=galleryInteractionSnapshot(node);
      jobs.insertBefore(node,jobs.children[index]||null);
    }
    if(interaction)restoreGalleryInteraction(node,interaction);
  }
  $('visible-count').textContent=`${Math.min(galleryLimit,all.length)} von ${all.length} Clips`;
  $('load-more').hidden=all.length<=galleryLimit;
  updatePreviewReview();
}
function videoCard(job,s){
  const title=job.result?.metadata?.title||job.clip.title||job.id, hasFile=Boolean(job.result?.file);
  const imported=job.clip.source_kind==='manual_import';
  const row=el('article',undefined,'job video-card');row.dataset.status=job.status;row.dataset.clipId=job.id;
  const sourceUrl=gallerySourceUrl(job.clip.url);
  const thumbnail=el(hasFile?'button':sourceUrl?'a':'div',undefined,'video-thumbnail');
  if(hasFile){thumbnail.type='button';thumbnail.setAttribute('aria-label','Fertigen Schnitt ansehen: '+title);thumbnail.onclick=()=>openPreview(job)}
  else if(sourceUrl){thumbnail.setAttribute('aria-label','Originalclip auf Twitch: '+title);thumbnail.href=sourceUrl;thumbnail.target='_blank';thumbnail.rel='noopener noreferrer'}
  thumbnail.dataset.galleryFocus='preview';
  const placeholder=el('span',undefined,'thumbnail-placeholder');placeholder.innerHTML=playSvg;placeholder.append(el('span',imported?'Importierter Film':'Kein Vorschaubild'));thumbnail.append(placeholder);
  const remote=galleryThumbnailUrl(job.clip.thumbnail_url,s.development);
  if(remote){
    const img=el('img');img.alt=(s.development&&remote==='/dev-thumbnail.svg'?'Synthetische Demo':imported?'Videovorschau':'Twitch-Originalvorschau')+': '+title;
    img.loading='lazy';img.decoding='async';img.width=640;img.height=360;img.src=remote;
    img.onload=()=>placeholder.hidden=true;img.onerror=()=>{img.hidden=true;placeholder.hidden=false;placeholder.lastChild.textContent='Kein Vorschaubild'};thumbnail.append(img);
  }
  const held=hasOpenReport(s,job.id)&&['queued','downloading','editing','ready','failed'].includes(job.status);
  thumbnail.append(el('span',galleryStatusLabel(job,s),'thumbnail-status status-'+(held?'failed':job.status)));
  if(hasFile||sourceUrl){const play=el('span',undefined,'thumbnail-play');play.innerHTML=playSvg;thumbnail.append(play)}
  thumbnail.append(el('span',s.development&&remote==='/dev-thumbnail.svg'?'Synthetische Demo':imported?'Import':'Original · Twitch','thumbnail-source'));
  const seconds=Math.max(0,Math.round(Number(job.clip.duration)||0));
  if(seconds)thumbnail.append(el('span',`${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`,'thumbnail-duration'));
  row.append(thumbnail);
  const body=el('div',undefined,'video-card-body');
  const heading=el('h3',title,'job-title');heading.title=title;body.append(heading);
  const byline=el('div',undefined,'creator-line');const creator=job.clip.broadcaster_name||'Unbekannte Quelle';
  byline.append(el('span',creator.slice(0,1).toUpperCase(),'creator-avatar'),el('span',creator,'creator-name'));
  if(!imported)byline.append(el('span',Number(job.clip.view_count||0).toLocaleString('de-DE')+' Twitch-Aufrufe','source-views'));body.append(byline);
  if(hasFile){const preview=el('button','Schnitt ansehen','card-preview-button');preview.type='button';preview.dataset.galleryFocus='view-cut';preview.onclick=()=>openPreview(job);body.append(preview)}
  if(job.error){const details=el('details',undefined,'job-error');details.append(el('summary',job.status==='policy_blocked'?'Grund der Prüfung':'Hinweis zur Verarbeitung'),el('small',job.error));body.append(details)}
  renderLearning(body,job,s.learning||{});
  if(!hasFile){
    const note=galleryWorkingStatuses.has(job.status)?'Die Vorschau des Schnitts erscheint nach der Verarbeitung.':job.status==='skipped'?'Dieser Clip wurde übersprungen.':galleryProblemStatuses.has(job.status)?'Die Verarbeitung benötigt eine Prüfung.':'Noch kein fertiger Schnitt vorhanden.';
    body.append(el('p',note,'preparing-note'));
  }
  const actions=el('div',undefined,'buttons card-actions');const report=el('button','Problem melden');report.type='button';report.onclick=()=>openReport(job);actions.append(report);
  if(job.youtube_id){const link=el('a','YouTube ↗','linkbutton');link.href='https://youtu.be/'+encodeURIComponent(job.youtube_id);link.target='_blank';link.rel='noopener noreferrer';actions.append(link)}
  for(const [states,route,text] of [[['failed'],'retry','Erneut schneiden'],[['queued','failed','ready'],'skip','Überspringen']])if(states.includes(job.status)){const button=el('button',text);button.type='button';button.onclick=()=>post(route,{id:job.id}).catch(e=>show(e.message));actions.append(button)}
  if(job.status==='upload_unknown'){const button=el('button','YouTube-ID übernehmen');button.type='button';button.onclick=()=>{const id=prompt('Falls bereits auf YouTube vorhanden: 11-stellige Video-ID eingeben.');if(id)post('reconcile',{id:job.id,video_id:id.trim()}).catch(e=>show(e.message))};actions.append(button)}
  body.append(actions);renderReports(body,job,s.reports||[]);row.append(body);markGalleryControls(row);return row;
}
