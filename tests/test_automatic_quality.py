"""Synthetic upload claims and bounded quality repair; no accounts or inference."""
import copy
import json
import math
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from clipmac import quality
from clipmac import profiles
from clipmac.engine import Engine
from clipmac.quality_gate import VERSION, rejection_reason, sha256_file
from clipmac.state import DEFAULTS, Store
from clipmac.visual_quality import VisualQualityUncertain


def receipt(clip_id, file):
    return {"version": VERSION, "clip_id": clip_id, "state": "passed",
            "file_sha256": sha256_file(file), "visual_samples": 2,
            "decode_ok": True, "captions_ok": True}


class GateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.file = self.root / "final.mp4"
        self.file.write_bytes(b"synthetic render A")
        self.clip = {"id": "synthetic", "source_kind": "twitch"}
        self.cfg = {"automatic_quality": True}
        self.result = {"file": str(self.file), "automatic_quality": receipt(self.clip["id"], self.file)}

    def test_only_exact_passed_receipt_for_same_clip_is_accepted(self):
        self.assertEqual(rejection_reason(self.clip, self.result, self.cfg, verify_file=True), "")
        for value in (None, {}, {**self.result["automatic_quality"], "state": "held"},
                      {**self.result["automatic_quality"], "clip_id": "another-clip"},
                      {**self.result["automatic_quality"], "version": True},
                      {**self.result["automatic_quality"], "version": VERSION + 1},
                      {**self.result["automatic_quality"], "captions_ok": False},
                      {**self.result["automatic_quality"], "decode_ok": "true"}):
            with self.subTest(value=value):
                result = {**self.result, "automatic_quality": value}
                self.assertTrue(rejection_reason(self.clip, result, self.cfg, verify_file=True))

    def test_malformed_sample_counts_are_rejected_without_throwing(self):
        for value in (None, "2", [], {}, math.nan, math.inf, -math.inf, 2.0, True, 0, 1):
            with self.subTest(value=value):
                result = copy.deepcopy(self.result)
                result["automatic_quality"]["visual_samples"] = value
                self.assertTrue(rejection_reason(self.clip, result, self.cfg))

    def test_nonhex_hash_cannot_masquerade_as_a_completed_receipt(self):
        for value in ("g" * 64, " " * 64, "a" * 63, 123, None):
            with self.subTest(value=value):
                result = copy.deepcopy(self.result)
                result["automatic_quality"]["file_sha256"] = value
                self.assertTrue(rejection_reason(self.clip, result, self.cfg))

    def test_changed_or_missing_video_is_not_approved(self):
        self.file.write_bytes(b"synthetic render B")
        self.assertTrue(rejection_reason(self.clip, self.result, self.cfg, verify_file=True))
        self.file.unlink()
        self.assertTrue(rejection_reason(self.clip, self.result, self.cfg, verify_file=True))

    def test_import_exception_requires_both_validated_markers(self):
        for source_kind, imported in (("manual_import", False), ("twitch", True), ("manual_import", "true")):
            with self.subTest(source_kind=source_kind, imported=imported):
                self.assertTrue(rejection_reason({**self.clip, "source_kind": source_kind},
                    {"imported_final": imported}, self.cfg))
        self.assertEqual(rejection_reason({**self.clip, "source_kind": "manual_import"},
                                         {"imported_final": True}, self.cfg), "")


