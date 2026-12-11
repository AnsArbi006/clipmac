"""Bounded local visual/caption checks with one corrective render attempt.

This is pretrained inference plus deterministic gates, not learned preferences
or a guarantee of semantic quality between sampled frames.
"""
import copy
import math
import re
import tempfile
import time
from pathlib import Path

from . import media, visual_quality
from .caption_quality import audit_transcript, compare_transcripts, choose_caption_position
from .captions import write_subtitles
from .quality_framing import build_timeline, section_layout, FramingUncertain, contains
from .quality_gate import VERSION, sha256_file
from .quality_pixels import inspect_pixels
from .state import atomic_json

MAX_SAMPLES = 24
MAX_ATTEMPTS = 2
MAX_PROCESS_SECONDS = 600


class QualityHeld(RuntimeError):
    pass


def confidence_known(audit):
    values=audit.get('stats',{}).get('confidence',{})
    return all(isinstance(values.get(k),dict) and values[k].get('status')=='known'
               for k in ('word_probability','no_speech_prob','avg_logprob','compression_ratio'))


def sample_plan(duration, transcript, scene_times=(), *, frame_count=None):
    """Keep every detected scene boundary; only optional probes may be thinned.

    The edited source and render use 30 fps. A scene's observation can be two
    frames after its boundary, but never enter the following scene. Keeping both
    times prevents the crop from changing late merely because the probe is late.
    """
    if type(duration) not in (int, float) or not math.isfinite(duration) or not 1 <= duration <= 190:
        raise QualityHeld('Qualitätsprüfung: ungültige Cliplänge.')
    fps = 30
    # ffprobe durations have six decimal places: 734/30 is printed 24.466667.
    # ceil() incorrectly treated that tiny rounding error as a 735th frame.
    # Edited videos are CFR30; prefer a validated count, otherwise recover the
    # nearest full frame count within half a frame from the rounded duration.
    if frame_count is not None:
        if (type(frame_count) is not int or frame_count<2
                or abs(frame_count-duration*fps)>.5+1e-4):
            raise QualityHeld('Qualitätsprüfung: Framezahl passt nicht zur 30-fps-Videodauer.')
    else:
        frame_count=math.floor(duration*fps+.5)
    last_frame = frame_count - 1
    tail_frame = last_frame
    mandatory = {0: 'start', tail_frame: 'end'}
    for t in scene_times:
        if type(t) not in (int, float) or not math.isfinite(t):
            raise QualityHeld('Qualitätsprüfung: ungültige Szenengrenze.')
        # showinfo rounds PTS decimals; recover the nearest original frame.
        frame = math.floor(t * fps + .5)
        if 0 < t < duration and 0 < frame <= last_frame:
            mandatory[frame] = 'scene'
    if len(mandatory) > MAX_SAMPLES:
        raise QualityHeld('Qualitätsprüfung: zu viele Szenenwechsel für eine vollständige Bildprüfung.')

    boundaries = sorted(mandatory)
    plan = []
    for i, boundary in enumerate(boundaries):
        next_frame = boundaries[i+1] if i+1 < len(boundaries) else last_frame + 1
        probe = boundary if mandatory[boundary] == 'end' else min(boundary + 2, next_frame - 1)
        plan.append({'time': probe / fps, 'boundary': boundary / fps,
                     'kind': mandatory[boundary]})

    optional = {t * fps for t in range(2, math.ceil(duration), 2)}
    for segment in transcript.get('segments',[]):
        t=segment.get('start')
        if type(t) in (int,float) and math.isfinite(t) and .8<t<duration:
            optional.add(math.floor((t + .05) * fps + .5))
    selected = []
    mandatory_frames = boundaries + [round(item['time'] * fps) for item in plan]
    for frame in sorted(optional):
        if (0 < frame < tail_frame
                and all(abs(frame - point) >= 21 for point in mandatory_frames)
                and (not selected or frame - selected[-1] >= 21)):
            selected.append(frame)
    capacity = MAX_SAMPLES - len(plan)
    if len(selected) > capacity:
        selected = ([selected[len(selected)//2]] if capacity == 1 else
                    [selected[round(i*(len(selected)-1)/(capacity-1))] for i in range(capacity)])
    plan.extend({'time': frame / fps, 'boundary': frame / fps, 'kind': 'optional'}
                for frame in selected)
    return sorted(plan, key=lambda item: item['boundary'])


def sample_times(duration, transcript, scene_times=()):
    return [item['time'] for item in sample_plan(duration, transcript, scene_times)]


def context_for(clip, transcript, t):
    # Segment text may describe an earlier target many seconds ago. Actual
    # word times keep UI/focus changes aligned with what is being said now.
    words=[w for s in transcript.get('segments',[]) for w in s.get('words',[])]
    if words:
        lookahead=6 if t<2 else 3
        nearby=' '.join(w.get('word','') for w in words
                        if w.get('start',0)<=t+lookahead and w.get('end',0)>=t-2)
    else:
        nearby=' '.join(s.get('text','') for s in transcript.get('segments',[])
                        if s.get('start',0)<=t+2 and s.get('end',0)>=t-2)
    return {'streamer':clip.get('streamer_login',clip.get('broadcaster_name','')),
            'game':clip.get('game_name',''),'title':clip.get('title',''),
            'nearby_transcript':nearby[:1600],'frame_time':t}


def extract_frame(source, path, t):
    # Six decimal places can round 1/30 s upward, skipping that frame. Seek
    # just before its exact PTS, then let ffmpeg return the first frame after it.
    seek = max(0, t - .000002)
    from PIL import Image
    path=Path(path)
    # A successful ffmpeg exit can still mean zero frames at EOF. Never accept
    # an old target file in that case; validate a fresh export before replacing.
    with tempfile.NamedTemporaryFile(prefix=path.stem+'.',suffix='.jpg',dir=path.parent,delete=False) as handle:
        temporary=Path(handle.name)
    try:
        media.run([media.binary('ffmpeg'),'-v','error','-nostdin','-y','-ss',f'{seek:.6f}',
                   '-i',source,'-frames:v','1','-vf',
                   "scale=w='min(960,iw)':h='min(960,ih)':force_original_aspect_ratio=decrease:out_range=full,format=yuvj420p",
                   '-c:v','mjpeg','-pix_fmt','yuvj420p','-color_range','pc','-threads:v','1',
                   '-q:v','3',temporary], timeout=30)
        try:
            with Image.open(temporary) as image:
                if image.format!='JPEG' or min(image.size)<2 or max(image.size)>960:
                    raise ValueError('Ungültiges Prüfbild.')
                image.load()
        except (OSError,ValueError) as exc:
            raise QualityHeld('Qualitätsprüfung: Bildexport lieferte kein gültiges neues JPEG für den Prüfzeitpunkt.') from exc
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def detect_scenes(source):
    result=media.run([media.binary('ffmpeg'),'-hide_banner','-nostdin','-i',source,
                     '-vf',"scale=320:-2,select='gt(scene,0.35)',showinfo",
                     '-an','-f','null','-'],timeout=120)
    return [float(v) for v in re.findall(r'pts_time:([0-9.]+)',result.stderr)]


def checked_transcript(source, transcript, cfg, directory, duration, log):
    primary=audit_transcript(transcript,duration)
    atomic_json(directory/'transcript-primary.json',transcript)
    if primary['accepted'] and not primary['retry_recommended'] and confidence_known(primary):
        return transcript,{'primary':primary,'retry':False}
    log('Qualitätsprüfung: unsichere Worterkennung wird mit Whisper medium erneut transkribiert.')
    secondary=media.transcribe(source,{**cfg,'whisper_model':'medium','whisper_beam_size':8})
    atomic_json(directory/'transcript-secondary.json',secondary)
    secondary_audit=audit_transcript(secondary,duration)
    comparison=compare_transcripts(transcript,secondary,duration=duration)
    evidence={'primary':primary,'secondary':secondary_audit,'comparison':comparison,'retry':True}
    atomic_json(directory/'transcript-audit.json',evidence)
    selected={'primary':transcript,'secondary':secondary}.get(comparison['recommended'])
    if selected is None:
        raise QualityHeld('Qualitätsprüfung: Untertitel bleiben nach zweitem Sprachmodell unsicher; keine ausreichend verlässliche Fassung.')
    selected_audit=primary if selected is transcript else secondary_audit
    if not selected_audit['accepted'] or selected_audit['retry_recommended'] or not confidence_known(selected_audit):
        raise QualityHeld('Qualitätsprüfung: Untertitel bleiben nach zweitem Sprachmodell unsicher.')
    return selected,evidence


def camera_pulses_safe(timeline,width,height):
    # 6.5% camera-only pulses may only remove margins outside every known head.
    for section in timeline:
        box=section['layout']['camera'];face=section['face']
        inner={'x':box['x']+box['w']*(1-1/1.065)/2,
               'y':box['y']+box['h']*(1-1/1.065)/2,
               'w':box['w']/1.065,'h':box['h']/1.065}
        actual={'x':face['x']*width,'y':face['y']*height,'w':face['w']*width,'h':face['h']*height}
        if not contains(inner,actual,slack=0):return False
    return True


def process_quality(source, directory, clip, cfg, transcript, log):
    directory=Path(directory);work=directory/'quality-v1';work.mkdir(exist_ok=True)
    deadline=time.monotonic()+MAX_PROCESS_SECONDS
    def check_budget():
        if time.monotonic()>=deadline:
            raise QualityHeld('Qualitätsprüfung: Zeitbudget erreicht; Clip wird zurückgehalten.')
    report={'version':VERSION,'clip_id':clip['id'],'state':'checking',
            'model':visual_quality.MODEL,'prompt_version':visual_quality.PROMPT_VERSION,
            'started_at':time.time(),'attempts':[],
            'limitations':['Sampled visual inference; not continuous semantic validation.',
                           'ASR confidence/agreement do not prove exact wording.',
                           'No model weights are trained or updated.']}
    def save():atomic_json(directory/'quality-report.json',report)
    save()
    try:
        info=media.probe(source);duration=float(info['format']['duration'])
        video=next(s for s in info['streams'] if s['codec_type']=='video')
        width,height=video['width'],video['height']
        transcript,audit=checked_transcript(source,transcript,cfg,work,duration,log)
        check_budget()
        report['caption_audit']=audit
        atomic_json(directory/'transcript.json',transcript)
        # Container duration can include AAC padding after the last video frame.
        video_duration=float(video.get('duration') or duration)
        if not math.isfinite(video_duration) or video_duration<=0:
            raise QualityHeld('Qualitätsprüfung: ungültige Videospurdauer.')
        count=video.get('nb_frames')
        frame_count=None
        if type(count) is int or (isinstance(count,str) and re.fullmatch(r'[0-9]+',count)):
            frame_count=int(count)
        samples=sample_plan(min(duration,video_duration),transcript,detect_scenes(source),frame_count=frame_count)
        times=[sample['time'] for sample in samples]
        report['sample_times']=times
        report['sample_plan']=samples
        report['sampling_policy']='All scene boundaries + endpoints; optional 2s/speech probes; 30fps; >24 mandatory probes held'
        frames=[]
        for i,t in enumerate(times):
            path=work/f'source-{i:02}.jpg';extract_frame(source,path,t);frames.append(path)
        feedback=None
        for attempt in range(MAX_ATTEMPTS):
            record={'number':attempt+1,'observations':[],'inspections':[]}
            report['attempts'].append(record);save()
            try:
                for i,(t,path) in enumerate(zip(times,frames)):
                    check_budget()
                    log(f'Qualitätsprüfung: Kamera und Inhalt {i+1}/{len(times)} (Durchlauf {attempt+1}).')
                    observation=visual_quality.analyze_frame(path,context_for(clip,transcript,t),feedback=feedback)
                    record['observations'].append({**samples[i],'analysis':observation})
                    save()
                    # Reject an impossible source composition before spending
                    # the remaining budget on unrelated frame queries. Global
                    # stabilization and caption placement still run below.
                    section_layout(observation,width,height)
                timeline=build_timeline(record['observations'],width,height,duration)
                placement=choose_caption_position(timeline,width,height,transcript=transcript,
                                                  protect_camera_panel=False)
                record['caption_placement']=placement
                if not placement['accepted']:
                    raise FramingUncertain('Keine sichere Untertitelposition ohne Überdeckung wichtiger Bildbereiche.')
                captions=write_subtitles(directory/'captions.ass',transcript,
                                         center_y=placement['center_y'],max_duration=duration,
                                         word_centers=placement.get('word_centers'),
                                         placement_events=placement.get('placement_events'))
                atomic_json(directory/'caption-layout.json',captions)
                log(f'Qualitätsprüfung: geprüften Schnitt rendern (Durchlauf {attempt+1}).')
                check_budget()
                # Pixel verification currently covers static camera crops. Keep
                # kinetic captions, but omit camera pulses in this checked path.
                rendering=media.render_vertical(source,directory,cfg,clip.get('streamer_login',''),
                    caption_info=captions,timeline_override=timeline,
                    camera_punches=False)
                final=directory/'final.mp4'
                media.run([media.binary('ffmpeg'),'-v','error','-nostdin','-i',final,'-f','null','-'],timeout=300)
                for i,(t,path) in enumerate(zip(times,frames)):
                    check_budget()
                    target=work/f'final-{attempt+1}-{i:02}.jpg';extract_frame(final,target,t)
                    log(f'Qualitätsprüfung: fertiges Bild {i+1}/{len(times)} (Durchlauf {attempt+1}).')
                    section=next(s for s in timeline if s['start']<=t<s['end'])
                    check=inspect_pixels(path,target,section,width,height,captions['bounds'],[],t,
                                         protect_camera_panel=False)
                    record['inspections'].append({'time':t,**check});save()
                failures=[item for item in record['inspections'] if not item['approved']]
                if failures:
                    feedback={'issues':[{'time':x['time'],'issues':x['issues'],
                                         'observation':'Rendered panels differ from selected source crops.'}
                                        for x in failures][:8]}
                    record['state']='correction_required';save()
                    if attempt+1<MAX_ATTEMPTS:
                        log('Qualitätsprüfung: erkannte Bildfehler werden einmal neu zugeschnitten und erneut geprüft.')
                        continue
                    raise QualityHeld('Qualitätsprüfung: Bildfehler bestehen nach automatischer Korrektur weiter.')
                record['state']='passed'
                report.update(state='passed',finished_at=time.time(),visual_samples=len(times),
                              file_sha256=sha256_file(final),decode_ok=True,captions_ok=True,
                              source_sha256=sha256_file(source))
                save()
                # Keep the large evidence/frames local, only the bounded receipt in jobs.
                proof={k:report[k] for k in ('version','clip_id','state','model','prompt_version','finished_at',
                        'visual_samples','file_sha256','source_sha256','decode_ok','captions_ok','limitations')}
                proof['render_attempts']=attempt+1
                return transcript,captions,rendering,proof
            except (visual_quality.VisualQualityError,FramingUncertain) as exc:
                record.update(state='uncertain',message=str(exc));save()
                feedback={'issues':[str(exc)]}
                if attempt+1<MAX_ATTEMPTS:
                    log('Qualitätsprüfung: unsicheren Ausschnitt einmal erneut analysieren.')
                    continue
                raise QualityHeld('Qualitätsprüfung zurückgehalten: '+str(exc)) from exc
    except Exception as exc:
        report.update(state='held',finished_at=time.time(),error=str(exc)[:600]);save()
        raise
    raise QualityHeld('Qualitätsprüfung konnte keine sichere Fassung erzeugen.')
