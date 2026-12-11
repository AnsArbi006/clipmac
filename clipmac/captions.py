"""Local kinetic single-word captions; deterministic styling, no learned scorer.

Accent rules: reaction/negation words, numbers, words with at least ten letters,
and exclamation/question marks. They change colour, never the transcript text.
"""
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

VERSION = 3
FONT_NAME = 'Impact'
FONT_PATH = Path('/System/Library/Fonts/Supplemental/Impact.ttf')
MAX_WIDTH = 800
CENTER_X = 520
CENTER_Y = 850
FONT_SIZE = 116
OUTLINE = 5.5
SHADOW = 1.6
MOVE_Y = 24
MAX_SCALE = 1.04
MAX_ROTATION = 2.2
SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, SAFE_BOTTOM = 80, 960, 660, 1100
ACCENT = '&H00A0FFB6&'
MIN_WORD_CS = 4  # At least one visible frame at the pipeline's 30 fps.
MAX_CAPTION_SECONDS = 190  # The local clip pipeline's maximum input duration.
MAX_TIMING_DRIFT = .25
MAX_NUMERIC_JOIN_GAP = .08  # Within the existing 120ms word display tail.
EMPHASIS_WORDS = frozenset({'nicht', 'nein', 'nie', 'niemals', 'wow', 'krass',
    'unfassbar', 'achtung', 'sorry', 'warum', 'wirklich', 'bro', 'budget'})


def ass_time(seconds):
    if not math.isfinite(seconds) or seconds > MAX_CAPTION_SECONDS:
        raise ValueError('Untertitelzeit muss endlich und höchstens 190 Sekunden sein.')
    cs = max(0, round(seconds * 100))
    return f'{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}'


def safe_ass(text):
    # Strip complete override blocks, then all remaining ASS syntax/control
    # characters. User/ASR text can never create an extra event or drawing.
    text = re.sub(r'\{[^}]*\}', ' ', str(text))
    text = ''.join(' ' if c in '\\{}' or unicodedata.category(c).startswith('C') else c for c in text)
    return ' '.join(text.split())


@lru_cache(maxsize=80)
def _load_font(path, size):
    from PIL import ImageFont
    return ImageFont.truetype(path, size)


def font(size):
    if not FONT_PATH.is_file():
        raise RuntimeError('Untertitel-Schrift Impact fehlt. Bitte die lokale Schriftinstallation prüfen; kein automatischer Ersatz oder Download.')
    return _load_font(str(FONT_PATH), size)


def _join_numeric_fragments(words):
    """Join only a timed integer + separator/digits pair for display.

    This is whitespace normalization, not ASR correction or number inference.
    No punctuation-only token, already formatted number, overlap or long pause
    is joined. The original source tokens remain available as provenance.
    """
    result = []
    i = 0
    while i < len(words):
        first = words[i]
        if i + 1 < len(words):
            second = words[i + 1]
            gap = second['start'] - first['end']
            if (re.fullmatch(r'[+-]?[0-9]+', first['word'])
                    and re.fullmatch(r'[.,][0-9]+', second['word'])
                    and -1e-8 <= gap <= MAX_NUMERIC_JOIN_GAP + 1e-8):
                result.append({**first, 'word': first['word'] + second['word'],
                    'end': second['end'],
                    'source_start': min(first['source_start'], second['source_start']),
                    'source_end': max(first['source_end'], second['source_end']),
                    'timing_adjusted': first['timing_adjusted'] or second['timing_adjusted'],
                    'numeric_parts': [{key: part[key] for key in
                                       ('word', 'start', 'end', 'source_start', 'source_end')}
                                      for part in (first, second)]})
                i += 2
                continue
        result.append(first)
        i += 1
    return result


