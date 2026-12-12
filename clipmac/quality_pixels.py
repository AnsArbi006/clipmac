"""Independent crop-to-render pixel comparison using PIL/NumPy, no model.

A match establishes that the selected source rectangles reached the expected
output panels. It does NOT establish that those rectangles are the correct
webcam or interesting content. Captions are masked only at their actual times.
Active camera pulses are explicitly unsupported, never silently accepted.
"""
from __future__ import annotations

import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


VERSION = 1
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_IMAGE_EDGE = 960
MAX_CAPTION_BOUNDS = 2000
MAX_MAE = .12                 # RGB mean absolute error in [0, 1], after blur.
MIN_CORRELATION = .78         # Pearson correlation of luminance.
MIN_STDDEV = .025             # Flat areas cannot establish crop identity.
MIN_VALID_FRACTION = .60       # Avoid approving a mostly masked comparison.
BLUR_RADIUS = 1.0             # Suppress JPEG and downsample/upsample detail.
FRAME_MARGIN = 1 / 30
PULSE_DURATION = .4           # 0.1 s attack + 0.3 s release in layout.py.
HEAD_CLEARANCE = 16          # Canonical 1080x1920 output pixels.


def _number(value):
    if type(value) not in (int, float):
        raise ValueError('Expected a finite number.')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('Expected a finite number.')
    return result


def _rect(value, width, height):
    if not isinstance(value, dict):
        raise ValueError('Missing rectangle.')
    x, y, w, h = (_number(value.get(k)) for k in ('x', 'y', 'w', 'h'))
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width + 1e-6 or y + h > height + 1e-6:
        raise ValueError('Rectangle outside source image.')
    return x, y, x + w, y + h


def _image(path):
    with Path(path).open('rb') as file:
        raw = file.read(MAX_IMAGE_BYTES + 1)
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError('Image exceeds input limit.')
    with Image.open(io.BytesIO(raw)) as image:
        if (image.format not in {'JPEG', 'PNG', 'WEBP'} or getattr(image, 'n_frames', 1) != 1
                or min(image.size) < 16 or max(image.size) > MAX_IMAGE_EDGE):
            raise ValueError('Expected a bounded single-frame image.')
        return image.convert('RGB')


def _empty_panel():
    return {'mae': None, 'correlation': None, 'valid_fraction': None,
            'reference_stddev': None, 'render_stddev': None, 'alignment': None}


def _caption_rectangles(bounds, at, *, section_window=None):
    if not isinstance(bounds, list) or len(bounds) > MAX_CAPTION_BOUNDS:
        raise ValueError('Missing or excessive caption bounds.')
    result = []
    for bound in bounds:
        if not isinstance(bound, dict):
            raise ValueError('Invalid caption bounds.')
        if all(key in bound for key in ('left', 'top', 'right', 'bottom')):
            left, top, right, bottom = (_number(bound[k]) for k in ('left', 'top', 'right', 'bottom'))
        else:
            left, top = _number(bound.get('x')), _number(bound.get('y'))
            right = left + _number(bound.get('width'))
            bottom = top + _number(bound.get('height'))
        if left < 0 or top < 0 or right <= left or bottom <= top or right > 1080 or bottom > 1920:
            raise ValueError('Caption bounds outside output.')
        if 'start' in bound or 'end' in bound:
            start, end = _number(bound.get('start')), _number(bound.get('end'))
            if start < 0 or end <= start:
                raise ValueError('Invalid caption times.')
            # A requested extraction time can land on either adjacent 30fps
            # frame; mask the union within one frame on both sides.
            if not start - FRAME_MARGIN <= at <= end + FRAME_MARGIN:
                continue
            # Masking needs both adjacent frames, but a head from this layout
            # section cannot collide with text that ended in the previous one.
            # Keep the one-frame margin within the section and half-open event
            # boundaries across sections, matching the caption-placement gate.
            if section_window is not None and not (
                    max(start, section_window[0]) < min(end, section_window[1])):
                continue
        result.append((left, top, right, bottom))
    return result


def _contains(outer, inner):
    return (outer[0] <= inner[0]+1e-6 and outer[1] <= inner[1]+1e-6
            and outer[2]+1e-6 >= inner[2] and outer[3]+1e-6 >= inner[3])


def _project(region, crop, output_y, output_height):
    left, top = max(region[0], crop[0]), max(region[1], crop[1])
    right, bottom = min(region[2], crop[2]), min(region[3], crop[3])
    if left >= right or top >= bottom:
        return None
    return ((left-crop[0])*1080/(crop[2]-crop[0]),
            output_y+(top-crop[1])*output_height/(crop[3]-crop[1]),
            (right-crop[0])*1080/(crop[2]-crop[0]),
            output_y+(bottom-crop[1])*output_height/(crop[3]-crop[1]))


