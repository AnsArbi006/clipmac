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


def normalized_words(transcript):
    """Keep valid timed tokens, including zero/short tokens, without overlap.

    ASS uses centiseconds. Tokens shorter than 40ms borrow available preceding
    time, then extend forward if necessary; overlapping tokens are serialized.
    Such display-time repairs are reported, not claimed as new ASR alignment.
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


def animated_bounds(text, size):
    """Conservative union over ALL positions/scales/rotations, including paint.

    Include font line metrics and glyph overhang, outline, shadow and a 2px
    rasterization allowance. cos(theta)<=1 bounds the complete rotation path,
    so this rectangle includes intermediate frames, not just keyframes.
    """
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
    x, y = math.floor(CENTER_X-half_w), math.floor(CENTER_Y-half_h)
    right, bottom = math.ceil(CENTER_X+half_w), math.ceil(CENTER_Y+MOVE_Y+half_h)
    return {'x': x, 'y': y, 'width': right-x, 'height': bottom-y,
            'left': x, 'top': y, 'right': right, 'bottom': bottom}


def word_layout(word):
    text = safe_ass(word['word']).upper()
    for size in range(FONT_SIZE, 11, -2):
        box = animated_bounds(text, size)
        if (box['left'] >= SAFE_LEFT and box['right'] <= SAFE_RIGHT
                and box['top'] >= SAFE_TOP and box['bottom'] <= SAFE_BOTTOM):
            return {**box, 'text': text, 'size': size, 'emphasis': emphasized(text)}
    raise ValueError('Ein erkanntes Wort passt auch verkleinert nicht sicher ins animierte Untertitelformat.')


def write_subtitles(path, transcript):
    events, srt, bounds = [], [], []
    path = Path(path)
    font(FONT_SIZE)  # Fail explicitly even when no transcribed words are present.
    def stamp(t):
        ms = round(t*1000)
        return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
    words = normalized_words(transcript)
    for i, word in enumerate(words):
        a = word['start']
        b = min(word['end']+.12, words[i+1]['start']) if i+1 < len(words) else word['end']+.12
        b = min(MAX_CAPTION_SECONDS, round(b*100)/100)
        p = word_layout(word)
        colour = ACCENT if p['emphasis'] else '&H00FFFFFF&'
        angle = -MAX_ROTATION if i%2 == 0 else MAX_ROTATION
        duration_ms = round((b-a)*1000)
        # Short words keep a visible centre rather than fading throughout their
        # entire event. Standard words retain the preview's 20/35ms fades.
        fade_in, fade_out = min(20, duration_ms//4), min(35, duration_ms//4)
        tags = (rf'\an5\move({CENTER_X},{CENTER_Y+MOVE_Y},{CENTER_X},{CENTER_Y},0,90)'
                rf'\fs{p["size"]}\1c{colour}\fscx85\fscy85\frz{angle}'
                r'\t(0,80,\fscx104\fscy104\frz0)\t(80,140,\fscx100\fscy100)'
                rf'\fad({fade_in},{fade_out})')
        events.append(f'Dialogue: 1,{ass_time(a)},{ass_time(b)},Caption,,0,0,0,,{{{tags}}}{p["text"]}')
        bounds.append({**p, 'start': a, 'end': b, 'word': word['word'],
            'source_start': word['source_start'], 'source_end': word['source_end'],
            'timing_adjusted': word['timing_adjusted']})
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
    return {'version':VERSION,'style':'kinetic-word','groups':len(srt),'words':len(bounds),'bounds':bounds,
            'font': {'family': FONT_NAME, 'file': FONT_PATH.name, 'fallback': False},
            'timing_policy': 'centiseconds-min40ms-no-overlap',
            'timing_adjusted_words': sum(w['timing_adjusted'] for w in words),
            'emphasis_policy': 'reaction-negation-numbers-long-words-punctuation-v1',
            'bounds_policy': 'animated-union-outline-shadow-v1'}