def normalized_words(transcript):
    """Keep valid timed tokens, including zero/short tokens, without overlap.

    ASS uses centiseconds. Tokens shorter than 40ms borrow available preceding
    time, then extend forward if necessary; overlapping tokens are serialized.
    Such display-time repairs are reported, not claimed as new ASR alignment.
    Adjacent numeric fragments share one display event over their combined
    interval; the transcript and its ASR confidence values are never modified.
    Untimed segment text is never used to invent words or timestamps.
    """
    raw = []
    if not isinstance(transcript, dict):
        return []
    for segment in transcript.get('segments', []) or []:
        if not isinstance(segment, dict):
            continue
        for w in segment.get('words', []) or []:
            try:
                if isinstance(w['start'], bool) or isinstance(w['end'], bool):
                    continue
                a, b = float(w['start']), float(w['end'])
                if (not isinstance(w['word'], str) or not math.isfinite(a) or not math.isfinite(b)
                        or not 0 <= a <= b <= MAX_CAPTION_SECONDS):
                    continue
                parts = safe_ass(w['word']).split()
                for i, part in enumerate(parts):
                    raw.append({'start': a + (b-a)*i/len(parts),
                        'end': a + (b-a)*(i+1)/len(parts), 'word': part,
                        'source_start': a, 'source_end': b, 'timing_adjusted': len(parts) != 1})
            except (KeyError, ValueError, TypeError, OverflowError):
                continue
    raw.sort(key=lambda w: w['start'])  # Stable order for shared ASR timestamps.
    raw = _join_numeric_fragments(raw)
    result, previous_end = [], 0
    for i, w in enumerate(raw):
        start, end = round(w['start']*100), round(w['end']*100)
        if end - start < MIN_WORD_CS:
            start = max(0, end - MIN_WORD_CS)
        start = max(start, previous_end)
        if i+1 < len(raw):
            end = min(end, round(raw[i+1]['start']*100))
        end = max(start + MIN_WORD_CS, end)
        if (end/100 > MAX_CAPTION_SECONDS or start/100-w['start'] > MAX_TIMING_DRIFT
                or end/100-w['end'] > MAX_TIMING_DRIFT):
            raise ValueError('Wortzeiten sind zu widersprüchlich: Timing-Reparatur würde 250 ms Verschiebung oder die maximale Cliplänge überschreiten.')
        result.append({**w, 'start': start/100, 'end': end/100,
            'timing_adjusted': w['timing_adjusted'] or abs(start/100-w['start']) > 1e-8 or abs(end/100-w['end']) > 1e-8})
        previous_end = end
    return result


def groups(transcript):
    """Use real word timestamps only, split at pauses and sentence boundaries."""
    words = normalized_words(transcript)
    result, group = [], []
    for w in words:
        if group and (len(group) >= 4 or w['start']-group[-1]['end'] > .42
                      or w['end']-group[0]['start'] > 2.2
                      or len(' '.join(x['word'] for x in group)) + len(w['word']) > 34
                      or re.search(r'[.!?]["»”]*$', group[-1]['word'])):
            result.append(group)
            group = []
        group.append(w)
    if group:
        result.append(group)
    return result


def layout(group):
    """Measure actual font advances, center at most two lines in the safe area."""
    texts = [w['word'].upper() for w in group]
    for size in range(84, 11, -2):
        f = font(size)
        widths = [float(f.getlength(t)) for t in texts]
        gap = 30
        def width(indices):
            return sum(widths[i] for i in indices) + gap * max(0, len(indices)-1)
        indices = list(range(len(texts)))
        if width(indices) <= MAX_WIDTH:
            lines = [indices]
            break
        choices = [(indices[:i], indices[i:]) for i in range(1,len(indices))]
        valid = [pair for pair in choices if max(map(width,pair)) <= MAX_WIDTH]
        if valid:
            lines = min(valid, key=lambda pair: abs(width(pair[0])-width(pair[1])))
            break
    else:
        raise ValueError('Ein erkanntes Wort passt nicht sicher ins Untertitelformat.')
    positions = []
    for line_no, indices in enumerate(lines):
        x = CENTER_X - width(indices)/2
        y = CENTER_Y + (line_no-(len(lines)-1)/2)*108
        for i in indices:
            positions.append({'index': i, 'text': texts[i], 'x': x+widths[i]/2,
                              'y': y, 'width': widths[i], 'size': size})
            x += widths[i]+gap
    return positions


