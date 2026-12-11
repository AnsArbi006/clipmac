import copy
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from clipmac import captions
from clipmac.caption_quality import (_minimal_anchor_path, audit_transcript,
                                    choose_caption_position, compare_transcripts)


def transcript(text="Das ist eine kurze klare Aussage", *, confidence=True, offset=0):
    words = [{"word": word, "start": round(offset + i * .3, 3),
              "end": round(offset + i * .3 + .2, 3)} for i, word in enumerate(text.split())]
    segment = {"start": words[0]["start"], "end": words[-1]["end"],
               "text": text, "words": words}
    if confidence:
        for word in words:
            word["probability"] = .95
        segment.update(no_speech_prob=.02, avg_logprob=-.2, compression_ratio=1.1)
    return {"language": "de", "segments": [segment], "text": text}


def section(*, regions=None, mode="split", start=0, end=10):
    return {"start": start, "end": end, "mode": mode, "face": None,
            "protected_regions": [] if regions is None else regions,
            "layout": {"mode": mode, "camera_height": 640 if mode == "split" else 0,
                       "camera": {"x": 0, "y": 0, "w": 400, "h": 240} if mode == "split" else None,
                       "content": {"x": 0, "y": 0, "w": 1920, "h": 1080}}}


def output_region(x=100, y=720, w=600, h=320):
    return {"x": x, "y": y, "w": w, "h": h, "space": "output", "kind": "content"}


