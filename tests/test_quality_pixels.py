"""Pixel verifier calibration on synthetic images; no actual video or inference."""
import copy
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

from clipmac.quality_pixels import inspect_pixels


class PixelVerificationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # Different nonperiodic shapes in each source region make a wrong crop
        # meaningfully different without relying on photographic private data.
        image = Image.new('RGB', (960, 540), '#26323e')
        draw = ImageDraw.Draw(image)
        rng = np.random.default_rng(42)
        for _ in range(120):
            x, y = map(int, rng.integers([0, 0], [930, 510]))
            w, h = map(int, rng.integers(10, 90, size=2))
            colour = tuple(map(int, rng.integers(20, 240, size=3)))
            if rng.integers(2):
                draw.rectangle((x, y, x+w, y+h), fill=colour)
            else:
                draw.ellipse((x, y, x+w, y+h), fill=colour)
        self.source = image
        self.source_path = self.root / 'source.jpg'
        self.source.save(self.source_path, quality=86)
        self.final_path = self.root / 'final.jpg'
        self.section = {'start': 0, 'end': 10, 'layout': {'mode': 'split', 'camera_height': 640,
                        'camera': {'x': 1500, 'y': 0, 'w': 400, 'h': 238},
                        'content': {'x': 100, 'y': 100, 'w': 810, 'h': 960}}}
        self.final = self.render(self.section)
        self.final.save(self.final_path, quality=90)

    def render(self, section):
        output = Image.new('RGB', (540, 960))
        for name, size, at in (('camera', (540, 320), (0, 0)), ('content', (540, 640), (0, 320))):
            c = section['layout'][name]
            box = (c['x']/2, c['y']/2, (c['x']+c['w'])/2, (c['y']+c['h'])/2)
            output.paste(self.source.resize(size, Image.Resampling.LANCZOS, box=box), at)
        return output

    def inspect(self, *, section=None, captions=None, pulses=None, at=1, protect_camera_panel=True):
        return inspect_pixels(self.source_path, self.final_path, section or self.section,
                              1920, 1080, [] if captions is None else captions,
                              [] if pulses is None else pulses, at,
                              protect_camera_panel=protect_camera_panel)

    def with_head(self, output_box=(270, 80, 810, 419.2)):
        section = copy.deepcopy(self.section)
        camera = section['layout']['camera']
        left, top, right, bottom = output_box
        section['face'] = {'x': (camera['x'] + left*camera['w']/1080)/1920,
                           'y': (camera['y'] + top*camera['h']/640)/1080,
                           'w': (right-left)*camera['w']/1080/1920,
                           'h': (bottom-top)*camera['h']/640/1080}
        section['protected_regions'] = []
        return section

    def test_correct_split_survives_independent_jpeg_resampling(self):
        result = self.inspect()
        self.assertTrue(result['approved'], result)
        self.assertLess(result['camera']['mae'], .05)
        self.assertGreater(result['camera']['correlation'], .95)
        self.assertLess(result['content']['mae'], .05)
        self.assertGreater(result['content']['correlation'], .95)

    def test_mild_encoding_brightness_change_and_low_jpeg_quality_are_tolerated(self):
        ImageEnhance.Brightness(self.final).enhance(1.05).save(self.final_path, quality=60)
        self.assertTrue(self.inspect()['approved'])

    def test_wrong_camera_crop_is_rejected_independently_of_main_panel(self):
        wrong = copy.deepcopy(self.section)
        wrong['layout']['camera']['x'] = 200
        self.render(wrong).save(self.final_path, quality=90)
        result = self.inspect()
        self.assertFalse(result['approved'])
        self.assertIn('camera_mismatch', result['issues'])
        self.assertNotIn('content_mismatch', result['issues'])

    def test_wrong_main_crop_is_rejected_even_with_correct_camera(self):
        wrong = copy.deepcopy(self.section)
        wrong['layout']['content']['x'] = 900
        self.render(wrong).save(self.final_path, quality=90)
        result = self.inspect()
        self.assertFalse(result['approved'])
        self.assertIn('content_mismatch', result['issues'])
        self.assertNotIn('camera_mismatch', result['issues'])

    def test_blank_output_cannot_match_nonblank_source(self):
        Image.new('RGB', (540, 960), 'black').save(self.final_path)
        result = self.inspect()
        self.assertFalse(result['approved'])
        self.assertIn('camera_insufficient_detail', result['issues'])
        self.assertIn('content_insufficient_detail', result['issues'])

    def test_matching_flat_frames_cannot_establish_correct_crop(self):
        Image.new('RGB', (960, 540), '#eeeeee').save(self.source_path)
        Image.new('RGB', (540, 960), '#eeeeee').save(self.final_path)
        self.assertFalse(self.inspect()['approved'])

    def test_active_caption_is_masked_but_unrelated_times_are_not(self):
        draw = ImageDraw.Draw(self.final)
        draw.rectangle((60, 580, 480, 690), fill='white')
        draw.text((100, 610), 'SYNTHETIC CAPTION', fill='black')
        self.final.save(self.final_path, quality=90)
        bounds = [{'left': 120, 'top': 1160, 'right': 960, 'bottom': 1380, 'start': .7, 'end': 1.3}]
        self.assertTrue(self.inspect(captions=bounds)['approved'])
        # The same text at an unrelated time must be compared, not hidden by
        # masking every caption from the entire clip.
        self.assertFalse(self.inspect(captions=bounds, at=5)['approved'])

    def test_excessive_masked_area_fails_closed(self):
        bounds = [{'left': 0, 'top': 640, 'right': 1080, 'bottom': 1920}]
        result = self.inspect(captions=bounds)
        self.assertFalse(result['approved'])
        self.assertIn('content_insufficient_unmasked_area', result['issues'])

    def test_captions_in_camera_are_not_silently_excluded(self):
        bounds = [{'left': 100, 'top': 100, 'right': 900, 'bottom': 300}]
        result = self.inspect(captions=bounds)
        self.assertFalse(result['approved'])
        self.assertIn('caption_in_camera', result['issues'])

    def test_explicit_static_policy_masks_free_lower_camera_with_head_clearance(self):
        # Head ends at419.2; actual animated caption union starts at436,
        # leaving16.8 canonical pixels. The caption also crosses the split.
        section = self.with_head()
        bounds = [{'left': 200, 'top': 436, 'right': 880, 'bottom': 656, 'start': .7, 'end': 1.3}]
        ImageDraw.Draw(self.final).rectangle((100, 218, 440, 328), fill='white')
        self.final.save(self.final_path, quality=90)
        result = self.inspect(section=section, captions=bounds, protect_camera_panel=False)
        self.assertTrue(result['approved'], result)
        self.assertGreaterEqual(result['camera']['valid_fraction'], .60)
        self.assertLess(result['camera']['mae'], .02)
        self.assertIn('caption_in_camera', self.inspect(section=section, captions=bounds)['issues'])

    def test_static_policy_never_masks_caption_over_head_or_inside_clearance(self):
        for top in (300, 435.1):
            with self.subTest(top=top):
                result = self.inspect(section=self.with_head(),
                    captions=[{'left': 300, 'top': top, 'right': 800, 'bottom': 656}],
                    protect_camera_panel=False)
                self.assertFalse(result['approved'])
                self.assertIn('caption_overlaps_head', result['issues'])

    def test_static_policy_requires_complete_head_and_explicit_region_evidence(self):
        sections = []
        for face in (None, {}, {'x': .7, 'y': 0, 'w': .2, 'h': .2},
                     {'x': math.nan, 'y': 0, 'w': .1, 'h': .1}):
            section = self.with_head()
            section['face'] = face
            sections.append(section)
        missing = self.with_head()
        del missing['protected_regions']
        sections.append(missing)
        for section in sections:
            with self.subTest(section=section):
                result = self.inspect(section=section, protect_camera_panel=False)
                self.assertFalse(result['approved'])
                self.assertIn('missing_or_invalid_head_evidence', result['issues'])

    def test_additional_source_and_output_heads_remain_protected(self):
        regions = [
            {'x': 200, 'y': 200, 'w': 100, 'h': 100, 'kind': 'face', 'space': 'source'},
            {'x': 250, 'y': 800, 'w': 200, 'h': 100, 'kind': 'face', 'space': 'output'}]
        for region in regions:
            with self.subTest(space=region['space']):
                section = self.with_head()
                section['protected_regions'] = [region]
                result = self.inspect(section=section,
                    captions=[{'left': 100, 'top': 760, 'right': 600, 'bottom': 960}],
                    protect_camera_panel=False)
                self.assertFalse(result['approved'])
                self.assertIn('caption_overlaps_head', result['issues'])

    def test_partially_cropped_additional_head_is_not_enough_evidence(self):
        section = self.with_head()
        section['protected_regions'] = [
            {'x': 50, 'y': 200, 'w': 100, 'h': 100, 'kind': 'face', 'space': 'source'}]
        result = self.inspect(section=section, protect_camera_panel=False)
        self.assertFalse(result['approved'])
        self.assertIn('missing_or_invalid_head_evidence', result['issues'])

    def test_only_active_caption_bounds_are_checked_against_heads(self):
        result = self.inspect(section=self.with_head(), captions=[
            {'left': 300, 'top': 100, 'right': 800, 'bottom': 300, 'start': 3, 'end': 4}],
            protect_camera_panel=False)
        self.assertTrue(result['approved'], result)

    def test_caption_anchor_from_previous_section_does_not_collide_with_new_head(self):
        from clipmac.quality_pixels import _caption_rectangles
        section = self.with_head()
        section['start'] = 1
        previous = {'left': 300, 'top': 100, 'right': 800, 'bottom': 300, 'start': .7, 'end': 1}
        current = {'left': 300, 'top': 760, 'right': 800, 'bottom': 950, 'start': 1, 'end': 1.1}
        bounds = [previous, current]
        # Both masks are retained for extraction-frame uncertainty.
        self.assertEqual(len(_caption_rectangles(bounds, 1)), 2)
        result = self.inspect(section=section, captions=bounds, at=1, protect_camera_panel=False)
        self.assertTrue(result['approved'], result)

    def test_caption_in_next_section_does_not_collide_with_previous_head(self):
        result = self.inspect(section=self.with_head(), at=9.99, captions=[
            {'left': 300, 'top': 100, 'right': 800, 'bottom': 300, 'start': 10, 'end': 10.1}],
            protect_camera_panel=False)
        self.assertTrue(result['approved'], result)

    def test_crossing_caption_and_same_section_frame_margin_still_protect_head(self):
        for start, end in ((.7, 1.01), (1.01, 1.1)):
            section = self.with_head()
            section['start'] = 1
            with self.subTest(start=start, end=end):
                result = self.inspect(section=section, at=1, captions=[
                    {'left': 300, 'top': 100, 'right': 800, 'bottom': 300, 'start': start, 'end': end}],
                    protect_camera_panel=False)
                self.assertFalse(result['approved'])
                self.assertIn('caption_overlaps_head', result['issues'])

    def test_static_policy_preserves_minimum_camera_comparison_area(self):
        result = self.inspect(section=self.with_head((300, 50, 700, 100)),
            captions=[{'left': 0, 'top': 140, 'right': 1080, 'bottom': 640}],
            protect_camera_panel=False)
        self.assertFalse(result['approved'])
        self.assertIn('camera_insufficient_unmasked_area', result['issues'])

    def test_static_policy_still_rejects_active_pulse_and_wrong_camera_render(self):
        section = self.with_head()
        pulse = self.inspect(section=section, pulses=[.9], protect_camera_panel=False)
        self.assertFalse(pulse['approved'])
        self.assertIn('active_camera_pulse', pulse['issues'])
        wrong = copy.deepcopy(self.section)
        wrong['layout']['camera']['x'] = 200
        self.render(wrong).save(self.final_path, quality=90)
        mismatch = self.inspect(section=section, protect_camera_panel=False)
        self.assertFalse(mismatch['approved'])
        self.assertIn('camera_mismatch', mismatch['issues'])

    def test_static_policy_must_be_an_explicit_boolean(self):
        for value in (0, 1, None, 'false'):
            with self.subTest(value=value):
                result = self.inspect(section=self.with_head(), protect_camera_panel=value)
                self.assertFalse(result['approved'])
                self.assertIn('invalid_input', result['issues'])

    def test_active_pulse_is_explicitly_unknown_while_main_is_still_checked(self):
        result = self.inspect(pulses=[.9])
        self.assertFalse(result['approved'])
        self.assertIn('active_camera_pulse', result['issues'])
        self.assertIsNone(result['camera']['mae'])
        self.assertIsNotNone(result['content']['mae'])
        self.assertTrue(self.inspect(pulses=[.9], at=2)['approved'])

    def test_near_pulse_frame_boundary_is_not_approved(self):
        self.assertIn('active_camera_pulse', self.inspect(pulses=[1.02])['issues'])
        self.assertIn('active_camera_pulse', self.inspect(pulses=[.58])['issues'])

    def test_invalid_bounds_timings_and_dimensions_return_no_approval(self):
        cases = [
            {'captions': [{'left': 0, 'top': 700, 'right': 2000, 'bottom': 800}]},
            {'captions': [{'left': 0, 'top': 700, 'right': 900, 'bottom': 800, 'start': 1}]},
            {'pulses': [math.nan]}, {'pulses': [True]}, {'at': math.inf}, {'at': -1}, {'at': 10}]
        for changes in cases:
            with self.subTest(changes=changes):
                result = self.inspect(**changes)
                self.assertFalse(result['approved'])
                self.assertIn('invalid_input', result['issues'])
        invalid = copy.deepcopy(self.section)
        invalid['layout']['camera']['x'] = 1900
        self.assertIn('invalid_input', self.inspect(section=invalid)['issues'])

    def test_mismatched_aspect_or_missing_image_is_not_an_empty_pass(self):
        Image.new('RGB', (540, 540), 'white').save(self.final_path)
        self.assertIn('invalid_input', self.inspect()['issues'])
        self.final_path.unlink()
        self.assertIn('invalid_input', self.inspect()['issues'])


if __name__ == '__main__':
    unittest.main()