def rounded_box(width, height, radius=15):
    w,h,r = round(width),round(height),radius
    return (f'm {r} 0 l {w-r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h-r} '
            f'b {w} {h} {w} {h} {w-r} {h} l {r} {h} b 0 {h} 0 {h} 0 {h-r} '
            f'l 0 {r} b 0 0 0 0 {r} 0')


def emphasized(text):
    letters = ''.join(c for c in text if c.isalpha())
    return (letters.casefold() in EMPHASIS_WORDS or len(letters) >= 10
            or any(c.isdigit() for c in text) or '!' in text or '?' in text)


def _caption_center(center_y):
    if isinstance(center_y, bool) or not isinstance(center_y, (int, float)):
        raise ValueError('Untertitelposition muss eine ganze Pixelposition sein.')
    try:
        value = float(center_y)
    except OverflowError:
        raise ValueError('Untertitelposition ist zu groß.') from None
    if not math.isfinite(value) or not value.is_integer():
        raise ValueError('Untertitelposition muss eine endliche ganze Pixelposition sein.')
    center_y = int(center_y)
    # Keep the complete animated safe area inside the output, including room
    # for platform overlays at the bottom. Never modify module constants.
    if not 80 <= SAFE_TOP + center_y - CENTER_Y or SAFE_BOTTOM + center_y - CENTER_Y > 1840:
        raise ValueError('Untertitelposition liegt außerhalb des sicheren Bildbereichs.')
    return center_y


def animated_bounds(text, size, *, center_y=CENTER_Y):
    """Conservative union over ALL positions/scales/rotations, including paint.

    Include font line metrics and glyph overhang, outline, shadow and a 2px
    rasterization allowance. cos(theta)<=1 bounds the complete rotation path,
    so this rectangle includes intermediate frames, not just keyframes.
    """
    center_y = _caption_center(center_y)
    f = font(size)
    left, top, right, bottom = f.getbbox(text, anchor='mm')
    ascent, descent = f.getmetrics()
    width = max(float(f.getlength(text)), 2*abs(left), 2*abs(right))
    height = max(ascent+descent, 2*abs(top), 2*abs(bottom))
    paint = 2*(OUTLINE + SHADOW + 2)
    w, h = width + paint, height + paint
    sine = math.sin(math.radians(MAX_ROTATION))
    half_w = MAX_SCALE * (w + h*sine) / 2
    half_h = MAX_SCALE * (h + w*sine) / 2
    x, y = math.floor(CENTER_X-half_w), math.floor(center_y-half_h)
    right, bottom = math.ceil(CENTER_X+half_w), math.ceil(center_y+MOVE_Y+half_h)
    return {'x': x, 'y': y, 'width': right-x, 'height': bottom-y,
            'left': x, 'top': y, 'right': right, 'bottom': bottom}


def word_layout(word, *, center_y=CENTER_Y):
    center_y = _caption_center(center_y)
    offset = center_y - CENTER_Y
    text = safe_ass(word['word']).upper()
    for size in range(FONT_SIZE, 11, -2):
        box = animated_bounds(text, size, center_y=center_y)
        if (box['left'] >= SAFE_LEFT and box['right'] <= SAFE_RIGHT
                and box['top'] >= SAFE_TOP + offset and box['bottom'] <= SAFE_BOTTOM + offset):
            return {**box, 'text': text, 'size': size, 'emphasis': emphasized(text)}
    raise ValueError('Ein erkanntes Wort passt auch verkleinert nicht sicher ins animierte Untertitelformat.')


