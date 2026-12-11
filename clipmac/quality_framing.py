"""Constrained geometry from local vision observations, never unchecked crops."""
import copy
import math

CAMERA_EPISODE_MIN_IOU = .45
MAX_OVERLAY_WIDTH = .5
MAX_OVERLAY_HEIGHT = .65


class FramingUncertain(ValueError):
    pass


def pixels(box, width, height):
    x1, y1, x2, y2 = box
    return {'x':x1*width/1000, 'y':y1*height/1000,
            'w':(x2-x1)*width/1000, 'h':(y2-y1)*height/1000}


def contains(outer, inner, slack=1e-6):
    return (outer['x']-slack <= inner['x'] and outer['y']-slack <= inner['y']
            and outer['x']+outer['w']+slack >= inner['x']+inner['w']
            and outer['y']+outer['h']+slack >= inner['y']+inner['h'])


def intersection(a,b):
    return max(0,min(a['x']+a['w'],b['x']+b['w'])-max(a['x'],b['x'])) * max(
        0,min(a['y']+a['h'],b['y']+b['h'])-max(a['y'],b['y']))


def union(boxes):
    x,y=min(b['x'] for b in boxes),min(b['y'] for b in boxes)
    return {'x':x,'y':y,'w':max(b['x']+b['w'] for b in boxes)-x,
            'h':max(b['y']+b['h'] for b in boxes)-y}


def candidates(bounds, focus, aspect, scales):
    max_h=min(bounds['h'],bounds['w']/aspect)
    for scale in scales:
        h=int(max_h*scale)//2*2;w=int(h*aspect)//2*2
        if min(h,w)<16:continue
        # Try the focus centre, then placements anchored to every bounding edge.
        for cx in (focus['x']+focus['w']/2, bounds['x']+w/2, bounds['x']+bounds['w']-w/2):
            for cy in (focus['y']+focus['h']/2, bounds['y']+h/2, bounds['y']+bounds['h']-h/2):
                x=max(bounds['x'],min(bounds['x']+bounds['w']-w,cx-w/2))
                y=max(bounds['y'],min(bounds['y']+bounds['h']-h,cy-h/2))
                crop={'x':math.ceil(x/2)*2,'y':math.ceil(y/2)*2,'w':w,'h':h}
                if contains(bounds,crop) and contains(crop,focus):yield crop


