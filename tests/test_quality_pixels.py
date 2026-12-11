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

    def inspect(self, *, section=None, captions=None, pulses=None, at=1):
        return inspect_pixels(self.source_path, self.final_path, section or self.section,
                              1920, 1080, [] if captions is None else captions,
                              [] if pulses is None else pulses, at)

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