def _placement_events(words, intervals, centers, supplied):
    """Validate complete subdivisions of existing ASS word events, never text."""
    if supplied is None:
        return [{'word_index': i, 'start': start, 'end': end, 'center_y': centers[i]}
                for i, (start, end) in enumerate(intervals)]
    if not isinstance(supplied, (list, tuple)) or len(supplied) > 12000:
        raise ValueError('Ungültiger Untertitel-Ereignisplan.')
    result, index = [], 0
    cursor = intervals[0][0] if intervals else None
    for event in supplied:
        if (not isinstance(event, dict) or set(event) != {'word_index', 'start', 'end', 'center_y'}
                or type(event['word_index']) is not int or event['word_index'] != index
                or index >= len(words)):
            raise ValueError('Untertitelplan muss vorhandene Wörter in ihrer Reihenfolge abdecken.')
        start, end = event['start'], event['end']
        if (any(type(t) not in (int, float) or not math.isfinite(t) or
                abs(t * 100 - round(t * 100)) > 1e-7 for t in (start, end))
                or abs(start - cursor) > 1e-8 or not start < end
                or end > intervals[index][1] + 1e-8):
            raise ValueError('Untertitelplan enthält eine Lücke, Überlappung oder verschobene Wortzeit.')
        anchor = _caption_center(event['center_y'])
        result.append({'word_index': index, 'start': start, 'end': end, 'center_y': anchor})
        cursor = end
        if abs(end - intervals[index][1]) <= 1e-8:
            index += 1
            cursor = intervals[index][0] if index < len(intervals) else None
    if index != len(words):
        raise ValueError('Untertitelplan lässt vorhandene Wortzeiten aus.')
    return result


