import io
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from clipmac import media, metadata
from clipmac.languages import language_for_clip
from clipmac.state import DEFAULTS


class StreamerLanguageTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {**DEFAULTS, "streamer_languages": {"papaplatte": "de", "ohnepixel": "en"}}

    def test_login_is_authoritative_and_missing_login_uses_valid_display_name(self):
        self.assertEqual(language_for_clip({"streamer_login": "OHNEPIXEL", "broadcaster_name": "Papaplatte"}, self.cfg), "en")
        self.assertEqual(language_for_clip({"streamer_login": "papaplatte", "broadcaster_name": "ohnePixel"}, self.cfg), "de")
        self.assertEqual(language_for_clip({"broadcaster_name": "ohnePixel"}, self.cfg), "en")
        # A display label/URL is not a trusted login, nor is Twitch's own
        # language field an instruction to override the local profile.
        self.assertEqual(language_for_clip({"broadcaster_name": "https://twitch.tv/ohnepixel", "language": "en"}, self.cfg), "de")
        self.assertEqual(language_for_clip({"streamer_login": "other_streamer", "language": "en"}, self.cfg), "de")

    def test_missing_override_preserves_legacy_default(self):
        clip = {"streamer_login": "ohnepixel"}
        self.assertEqual(language_for_clip(clip, {}), "de")
        self.assertEqual(language_for_clip(clip, {"language": "en"}), "en")
        self.assertEqual(language_for_clip(clip, {"language": "de", "streamer_languages": {}}), "de")

    def test_invalid_language_fails_before_silent_german_fallback(self):
        with self.assertRaises(ValueError):
            language_for_clip({"streamer_login": "ohnepixel"}, {"streamer_languages": {"ohnepixel": "invalid"}})
        with self.assertRaises(ValueError):
            language_for_clip({}, {"streamer_languages": []})

    def test_legacy_description_call_stays_german_and_english_omits_twitchde(self):
        clip = {"broadcaster_name": "Synthetic", "game_name": "Test Game"}
        self.assertIn("#TwitchDE", metadata.description_metadata(clip)["hashtags"])
        english = metadata.description_metadata(clip, language="en")
        self.assertNotIn("#TwitchDE", english["hashtags"])
        self.assertIn("#TwitchClips", english["hashtags"])
        self.assertIn("#TestGame", english["hashtags"])

    def test_direct_metadata_call_selects_language_without_prior_processing(self):
        requests = []

        def respond(request, timeout):
            requests.append(json.loads(request.data))
            return io.BytesIO(json.dumps({"response": json.dumps({"title": "Synthetic title"})}).encode())

        with patch("clipmac.metadata.urlopen", side_effect=respond):
            en = metadata.generate_metadata({}, {"streamer_login": "ohnepixel", "broadcaster_name": "ohnePixel"}, self.cfg)
            de = metadata.generate_metadata({}, {"broadcaster_name": "Papaplatte"}, {"ollama_model": "test-local-model"})
        self.assertIn("in English", requests[0]["system"])
        self.assertIn("auf Deutsch", requests[1]["system"])
        self.assertEqual(en["language"], "en")
        self.assertNotIn("TwitchDE", en["tags"])
        self.assertEqual(de["language"], "de")
        self.assertIn("TwitchDE", de["tags"])

    def test_alternating_jobs_use_correct_whisper_language_without_profile_leak(self):
        # Exercise process -> actual transcribe adapter -> actual metadata
        # generation with mocked local models. No model download or network I/O.
        original = deepcopy(self.cfg)
        model = Mock()
        model_factory = Mock(return_value=model)
        seen_languages, requests = [], []
        captions = {"version": 3, "style": "kinetic-word", "bounds": []}

        def transcribe(source, **options):
            language = options["language"]
            seen_languages.append(language)
            word = SimpleNamespace(start=0.1, end=0.4, word="Hello" if language == "en" else "Hallo")
            segment = SimpleNamespace(start=0.1, end=0.4, text=word.word, words=[word], no_speech_prob=0)
            return [segment], SimpleNamespace(language=language)

        def respond(request, timeout):
            requests.append(json.loads(request.data))
            return io.BytesIO(json.dumps({"response": json.dumps({"title": "Synthetic title"})}).encode())

        model.transcribe.side_effect = transcribe
        logs = []
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict("sys.modules", {"faster_whisper": SimpleNamespace(WhisperModel=model_factory)}), \
             patch("clipmac.media._whisper", None), patch("clipmac.media._whisper_name", None), \
             patch("clipmac.media.cut_silence", return_value={"kept_seconds": 1}), \
             patch("clipmac.media.write_subtitles", return_value=captions), \
             patch("clipmac.media.render_vertical", return_value={"layout_version": 5}), \
             patch("clipmac.metadata.urlopen", side_effect=respond):
            for index, (login, language) in enumerate((("ohnepixel", "en"), ("papaplatte", "de"), ("ohnepixel", "en"))):
                directory = Path(tmp) / str(index)
                clip = {"streamer_login": login, "broadcaster_name": login, "title": "Synthetic source"}
                result = media.process(Path(tmp) / "synthetic.mp4", directory, clip, self.cfg, logs.append)
                self.assertEqual(result["language"], language)
                self.assertEqual(result["metadata"]["language"], language)
                self.assertEqual(result["caption_style"], "kinetic-word")
                self.assertEqual(result["caption_version"], 3)
                self.assertEqual(json.loads((directory / "transcript.json").read_text())["language"], language)
                self.assertEqual(json.loads((directory / "result.json").read_text())["language"], language)
                self.assertEqual(self.cfg, original)
        self.assertEqual(seen_languages, ["en", "de", "en"])
        self.assertEqual(model_factory.call_count, 1)
        self.assertTrue(model_factory.call_args.kwargs["local_files_only"])
        self.assertIn("in English", requests[0]["system"])
        self.assertIn("auf Deutsch", requests[1]["system"])
        self.assertTrue(any("Untertitel erkennen (en)" in log for log in logs))
        self.assertFalse(any("deutsche Untertitel" in log for log in logs))


if __name__ == "__main__":
    unittest.main()