def _inside_camera(panel, head, width, height):
    # Detector boxes have fractional edges. Round the available panel outwards
    # before choosing an even crop, otherwise ceil(origin) can falsely discard
    # a valid crop or shave a head touching the panel's upper/left edge.
    left=max(0,math.floor(panel['x']/2)*2)
    top=max(0,math.floor(panel['y']/2)*2)
    right=min(width//2*2,math.ceil((panel['x']+panel['w'])/2)*2)
    bottom=min(height//2*2,math.ceil((panel['y']+panel['h'])/2)*2)
    bounds={'x':left,'y':top,'w':right-left,'h':bottom-top}
    return next(candidates(bounds,head,1080/640,[1]),None)


def section_layout(observation, width, height):
    cam=observation['webcam']
    if cam['certainty']!='high' or cam['overlay'] is not True:
        raise FramingUncertain('Streamer-Webcam nicht eindeutig als separate Kamera erkannt.')
    panel=pixels(cam['panel_bbox'],width,height);face=pixels(cam['face_bbox'],width,height)
    if not contains(panel,face):raise FramingUncertain('Gesicht liegt nicht in der Webcam.')
    if cam.get('kind','panel')=='cutout':
        # A cut-out subject has no rectangular source panel boundary. Extend
        # horizontally into the original image, never synthesize blur/padding.
        if panel['w']>width*.5 or panel['h']>height*.65:
            raise FramingUncertain('Freigestellte Kamera ist nicht als kleine Overlayregion abgegrenzt.')
        camera=_covering_camera(panel,width,height)
        if not contains(camera,face):camera=None
    else:
        camera=_inside_camera(panel,face,width,height)
        if camera is None and panel['w']<=width*.5 and panel['h']<=height*.65:
            # A tall inset (or a cutout classified as an inset) cannot preserve
            # a complete head by cropping inside its box. Expand into real
            # source pixels to achieve the target aspect instead of shaving it.
            camera=_covering_camera(panel,width,height)
            if not contains(camera,face):camera=None
    if camera is None:raise FramingUncertain('Kopf passt nicht vollständig in das obere Drittel.')
    focuses=[pixels(box,width,height) for box in observation['focus']['boxes']]
    if not focuses or observation['focus']['certainty']!='high':
        raise FramingUncertain('Hauptinhalt nicht eindeutig erkannt.')
    wanted=union(focuses)
    obstacles=[panel]+[pixels(box,width,height) for box in observation['baked_captions']]
    frame={'x':0,'y':0,'w':width,'h':height}
    content=None
    for crop in candidates(frame,wanted,1080/1280,[1,.95,.9,.85,.8,.75,.7,.65,.6,.55,.5,.45,.4]):
        if all(intersection(crop,b)<=2 for b in obstacles):
            content=crop;break
    if content is None:
        raise FramingUncertain('Wichtiger Inhalt passt nicht ohne Doppel-Webcam oder Quelluntertitel ins Hochformat.')
    return {'mode':'split','face':{'x':face['x']/width,'y':face['y']/height,
                                  'w':face['w']/width,'h':face['h']/height},
            'layout':{'mode':'split','camera_height':640,'camera':camera,'content':content},
            'protected_regions':[{**b,'space':'source','kind':'content'} for b in focuses]}


def _small_overlay(box, width, height):
    frame={'x':0,'y':0,'w':width,'h':height}
    return (all(type(v) in (int,float) and math.isfinite(v) for v in box.values())
            and min(box['w'],box['h'])>0 and contains(frame,box)
            and box['w']<=width*MAX_OVERLAY_WIDTH
            and box['h']<=height*MAX_OVERLAY_HEIGHT)


def _same_overlay_zone(anchor, panel):
    overlap=intersection(anchor,panel)
    total=anchor['w']*anchor['h']+panel['w']*panel['h']-overlap
    # Compare with the first panel, not just the previous one: a sequence of
    # overlapping detections must not drift across the whole source image.
    return (total>0 and overlap/total>=CAMERA_EPISODE_MIN_IOU
            and all(abs(anchor[axis]+anchor[size]/2-panel[axis]-panel[size]/2)
                    <=max(anchor[size],panel[size])*.5
                    for axis,size in (('x','w'),('y','h'))))


def _covering_camera(envelope, width, height):
    # Round outwards. fitted_crop rounds dimensions down and can shave a union
    # by a pixel; a stable camera must contain every measured panel and head.
    left=math.floor(envelope['x']/2)*2
    top=math.floor(envelope['y']/2)*2
    right=math.ceil((envelope['x']+envelope['w'])/2)*2
    bottom=math.ceil((envelope['y']+envelope['h'])/2)*2
    aspect=1080/640
    h=math.ceil(max(bottom-top,(right-left)/aspect)/2)*2
    w=math.ceil(h*aspect/2)*2
    if w>width or h>height:
        raise FramingUncertain('Gemeinsamer Kameraausschnitt passt nicht vollständig in die Quelle.')
    crop={'w':w,'h':h}
    for axis,minimum,maximum,size,limit in (
            ('x',left,right,w,width),('y',top,bottom,h,height)):
        low=math.ceil(max(0,maximum-size)/2)*2
        high=math.floor(min(minimum,limit-size)/2)*2
        if low>high:
            raise FramingUncertain('Gemeinsamer Kameraausschnitt ist an der Quellgrenze nicht darstellbar.')
        centered=round(((minimum+maximum-size)/2)/2)*2
        crop[axis]=max(low,min(high,centered))
    if not contains(crop,envelope):
        raise FramingUncertain('Gemeinsamer Kameraausschnitt würde einen Kopf oder Panelrand abschneiden.')
    return {key:crop[key] for key in ('x','y','w','h')}


def stabilize_cameras(sections, observations, width, height):
    """Fix each geometrically consistent overlay episode to one source crop.

    Original panel observations determine episodes, never already-fitted crop
    boxes. This is spatial grouping, not a claim about a person's identity.
    Main crops, time boundaries, faces and caption-protection regions are copied
    unchanged. Prefer the largest crop inside the rounded panel envelope that
    contains every head; only genuinely too-tall heads require the old expanded
    source crop. Extra panel/chat space is not itself required in the output.
    """
    if len(sections)!=len(observations):
        raise FramingUncertain('Kameraabschnitte und Bildbeobachtungen passen nicht zusammen.')
    stable=copy.deepcopy(sections)
    episodes=[]
    for index,sample in enumerate(observations):
        cam=sample['analysis']['webcam']
        panel=pixels(cam['panel_bbox'],width,height)
        head=pixels(cam['face_bbox'],width,height)
        if not _small_overlay(panel,width,height) or not contains(panel,head):
            raise FramingUncertain('Kamera ist nicht als begrenzte Overlayregion mit vollständigem Kopf abgegrenzt.')
        previous=episodes[-1] if episodes else None
        enlarged=union([previous['envelope'],panel,head]) if previous else panel
        if (previous and _same_overlay_zone(previous['anchor'],panel)
                and _small_overlay(enlarged,width,height)):
            previous['envelope']=enlarged
            previous['head']=union([previous['head'],head])
            previous['indices'].append(index)
        else:
            episodes.append({'anchor':panel,'envelope':union([panel,head]),'head':head,'indices':[index]})
    for episode in episodes:
        camera=_inside_camera(episode['envelope'],episode['head'],width,height)
        if camera is None:
            camera=_covering_camera(episode['envelope'],width,height)
        for index in episode['indices']:
            stable[index]['layout']['camera']=camera.copy()
    return stable


def build_timeline(observations, width, height, duration):
    if len(observations)<2:raise FramingUncertain('Zu wenige Bildprüfungen für den Clip.')
    boundaries = [0 if i == 0 else sample.get('boundary', sample['time'])
                  for i, sample in enumerate(observations)] + [duration]
    sections=[]
    for i, sample in enumerate(observations):
        start, end = boundaries[i:i+2]
        if (any(type(t) not in (int, float) or not math.isfinite(t) for t in (start, end, sample['time']))
                or not 0 <= start <= sample['time'] < end <= duration):
            raise FramingUncertain('Bildprüfung liegt außerhalb ihrer Szenengrenzen.')
        section=section_layout(sample['analysis'],width,height)
        section.update(start=start,end=end)
        sections.append(section)
    stable=stabilize_cameras(sections,observations,width,height)
    timeline=[]
    previous_original=None
    for original,section in zip(sections,stable):
        # Small detector jitter must not cause a camera/content pan each sample.
        # Preserve the pre-existing main-crop merge decisions: stabilizing the
        # camera alone must not merge more main sections or protection regions.
        face_px={'x':section['face']['x']*width,'y':section['face']['y']*height,
                 'w':section['face']['w']*width,'h':section['face']['h']*height}
        if (timeline and timeline[-1]['layout']['camera']==section['layout']['camera']
                and contains(previous_original['layout']['camera'],face_px)
                and all(contains(previous_original['layout']['content'],r) for r in original['protected_regions'])
                and all(contains(previous_original['layout'][k],original['layout'][k],slack=8)
                            and contains(original['layout'][k],previous_original['layout'][k],slack=8)
                            for k in ('camera','content'))):
            timeline[-1]['end']=section['end']
            timeline[-1]['protected_regions'].extend(section['protected_regions'])
            timeline[-1]['face']=union([timeline[-1]['face'],section['face']])
        else:
            timeline.append(section)
            previous_original=original
    return timeline
