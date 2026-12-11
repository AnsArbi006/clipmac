"""Scene-boundary regressions; synthetic observations, no models or accounts."""
import copy
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clipmac.quality import QualityHeld, extract_frame, sample_plan, sample_times
from clipmac.quality_framing import FramingUncertain, build_timeline


class SceneSamplingTests(unittest.TestCase):
    def test_grid_or_speech_probe_cannot_displace_a_real_cut(self):
        plan = sample_plan(18, {'segments': [{'start': 6.1}]}, [6.4])
        scene = next(item for item in plan if item['kind'] == 'scene')
        self.assertEqual(scene['boundary'], 6.4)
        self.assertGreaterEqual(scene['time'], scene['boundary'])
        self.assertLessEqual(scene['time'] - scene['boundary'], 2 / 30 + 1e-9)
        self.assertNotIn(6, [item['time'] for item in plan])

    def test_all_detected_cuts_survive_dense_optional_speech(self):
        cuts = [2.4, 6.4, 10.4, 14.4, 18.4]
        transcript = {'segments': [{'start': i / 30} for i in range(600)]}
        plan = sample_plan(20, transcript, cuts)
        self.assertEqual([item['boundary'] for item in plan if item['kind'] == 'scene'], cuts)
        self.assertLessEqual(len(plan), 24)

    def test_too_many_mandatory_cuts_hold_instead_of_silent_downsampling(self):
        with self.assertRaisesRegex(QualityHeld, 'zu viele Szenenwechsel'):
            sample_plan(31, {'segments': []}, range(1, 30))

    def test_exact_capacity_preserves_all_cuts_and_omits_optional_probes(self):
        plan = sample_plan(30, {'segments': [{'start': i / 10} for i in range(300)]}, range(1, 23))
        self.assertEqual(len(plan), 24)
        self.assertEqual(len([item for item in plan if item['kind'] == 'scene']), 22)
        self.assertFalse(any(item['kind'] == 'optional' for item in plan))

    def test_short_scenes_and_late_cut_are_not_skipped(self):
        plan = sample_plan(1, {'segments': []}, [1 / 30, 2 / 30, 28 / 30])
        self.assertEqual([item['boundary'] for item in plan if item['kind'] == 'scene'],
                         [1 / 30, 2 / 30, 28 / 30])
        for item, following in zip(plan, plan[1:]):
            self.assertLess(item['time'], following['boundary'])
        self.assertEqual(plan[-1]['time'], 29 / 30)

    def test_all_probes_share_the_30fps_timebase(self):
        times = sample_times(190, {'segments': [{'start': i / 7} for i in range(1200)]})
        self.assertLessEqual(len(times), 24)
        self.assertEqual(times, sorted(set(times)))
        self.assertEqual((times[0], times[-1]), (2 / 30, 5699 / 30))
        self.assertTrue(all(abs(t * 30 - round(t * 30)) < 1e-9 for t in times))

    def test_invalid_detected_boundary_does_not_silently_disappear(self):
        for value in (math.nan, math.inf, '6.4', True):
            with self.subTest(value=value), self.assertRaises(QualityHeld):
                sample_plan(18, {'segments': []}, [value])

    def test_extraction_seeks_just_before_quantized_frame(self):
        from PIL import Image
        def export(args, **kwargs):
            Image.new('RGB', (16, 16)).save(Path(args[-1]), format='JPEG')
        with tempfile.TemporaryDirectory() as directory, \
                patch('clipmac.quality.media.binary', return_value='ffmpeg'), \
                patch('clipmac.quality.media.run', side_effect=export) as run:
            extract_frame('source.mp4', Path(directory) / 'frame.jpg', 194 / 30)
        args = run.call_args.args[0]
        seek = float(args[args.index('-ss') + 1])
        self.assertLess(seek, 194 / 30)
        self.assertGreater(seek, 194 / 30 - 1e-5)


class SceneTimelineTests(unittest.TestCase):
    @staticmethod
    def section(x):
        return {'mode': 'split', 'face': {'x': x / 1000, 'y': 0, 'w': .1, 'h': .1},
                'layout': {'mode': 'split', 'camera_height': 640,
                           'camera': {'x': x, 'y': 0, 'w': 100, 'h': 100},
                           'content': {'x': x, 'y': 100, 'w': 100, 'h': 100}},
                'protected_regions': []}

    def test_new_crop_starts_at_cut_not_at_delayed_observation(self):
        plan = sample_plan(18, {'segments': []}, [6.4])
        observations = [{**item, 'analysis': {}} for item in plan]
        sections = [self.section(0 if item['boundary'] < 6.4 else 500) for item in plan]
        with patch('clipmac.quality_framing.section_layout', side_effect=copy.deepcopy(sections)), \
                patch('clipmac.quality_framing.stabilize_cameras', side_effect=lambda sections, *args: sections):
            timeline = build_timeline(observations, 1000, 1000, 18)
        self.assertEqual([(item['start'], item['end']) for item in timeline], [(0, 6.4), (6.4, 18)])
        for observation in observations:
            selected = next(item for item in timeline if item['start'] <= observation['time'] < item['end'])
            self.assertEqual(selected['layout']['camera']['x'],
                             0 if observation['boundary'] < 6.4 else 500)

    def test_probe_cannot_be_applied_to_another_scene(self):
        observations = [{'boundary': 0, 'time': .1, 'analysis': {}},
                        {'boundary': 6.4, 'time': 6.3, 'analysis': {}}]
        with patch('clipmac.quality_framing.section_layout', return_value=self.section(0)), \
                patch('clipmac.quality_framing.stabilize_cameras', side_effect=lambda sections, *args: sections), \
                self.assertRaisesRegex(FramingUncertain, 'Szenengrenzen'):
            build_timeline(observations, 1000, 1000, 18)


if __name__ == '__main__':
    unittest.main()
