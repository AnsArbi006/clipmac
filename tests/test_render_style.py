import math
import array
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from clipmac.media import binary, caption_punch_ins, cut_silence, probe, process
from clipmac.state import DEFAULTS


class RenderStyleTests(unittest.TestCase):
    def test_pulses_use_sorted_edited_word_times_with_limits(self):
        info = {"bounds": [
            {"start": 3.2, "emphasis": True}, {"start": 0.4, "emphasis": True},
            {"start": 0.5, "emphasis": True}, {"start": 7.0, "emphasis": False},
            {"start": "nan", "emphasis": True}, {"start": -1, "emphasis": True},
            {"start": 9.9, "emphasis": True}, {"start": {}, "emphasis": True},
            {"start": 8.5, "emphasis": True}, {"start": 3.2, "emphasis": True},
        ]}
        self.assertEqual(caption_punch_ins(info, 10), [.4, 3.2, 8.5])
        many = {"bounds": [{"start": t, "emphasis": True} for t in range(0, 400, 3)]}
        self.assertEqual(len(caption_punch_ins(many, 190)), 20)
        self.assertEqual(caption_punch_ins(info, math.nan), [])
        self.assertEqual(caption_punch_ins(None, 10), [])

    def test_cut_then_transcribe_and_render_use_the_same_final_timeline(self):
        transcript = {"segments": [{"words": [{"word": "Wow!", "start": 1.2, "end": 1.5}]}]}
        captions = {"version": 3, "style": "kinetic-word", "bounds": [{"start": 1.2, "emphasis": True}]}
        stages = []
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / "source.mp4"
            edited = directory / "edited.mp4"
            def cut(src, out, cfg):
                stages.append("cut")
                self.assertEqual(src, source)
                self.assertEqual(out, edited)
                return {"kept_seconds": 4.0}
            def transcribe(src, cfg):
                stages.append("transcribe")
                self.assertEqual(src, edited)
                return transcript
            def subtitles(path, data):
                stages.append("captions")
                self.assertIs(data, transcript)
                return captions
            def render(src, folder, cfg, streamer, *, caption_info):
                stages.append("render")
                self.assertEqual(src, edited)
                self.assertIs(caption_info, captions)
                return {"duration": 4.0}
            with patch("clipmac.media.cut_silence", side_effect=cut), \
                 patch("clipmac.media.transcribe", side_effect=transcribe), \
                 patch("clipmac.media.write_subtitles", side_effect=subtitles), \
                 patch("clipmac.metadata.generate_metadata", return_value={"title": "Synthetic"}), \
                 patch("clipmac.media.render_vertical", side_effect=render):
                result = process(source, directory, {"broadcaster_name": "Synthetic"}, dict(DEFAULTS), lambda _: None)
            self.assertEqual(stages, ["cut", "transcribe", "captions", "render"])
            self.assertEqual(result["caption_style"], "kinetic-word")
            self.assertEqual(result["caption_version"], 3)

    @unittest.skipUnless(Path('/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg').is_file() or shutil.which('ffmpeg'),
                         'FFmpeg is required for the synthetic audio/video integration')
    def test_tighter_silent_pause_preserves_audio_video_alignment(self):
        # Two audible one-second phrases with a 0.7-second silent pause.
        # No real clip, model, credentials or network access is used.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            samples = array.array('h', (int(8000 * math.sin(2*math.pi*440*i/48000))
                                     if i < 48000 or i >= 81600 else 0 for i in range(129600)))
            with wave.open(str(folder/'audio.wav'), 'wb') as audio:
                audio.setparams((1, 2, 48000, 0, 'NONE', 'not compressed'))
                audio.writeframes(samples.tobytes())
            source = folder/'source.mp4'
            subprocess.run([binary('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i',
                            'color=c=black:s=128x72:r=30:d=2.7', '-i', str(folder/'audio.wav'),
                            '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'aac', '-shortest', str(source)],
                           capture_output=True, check=True, timeout=30)
            new = cut_silence(source, folder/'tight.mp4', dict(DEFAULTS))
            old = cut_silence(source, folder/'old.mp4', {**DEFAULTS, 'silence_min_seconds': .8})
            self.assertGreater(old['kept_seconds'] - new['kept_seconds'], .3)
            self.assertEqual(len(new['kept_intervals']), 2)
            self.assertGreaterEqual(new['kept_intervals'][0][1], 1.1)
            self.assertLessEqual(new['kept_intervals'][1][0], 1.6)
            streams = probe(folder/'tight.mp4')['streams']
            vd = float(next(s['duration'] for s in streams if s['codec_type']=='video'))
            ad = float(next(s['duration'] for s in streams if s['codec_type']=='audio'))
            self.assertLess(abs(vd-ad), .04)


if __name__ == "__main__":
    unittest.main()
