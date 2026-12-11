"""Deterministic caption checks, not a transcription-correctness classifier.

No inference or transcript repair happens here. Timed placement reads local
font metrics through the caption renderer. ``accepted`` means that
the available timing/plausibility evidence has no blocking finding; confidence
coverage remains explicit and missing model scores are never called a pass.
All times refer to the same already-edited video. All placement rectangles are
pixels unless they are the existing normalized ``section.face`` rectangle.
"""
import math
import re
import statistics
import unicodedata
from difflib import SequenceMatcher


VERSION = 1
MAX_WORDS = 10000


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _tokens(text):
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())


def _words(transcript):
    if not isinstance(transcript, dict) or not isinstance(transcript.get("segments"), list):
        return []
    return [word for segment in transcript["segments"] if isinstance(segment, dict)
            for word in (segment.get("words") if isinstance(segment.get("words"), list) else [])]


def _score_summary(values, expected, *, low=None, high=None):
    count = len(values)
    return {"status": "unknown" if not count else "known" if count == expected else "partial",
            "available": count, "expected": expected,
            "mean": sum(values) / count if count else None,
            "minimum": min(values) if count else None,
            "maximum": max(values) if count else None,
            "flagged": sum((low is not None and value < low) or
                           (high is not None and value > high) for value in values) if count else None}


