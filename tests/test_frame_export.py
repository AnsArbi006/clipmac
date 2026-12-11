"""Frame-count/EOF regressions; temporary synthetic media, no accounts/models."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from clipmac import media
from clipmac.quality import QualityHeld, extract_frame, sample_plan


class FrameCountTests(unittest.TestCase):
    def test_six_decimal_duration_does_not_invent_an_extra_last_frame(self):
        plan = sample_plan(24.466667, {'segments': []})
        self.assertEqual(plan[-1]['time'], 733 / 30)
        self.assertNotIn(734 / 30, [item['time'] for item in plan])

    def test_rounded_cfr_durations_recover_the_real_last_frame(self):
        for count in (31, 32, 61, 62, 734, 898, 1522, 5699):
            with self.subTest(count=count):
                duration = float(f'{count / 30:.6f}')
                self.assertEqual(sample_plan(duration, {'segments': []})[-1]['time'], (count - 1) / 30)

    def test_explicit_suitable_frame_count_wins_over_half_frame_duration_rounding(self):
        plan = sample_plan(734.5 / 30, {'segments': []}, frame_count=734)
        self.assertEqual(plan[-1]['time'], 733 / 30)

    def test_inconsistent_or_invalid_frame_count_holds(self):
        for count in (True, 0, -1, 600, 800, '734', 734.0):
            with self.subTest(count=count), self.assertRaises(QualityHeld):
                sample_plan(24.466667, {'segments': []}, frame_count=count)


class FreshFrameTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.target = self.directory / 'frame.jpg'
        Image.new('RGB', (16, 16), 'blue').save(self.target)
        self.previous = self.target.read_bytes()

    def test_successful_command_without_new_frame_cannot_reuse_old_jpeg(self):
        with patch('clipmac.quality.media.binary', return_value='ffmpeg'), \
                patch('clipmac.quality.media.run'), self.assertRaisesRegex(QualityHeld, 'Bildexport'):
            extract_frame('synthetic.mp4', self.target, 2)
        self.assertEqual(self.target.read_bytes(), self.previous)
        self.assertEqual(list(self.directory.iterdir()), [self.target])

    def test_corrupt_new_frame_cannot_replace_previous_image(self):
        def malformed(args, **kwargs):
            Path(args[-1]).write_bytes(b'not a JPEG')
        with patch('clipmac.quality.media.binary', return_value='ffmpeg'), \
                patch('clipmac.quality.media.run', side_effect=malformed), \
                self.assertRaisesRegex(QualityHeld, 'Bildexport'):
            extract_frame('synthetic.mp4', self.target, 2)
        self.assertEqual(self.target.read_bytes(), self.previous)
        self.assertEqual(list(self.directory.iterdir()), [self.target])

    def test_encoder_failure_cleans_temporary_output_without_fallback(self):
        with patch('clipmac.quality.media.binary', return_value='ffmpeg'), \
                patch('clipmac.quality.media.run', side_effect=RuntimeError('synthetic encoder failure')), \
                self.assertRaisesRegex(RuntimeError, 'encoder failure'):
            extract_frame('synthetic.mp4', self.target, 2)
        self.assertEqual(self.target.read_bytes(), self.previous)
        self.assertEqual(list(self.directory.iterdir()), [self.target])


class FFmpegFrameExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.ffmpeg, cls.ffprobe = media.binary('ffmpeg'), media.binary('ffprobe')
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc))
        temporary = tempfile.TemporaryDirectory(prefix='clipmac-synthetic-export-')
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.source = cls.root / 'synthetic.mp4'
        # 734 CFR frames reproduce the six-decimal 24.466667s duration which
        # previously scheduled frame734, after the last real frame733.
        subprocess.run([cls.ffmpeg, '-v', 'error', '-nostdin', '-y', '-f', 'lavfi',
                        '-i', 'testsrc2=size=128x72:rate=30', '-frames:v', '734',
                        '-c:v', 'libx264', '-preset', 'ultrafast', '-threads', '2',
                        '-pix_fmt', 'yuv420p', '-color_range', 'tv', str(cls.source)],
                       capture_output=True, check=True, timeout=30)

    def test_actual_last_frame_exports_as_valid_full_range_jpeg(self):
        info = media.probe(self.source)
        video = next(s for s in info['streams'] if s['codec_type'] == 'video')
        self.assertEqual(int(video['nb_frames']), 734)
        plan = sample_plan(float(video['duration']), {'segments': []}, frame_count=int(video['nb_frames']))
        target = self.root / 'last-frame.jpg'
        extract_frame(self.source, target, plan[-1]['time'])
        with Image.open(target) as image:
            image.load()
            self.assertEqual((image.format, image.size), ('JPEG', (128, 72)))
        colour = json.loads(subprocess.run([self.ffprobe, '-v', 'error', '-show_entries',
                            'stream=color_range', '-of', 'json', str(target)],
                            capture_output=True, check=True, text=True, timeout=10).stdout)
        self.assertEqual(colour['streams'][0]['color_range'], 'pc')

    def test_eof_request_holds_instead_of_accepting_an_old_frame(self):
        target = self.root / 'eof.jpg'
        Image.new('RGB', (16, 16), 'blue').save(target)
        previous = target.read_bytes()
        with self.assertRaisesRegex(QualityHeld, 'Bildexport'):
            extract_frame(self.source, target, 734 / 30)
        self.assertEqual(target.read_bytes(), previous)


if __name__ == '__main__':
    unittest.main()
