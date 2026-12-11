"""Pixel crops for a filled portrait frame, without padding or background copies."""
import math
import re


PUNCH_FPS = 30
PUNCH_MAX_COUNT = 20
PUNCH_MAX_SECONDS = 190.0
PUNCH_ATTACK = 0.10
PUNCH_RELEASE = 0.30
PUNCH_AMOUNT = 0.065


def sanitize_punch_ins(punch_ins, duration=PUNCH_MAX_SECONDS):
    """Accept at most 20 finite onsets on the edited video's time axis.

    Invalid input disables the optional effect, never changes the source duration.
    A pulse may finish at the clip boundary; no frames or audio are extended.
    """
    if not isinstance(punch_ins, (list, tuple)):
        return []
    try:
        end = float(duration)
    except (TypeError, ValueError, OverflowError):
        return []
    if not math.isfinite(end) or end <= 0:
        return []
    end = min(end, PUNCH_MAX_SECONDS)
    values = set()
    for value in punch_ins:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        try:
            value = float(value)
        except OverflowError:
            continue
        if math.isfinite(value) and 0 <= value < end:
            values.add(value)
            if len(values) == PUNCH_MAX_COUNT:
                break
    return sorted(values)


def _camera_punch_filter(punch_ins, height, offset=0.0):
    # on is zoompan's output-frame index. Every input branch has already been
    # normalized to 30 fps, and d=1 preserves one output per input frame.
    t = f"(on/{PUNCH_FPS}+{offset:.6f})"
    envelopes = [f"clip(min(({t}-{start:.6f})/{PUNCH_ATTACK:.6f},"
                 f"({start+PUNCH_ATTACK+PUNCH_RELEASE:.6f}-{t})/{PUNCH_RELEASE:.6f}),0,1)"
                 for start in punch_ins]
    envelope = envelopes[0]
    for item in envelopes[1:]:
        envelope = f"max({envelope},{item})"
    # Overlaps use max rather than addition: the zoom never exceeds 6.5%.
    # Centering stays inside the already approved camera crop at every zoom.
    return (f"zoompan=z='1+{PUNCH_AMOUNT:.6f}*({envelope})':"
            f"x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1080x{height}:fps={PUNCH_FPS}")