def write_subtitles(path, transcript, *, center_y=CENTER_Y, max_duration=None,
                    word_centers=None, placement_events=None):
    """Write Style C at an explicit safe anchor, optionally bounded by the clip.

    ``max_duration`` caps only the 120ms display tail. An actual word or timing
    repair extending beyond that bound is rejected instead of silently clipped.
    ``word_centers`` optionally assigns one checked anchor per normalized word;
    it never changes the transcript, word order, timing or animation limits.
    ``placement_events`` may split those exact display intervals at scene cuts;
    text always comes from word_index, and gaps/overlaps/time changes are rejected.
    Legacy callers keep byte-identical ASS styling and the original position.
    """
    events, srt, bounds = [], [], []
    path = Path(path)
    center_y = _caption_center(center_y)
    limit = MAX_CAPTION_SECONDS
    if max_duration is not None:
        if (isinstance(max_duration, bool) or not isinstance(max_duration, (int, float))
                or not 0 < max_duration <= MAX_CAPTION_SECONDS or not math.isfinite(max_duration)):
            raise ValueError('Untertitelgrenze muss endlich, positiv und höchstens 190 Sekunden sein.')
        # ASS is centisecond-based: rounding up could extend past the clip.
        limit = math.floor(max_duration * 100 + 1e-8) / 100
        # Unlike the permissive legacy export helper, a bounded production
        # render must not silently discard words before checking their limits.
        if not isinstance(transcript, dict) or not isinstance(transcript.get('segments'), list):
            raise ValueError('Ungültiges Transkript für begrenzte Untertitel.')
        for segment in transcript['segments']:
            if not isinstance(segment, dict):
                raise ValueError('Ungültiges Segment für begrenzte Untertitel.')
            if not isinstance(segment.get('words'), list):
                raise ValueError('Echte Wortzeiten fehlen für begrenzte Untertitel.')
            for word in segment['words']:
                if (not isinstance(word, dict) or
                        any(isinstance(word.get(key), bool) or not isinstance(word.get(key), (int, float))
                            for key in ('start', 'end')) or
                        not 0 <= word['start'] <= word['end'] <= max_duration + 1e-8):
                    raise ValueError('Ein Wort hat ungültige Zeiten oder reicht über das Clipende hinaus.')
    font(FONT_SIZE)  # Fail explicitly even when no transcribed words are present.
    def stamp(t):
        ms = round(t*1000)
        return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
    words = normalized_words(transcript)
    if word_centers is None:
        centers = [center_y] * len(words)
    else:
        if not isinstance(word_centers, (list, tuple)) or len(word_centers) != len(words):
            raise ValueError('Untertitelpositionen müssen genau den normalisierten Wörtern entsprechen.')
        centers = [_caption_center(value) for value in word_centers]
    if max_duration is not None and any(word['source_end'] > max_duration + 1e-8 or
                                        word['end'] > limit + 1e-8 for word in words):
        raise ValueError('Ein Wort reicht über das Clipende hinaus; nur Untertitel-Nachlauf darf begrenzt werden.')
    intervals = []
    for i, word in enumerate(words):
        a = word['start']
        b = min(word['end']+.12, words[i+1]['start']) if i+1 < len(words) else word['end']+.12
        b = min(limit, round(b*100)/100)
        intervals.append((a, b))
    positions = _placement_events(words, intervals, centers, placement_events)
    if placement_events is not None:
        actual_centers = [None] * len(words)
        for event in positions:
            if actual_centers[event['word_index']] is None:
                actual_centers[event['word_index']] = event['center_y']
        if word_centers is not None and centers != actual_centers:
            raise ValueError('Wortpositionen widersprechen dem Untertitel-Ereignisplan.')
        centers = actual_centers
    for event in positions:
        i, a, b = event['word_index'], event['start'], event['end']
        word, word_center = words[i], event['center_y']
        p = word_layout(word, center_y=word_center)
        colour = ACCENT if p['emphasis'] else '&H00FFFFFF&'
        angle = -MAX_ROTATION if i%2 == 0 else MAX_ROTATION
        duration_ms = round((b-a)*1000)
        # Short words keep a visible centre rather than fading throughout their
        # entire event. Standard words retain the preview's 20/35ms fades.
        fade_in, fade_out = min(20, duration_ms//4), min(35, duration_ms//4)
        tags = (rf'\an5\move({CENTER_X},{word_center+MOVE_Y},{CENTER_X},{word_center},0,90)'
                rf'\fs{p["size"]}\1c{colour}\fscx85\fscy85\frz{angle}'
                r'\t(0,80,\fscx104\fscy104\frz0)\t(80,140,\fscx100\fscy100)'
                rf'\fad({fade_in},{fade_out})')
        events.append(f'Dialogue: 1,{ass_time(a)},{ass_time(b)},Caption,,0,0,0,,{{{tags}}}{p["text"]}')
        bounds.append({**p, 'start': a, 'end': b, 'word': word['word'],
            'source_start': word['source_start'], 'source_end': word['source_end'],
            'timing_adjusted': word['timing_adjusted'],
            **({'numeric_parts': word['numeric_parts']} if 'numeric_parts' in word else {})})
    for group in groups(transcript):
        a,b = group[0]['start'],group[-1]['end']
        srt.append(f'{len(srt)+1}\n{stamp(a)} --> {stamp(b)}\n'+ ' '.join(w['word'] for w in group)+'\n')
    header = '''[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Caption,Impact,116,&H00FFFFFF,&H00A0FFB6,&H0012141A,&H90000000,0,0,0,0,100,100,0,0,1,5.5,1.6,5,80,100,0,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
'''
    path.write_text(header+'\n'.join(events)+'\n',encoding='utf-8')
    path.with_suffix('.srt').write_text('\n'.join(srt),encoding='utf-8')
    return {'version':VERSION,'style':'kinetic-word','groups':len(srt),'words':len(words),'bounds':bounds,
            'center_y': centers[0] if centers else center_y, 'word_centers': centers,
            'placement_events': positions, 'events': len(positions),
            'max_duration': max_duration,
            'font': {'family': FONT_NAME, 'file': FONT_PATH.name, 'fallback': False},
            'timing_policy': 'centiseconds-min40ms-no-overlap',
            'timing_adjusted_words': sum(w['timing_adjusted'] for w in words),
            'display_normalization': {'version': 1,
                'policy': 'integer-plus-separator-digits-pair',
                'max_join_gap_seconds': MAX_NUMERIC_JOIN_GAP,
                'joined_numeric_words': sum('numeric_parts' in w for w in words)},
            'emphasis_policy': 'reaction-negation-numbers-long-words-punctuation-v1',
            'bounds_policy': 'animated-union-outline-shadow-v1'}