def _head_rectangles(section, camera, content, width, height):
    # Opting out of the blanket panel ban requires an explicit complete camera
    # head. A merely visible intersection is not proof of an uncropped head.
    normalized = _rect(section.get('face'), 1, 1)
    primary = tuple(value*scale for value, scale in zip(normalized, (width, height, width, height)))
    if not _contains(camera, primary):
        raise ValueError('Camera head is not completely inside its selected crop.')
    declared = section.get('protected_regions')
    if not isinstance(declared, list) or len(declared) > 1000:
        raise ValueError('Missing or excessive protected-region evidence.')
    source_heads, output_heads = [primary], []
    for region in declared:
        if (not isinstance(region, dict) or region.get('kind') not in {'face', 'content'}
                or region.get('space') not in {'source', 'output'}):
            raise ValueError('Invalid protected-region evidence.')
        if region['kind'] != 'face':
            continue  # Main-content clearance remains the caption-placement gate.
        if region['space'] == 'output':
            output_heads.append(_rect(region, 1080, 1920))
        else:
            head = _rect(region, width, height)
            if not any(_contains(crop, head) for crop in (camera, content)):
                raise ValueError('Additional head is not completely visible in either panel.')
            source_heads.append(head)
    for head in source_heads:
        for crop, output_y, output_height in ((camera, 0, 640), (content, 640, 1280)):
            projected = _project(head, crop, output_y, output_height)
            if projected is not None:
                output_heads.append(projected)
    return output_heads


def _overlaps_head(caption, head):
    return (caption[0] < head[2]+HEAD_CLEARANCE and caption[2] > head[0]-HEAD_CLEARANCE
            and caption[1] < head[3]+HEAD_CLEARANCE and caption[3] > head[1]-HEAD_CLEARANCE)


def _mask(size, output_y, output_height, captions):
    width, height = size
    result = np.ones((height, width), dtype=bool)
    for left, top, right, bottom in captions:
        # Two comparison pixels include blur/antialiasing around the bounds.
        x1 = max(0, math.floor(left * width / 1080) - 2)
        x2 = min(width, math.ceil(right * width / 1080) + 2)
        y1 = max(0, math.floor((top - output_y) * height / output_height) - 2)
        y2 = min(height, math.ceil((bottom - output_y) * height / output_height) + 2)
        if x1 < x2 and y1 < y2:
            result[y1:y2, x1:x2] = False
    # Crop edges are more susceptible to independent JPEG/resizer rounding.
    result[:2, :] = result[-2:, :] = False
    result[:, :2] = result[:, -2:] = False
    return result


def _array(image, size, box):
    resized = image.resize(size, Image.Resampling.LANCZOS, box=box)
    return np.asarray(resized.filter(ImageFilter.GaussianBlur(BLUR_RADIUS)), dtype=np.float32) / 255


def _score(reference, rendered, mask):
    # Allow one common-resolution pixel of rounding, not a crop search over
    # unrelated regions. Use the same alignment for RGB error and correlation.
    height, width = mask.shape
    candidates = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            y1, y2 = max(0, -dy), min(height, height - dy)
            x1, x2 = max(0, -dx), min(width, width - dx)
            good = mask[y1:y2, x1:x2] & mask[y1+dy:y2+dy, x1+dx:x2+dx]
            valid = float(np.count_nonzero(good)) / (height * width)
            if not np.any(good):
                continue
            a = reference[y1:y2, x1:x2][good]
            b = rendered[y1+dy:y2+dy, x1+dx:x2+dx][good]
            mae = float(np.mean(np.abs(a - b)))
            lum_a = a @ np.array([.2126, .7152, .0722], dtype=np.float32)
            lum_b = b @ np.array([.2126, .7152, .0722], dtype=np.float32)
            std_a, std_b = float(np.std(lum_a)), float(np.std(lum_b))
            if min(std_a, std_b) < 1e-8:
                correlation = None
            else:
                aa, bb = lum_a - np.mean(lum_a), lum_b - np.mean(lum_b)
                correlation = float(np.clip(np.dot(aa, bb) / math.sqrt(float(np.dot(aa, aa) * np.dot(bb, bb))), -1, 1))
            candidates.append({'mae': mae, 'correlation': correlation, 'valid_fraction': valid,
                               'reference_stddev': std_a, 'render_stddev': std_b,
                               'alignment': {'x': dx, 'y': dy}})
    return min(candidates, key=lambda score: score['mae']) if candidates else _empty_panel()