class TranscriptQualityTests(unittest.TestCase):
    def codes(self, result):
        return {issue["code"] for issue in result["issues"]}

    def test_valid_words_and_known_confidence_pass_without_mutation(self):
        source = transcript()
        saved = copy.deepcopy(source)
        result = audit_transcript(source, 5)
        self.assertTrue(result["accepted"])
        self.assertFalse(result["retry_recommended"])
        self.assertEqual(source, saved)
        self.assertEqual(result["stats"]["semantic_accuracy"], "unknown")
        self.assertTrue(all(v["status"] == "known" for v in result["stats"]["confidence"].values()))

    def test_missing_confidence_is_unknown_not_invented_high_confidence(self):
        result = audit_transcript(transcript(confidence=False), 5)
        self.assertTrue(result["accepted"])  # Technical checks only.
        for summary in result["stats"]["confidence"].values():
            self.assertEqual(summary["status"], "unknown")
            self.assertIsNone(summary["mean"])
            self.assertIsNone(summary["flagged"])

    def test_partial_confidence_remains_partial(self):
        value = transcript()
        value["segments"][0]["words"][1].pop("probability")
        result = audit_transcript(value, 5)
        self.assertEqual(result["stats"]["confidence"]["word_probability"]["status"], "partial")

    def test_nonfinite_boolean_reversed_and_missing_word_times_are_rejected(self):
        for start, end in [(float("nan"), 1), (0, float("inf")), (True, 1), (-.1, 1),
                           (2, 1), (None, 1), ("0", 1)]:
            with self.subTest(start=start, end=end):
                value = transcript()
                value["segments"][0]["words"][0].update(start=start, end=end)
                result = audit_transcript(value, 5)
                self.assertFalse(result["accepted"])
                self.assertIn("invalid_word", self.codes(result))
                json.dumps(result, allow_nan=False)

    def test_outside_words_not_silently_removed_and_raw_order_preserved(self):
        value = transcript()
        words = value["segments"][0]["words"]
        words[1], words[2] = words[2], words[1]
        words[-1]["end"] = 6
        result = audit_transcript(value, 5)
        self.assertIn("unordered_words", self.codes(result))
        self.assertIn("word_outside_clip", self.codes(result))
        self.assertEqual(result["stats"]["word_count"], len(words))

    def test_overlap_beyond_tiny_rounding_tolerance_is_rejected(self):
        value = transcript()
        value["segments"][0]["words"][0]["end"] = .8
        self.assertIn("overlapping_words", self.codes(audit_transcript(value, 5)))

    def test_empty_and_untimed_text_are_not_successful_captions(self):
        for value in (None, {}, {"segments": []}, {"segments": [{"text": "Words without times"}]}):
            with self.subTest(value=value):
                result = audit_transcript(value, 5)
                self.assertFalse(result["accepted"])
                self.assertTrue(result["retry_recommended"])

    def test_invalid_duration_does_not_request_inference_to_fix_metadata(self):
        result = audit_transcript(transcript(), float("nan"))
        self.assertEqual(self.codes(result), {"invalid_duration"})
        self.assertFalse(result["retry_recommended"])
        json.dumps(result, allow_nan=False)

    def test_language_independent_repetition_and_short_emphasis(self):
        for text in ("oui oui oui oui oui oui", "本当 本当 本当 本当 本当 本当",
                     "one more time one more time one more time"):
            self.assertIn("repeated_phrase", self.codes(audit_transcript(transcript(text), 20)))
        result = audit_transcript(transcript("Ja ja ja das meine ich wirklich"), 10)
        self.assertNotIn("repeated_phrase", self.codes(result))

    def test_words_are_neither_censored_nor_replaced(self):
        source = transcript("Holy fuck that game looks good")
        saved = copy.deepcopy(source)
        self.assertTrue(audit_transcript(source, 5)["accepted"])
        self.assertEqual(source, saved)

    def test_fast_speech_and_long_single_word_are_flagged(self):
        value = transcript()
        for i, word in enumerate(value["segments"][0]["words"]):
            word.update(start=i * .05, end=(i + 1) * .05)
        self.assertIn("high_speech_rate", self.codes(audit_transcript(value, 5)))
        value = transcript("I")
        value["segments"][0]["words"][0]["end"] = 4
        value["segments"][0]["end"] = 4
        self.assertIn("stretched_word_times", self.codes(audit_transcript(value, 5)))

    def test_whisper_zero_duration_word_is_allowed_but_many_are_flagged(self):
        value = transcript()
        value["segments"][0]["words"][0]["end"] = 0
        self.assertTrue(audit_transcript(value, 5)["accepted"])
        for word in value["segments"][0]["words"][:3]:
            word["end"] = word["start"]
        self.assertIn("many_zero_duration_words", self.codes(audit_transcript(value, 5)))

    def test_asr_scores_trigger_retry_without_fabricated_fixes(self):
        value = transcript()
        segment = value["segments"][0]
        segment.update(no_speech_prob=.8, avg_logprob=-1.5, compression_ratio=3)
        segment["words"][2]["probability"] = .05
        saved = copy.deepcopy(value)
        result = audit_transcript(value, 5)
        self.assertTrue(result["retry_recommended"])
        self.assertTrue({"high_no_speech_probability", "low_average_log_probability",
                         "high_compression_ratio", "low_word_probability"} <= self.codes(result))
        self.assertEqual(value, saved)

    def test_invalid_confidence_is_not_treated_as_known_good(self):
        value = transcript()
        value["segments"][0]["avg_logprob"] = float("nan")
        value["segments"][0]["words"][0]["probability"] = 4
        result = audit_transcript(value, 5)
        self.assertIn("invalid_confidence", self.codes(result))
        self.assertEqual(result["stats"]["confidence"]["avg_logprob"]["status"], "unknown")
        json.dumps(result, allow_nan=False)

    def test_comparison_keeps_whole_candidate_and_does_not_claim_accuracy(self):
        primary = transcript()
        secondary = transcript("das ist eine kurze klare Aussage!", offset=.05)
        result = compare_transcripts(primary, secondary, duration=5)
        self.assertEqual(result["recommended"], "primary")
        self.assertEqual(result["agreement"]["token_similarity"], 1)
        self.assertEqual(result["semantic_accuracy"], "unknown")
        self.assertNotIn("transcript", result)
        self.assertTrue(result["clip_boundary_verified"])

    def test_bad_primary_can_only_be_replaced_by_plausible_agreeing_candidate(self):
        primary, secondary = transcript(), transcript()
        primary["segments"][0]["avg_logprob"] = -1.5
        self.assertEqual(compare_transcripts(primary, secondary, duration=5)["recommended"], "secondary")
        secondary = transcript("Completely unrelated text with different subject")
        self.assertEqual(compare_transcripts(primary, secondary, duration=5)["recommended"], "review")

    def test_scored_secondary_replaces_agreeing_primary_with_unknown_scores(self):
        result = compare_transcripts(transcript(confidence=False), transcript(offset=.05), duration=5)
        self.assertEqual(result["recommended"], "secondary")
        self.assertEqual(result["confidence_known"], {"primary": False, "secondary": True})
        self.assertEqual(result["semantic_accuracy"], "unknown")

    def test_agreement_without_complete_scores_is_not_automatic_approval(self):
        primary, secondary = transcript(confidence=False), transcript()
        secondary["segments"][0]["words"][0].pop("probability")
        result = compare_transcripts(primary, secondary, duration=5)
        self.assertEqual(result["recommended"], "review")
        self.assertEqual(result["confidence_known"], {"primary": False, "secondary": False})

    def test_bad_primary_cannot_be_replaced_by_unscored_secondary(self):
        primary = transcript()
        primary["segments"][0]["avg_logprob"] = -1.5
        result = compare_transcripts(primary, transcript(confidence=False), duration=5)
        self.assertEqual(result["recommended"], "review")

    def test_same_repetition_twice_does_not_prove_correctness(self):
        value = transcript("again again again again again again")
        self.assertEqual(compare_transcripts(value, value, duration=10)["recommended"], "review")

    def test_empty_displaced_or_outside_secondary_is_not_auto_selected(self):
        value = transcript()
        for secondary in ({"segments": []}, transcript(offset=2), transcript(offset=8)):
            self.assertEqual(compare_transcripts(value, secondary, duration=5)["recommended"], "review")
        self.assertFalse(compare_transcripts(value, value)["clip_boundary_verified"])


