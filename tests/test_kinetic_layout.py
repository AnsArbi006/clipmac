"""Camera-only pulses, edited timeline timing, and synthetic FFmpeg regression."""
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave

from clipmac.layout import filter_graph, sanitize_punch_ins, timeline_filter_graph


SPLIT = {'mode': 'split', 'camera_height': 640,
         'camera': {'x': 0, 'y': 0, 'w': 80, 'h': 48},
         'content': {'x': 100, 'y': 0, 'w': 150, 'h': 180}}
PORTRAIT = {'mode': 'portrait', 'camera_height': 0, 'camera': None,
            'content': {'x': 100, 'y': 0, 'w': 100, 'h': 180}}


class KineticLayoutTests(unittest.TestCase):
    def test_quality_timeline_uses_shared_frame_indices_without_camera_pulses(self):
        boundary = 182 / 30
        timeline = [{'start': 0, 'end': boundary, 'layout': SPLIT},
                    {'start': boundary, 'end': 8, 'layout': SPLIT}]
        graph = ';'.join(timeline_filter_graph(timeline, frame_exact=True))
        self.assertIn('fps=30:start_time=0', graph)
        self.assertIn('trim=start_frame=0:end_frame=182', graph)
        self.assertIn('trim=start_frame=182:end_frame=240', graph)
        self.assertNotIn('zoompan', graph)

    def test_no_pulses_keeps_legacy_graph(self):
        expected = ['[0:v]split=2[camsrc][contentsrc]',
                    '[camsrc]crop=80:48:0:0,scale=1080:640:flags=lanczos,setsar=1[cam]',
                    '[contentsrc]crop=150:180:100:0,scale=1080:1280:flags=lanczos,setsar=1[content]',
                    '[cam][content]vstack=inputs=2[framed]',
                    '[framed]subtitles=captions.ass[out]']
        self.assertEqual(filter_graph(SPLIT), expected)
        self.assertEqual(filter_graph(SPLIT, []), expected)
        self.assertEqual(filter_graph(SPLIT, [math.nan, math.inf, -1]), expected)
        timeline = [{'start': 0, 'end': 1, 'layout': SPLIT}]
        self.assertEqual(timeline_filter_graph(timeline), expected)
        self.assertEqual(timeline_filter_graph(timeline, []), expected)
        self.assertEqual(timeline_filter_graph([{'layout': SPLIT}]), expected)

    def test_sanitization_rejects_nonfinite_non_numeric_and_outside_clip(self):
        self.assertEqual(sanitize_punch_ins([math.nan, math.inf, -math.inf, True, False,
                                           '0.5', None, {}, 10**1000, -1, 0, .2, .2, 2], 2), [0, .2])
        self.assertEqual(sanitize_punch_ins([189.9, 190, 191], 300), [189.9])
        self.assertEqual(sanitize_punch_ins([1], math.inf), [])
        self.assertEqual(sanitize_punch_ins([1], 0), [])
        self.assertEqual(sanitize_punch_ins('1,2'), [])
        self.assertEqual(sanitize_punch_ins(list(range(50))), list(range(20)))

    def test_only_approved_camera_crop_zooms_and_height_stays_fixed(self):
        graph = filter_graph(SPLIT, [.2, .21])
        self.assertTrue(graph[0].startswith('[0:v]fps=30:start_time=0,split=2'))
        zoom = next(line for line in graph if 'zoompan=' in line)
        self.assertTrue(zoom.startswith('[camsrc]crop=80:48:0:0,'))
        self.assertIn('s=1080x640:fps=30', zoom)
        self.assertIn('d=1:', zoom)
        self.assertIn('1+0.065000*(max(', zoom)
        self.assertIn("x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'", zoom)
        self.assertEqual([line for line in graph if '[contentsrc]crop=' in line],
                         [filter_graph(SPLIT)[2]])
        self.assertEqual(filter_graph(PORTRAIT, [.2]), filter_graph(PORTRAIT))
        half = {**SPLIT, 'camera_height': 960}
        self.assertIn('s=1080x960:fps=30', ';'.join(filter_graph(half, [.2])))

    def test_single_timeline_uses_actual_duration(self):
        section = [{'start': 0, 'end': 1, 'layout': SPLIT}]
        self.assertNotIn('zoompan', ';'.join(timeline_filter_graph(section, [1, 2])))
        self.assertIn('trim=start_frame=0:end_frame=30', ';'.join(timeline_filter_graph(section, [.2])))

    def test_multiple_scenes_share_frame_boundaries_and_global_offsets(self):
        timeline = [{'start': 0, 'end': 1.15, 'layout': SPLIT},
                    {'start': 1.15, 'end': 2.1, 'layout': PORTRAIT},
                    {'start': 2.1, 'end': 3.8, 'layout': SPLIT}]
        graph = timeline_filter_graph(timeline, [1.1, 2.2])
        joined = ';'.join(graph)
        self.assertTrue(graph[0].startswith('[0:v]fps=30:start_time=0,split=3'))
        self.assertEqual(joined.count('fps=30:start_time=0'), 1)
        for start, end in [(0, 35), (35, 63), (63, 114)]:
            self.assertIn(f'trim=start_frame={start}:end_frame={end}', joined)
        self.assertIn('(on/30+2.100000)-2.200000', joined)
        self.assertFalse(any('zoompan=' in line for line in graph if line.startswith('[section1]')))
        self.assertEqual(sum('zoompan=' in line for line in graph), 2)
        self.assertEqual(joined.count('subtitles='), 1)

    def test_decay_survives_split_scene_boundary(self):
        timeline = [{'start': 0, 'end': .4, 'layout': SPLIT},
                    {'start': .4, 'end': 1, 'layout': SPLIT}]
        graph = timeline_filter_graph(timeline, [.3])
        second = next(line for line in graph if line.startswith('[s1_camsrc]'))
        self.assertIn('(on/30+0.400000)-0.300000', second)
        self.assertIn('(0.700000-(on/30+0.400000))', second)

    def test_zero_frame_scene_is_skipped_without_duplicate_frames(self):
        timeline = [{'start': 0, 'end': .001, 'layout': SPLIT},
                    {'start': .001, 'end': 1, 'layout': SPLIT}]
        graph = timeline_filter_graph(timeline, [.2])
        self.assertIn('split=1[src0]', graph[0])
        self.assertIn('trim=start_frame=0:end_frame=30', graph[1])


@unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg is needed for the synthetic frame/audio check')
class KineticFFmpegTests(unittest.TestCase):
    def test_25_30_60fps_sources_keep_frame_count_audio_and_main_content(self):
        # Static graphic only: no runtime media, models, accounts or network.
        cuts = [0, .13, .29, .45, .62, .9, 1.18, 1.49, 2]
        timeline = [{'start': a, 'end': b, 'layout': SPLIT} for a, b in zip(cuts, cuts[1:])]
        for fps in (25, 30, 60):
            with self.subTest(fps=fps), tempfile.TemporaryDirectory() as directory:
                directory = Path(directory)
                graph = timeline_filter_graph(timeline, [.33, .97])[:-1]
                graph.extend(['[framed]split=2[camcheck][maincheck]',
                              '[camcheck]crop=1080:640:0:0,scale=54:32,format=rgb24[camqa]',
                              '[maincheck]crop=1080:1280:0:640,scale=54:64,format=rgb24[mainqa]'])
                command = [shutil.which('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', '-y',
                           '-f', 'lavfi', '-i', f'color=c=black:s=320x180:r={fps}:d=2,drawgrid=w=16:h=12:t=2:c=white',
                           '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=2',
                           '-filter_complex_threads', '2', '-filter_complex', ';'.join(graph),
                           '-map', '[camqa]', '-f', 'rawvideo', '-pix_fmt', 'rgb24', str(directory/'camera.rgb'),
                           '-map', '[mainqa]', '-f', 'rawvideo', '-pix_fmt', 'rgb24', str(directory/'main.rgb'),
                           '-map', '1:a:0', '-c:a', 'pcm_s16le', str(directory/'audio.wav')]
                result = subprocess.run(command, capture_output=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr.decode()[-3000:])
                def frames(name, height):
                    data = (directory/name).read_bytes()
                    size = 54*height*3
                    self.assertEqual(len(data) % size, 0)
                    return [data[i:i+size] for i in range(0, len(data), size)]
                camera, main = frames('camera.rgb', 32), frames('main.rgb', 64)
                self.assertEqual(len(camera), 60)
                self.assertEqual(len(main), 60)
                self.assertEqual(len(set(main)), 1, 'Main content changed during a camera pulse')
                self.assertNotEqual(camera[13], camera[0], 'First global pulse was not visible')
                self.assertNotEqual(camera[32], camera[0], 'Second global pulse was not visible')
                self.assertEqual(camera[25], camera[0], 'Camera did not return after the first pulse')
                self.assertEqual(camera[55], camera[0], 'Camera did not return after the second pulse')
                with wave.open(str(directory/'audio.wav')) as audio:
                    self.assertEqual(audio.getnframes()/audio.getframerate(), len(camera)/30)