def inspect_pixels(source_jpeg, final_jpeg, section, source_width, source_height,
                   caption_bounds, punch_ins, time, *, protect_camera_panel=True):
    """Compare a split render with exactly the selected source crops.

    ``section`` is a layout-timeline section; crops use original source pixels.
    Images are corresponding source/final samples, already resized to <=960px.
    ``caption_bounds`` is the list from caption-layout.json (1080x1920 units).
    The default forbids captions anywhere in the camera panel. Explicit False
    permits free areas only with complete head evidence and16px clearance to
    every declared visible head; active camera pulses remain unsupported.
    On invalid input or insufficient evidence, return approved=False and codes;
    never infer missing bounds, ignore active zoom, or treat a flat match as proof.
    """
    result = {'version': VERSION, 'approved': False, 'camera': _empty_panel(),
              'content': _empty_panel(), 'issues': [],
              'scope': 'selected_crop_pixel_consistency_not_semantic_quality',
              'thresholds': {'max_mae': MAX_MAE, 'min_correlation': MIN_CORRELATION,
                             'min_stddev': MIN_STDDEV, 'min_valid_fraction': MIN_VALID_FRACTION,
                             'head_clearance_px': HEAD_CLEARANCE}}
    try:
        at, width, height = _number(time), _number(source_width), _number(source_height)
        if min(width, height) <= 0 or at < 0 or not isinstance(section, dict):
            raise ValueError('Invalid source/time.')
        start, end = _number(section.get('start')), _number(section.get('end'))
        if start < 0 or end <= start or not start <= at < end:
            raise ValueError('Sample lies outside section.')
        layout = section.get('layout')
        if not isinstance(layout, dict) or layout.get('mode') != 'split' or layout.get('camera_height') != 640:
            raise ValueError('Expected 640/1280 split layout.')
        camera, content = _rect(layout.get('camera'), width, height), _rect(layout.get('content'), width, height)
        captions = _caption_rectangles(caption_bounds, at)
        if type(protect_camera_panel) is not bool:
            raise ValueError('Camera-protection policy must be explicit boolean.')
        result['caption_policy'] = 'whole_camera_panel' if protect_camera_panel else 'static_camera_head_clearance'
        if protect_camera_panel:
            if any(top < 640 for _, top, _, _ in captions):
                result['issues'].append('caption_in_camera')
        else:
            try:
                heads = _head_rectangles(section, camera, content, width, height)
            except (ValueError, TypeError, KeyError, OverflowError):
                result['issues'].append('missing_or_invalid_head_evidence')
                return result
            co_visible_captions = _caption_rectangles(caption_bounds, at, section_window=(start, end))
            if any(_overlaps_head(caption, head) for caption in co_visible_captions for head in heads):
                result['issues'].append('caption_overlaps_head')
        if not isinstance(punch_ins, (list, tuple)) or len(punch_ins) > 20:
            raise ValueError('Invalid camera-pulse data.')
        pulses = [_number(p) for p in punch_ins]
        if any(p < 0 or p > 190 for p in pulses):
            raise ValueError('Invalid camera-pulse time.')
        active_pulse = any(p - FRAME_MARGIN <= at <= p + PULSE_DURATION + FRAME_MARGIN for p in pulses)
        if active_pulse:
            result['issues'].append('active_camera_pulse')
        source, final = _image(source_jpeg), _image(final_jpeg)
        if (abs(source.width/source.height - width/height) > .01
                or abs(final.width/final.height - 1080/1920) > .01
                or final.width < 180 or final.height < 320):
            raise ValueError('Sample aspect ratio or resolution mismatch.')
        for key, crop, size, output_y, output_height in (
                ('camera', camera, (270, 160), 0, 640),
                ('content', content, (270, 320), 640, 1280)):
            if key == 'camera' and active_pulse:
                continue
            source_box = (crop[0]*source.width/width, crop[1]*source.height/height,
                          crop[2]*source.width/width, crop[3]*source.height/height)
            target_box = (0, output_y*final.height/1920, final.width,
                          (output_y+output_height)*final.height/1920)
            stats = _score(_array(source, size, source_box), _array(final, size, target_box),
                           _mask(size, output_y, output_height, captions))
            result[key] = stats
            if stats['valid_fraction'] is None or stats['valid_fraction'] < MIN_VALID_FRACTION:
                result['issues'].append(key + '_insufficient_unmasked_area')
            elif min(stats['reference_stddev'], stats['render_stddev']) < MIN_STDDEV:
                result['issues'].append(key + '_insufficient_detail')
            elif (stats['mae'] > MAX_MAE or stats['correlation'] is None
                  or stats['correlation'] < MIN_CORRELATION):
                result['issues'].append(key + '_mismatch')
        result['approved'] = not result['issues']
    except (OSError, ValueError, TypeError, KeyError, OverflowError, Image.DecompressionBombError):
        result['issues'].append('invalid_input')
    return result