def fitted_crop(width, height, aspect, center=(0.5, 0.5), minimum=None):
    if minimum:
        crop_w, crop_h = minimum
        crop_w = max(crop_w, crop_h * aspect)
        crop_h = crop_w / aspect
        scale = min(1, width / crop_w, height / crop_h)
        crop_w, crop_h = crop_w * scale, crop_h * scale
    elif width / height > aspect:
        crop_w, crop_h = height * aspect, height
    else:
        crop_w, crop_h = width, width / aspect
    crop_w = max(2, min(width, int(crop_w) // 2 * 2))
    crop_h = max(2, min(height, int(crop_h) // 2 * 2))
    x = max(0, min(width - crop_w, int(center[0] * width - crop_w / 2))) // 2 * 2
    y = max(0, min(height - crop_h, int(center[1] * height - crop_h / 2))) // 2 * 2
    return {"x": x, "y": y, "w": crop_w, "h": crop_h}


def portrait_layout(width, height, face, share=1 / 3, mode=None):
    center = (face["x"] + face["w"] / 2, face["y"] + face["h"] / 2) if face else (0.5, 0.5)
    # A large central face is usually a full-camera shot, not a corner overlay.
    full_camera = face and 0.25 < center[0] < 0.75 and face["h"] > 0.30
    if mode is not None:
        full_camera = mode != "split"
    if not face or full_camera:
        return {"mode": "portrait", "camera_height": 0, "camera": None,
                "content": fitted_crop(width, height, 1080 / 1920, center=center)}
    camera_height = 960 if share == 0.5 else 640
    camera = fitted_crop(width, height, 1080 / camera_height, center,
                         minimum=(face["w"] * width, face["h"] * height))
    content = fitted_crop(width, height, 1080 / (1920 - camera_height))
    return {"mode": "split", "camera_height": camera_height, "camera": camera, "content": content}


def _framing_graph(layout, punch_ins=(), offset=0.0):
    def crop(c):
        return f"crop={c['w']}:{c['h']}:{c['x']}:{c['y']}"
    if layout["mode"] == "split":
        h = layout["camera_height"]
        camera_filter = f"{crop(layout['camera'])},scale=1080:{h}:flags=lanczos"
        if punch_ins:
            camera_filter += "," + _camera_punch_filter(punch_ins, h, offset)
        graph = ["[0:v]split=2[camsrc][contentsrc]",
                 f"[camsrc]{camera_filter},setsar=1[cam]",
                 f"[contentsrc]{crop(layout['content'])},scale=1080:{1920-h}:flags=lanczos,setsar=1[content]",
                 "[cam][content]vstack=inputs=2[framed]"]
    else:
        graph = [f"[0:v]{crop(layout['content'])},scale=1080:1920:flags=lanczos,setsar=1[framed]"]
    return graph + ["[framed]subtitles=captions.ass[out]"]


def filter_graph(layout, punch_ins=None):
    """Build the legacy frame, with optional camera-only pulse onsets in seconds."""
    pulses = sanitize_punch_ins(punch_ins) if layout["mode"] == "split" else []
    graph = _framing_graph(layout, pulses)
    if pulses:
        graph[0] = graph[0].replace("[0:v]", f"[0:v]fps={PUNCH_FPS}:start_time=0,", 1)
    return graph


def timeline_filter_graph(timeline, punch_ins=None, *, frame_exact=False):
    """Frame the edited-video timeline; pulse times are global, not scene-local.

    The optional path samples to 30 fps once, before partitioning scenes. Shared
    rounded frame boundaries avoid accumulated per-scene rounding/audio drift.
    frame_exact also uses shared frame-index boundaries without camera pulses.
    """
    pulses = []
    if isinstance(punch_ins, (list, tuple)) and punch_ins:
        duration = max((section.get("end", 0) for section in timeline), default=0)
        pulses = sanitize_punch_ins(punch_ins, duration)
    if frame_exact or (pulses and any(section["layout"]["mode"] == "split" for section in timeline)):
        return _kinetic_timeline_graph(timeline, pulses)
    if len(timeline) == 1:
        return filter_graph(timeline[0]["layout"])
    graph = [f"[0:v]split={len(timeline)}" + "".join(f"[src{i}]" for i in range(len(timeline)))]
    for i, section in enumerate(timeline):
        graph.append(f"[src{i}]trim=start={section['start']:.6f}:end={section['end']:.6f},setpts=PTS-STARTPTS[section{i}]")
        # Prefix all local labels so independently cropped scenes can be joined.
        for line in filter_graph(section["layout"])[:-1]:
            line = re.sub(r"\[([^]]+)\]", lambda m: f"[section{i}]" if m[1] == "0:v" else f"[s{i}_{m[1]}]", line)
            graph.append(line)
    graph.append("".join(f"[s{i}_framed]" for i in range(len(timeline))) + f"concat=n={len(timeline)}:v=1:a=0[framed]")
    return graph + ["[framed]subtitles=captions.ass[out]"]


def _kinetic_timeline_graph(timeline, pulses):
    sections = []
    for section in timeline:
        start = max(0, math.floor(section["start"] * PUNCH_FPS + 0.5))
        end = max(start, math.floor(section["end"] * PUNCH_FPS + 0.5))
        if end > start:
            sections.append((section["layout"], start, end))
    if not sections:
        return timeline_filter_graph(timeline)
    graph = [f"[0:v]fps={PUNCH_FPS}:start_time=0,split={len(sections)}" +
             "".join(f"[src{i}]" for i in range(len(sections)))]
    for i, (layout, start, end) in enumerate(sections):
        offset = start / PUNCH_FPS
        active = [p for p in pulses if p < end / PUNCH_FPS and p + PUNCH_ATTACK + PUNCH_RELEASE > offset]
        graph.append(f"[src{i}]trim=start_frame={start}:end_frame={end},setpts=N/({PUNCH_FPS}*TB)[section{i}]")
        for line in _framing_graph(layout, active, offset)[:-1]:
            line = re.sub(r"\[([^]]+)\]", lambda m: f"[section{i}]" if m[1] == "0:v" else f"[s{i}_{m[1]}]", line)
            graph.append(line)
    graph.append("".join(f"[s{i}_framed]" for i in range(len(sections))) + f"concat=n={len(sections)}:v=1:a=0[framed]")
    return graph + ["[framed]subtitles=captions.ass[out]"]