class ProfileQualityConfigTests(unittest.TestCase):
    def test_focus_context_excludes_old_words_in_a_long_segment(self):
        transcript={'segments':[{'start':0,'end':12,'text':'old target new target',
            'words':[{'start':1,'end':2,'word':'old target'},
                     {'start':8,'end':9,'word':'new target'}]}]}
        context=quality.context_for({'title':'old title'},transcript,8)
        self.assertEqual(context['nearby_transcript'],'new target')

    def test_quality_is_explicit_and_does_not_change_legacy_default(self):
        self.assertIs(DEFAULTS["automatic_quality"], False)
        self.assertEqual(rejection_reason({"id": "legacy"}, {}, DEFAULTS), "")
        self.assertEqual(profiles._validate({"automatic_quality": True}), {"automatic_quality": True})
        self.assertEqual(profiles._validate({"automatic_quality": False}), {"automatic_quality": False})
        for value in ("true", "false", 1, 0, None, {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                profiles._validate({"automatic_quality": value})

    def test_dated_bonus_validation_never_changes_base_limit(self):
        changes = {"daily_publish_exception": {"date": "2026-12-10", "extra": 2}}
        self.assertEqual(profiles._validate(changes), changes)
        self.assertNotIn("daily_publish_limit", profiles._validate(changes))
        self.assertEqual(profiles._validate({"daily_publish_exception": {}}), {"daily_publish_exception": {}})
        for value in ({"date": "2026-02-30", "extra": 2}, {"date": "2026-12-10", "extra": True},
                      {"date": "2026-12-10", "extra": 11}, {"date": "2026-12-10", "extra": 2, "reset": True}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                profiles._validate({"daily_publish_exception": value})


class UploadIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cfg = {**DEFAULTS, "automatic_quality": True, "channel_id": "synthetic-a",
                    "channel_title": "Synthetic A", "enabled": True, "streamers": ["synthetic"],
                    "lookback_hours": 24, "daily_publish_limit": 10,
                    "publish_batch_size": 1, "publish_interval_minutes": 0,
                    "require_split_facecam": False, "telegram_approval_required": False}
        for target in ("clipmac.state.RUNTIME", "clipmac.engine.RUNTIME"):
            self.patched(target, self.root)
        for target in ("clipmac.state.settings", "clipmac.engine.settings", "clipmac.telegram_review.settings"):
            self.patched(target, return_value=self.cfg)
        self.patched("clipmac.profiles.configs", return_value=[self.cfg])
        self.patched("clipmac.profiles.config_for", return_value=self.cfg)
        self.service = self.patched("clipmac.publisher.service_for_channel")
        self.upload = self.patched("clipmac.publisher.upload")
        self.store = Store(self.root / "queue.sqlite")
        self.engine = Engine(self.store)
        self.engine.active.set()
        self.engine.scan_times[self.cfg["channel_id"]] = time.time()
        self.counter = 0

    def patched(self, target, *args, **kwargs):
        patcher = patch(target, *args, **kwargs)
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def add(self, *, status="ready", owner="synthetic-a", approved=False, youtube_id=""):
        self.counter += 1
        cid = "synthetic-" + str(self.counter)
        clip = {"id": cid, "created_at": datetime.fromtimestamp(time.time() - 60, timezone.utc).isoformat(),
                "streamer_login": "synthetic", "broadcaster_name": "Synthetic", "title": "Test",
                "duration": 20, "view_count": 100}
        self.store.add(clip, target_channel_id=owner)
        directory = self.root / "clips" / cid
        directory.mkdir(parents=True)
        file = directory / "final.mp4"
        file.write_bytes(b"synthetic MP4 content")
        result = {"file": str(file), "metadata": {"title": "Test", "made_for_kids": False}}
        if approved:
            result["automatic_quality"] = receipt(cid, file)
        self.store.update(cid, status, result=result, youtube_id=youtube_id)
        return cid

    def test_direct_upload_claim_cannot_bypass_missing_or_failed_quality(self):
        cid = self.add()
        self.assertFalse(self.store.transition(cid, "ready", "uploading", cfg=self.cfg))
        result = self.store.get(cid)["result"]
        result["automatic_quality"] = {**receipt(cid, Path(result["file"])), "state": "held"}
        self.store.update(cid, "ready", result=result)
        self.assertFalse(self.store.transition(cid, "ready", "uploading", cfg=self.cfg))
        self.assertEqual(self.store.daily_publish_status(self.cfg)["reserved"], 0)
        self.assertEqual(self.store.get(cid)["status"], "ready")

    def test_validated_claim_consumes_reservation_once(self):
        cid = self.add(approved=True)
        self.assertTrue(self.store.transition(cid, "ready", "uploading", cfg=self.cfg))
        self.assertFalse(self.store.transition(cid, "ready", "uploading", cfg=self.cfg))
        self.assertEqual(self.store.daily_publish_status(self.cfg)["reserved"], 1)

    def test_mutated_file_is_blocked_even_at_direct_claim_boundary(self):
        cid = self.add(approved=True)
        Path(self.store.get(cid)["result"]["file"]).write_bytes(b"another render")
        self.assertFalse(self.store.transition(cid, "ready", "uploading", cfg=self.cfg))
        self.assertEqual(self.store.daily_publish_status(self.cfg)["reserved"], 0)

    def test_uploader_does_not_contact_youtube_without_quality(self):
        cid = self.add()
        self.engine.publish_one(self.cfg)
        self.service.assert_not_called()
        self.upload.assert_not_called()
        self.assertEqual(self.store.get(cid)["status"], "ready")
        self.assertIn("Qualitätsprüfung", self.store.get(cid)["error"])

    def test_quality_hold_cannot_revert_concurrent_processing(self):
        cid = self.add()
        def requeued(*args, **kwargs):
            self.store.transition(cid, "ready", "queued")
            self.store.transition(cid, "queued", "editing")
            return "Qualitätsprüfung läuft"
        with patch("clipmac.quality_gate.rejection_reason", side_effect=requeued):
            self.engine.publish_one(self.cfg)
        self.assertEqual(self.store.get(cid)["status"], "editing")
        self.assertEqual(self.store.daily_publish_status(self.cfg)["reserved"], 0)
        self.service.assert_not_called()
        self.upload.assert_not_called()

    def test_recheck_respects_reports_channel_and_publication(self):
        held = self.add()
        self.store.add_report(held, "Synthetic crop needs review", 1, self.cfg)
        other = self.add(owner="synthetic-b")
        published = self.add(status="published", youtube_id="synthetic-youtube")
        receipted = self.add(youtube_id="synthetic-existing")
        candidate = self.add()
        process = self.patched("clipmac.engine.Engine.process_one")
        self.engine.process_cycle()
        self.assertEqual(process.call_count, 1)
        self.assertEqual(process.call_args.args[0]["id"], candidate)
        self.assertEqual(self.store.get(candidate)["status"], "queued")
        for cid, expected in ((held, "ready"), (other, "ready"), (published, "published"), (receipted, "ready")):
            self.assertEqual(self.store.get(cid)["status"], expected)
        self.upload.assert_not_called()

    def test_mutated_previously_approved_video_enters_serial_recheck(self):
        cid = self.add(approved=True)
        Path(self.store.get(cid)["result"]["file"]).write_bytes(b"changed after approval")
        self.engine.publish_one(self.cfg)
        process = self.patched("clipmac.engine.Engine.process_one")
        self.engine.process_cycle()
        self.assertEqual(process.call_count, 1)
        self.assertEqual(process.call_args.args[0]["id"], cid)
        self.assertEqual(self.store.get(cid)["status"], "queued")
        self.upload.assert_not_called()


class CorrectivePipelineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "edited.mp4"
        self.source.write_bytes(b"synthetic source")
        self.clip = {"id": "synthetic", "streamer_login": "synthetic"}
        self.transcript = {"segments": [{"start": .1, "end": 1, "text": "Hello there",
                             "words": [{"start": .1, "end": .4, "word": "Hello"},
                                       {"start": .5, "end": 1, "word": "there"}]}]}
        self.timeline = [{"start": 0, "end": 2, "mode": "split",
            "face": {"x": .8, "y": .05, "w": .05, "h": .1},
            "layout": {"mode": "split", "camera_height": 640,
                       "camera": {"x": 1400, "y": 0, "w": 500, "h": 296},
                       "content": {"x": 0, "y": 0, "w": 810, "h": 960}},
            "protected_regions": []}]
        self.patched("clipmac.quality.media.probe", return_value={"format": {"duration": "2"},
                      "streams": [{"codec_type": "video", "width": 1920, "height": 1080}]})
        self.patched("clipmac.quality.checked_transcript", return_value=(self.transcript, {"retry": False}))
        self.patched("clipmac.quality.detect_scenes", return_value=[])
        self.patched("clipmac.quality.extract_frame", side_effect=lambda source, path, t: Path(path).write_bytes(b"frame"))
        self.analysis = self.patched("clipmac.quality.visual_quality.analyze_frame", return_value={"synthetic": True})
        self.geometry = self.patched("clipmac.quality.section_layout", return_value=self.timeline[0])
        self.patched("clipmac.quality.build_timeline", return_value=self.timeline)
        self.placement = self.patched("clipmac.quality.choose_caption_position", return_value={"accepted": True, "center_y": 1390})
        self.patched("clipmac.quality.write_subtitles", return_value={"version": 3, "style": "kinetic-word", "bounds": []})
        self.patched("clipmac.quality.media.binary", return_value="synthetic-ffmpeg")
        self.decode = self.patched("clipmac.quality.media.run")
        self.render = self.patched("clipmac.quality.media.render_vertical", side_effect=self.render_file)
        self.inspect = self.patched("clipmac.quality.inspect_pixels",
                                   return_value={"approved": True, "issues": [], "reason": "Visible content preserved."})

    def patched(self, target, *args, **kwargs):
        patcher = patch(target, *args, **kwargs)
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def render_file(self, *args, **kwargs):
        (self.root / "final.mp4").write_bytes(f"synthetic render {self.render.call_count}".encode())
        return {"width": 1080, "height": 1920, "duration": 2, "timeline": self.timeline}

    def run_quality(self):
        return quality.process_quality(self.source, self.root, self.clip, {"automatic_quality": True}, self.transcript, Mock())

    def report(self):
        return json.loads((self.root / "quality-report.json").read_text())

    def test_success_receipt_is_bound_to_actual_final_and_complete_checks(self):
        _, _, _, proof = self.run_quality()
        self.assertEqual(proof["state"], "passed")
        self.assertEqual(proof["visual_samples"], 2)
        self.assertEqual(proof["file_sha256"], sha256_file(self.root / "final.mp4"))
        self.assertEqual(proof["source_sha256"], sha256_file(self.source))
        self.assertTrue(proof["decode_ok"])
        self.assertTrue(proof["captions_ok"])
        self.assertEqual(self.render.call_count, 1)
        self.assertEqual(self.inspect.call_count, 2)

    def test_failed_first_render_is_corrected_once_and_whole_final_rechecked(self):
        self.inspect.side_effect = [
            {"approved": False, "issues": ["focus_cut"], "reason": "Main object cut."},
            {"approved": True, "issues": [], "reason": "Clear."},
            {"approved": True, "issues": [], "reason": "Clear."},
            {"approved": True, "issues": [], "reason": "Clear."}]
        _, _, _, proof = self.run_quality()
        self.assertEqual((self.render.call_count, self.inspect.call_count, proof["render_attempts"]), (2, 4, 2))
        self.assertIsNone(self.analysis.call_args_list[0].kwargs["feedback"])
        correction = self.analysis.call_args_list[2].kwargs["feedback"]
        self.assertIn("focus_cut", correction["issues"][0]["issues"])
        self.assertEqual(self.report()["attempts"][0]["state"], "correction_required")

    def test_persistent_bad_crop_stops_after_two_renders_with_no_passed_receipt(self):
        self.inspect.return_value = {"approved": False, "issues": ["face_cut"], "reason": "Head clipped."}
        with self.assertRaises(quality.QualityHeld):
            self.run_quality()
        self.assertEqual((self.render.call_count, self.inspect.call_count), (2, 4))
        report = self.report()
        self.assertEqual(report["state"], "held")
        self.assertNotIn("file_sha256", report)
        self.assertFalse((self.root / "result.json").exists())

    def test_uncertain_webcam_never_produces_a_render_and_is_bounded(self):
        self.analysis.side_effect = VisualQualityUncertain("Webcam not determined.")
        with self.assertRaises(quality.QualityHeld):
            self.run_quality()
        self.assertEqual(self.analysis.call_count, 2)
        self.render.assert_not_called()
        self.inspect.assert_not_called()
        self.assertEqual(self.report()["state"], "held")

    def test_no_safe_caption_area_never_renders_or_approves(self):
        self.placement.return_value = {"accepted": False, "center_y": None}
        with self.assertRaises(quality.QualityHeld):
            self.run_quality()
        self.render.assert_not_called()
        self.assertEqual(self.report()["state"], "held")

    def test_decode_failure_never_reaches_visual_approval(self):
        self.decode.side_effect = RuntimeError("Synthetic decoder failure")
        with self.assertRaisesRegex(RuntimeError, "decoder failure"):
            self.run_quality()
        self.inspect.assert_not_called()
        self.assertEqual(self.report()["state"], "held")

    def test_impossible_source_is_held_without_scanning_all_later_frames(self):
        from clipmac.quality_framing import FramingUncertain
        self.geometry.side_effect=FramingUncertain('Main subject overlaps source webcam')
        with self.assertRaises(quality.QualityHeld):
            self.run_quality()
        self.assertEqual(self.analysis.call_count, 2)
        self.assertEqual([len(a['observations']) for a in self.report()['attempts']], [1,1])
        self.render.assert_not_called()
        self.inspect.assert_not_called()

    def test_elapsed_clip_budget_holds_before_inference(self):
        with patch('clipmac.quality.time.monotonic', side_effect=[100, 701]):
            with self.assertRaisesRegex(quality.QualityHeld, 'Zeitbudget'):
                self.run_quality()
        self.analysis.assert_not_called()
        self.render.assert_not_called()
        self.assertEqual(self.report()['state'], 'held')

    def test_optional_word_samples_stay_bounded_and_include_endpoints(self):
        transcript = {"segments": [{"start": i / 3} for i in range(500)]}
        times = quality.sample_times(190, transcript, [])
        self.assertLessEqual(len(times), quality.MAX_SAMPLES)
        self.assertEqual(times, sorted(set(times)))
        self.assertAlmostEqual(times[0], 2 / 30)
        self.assertAlmostEqual(times[-1], 190 - 1 / 30)
        self.assertTrue(all(abs(t * 30 - round(t * 30)) < 1e-8 for t in times))
        self.assertTrue(all(0 <= t < 190 for t in times))

    def test_excessive_mandatory_scene_samples_hold_instead_of_skipping_scenes(self):
        with self.assertRaises(quality.QualityHeld):
            quality.sample_times(190, {"segments": []}, list(range(190)))


if __name__ == "__main__":
    unittest.main()