class CaptionPositionTests(unittest.TestCase):
    def test_explicit_clear_regions_preserve_default_and_input(self):
        timeline = [section()]
        saved = copy.deepcopy(timeline)
        result = choose_caption_position(timeline, 1920, 1080)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["center_y"], 850)
        self.assertEqual(timeline, saved)

    def test_320_pixel_object_gets_clearance_instead_of_caption_overlap(self):
        result = choose_caption_position([section(regions=[output_region()])], 1920, 1080)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["center_y"], 1390)
        self.assertGreaterEqual(result["bounds"]["y"], 720 + 320 + 16)

    def test_all_timeline_sections_participate_in_fixed_position(self):
        timeline = [section(start=0, end=5), section(start=5, end=10, regions=[output_region()])]
        self.assertEqual(choose_caption_position(timeline, 1920, 1080)["center_y"], 1390)

    def test_source_region_is_projected_into_main_output_panel(self):
        region = {"x": 200, "y": 50, "w": 1000, "h": 300, "space": "source", "kind": "content"}
        result = choose_caption_position([section(regions=[region])], 1920, 1080)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["center_y"], 1390)

    def test_portrait_face_is_projected_and_avoided(self):
        value = section(mode="portrait")
        value["face"] = {"x": .3, "y": .3, "w": .3, "h": .35}
        result = choose_caption_position([value], 1920, 1080)
        self.assertEqual(result["center_y"], 1580)

    def test_half_height_camera_never_has_caption_over_it(self):
        value = section()
        value["layout"]["camera_height"] = 960
        result = choose_caption_position([value], 1920, 1080)
        self.assertEqual(result["center_y"], 1390)

    def test_unknown_content_evidence_missing_or_invalid_layout_fails_closed(self):
        missing = section()
        del missing["protected_regions"]
        malformed = section()
        malformed["layout"]["content"]["w"] = float("nan")
        gap = [section(end=4), section(start=5)]
        invalid_region = section(regions=[{"x": 1, "y": 1, "w": 5, "h": 5}])
        for timeline in ([], [missing], [malformed], gap, [invalid_region]):
            with self.subTest(timeline=timeline):
                result = choose_caption_position(timeline, 1920, 1080)
                self.assertFalse(result["accepted"])
                self.assertIsNone(result["center_y"])

    def test_protected_region_outside_rendered_crop_cannot_pass(self):
        value = section(regions=[{"x": 1700, "y": 500, "w": 100, "h": 100,
                                  "space": "source", "kind": "content"}])
        value["layout"]["content"] = {"x": 0, "y": 0, "w": 800, "h": 1000}
        self.assertFalse(choose_caption_position([value], 1920, 1080)["accepted"])

    def test_partially_visible_content_region_is_not_treated_as_fully_preserved(self):
        value = section(regions=[{"x": 750, "y": 300, "w": 100, "h": 100,
                                  "space": "source", "kind": "content"}])
        value["layout"]["content"] = {"x": 0, "y": 0, "w": 800, "h": 1000}
        result = choose_caption_position([value], 1920, 1080)
        self.assertFalse(result["accepted"])
        self.assertIsNone(result["center_y"])
        self.assertIn("protected_region_partially_cropped", {x["code"] for x in result["issues"]})

    def test_face_must_fit_camera_even_when_whole_face_remains_in_main_copy(self):
        value = section()
        # Source face extends beyond the camera's right edge at x400. The full
        # source is still visible below, but that cannot approve a cut webcam.
        value["face"] = {"x": 350 / 1920, "y": 80 / 1080, "w": 100 / 1920, "h": 100 / 1080}
        result = choose_caption_position([value], 1920, 1080)
        self.assertFalse(result["accepted"])
        self.assertIn("face_partially_cropped", {x["code"] for x in result["issues"]})

    def test_face_region_inside_camera_need_not_also_fit_main_crop(self):
        value = section()
        value["face"] = {"x": 100 / 1920, "y": 40 / 1080, "w": 100 / 1920, "h": 100 / 1080}
        value["layout"]["content"] = {"x": 900, "y": 0, "w": 800, "h": 1000}
        result = choose_caption_position([value], 1920, 1080)
        self.assertTrue(result["accepted"])

    def test_entire_main_area_protected_yields_no_fake_safe_position(self):
        value = section(regions=[output_region(0, 640, 1080, 1280)])
        result = choose_caption_position([value], 1920, 1080)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["issues"][-1]["code"], "no_safe_caption_position")