def audit_transcript(transcript, duration):
    """Audit raw word order/times and available ASR signals, without mutation.

    Repetition/rate/ASR findings request another local pass; they are warnings
    about ambiguity, not a reason to delete words. Missing confidence is unknown
    and separately reported. Callers decide whether that evidence is required.
    """
    issues = []

    def issue(code, message, *, severity="warning", retry=True, **details):
        issues.append({"code": code, "severity": severity, "message": message,
                       "retry_recommended": retry, **details})

    clip_duration = _number(duration)
    if clip_duration is None or clip_duration <= 0:
        issue("invalid_duration", "Cliplänge fehlt oder ist nicht endlich und positiv.", severity="error", retry=False)
    segments = transcript.get("segments") if isinstance(transcript, dict) else None
    if not isinstance(segments, list):
        issue("invalid_transcript", "Transkript enthält keine gültige Segmentliste.", severity="error")
        segments = []
    raw_words = _words(transcript)
    if len(raw_words) > MAX_WORDS:
        issue("too_many_words", "Wortliste überschreitet die lokale Prüfgrenze.", severity="error")
        raw_words = raw_words[:MAX_WORDS]
    valid, invalid_indices, out_of_clip, reversed_indices, overlaps = [], [], [], [], []
    zero_duration = 0
    probabilities, no_speech, logprobs, compression = [], [], [], []
    invalid_scores = 0
    previous_start = previous_end = None
    for index, word in enumerate(raw_words):
        if not isinstance(word, dict):
            invalid_indices.append(index)
            continue
        a, b = _number(word.get("start")), _number(word.get("end"))
        text = word.get("word")
        if a is None or b is None or a < 0 or b < a or not isinstance(text, str) or not text.strip():
            invalid_indices.append(index)
            continue
        if clip_duration is not None and b > clip_duration + 1e-6:
            out_of_clip.append(index)
        if previous_start is not None and a < previous_start - 1e-6:
            reversed_indices.append(index)
        if previous_end is not None and a < previous_end - .02:
            overlaps.append(index)
        previous_start, previous_end = a, b
        zero_duration += b == a
        valid.append({"start": a, "end": b, "word": text, "tokens": _tokens(text)})
        if "probability" in word and word["probability"] is not None:
            probability = _number(word["probability"])
            if probability is None or not 0 <= probability <= 1:
                invalid_scores += 1
            else:
                probabilities.append(probability)
    for code, indices, message in (
            ("invalid_word", invalid_indices, "Wörter haben ungültige, fehlende oder nicht endliche Zeitangaben/Textfelder."),
            ("word_outside_clip", out_of_clip, "Wortzeiten liegen außerhalb des Clips; Wörter werden nicht abgeschnitten."),
            ("unordered_words", reversed_indices, "Wörter stehen nicht in zeitlicher Reihenfolge."),
            ("overlapping_words", overlaps, "Wortzeiten überschneiden sich um mehr als 20 ms.")):
        if indices:
            issue(code, message, severity="error", count=len(indices), word_indices=indices[:8])
    if not valid:
        issue("no_timed_words", "Keine überprüfbaren Wörter mit Zeitangaben vorhanden.", severity="error")

    segment_score_count = 0
    rate_flags = []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            issue("invalid_segment", "Ungültiges Segment in der Transkription.", severity="error", segment_index=index)
            continue
        words = segment.get("words")
        if not isinstance(words, list) or not words:
            if str(segment.get("text", "")).strip():
                issue("missing_word_times", "Segmenttext hat keine echten Wortzeiten.", severity="error", segment_index=index)
            continue
        segment_score_count += 1
        if "start" in segment or "end" in segment:
            a, b = _number(segment.get("start")), _number(segment.get("end"))
            if a is None or b is None or a < 0 or b < a:
                issue("invalid_segment_times", "Segmentzeit ist ungültig.", severity="error", segment_index=index)
            elif clip_duration is not None and b > clip_duration + 1e-6:
                issue("segment_outside_clip", "Segmentzeit reicht über die Cliplänge hinaus.", severity="error", segment_index=index)
        timed = [(word, _number(word.get("start")), _number(word.get("end")))
                 for word in words if isinstance(word, dict)]
        timed = [(word, a, b) for word, a, b in timed if a is not None and b is not None and b >= a]
        token_count = sum(len(_tokens(w.get("word", ""))) for w, _, _ in timed if isinstance(w.get("word"), str))
        span = max((b for _, _, b in timed), default=0) - min((a for _, a, _ in timed), default=0)
        if token_count >= 6 and (span <= 0 or token_count / span > 8):
            rate_flags.append(index)
        for key, target, minimum, maximum in (
                ("no_speech_prob", no_speech, 0, 1), ("avg_logprob", logprobs, None, 0),
                ("compression_ratio", compression, 0, None)):
            if key not in segment or segment[key] is None:
                continue
            score = _number(segment[key])
            if score is None or (minimum is not None and score < minimum) or (maximum is not None and score > maximum):
                invalid_scores += 1
            else:
                target.append(score)
    if rate_flags:
        issue("high_speech_rate", "Mehr als acht Wörter pro Sekunde in einem Segment: Timing/Erkennung überprüfen.", segment_indices=rate_flags[:8])
    stretched = [i for i, word in enumerate(valid)
                 if word["end"] - word["start"] > 4.5 or
                 (word["end"] - word["start"] > 2.5 and len("".join(word["tokens"])) <= 3)]
    if stretched:
        issue("stretched_word_times", "Einzelne Wortzeiten sind ungewöhnlich lang; keine automatische Kürzung.", word_indices=stretched[:8])
    if zero_duration >= 3 and zero_duration / max(1, len(valid)) > .25:
        issue("many_zero_duration_words", "Viele Wörter teilen einen Zeitpunkt ohne eigene Dauer.", count=zero_duration)

    tokens = [token for word in valid for token in word["tokens"]]
    repeated = None
    # Consecutive repeated phrases, language-independent. A short stutter or a
    # natural double/triple emphasis is allowed; this does not censor words.
    for size in range(1, min(8, len(tokens) // 3) + 1):
        for start in range(len(tokens) - size * 3 + 1):
            phrase = tokens[start:start + size]
            count, cursor = 1, start + size
            while tokens[cursor:cursor + size] == phrase:
                count, cursor = count + 1, cursor + size
            if (size == 1 and count >= 6) or (size > 1 and count >= 3 and count * size >= 9):
                repeated = {"token_index": start, "phrase_length": size, "repetitions": count}
                break
        if repeated:
            break
    if repeated:
        issue("repeated_phrase", "Auffällig oft direkt wiederholte Wortfolge; zweite Transkription nötig.", **repeated)
    if invalid_scores:
        issue("invalid_confidence", "Vorhandene ASR-Messwerte sind ungültig und werden nicht als gute Erkennung gewertet.", count=invalid_scores)
    if probabilities and (min(probabilities) < .12 or
                          (len(probabilities) >= 3 and (sum(probabilities) / len(probabilities) < .5 or
                           sum(p < .35 for p in probabilities) / len(probabilities) >= .25))):
        issue("low_word_probability", "Vorhandene Wortwahrscheinlichkeiten sind auffällig niedrig.")
    if any(value > .6 for value in no_speech):
        issue("high_no_speech_probability", "ASR meldet hohe Wahrscheinlichkeit für Nicht-Sprache trotz erkannter Wörter.")
    if any(value < -1 for value in logprobs):
        issue("low_average_log_probability", "ASR-Segmentwahrscheinlichkeit ist auffällig niedrig.")
    if any(value > 2.4 for value in compression):
        issue("high_compression_ratio", "Hohe ASR-Kompression kann auf wiederholte Halluzinationen hinweisen.")
    span = max((w["end"] for w in valid), default=0) - min((w["start"] for w in valid), default=0)
    confidence = {"word_probability": _score_summary(probabilities, len(valid), low=.35),
                  "no_speech_prob": _score_summary(no_speech, segment_score_count, high=.6),
                  "avg_logprob": _score_summary(logprobs, segment_score_count, low=-1),
                  "compression_ratio": _score_summary(compression, segment_score_count, high=2.4)}
    return {"version": VERSION, "accepted": not issues, "issues": issues,
            "retry_recommended": any(i["retry_recommended"] for i in issues),
            "stats": {"word_count": len(valid), "raw_word_count": len(raw_words), "token_count": len(tokens),
                      "duration": clip_duration, "speech_span": span,
                      "words_per_second": len(tokens) / span if span > 0 else None,
                      "zero_duration_words": zero_duration, "confidence": confidence,
                      "semantic_accuracy": "unknown", "check_scope": "timing_and_asr_plausibility"}}


def compare_transcripts(primary, secondary, *, duration=None):
    """Compare whole ASR candidates. Never merge text or invent a correction.

    Agreement cannot prove truth, especially for two passes of the same model.
    A replacement must itself pass the checks and retain >=70% token agreement;
    two valid candidates need >=90% agreement for automatic selection. Only a
    candidate with complete model-score coverage may be selected. An old
    primary without scores is replaced by the agreeing scored secondary.
    """
    def timed_words(transcript):
        return [w for w in _words(transcript) if isinstance(w, dict) and isinstance(w.get("word"), str)]

    left, right = timed_words(primary), timed_words(secondary)
    inferred = max((_number(w.get("end")) or 0 for w in left + right), default=0)
    bound = duration if duration is not None else inferred
    audits = {"primary": audit_transcript(primary, bound), "secondary": audit_transcript(secondary, bound)}

    def aligned(words):
        return [(token, _number(w.get("start"))) for w in words for token in _tokens(w["word"])]

    a, b = aligned(left), aligned(right)
    issues, similarity, matched, deltas = [], None, 0, []
    if a and b and len(a) <= MAX_WORDS and len(b) <= MAX_WORDS:
        matcher = SequenceMatcher(None, [x[0] for x in a], [x[0] for x in b], autojunk=False)
        similarity = matcher.ratio()
        for block in matcher.get_matching_blocks():
            matched += block.size
            for i in range(block.size):
                ta, tb = a[block.a + i][1], b[block.b + i][1]
                if ta is not None and tb is not None:
                    deltas.append(abs(ta - tb))
    median_delta = statistics.median(deltas) if deltas else None
    timing_agrees = median_delta is not None and median_delta <= .5
    confidence_known = {name: all(audit["stats"]["confidence"][key]["status"] == "known"
                                 for key in ("word_probability", "no_speech_prob", "avg_logprob", "compression_ratio"))
                        for name, audit in audits.items()}
    recommended = "review"
    if audits["primary"]["accepted"] and audits["secondary"]["accepted"] and similarity is not None and similarity >= .9 and timing_agrees:
        if confidence_known["primary"]:
            recommended = "primary"
        elif confidence_known["secondary"]:
            recommended = "secondary"
    elif not audits["primary"]["accepted"] and audits["secondary"]["accepted"] and confidence_known["secondary"] and similarity is not None and similarity >= .7 and timing_agrees:
        recommended = "secondary"
    if recommended == "review":
        issues.append({"code": "transcription_disagreement", "severity": "warning",
                       "message": "Transkriptionen bestätigen sich nicht ausreichend; keine automatische Wortkorrektur."})
    return {"version": VERSION, "agreement": {"status": "known" if similarity is not None else "unknown",
            "token_similarity": similarity, "matched_words": matched, "timing_median_delta": median_delta},
            "plausibility": audits, "recommended": recommended, "issues": issues,
            "confidence_known": confidence_known, "clip_boundary_verified": duration is not None,
            "semantic_accuracy": "unknown"}


def _rectangle(value, width, height):
    if not isinstance(value, dict):
        return None
    values = [_number(value.get(key)) for key in ("x", "y", "w", "h")]
    if any(v is None for v in values):
        return None
    x, y, w, h = values
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width + 1e-6 or y + h > height + 1e-6:
        return None
    return {"x": x, "y": y, "w": w, "h": h}


def _project(region, crop, output_y, output_height):
    left, top = max(region["x"], crop["x"]), max(region["y"], crop["y"])
    right = min(region["x"] + region["w"], crop["x"] + crop["w"])
    bottom = min(region["y"] + region["h"], crop["y"] + crop["h"])
    if left >= right or top >= bottom:
        return None
    return {"x": (left - crop["x"]) * 1080 / crop["w"],
            "y": output_y + (top - crop["y"]) * output_height / crop["h"],
            "w": (right - left) * 1080 / crop["w"], "h": (bottom - top) * output_height / crop["h"]}


def _contains(crop, region):
    # Projection alone only proves that an intersection is visible. A protected
    # face/card must fit completely; retain tolerance only for float arithmetic.
    return (crop is not None and crop["x"] <= region["x"] + 1e-6
            and crop["y"] <= region["y"] + 1e-6
            and crop["x"] + crop["w"] >= region["x"] + region["w"] - 1e-6
            and crop["y"] + crop["h"] >= region["y"] + region["h"] - 1e-6)


def _minimal_anchor_path(allowed, anchors):
    """Minimize anchor changes first, then prefer the earlier safe anchors."""
    costs, parents = {}, []
    for index, choices in enumerate(allowed):
        current, previous = {}, {}
        for rank, anchor in enumerate(anchors):
            if anchor not in choices:
                continue
            if index == 0:
                current[anchor] = (0, rank)
                previous[anchor] = None
            else:
                score, prior = min(((value[0] + (old != anchor), value[1] + rank), old)
                                   for old, value in costs.items())
                current[anchor] = score
                previous[anchor] = prior
        if not current:
            return None
        costs = current
        parents.append(previous)
    if not costs:
        return None
    anchor = min(costs, key=lambda value: (costs[value], anchors.index(value)))
    result = []
    for previous in reversed(parents):
        result.append(anchor)
        anchor = previous[anchor]
    return list(reversed(result))


def choose_caption_position(timeline, source_width, source_height, *, transcript=None,
                            protect_camera_panel=True):
    """Legacy panel protection by default; static cameras may protect heads.

    The static mode requires a complete validated head in every split section.
    It tries the legacy four anchors first, including their word/event paths,
    before considering additional anchors derived from actual protected edges.
    """
    return _choose_caption_position(timeline, source_width, source_height,
        transcript=transcript, protect_camera_panel=protect_camera_panel,
        anchors=(850, 1120, 1390, 1580), allow_extra_search=protect_camera_panel is False)


def _choose_caption_position(timeline, source_width, source_height, *, transcript,
                             protect_camera_panel, anchors, allow_extra_search):
    """Prefer one safe Style-C anchor, then the fewest safe word-level changes.

    Every section must declare ``protected_regions`` (even if explicitly empty).
    Each region has x/y/w/h, space='source'|'output', kind='content'|'face'.
    The existing normalized ``face`` is also protected in both visible panels.
    With a transcript, use the renderer's animated word bounds and centisecond
    event timings, including its 120ms tail. A word only collides with protected
    regions in sections during which it is actually displayed. Without a
    transcript retain the conservative whole-safe-area legacy policy.
    No free anchor or missing/malformed evidence fails closed.
    """
    issues, protected = [], []
    width, height = _number(source_width), _number(source_height)

    def failure(code, message):
        issues.append({"code": code, "severity": "error", "message": message})

    if type(protect_camera_panel) is not bool:
        failure("invalid_camera_protection", "Kameraschutz muss ausdrücklich aktiviert oder deaktiviert sein.")
    if width is None or height is None or width <= 0 or height <= 0:
        failure("invalid_source_dimensions", "Quellabmessungen sind ungültig.")
    if not isinstance(timeline, list) or not timeline:
        failure("missing_layout", "Keine überprüfbare Layout-Timeline vorhanden.")
        timeline = []
    previous_end = 0.0
    for section in timeline if not issues else []:
        if not isinstance(section, dict):
            failure("invalid_layout", "Ungültiger Layoutabschnitt.")
            continue
        start, end = _number(section.get("start")), _number(section.get("end"))
        if start is None or end is None or start < 0 or end <= start or abs(start - previous_end) > .001:
            failure("invalid_layout_times", "Layoutabschnitte sind ungültig, überlappend oder lückenhaft.")
        previous_end = end if end is not None else previous_end
        layout = section.get("layout")
        if not isinstance(layout, dict) or layout.get("mode") not in ("split", "portrait"):
            failure("invalid_layout", "Gerenderter Ausschnitt ist nicht bekannt.")
            continue
        content = _rectangle(layout.get("content"), width, height)
        camera = None
        camera_height = 0
        if layout["mode"] == "split":
            camera_height = _number(layout.get("camera_height"))
            camera = _rectangle(layout.get("camera"), width, height)
            if camera_height not in (640, 960) or camera is None:
                failure("invalid_camera_layout", "Facecam-Ausschnitt ist ungültig.")
                continue
            if protect_camera_panel:
                # Legacy mode also covers possible camera zoom pulses.
                protected.append({"x": 0, "y": 0, "w": 1080, "h": camera_height,
                                  "start": start, "end": end})
            elif section.get('face') is None:
                failure("missing_head_region", "Statische Kamera benötigt einen vollständigen geprüften Kopfschutzbereich.")
        if content is None:
            failure("invalid_content_layout", "Hauptausschnitt ist ungültig.")
            continue
        regions = section.get("protected_regions")
        if not isinstance(regions, list):
            failure("unknown_content_regions", "Wesentliche Bildbereiche wurden nicht ausdrücklich geprüft.")
            continue
        regions = list(regions)
        face = section.get("face")
        if face is not None:
            normalized = _rectangle(face, 1, 1)
            if normalized is None:
                failure("invalid_face_region", "Facecam-Schutzbereich ist ungültig.")
            else:
                source_face = {"x": normalized["x"] * width, "y": normalized["y"] * height,
                               "w": normalized["w"] * width, "h": normalized["h"] * height,
                               "space": "source", "kind": "face"}
                if not _contains(camera if camera is not None else content, source_face):
                    failure("face_partially_cropped", "Das erkannte Gesicht passt nicht vollständig in seinen Bildbereich.")
                regions.append(source_face)
        for raw in regions:
            if not isinstance(raw, dict) or raw.get("space") not in ("source", "output") or raw.get("kind") not in ("face", "content"):
                failure("invalid_protected_region", "Bildschutzbereich hat kein eindeutiges Koordinatensystem.")
                continue
            region = _rectangle(raw, 1080 if raw["space"] == "output" else width,
                                1920 if raw["space"] == "output" else height)
            if region is None:
                failure("invalid_protected_region", "Bildschutzbereich liegt außerhalb des Bildes.")
                continue
            if raw["space"] == "output":
                protected.append({**region, "start": start, "end": end})
                continue
            containers = [content] if raw["kind"] == "content" else [content, camera]
            if not any(_contains(crop, region) for crop in containers):
                failure("protected_region_partially_cropped", "Ein wesentlicher Quellbereich ist abgeschnitten oder fehlt im Ausschnitt.")
                continue
            mapped = [_project(region, content, camera_height, 1920 - camera_height)]
            if raw["kind"] == "face" and camera is not None:
                mapped.append(_project(region, camera, 0, camera_height))
            mapped = [box for box in mapped if box]
            if not mapped:
                failure("protected_region_not_visible", "Ein wesentlicher Quellbereich ist im Ausschnitt nicht sichtbar.")
            protected.extend({**box, "start": start, "end": end} for box in mapped)
    selected, bounds, time_bounds, word_centers, placement_events = None, None, [], None, None
    events = None
    policy = "full_timeline_protected_regions_v1"
    if transcript is not None:
        policy = "timed_animated_word_bounds_v1"
    if not issues and transcript is not None:
        audit = audit_transcript(transcript, previous_end)
        if not audit['accepted']:
            failure("invalid_caption_transcript", "Untertitel bestehen die Zeit- und Plausibilitätsprüfung nicht.")
        else:
            from .captions import _caption_center, normalized_words, word_layout
            try:
                words = normalized_words(transcript)
                limit = math.floor(previous_end * 100 + 1e-8) / 100
                if not words or any(word['source_end'] > previous_end + 1e-8 or
                                    word['end'] > limit + 1e-8 for word in words):
                    raise ValueError('Keine vollständigen Wortzeiten innerhalb der Cliplänge.')
                events = []
                for i, word in enumerate(words):
                    end = min(word['end'] + .12, words[i+1]['start']) if i+1 < len(words) else word['end'] + .12
                    events.append((word, word['start'], min(limit, round(end * 100) / 100)))
            except (ValueError, RuntimeError) as exc:
                failure("invalid_caption_display_times", str(exc))

    def overlaps(box, region):
        return (box['x'] < region['x'] + region['w'] + 16 and
                box['x'] + box['w'] > region['x'] - 16 and
                box['y'] < region['y'] + region['h'] + 16 and
                box['y'] + box['h'] > region['y'] - 16)

    # ASS is sampled on the output's 30fps frames. A split at e.g. 6.43s and
    # a crop boundary at 6.433333s take effect on exactly the same output frame.
    # Only use that equivalence when every internal layout boundary is exact.
    frame_exact = bool(events) and all(
        abs(section['start'] * 30 - round(section['start'] * 30)) < 1e-6
        for section in timeline)

    def safe(box):
        def simultaneous(region):
            if frame_exact:
                return (math.ceil(box['start'] * 30 - 1e-8) < math.ceil(region['end'] * 30 - 1e-8)
                        and math.ceil(box['end'] * 30 - 1e-8) > round(region['start'] * 30)
                        and math.ceil(box['start'] * 30 - 1e-8) < math.ceil(box['end'] * 30 - 1e-8))
            return box['start'] < region['end'] and box['end'] > region['start']
        return not any(simultaneous(region) and overlaps(box, region) for region in protected)

    if not issues:
        candidate_boxes = {}
        painted_words = {}
        for center_y in anchors:
            if events is None:
                boxes = [{"x": 80, "y": center_y - 190, "w": 880, "h": 440,
                          "start": 0, "end": previous_end}]
            else:
                boxes = []
                try:
                    _caption_center(center_y)
                    for i, (word, start, end) in enumerate(events):
                        if i not in painted_words:
                            painted_words[i] = word_layout(word, center_y=850)
                        painted = painted_words[i]
                        # Anchor translation does not change font, animation,
                        # painted extent, word time or the renderer's safe area.
                        boxes.append({'x': painted['left'], 'y': painted['top'] + center_y - 850,
                                      'w': painted['right'] - painted['left'],
                                      'h': painted['bottom'] - painted['top'],
                                      'start': start, 'end': end, 'word': word['word']})
                except (ValueError, RuntimeError, OSError) as exc:
                    failure("caption_geometry_unavailable", str(exc))
                    break
            candidate_boxes[center_y] = boxes
            if all(safe(box) for box in boxes):
                selected = center_y
                time_bounds = boxes if events is not None else []
                word_centers = [center_y] * len(events) if events is not None else None
                break
        if selected is None and not issues and events is not None:
            allowed = [{anchor for anchor in anchors if safe(candidate_boxes[anchor][i])}
                       for i in range(len(events))]
            word_centers = _minimal_anchor_path(allowed, anchors)
            if word_centers:
                selected = word_centers[0]
                time_bounds = [candidate_boxes[anchor][i] for i, anchor in enumerate(word_centers)]
                boxes = time_bounds
                policy = 'timed_animated_word_bounds_minimum_anchor_changes_v1'
            else:
                # The same word can straddle incompatible layouts. Subdivide
                # only its existing display interval; keep ASR/text unchanged.
                cuts = sorted({math.floor(section['start'] * 100 + 1e-8) / 100
                               for section in timeline[1:]})
                pieces, choices, piece_boxes = [], [], []
                for i, (_, start, end) in enumerate(events):
                    edges = [start] + [cut for cut in cuts if start < cut < end] + [end]
                    for a, b in zip(edges, edges[1:]):
                        by_anchor = {anchor: {**candidate_boxes[anchor][i], 'start': a, 'end': b}
                                     for anchor in anchors}
                        pieces.append({'word_index': i, 'start': a, 'end': b})
                        piece_boxes.append(by_anchor)
                        choices.append({anchor for anchor in anchors if safe(by_anchor[anchor])})
                path = _minimal_anchor_path(choices, anchors)
                if path:
                    placement_events, time_bounds = [], []
                    for piece, by_anchor, anchor in zip(pieces, piece_boxes, path):
                        if (placement_events and placement_events[-1]['word_index'] == piece['word_index']
                                and placement_events[-1]['center_y'] == anchor
                                and placement_events[-1]['end'] == piece['start']):
                            # Do not restart the same word's animation at a cut
                            # when its existing anchor is safe on both sides.
                            placement_events[-1]['end'] = piece['end']
                            time_bounds[-1]['end'] = piece['end']
                        else:
                            placement_events.append({**piece, 'center_y': anchor})
                            time_bounds.append(dict(by_anchor[anchor]))
                    boxes, selected = time_bounds, path[0]
                    word_centers = [None] * len(events)
                    for event in placement_events:
                        if word_centers[event['word_index']] is None:
                            word_centers[event['word_index']] = event['center_y']
                    policy = 'timed_animated_event_bounds_minimum_anchor_changes_v1'
        if selected is not None:
            if events is not None and placement_events is None:
                placement_events = [{'word_index': i, 'start': start, 'end': end, 'center_y': word_centers[i]}
                                    for i, (_, start, end) in enumerate(events)]
            x, y = min(box['x'] for box in boxes), min(box['y'] for box in boxes)
            bounds = {'x': x, 'y': y,
                      'w': max(box['x'] + box['w'] for box in boxes) - x,
                      'h': max(box['y'] + box['h'] for box in boxes) - y}
        if selected is None and not issues:
            if allow_extra_search and events is not None:
                extra = set()
                # Each valid vertical interval starts/ends at a protected edge
                # plus the unchanged clearance and actual animated word extent.
                # Integer anchors within existing renderer bounds form a finite
                # set; no per-clip position, font shrinking or gap relaxation.
                for box in candidate_boxes[850]:
                    for region in protected:
                        if (box['x'] >= region['x'] + region['w'] + 16 or
                                box['x'] + box['w'] <= region['x'] - 16):
                            continue
                        positions = (math.ceil(region['y'] + region['h'] + 16 - (box['y'] - 850)),
                                     math.floor(region['y'] - 16 - (box['y'] + box['h'] - 850)))
                        for position in positions:
                            try:
                                _caption_center(position)
                            except ValueError:
                                continue
                            if position not in anchors:
                                extra.add(position)
                if extra:
                    expanded = anchors + tuple(sorted(extra, key=lambda value: (abs(value - 850), value)))
                    result = _choose_caption_position(timeline, source_width, source_height,
                        transcript=transcript, protect_camera_panel=protect_camera_panel,
                        anchors=expanded, allow_extra_search=False)
                    result['anchor_search'] = 'protected_region_edges_v1'
                    return result
            failure("no_safe_caption_position", "Mindestens ein Untertitelwort hat keinen sicheren Platz in allen gleichzeitig sichtbaren Szenen.")
    return {"version": VERSION, "accepted": not issues, "center_y": selected, "bounds": bounds,
            "time_bounds": time_bounds, "word_centers": word_centers, "clearance_px": 16,
            "placement_events": placement_events,
            "camera_protection": ('full_panel' if protect_camera_panel is True else
                                  'validated_heads_static' if protect_camera_panel is False else 'invalid'),
            "anchor_search": 'legacy_four_v1', "candidate_count": len(anchors),
            "temporal_policy": 'rendered_30fps_frames' if frame_exact else 'continuous_intervals',
            "anchor_changes": sum(a['center_y'] != b['center_y']
                                  for a, b in zip(placement_events or [], (placement_events or [])[1:])),
            "issues": issues, "protected_count": len(protected), "policy": policy}