class FakeFont:
    def __init__(self, size):
        self.size = size

    def getlength(self, text):
        return len(text) * self.size * .6

    def getbbox(self, text, anchor=None):
        width = self.getlength(text)
        return (-width / 2, -self.size / 2, width / 2, self.size / 2)

    def getmetrics(self):
        return self.size, self.size * .2


class TimedCaptionPositionTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(captions, "font", side_effect=FakeFont)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_real_word_width_can_fit_beside_a_protected_side_column(self):
        timeline = [section(regions=[output_region(100, 640, 150, 1280)])]
        self.assertFalse(choose_caption_position(timeline, 1920, 1080)['accepted'])
        value = transcript('Test')
        before = copy.deepcopy((timeline, value))
        result = choose_caption_position(timeline, 1920, 1080, transcript=value)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['center_y'], 850)
        self.assertEqual(result['policy'], 'timed_animated_word_bounds_v1')
        self.assertEqual(result['clearance_px'], 16)
        self.assertGreaterEqual(result['bounds']['x'], 250 + 16)
        self.assertEqual((timeline, value), before)

    def test_protected_area_without_simultaneous_caption_does_not_block(self):
        timeline = [section(end=2, regions=[output_region(0, 640, 1080, 1280)]),
                    section(start=2, end=10)]
        value = transcript('Test', offset=3)
        result = choose_caption_position(timeline, 1920, 1080, transcript=value)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['center_y'], 850)
        self.assertEqual(result['time_bounds'][0]['start'], 3)

    def test_display_tail_is_checked_in_the_next_scene(self):
        timeline = [section(end=.25), section(start=.25, regions=[output_region(350, 800, 340, 100)])]
        result = choose_caption_position(timeline, 1920, 1080, transcript=transcript('Test'))
        self.assertTrue(result['accepted'])
        self.assertNotEqual(result['center_y'], 850)
        self.assertEqual(result['time_bounds'][0]['end'], .32)

    def test_real_simultaneous_overlap_still_holds(self):
        result = choose_caption_position([section(regions=[output_region(0, 640, 1080, 1280)])],
                                         1920, 1080, transcript=transcript('Test'))
        self.assertFalse(result['accepted'])
        self.assertEqual(result['issues'][-1]['code'], 'no_safe_caption_position')

    def test_empty_or_failed_asr_cannot_bypass_protection_by_having_no_words(self):
        bad = transcript('Test')
        bad['segments'][0]['words'][0]['probability'] = .01
        for value in ({'segments': []}, bad):
            with self.subTest(value=value):
                result = choose_caption_position([section()], 1920, 1080, transcript=value)
                self.assertFalse(result['accepted'])
                self.assertEqual(result['issues'][-1]['code'], 'invalid_caption_transcript')

    def test_time_bounds_exactly_match_written_animated_captions(self):
        value = transcript('Test lange Wortfolge')
        result = choose_caption_position([section(end=.85)], 1920, 1080, transcript=value)
        self.assertTrue(result['accepted'])
        with tempfile.TemporaryDirectory() as directory:
            rendered = captions.write_subtitles(Path(directory) / 'captions.ass', value,
                center_y=result['center_y'], max_duration=.85)
        expected = [{'x': b['left'], 'y': b['top'], 'w': b['right'] - b['left'],
                     'h': b['bottom'] - b['top'], 'start': b['start'], 'end': b['end'], 'word': b['word']}
                    for b in rendered['bounds']]
        self.assertEqual(result['time_bounds'], expected)
        self.assertEqual([box['end'] for box in result['time_bounds']], [.3, .6, .85])

    def test_timing_repair_outside_clip_is_not_approved(self):
        value = transcript('Test')
        word = value['segments'][0]['words'][0]
        word.update(start=.256, end=.256)
        value['segments'][0].update(start=.256, end=.256)
        result = choose_caption_position([section(end=.259)], 1920, 1080, transcript=value)
        self.assertFalse(result['accepted'])

    def test_missing_font_fails_closed(self):
        with patch.object(captions, 'font', side_effect=RuntimeError('Font unavailable')):
            result = choose_caption_position([section()], 1920, 1080, transcript=transcript('Test'))
        self.assertFalse(result['accepted'])
        self.assertEqual(result['issues'][-1]['code'], 'caption_geometry_unavailable')


class DynamicCaptionPositionTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(captions, "font", side_effect=FakeFont)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.timeline = [section(end=2, regions=[output_region(0, 1000, 1080, 920)]),
                         section(start=2, regions=[output_region(0, 640, 1080, 800)])]
        self.value = transcript('Test')
        self.value['segments'] += transcript('Test', offset=3)['segments']

    def test_incompatible_scenes_get_safe_word_anchors(self):
        result = choose_caption_position(self.timeline, 1920, 1080, transcript=self.value)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['word_centers'], [850, 1580])
        self.assertEqual(result['center_y'], 850)
        self.assertEqual(result['anchor_changes'], 1)
        self.assertEqual(result['policy'], 'timed_animated_word_bounds_minimum_anchor_changes_v1')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'captions.ass'
            rendered = captions.write_subtitles(path, self.value, center_y=result['center_y'],
                word_centers=result['word_centers'], max_duration=10)
            ass = path.read_text()
        self.assertEqual(rendered['word_centers'], result['word_centers'])
        for expected, actual in zip(result['time_bounds'], rendered['bounds']):
            self.assertEqual((expected['x'], expected['y'], expected['w'], expected['h'], expected['start'], expected['end']),
                (actual['left'], actual['top'], actual['width'], actual['height'], actual['start'], actual['end']))
        self.assertIn(r'\move(520,874,520,850,0,90)', ass)
        self.assertIn(r'\move(520,1604,520,1580,0,90)', ass)

    def test_one_global_anchor_is_preferred_when_safe(self):
        result = choose_caption_position([section()], 1920, 1080, transcript=self.value)
        self.assertEqual(result['word_centers'], [850, 850])
        self.assertEqual(result['anchor_changes'], 0)
        self.assertEqual(result['policy'], 'timed_animated_word_bounds_v1')

    def test_word_crossing_incompatible_scenes_is_split_without_changing_text_or_times(self):
        timeline = copy.deepcopy(self.timeline)
        timeline[0]['end'] = timeline[1]['start'] = .25
        value = transcript('Test')
        before = copy.deepcopy(value)
        result = choose_caption_position(timeline, 1920, 1080, transcript=value)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['word_centers'], [850])
        self.assertEqual(result['placement_events'], [
            {'word_index': 0, 'start': 0, 'end': .25, 'center_y': 850},
            {'word_index': 0, 'start': .25, 'end': .32, 'center_y': 1580}])
        self.assertEqual(result['anchor_changes'], 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'captions.ass'
            rendered = captions.write_subtitles(path, value, max_duration=10,
                word_centers=result['word_centers'], placement_events=result['placement_events'])
            dialogues = [line for line in path.read_text().splitlines() if line.startswith('Dialogue:')]
            srt = path.with_suffix('.srt').read_text()
        self.assertEqual(rendered['words'], 1)
        self.assertEqual(rendered['events'], 2)
        self.assertTrue(all(line.endswith('TEST') for line in dialogues))
        self.assertEqual(len(dialogues), 2)
        self.assertIn('00:00:00,000 --> 00:00:00,200', srt)
        self.assertEqual(value, before)
        for expected, actual in zip(result['time_bounds'], rendered['bounds']):
            self.assertEqual((expected['x'], expected['y'], expected['w'], expected['h'], expected['start'], expected['end']),
                (actual['left'], actual['top'], actual['width'], actual['height'], actual['start'], actual['end']))

    def test_non_centisecond_frame_boundary_changes_anchor_on_the_correct_output_frame(self):
        timeline = copy.deepcopy(self.timeline)
        timeline[0]['end'] = timeline[1]['start'] = 8 / 30
        result = choose_caption_position(timeline, 1920, 1080, transcript=transcript('Test'))
        self.assertTrue(result['accepted'])
        self.assertEqual(result['temporal_policy'], 'rendered_30fps_frames')
        self.assertEqual(result['placement_events'][0]['end'], .26)
        self.assertEqual(result['placement_events'][1]['start'], .26)
        for frame in range(10):
            time = frame / 30
            event = next(e for e in result['placement_events'] if e['start'] <= time < e['end'])
            self.assertEqual(event['center_y'], 850 if frame < 8 else 1580)

    def test_non_frame_aligned_boundary_keeps_conservative_time_checks(self):
        timeline = copy.deepcopy(self.timeline)
        timeline[0]['end'] = timeline[1]['start'] = .251
        result = choose_caption_position(timeline, 1920, 1080, transcript=transcript('Test'))
        self.assertFalse(result['accepted'])
        self.assertEqual(result['temporal_policy'], 'continuous_intervals')

    def test_path_minimizes_changes_instead_of_greedily_picking_first_anchor(self):
        result = _minimal_anchor_path([{850, 1120}, {1120, 1390}, {1390}], (850, 1120, 1390, 1580))
        self.assertEqual(result, [1120, 1120, 1390])
        self.assertIsNone(_minimal_anchor_path([{850}, set(), {1390}], (850, 1120, 1390, 1580)))


class StaticCameraCaptionTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(captions, 'font', side_effect=FakeFont)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.value = section(regions=[output_region(0, 640, 1080, 1280)])
        self.value['face'] = {'x': 100 / 1920, 'y': 20 / 1080,
                              'w': 100 / 1920, 'h': 80 / 1080}

    def place(self, value=None, **kwargs):
        return choose_caption_position([self.value if value is None else value], 1920, 1080,
            transcript=kwargs.pop('transcript', transcript('Test')), **kwargs)

    def test_static_background_can_fit_without_covering_head_or_main(self):
        saved = copy.deepcopy(self.value)
        legacy = self.place()
        result = self.place(protect_camera_panel=False)
        self.assertFalse(legacy['accepted'])
        self.assertEqual(legacy['camera_protection'], 'full_panel')
        self.assertEqual(legacy['anchor_search'], 'legacy_four_v1')
        self.assertEqual(legacy['candidate_count'], 4)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['camera_protection'], 'validated_heads_static')
        self.assertEqual(result['anchor_search'], 'protected_region_edges_v1')
        self.assertNotIn(result['center_y'], (850, 1120, 1390, 1580))
        box = result['time_bounds'][0]
        head_bottom = (20 + 80) * 640 / 240
        self.assertGreaterEqual(box['y'], head_bottom + 16)
        self.assertLessEqual(box['y'] + box['h'], 640 - 16)
        self.assertEqual(result['clearance_px'], 16)
        self.assertEqual(self.value, saved)
        with tempfile.TemporaryDirectory() as directory:
            written = captions.write_subtitles(Path(directory) / 'captions.ass', transcript('Test'),
                center_y=result['center_y'], word_centers=result['word_centers'],
                placement_events=result['placement_events'], max_duration=10)
        actual = written['bounds'][0]
        self.assertEqual((box['x'], box['y'], box['w'], box['h']),
                         (actual['left'], actual['top'], actual['width'], actual['height']))

    def test_old_anchors_are_used_before_additional_static_positions(self):
        value = copy.deepcopy(self.value)
        value['protected_regions'] = []
        result = self.place(value, protect_camera_panel=False)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['center_y'], 850)
        self.assertEqual(result['candidate_count'], 4)
        self.assertEqual(result['anchor_search'], 'legacy_four_v1')

    def test_missing_full_head_cannot_enable_background_placement(self):
        value = copy.deepcopy(self.value)
        value['face'] = None
        result = self.place(value, protect_camera_panel=False)
        self.assertFalse(result['accepted'])
        self.assertIn('missing_head_region', {i['code'] for i in result['issues']})

    def test_head_filling_camera_leaves_no_fake_free_background(self):
        value = copy.deepcopy(self.value)
        value['face'] = {'x': 0, 'y': 0, 'w': 400 / 1920, 'h': 240 / 1080}
        result = self.place(value, protect_camera_panel=False)
        self.assertFalse(result['accepted'])
        self.assertIn('no_safe_caption_position', {i['code'] for i in result['issues']})

    def test_additional_head_or_hat_region_is_still_protected(self):
        value = copy.deepcopy(self.value)
        value['protected_regions'].append({**output_region(0, 270, 1080, 370), 'kind': 'face'})
        self.assertFalse(self.place(value, protect_camera_panel=False)['accepted'])

    def test_static_mode_does_not_bypass_invalid_word_times_or_cropped_head(self):
        self.assertFalse(self.place(protect_camera_panel=False,
                                    transcript=transcript('Test', offset=11))['accepted'])
        value = copy.deepcopy(self.value)
        value['face']['w'] = 500 / 1920
        result = self.place(value, protect_camera_panel=False)
        self.assertFalse(result['accepted'])
        self.assertIn('face_partially_cropped', {i['code'] for i in result['issues']})

    def test_camera_protection_requires_a_real_boolean(self):
        for flag in (1, 0, 'false', None, {}):
            with self.subTest(flag=flag):
                result = self.place(protect_camera_panel=flag)
                self.assertFalse(result['accepted'])
                self.assertEqual(result['camera_protection'], 'invalid')
                self.assertIn('invalid_camera_protection', {i['code'] for i in result['issues']})


class BoundedCaptionRenderTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.font = patch.object(captions, "font", side_effect=FakeFont)
        self.font.start()
        self.addCleanup(self.font.stop)

    def write(self, name="default", **kwargs):
        path = Path(self.directory.name) / (name + ".ass")
        info = captions.write_subtitles(path, transcript("Test"), **kwargs)
        return info, path.read_text(), path.with_suffix(".srt").read_text()

    def test_explicit_default_position_keeps_ass_and_srt_identical(self):
        a = self.write("old")
        b = self.write("explicit", center_y=850)
        self.assertEqual(a, b)
        self.assertIn(r"\move(520,874,520,850,0,90)", a[1])
        self.assertIn(r"\fscx85\fscy85", a[1])
        self.assertEqual(a[0]["style"], "kinetic-word")

    def test_explicit_word_positions_preserve_default_render(self):
        self.assertEqual(self.write('legacy'), self.write('word', word_centers=[850]))

    def test_word_positions_are_validated_before_writing_files(self):
        for value in ([], [850, 1120], '850', {'position': 850}, [True], [float('nan')], [850.4], [1800]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.write(word_centers=value)
        self.assertFalse(list(Path(self.directory.name).iterdir()))

    def test_placement_plan_rejects_gaps_overlap_missing_words_and_invented_text(self):
        valid = [{'word_index': 0, 'start': 0, 'end': .1, 'center_y': 850},
                 {'word_index': 0, 'start': .1, 'end': .32, 'center_y': 1580}]
        cases = [[], 'invalid', [valid[0]],
                 [{**valid[0], 'start': .01}, valid[1]],
                 [valid[0], {**valid[1], 'start': .09}],
                 [valid[0], {**valid[1], 'end': .33}],
                 [{**valid[0], 'end': .105}, {**valid[1], 'start': .105}],
                 [{**valid[0], 'word_index': True}, valid[1]],
                 [{**valid[0], 'word_index': 1}, valid[1]],
                 [{**valid[0], 'text': 'Invented'}, valid[1]],
                 [{**valid[0], 'center_y': float('nan')}, valid[1]]]
        for plan in cases:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                self.write(placement_events=plan)
        with self.assertRaises(ValueError):
            self.write(word_centers=[1120], placement_events=valid)
        self.assertFalse(list(Path(self.directory.name).iterdir()))

    def test_padding_is_capped_but_word_and_srt_remain_intact(self):
        info, ass, srt = self.write(max_duration=.25)
        self.assertEqual(info["bounds"][0]["source_end"], .2)
        self.assertEqual(info["bounds"][0]["end"], .25)
        self.assertIn("0:00:00.00,0:00:00.25", ass)
        self.assertIn("00:00:00,000 --> 00:00:00,200", srt)

    def test_non_centisecond_boundary_never_extends_past_clip(self):
        info, _, _ = self.write(max_duration=.259)
        self.assertEqual(info["bounds"][0]["end"], .25)

    def test_words_beyond_bound_are_rejected_instead_of_truncated(self):
        path = Path(self.directory.name) / "bad.ass"
        for end in (.3, 191, float("nan")):
            value = transcript("Test")
            value["segments"][0]["words"][0]["end"] = end
            with self.assertRaises(ValueError):
                captions.write_subtitles(path, value, max_duration=.25)
        self.assertFalse(path.exists())

    def test_bad_duration_and_positions_fail_before_files_are_written(self):
        for kwargs in ({"max_duration": True}, {"max_duration": -1}, {"max_duration": float("inf")},
                       {"center_y": 1800}, {"center_y": float("nan")}, {"center_y": 850.4}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.write(**kwargs)
        self.assertFalse(list(Path(self.directory.name).iterdir()))

    def test_concurrent_positions_have_independent_events_and_true_bounds(self):
        centers = [850, 1120, 1390, 1580] * 4
        with ThreadPoolExecutor(max_workers=4) as executor:
            outputs = list(executor.map(lambda item: self.write(str(item[0]), center_y=item[1], max_duration=1), enumerate(centers)))
        for center, (info, ass, _) in zip(centers, outputs):
            self.assertIn(rf"\move(520,{center+24},520,{center},0,90)", ass)
            self.assertGreaterEqual(info["bounds"][0]["top"], center - 190)
            self.assertLessEqual(info["bounds"][0]["bottom"], center + 250)
            self.assertLessEqual(info["bounds"][0]["bottom"], 1840)
        self.assertEqual(captions.CENTER_Y, 850)
        self.assertEqual(captions.SAFE_BOTTOM, 1100)


if __name__ == "__main__":
    unittest.main()
