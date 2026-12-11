"""Geometry regressions from described error classes; no real media fixtures."""
import copy
import unittest

from clipmac.quality import camera_pulses_safe
from clipmac.quality_framing import (FramingUncertain, build_timeline, contains,
                                    intersection, pixels, section_layout, stabilize_cameras)


def observation(panel, face, focus, captions=()):
    return {"webcam": {"panel_bbox": panel, "face_bbox": face, "certainty": "high", "overlay": True},
            "focus": {"boxes": focus, "certainty": "high"}, "baked_captions": list(captions),
            "content_kind": "reaction", "reason": "Synthetic observation"}


class FramingRegressionTests(unittest.TestCase):
    def test_cutout_can_use_source_background_without_trimming_head(self):
        item=observation([17,345,156,520],[42,345,116,495],[[390,300,600,600]])
        panel_section=section_layout(item,2560,1440)
        self.assertTrue(contains(panel_section['layout']['camera'],pixels(item['webcam']['face_bbox'],2560,1440)))
        item['webcam']['kind']='cutout'
        section=section_layout(item,2560,1440)
        self.assertTrue(contains(section['layout']['camera'],pixels(item['webcam']['face_bbox'],2560,1440)))
        self.assertLess(section['layout']['camera']['w'],700)

    def test_fractional_panel_top_is_rounded_outward_before_stabilization(self):
        # A normalized top edge becomes y=983.52px. Rounding the crop origin
        # upward to984 used to shave the head and hold before stabilization.
        item=observation([62,683,256,999],[100,683,225,900],[[177,97,310,360]])
        for kind in ('panel','cutout'):
            with self.subTest(kind=kind):
                item['webcam']['kind']=kind
                section=section_layout(item,2560,1440)
                camera=section['layout']['camera']
                self.assertLessEqual(camera['y'],983.52)
                self.assertTrue(contains(camera,pixels(item['webcam']['panel_bbox'],2560,1440)))
                self.assertTrue(contains(camera,pixels(item['webcam']['face_bbox'],2560,1440)))

    def test_reaction_video_face_is_not_used_as_top_camera(self):
        item = observation([790, 0, 1000, 282], [875, 20, 970, 200],
                           [[70, 80, 330, 590]], [[350, 910, 660, 980]])
        section = section_layout(item, 1920, 1080)
        layout = section["layout"]
        self.assertEqual(layout["camera_height"], 640)
        self.assertGreater(layout["camera"]["x"], 1400)
        self.assertTrue(contains(layout["camera"], pixels(item["webcam"]["face_bbox"], 1920, 1080)))
        self.assertTrue(contains(layout["content"], pixels(item["focus"]["boxes"][0], 1920, 1080)))
        for box in item["baked_captions"]:
            self.assertLessEqual(intersection(layout["content"], pixels(box, 1920, 1080)), 2)
        self.assertLessEqual(intersection(layout["content"], pixels(item["webcam"]["panel_bbox"], 1920, 1080)), 2)

    def test_left_poll_card_is_kept_instead_of_fixed_center_crop(self):
        item = observation([0, 720, 260, 1000], [60, 740, 130, 920], [[185, 90, 305, 360]])
        section = section_layout(item, 2560, 1440)
        wanted = pixels(item["focus"]["boxes"][0], 2560, 1440)
        previous = {"x": 672, "y": 0, "w": 1214, "h": 1440}
        self.assertFalse(contains(previous, wanted))
        self.assertTrue(contains(section["layout"]["content"], wanted))
        self.assertLessEqual(intersection(section["layout"]["content"], pixels(item["webcam"]["panel_bbox"], 2560, 1440)), 2)

    def test_focus_change_generates_contiguous_distinct_main_crops(self):
        camera, face = [0, 720, 260, 1000], [60, 740, 130, 920]
        left = observation(camera, face, [[185, 90, 305, 360]])
        right = observation(camera, face, [[560, 670, 700, 980]])
        timeline = build_timeline([{"time": .05, "analysis": right}, {"time": 7.9, "analysis": left}], 2560, 1440, 30)
        self.assertEqual(len(timeline), 2)
        self.assertEqual([(s["start"], s["end"]) for s in timeline], [(0, 7.9), (7.9, 30)])
        self.assertTrue(contains(timeline[0]["layout"]["content"], pixels(right["focus"]["boxes"][0], 2560, 1440)))
        self.assertTrue(contains(timeline[1]["layout"]["content"], pixels(left["focus"]["boxes"][0], 2560, 1440)))

    def test_no_feasible_crop_or_uncertain_role_does_not_guess(self):
        item = observation([790, 0, 1000, 282], [875, 20, 970, 200], [[0, 0, 1000, 1000]])
        with self.assertRaises(FramingUncertain):
            section_layout(item, 1920, 1080)
        item["focus"]["boxes"] = [[70, 80, 330, 590]]
        for field, value in (("overlay", False), ("certainty", "uncertain")):
            bad = copy.deepcopy(item)
            bad["webcam"][field] = value
            with self.subTest(field=field), self.assertRaises(FramingUncertain):
                section_layout(bad, 1920, 1080)

    def test_camera_zoom_disabled_when_head_reaches_crop_boundary(self):
        timeline = [{"face": {"x": 0, "y": 0, "w": .2, "h": .2},
                     "layout": {"camera": {"x": 0, "y": 0, "w": 400, "h": 238}}}]
        self.assertFalse(camera_pulses_safe(timeline, 1920, 1080))
        timeline[0]["face"] = {"x": .05, "y": .05, "w": .05, "h": .05}
        self.assertTrue(camera_pulses_safe(timeline, 1920, 1080))

    def test_jitter_merge_does_not_clip_a_later_head_at_the_old_camera_edge(self):
        first = observation([700, 0, 1000, 300], [700, 20, 810, 130], [[50, 450, 300, 700]])
        second = observation([700, 0, 1000, 300], [890, 20, 1000, 130], [[50, 450, 300, 700]])
        timeline = build_timeline([{"time": .05, "analysis": first}, {"time": 1, "analysis": second}], 1000, 1000, 2)
        last = timeline[-1]
        self.assertTrue(contains(last["layout"]["camera"], pixels(second["webcam"]["face_bbox"], 1000, 1000), slack=0))

    def test_merged_camera_protects_all_head_positions_from_zoom(self):
        first = observation([700, 0, 1000, 300], [880, 20, 950, 130], [[50, 450, 300, 700]])
        second = observation([700, 0, 1000, 300], [900, 20, 1000, 130], [[50, 450, 300, 700]])
        timeline = build_timeline([{"time": .05, "analysis": first}, {"time": 1, "analysis": second}], 1000, 1000, 2)
        self.assertEqual(len(timeline), 1)
        self.assertFalse(camera_pulses_safe(timeline, 1000, 1000))

    def test_noisy_panels_share_one_camera_containing_every_panel_and_head(self):
        observations = [
            observation([0, 720, 240, 1000], [60, 740, 130, 920], [[500, 100, 650, 350]]),
            observation([0, 700, 245, 1000], [80, 710, 160, 940], [[500, 100, 650, 350]]),
            observation([0, 725, 238, 1000], [100, 750, 180, 980], [[500, 100, 650, 350]])]
        samples = [{'time': t, 'analysis': item} for t, item in zip((.05, 2, 4), observations)]
        before = copy.deepcopy(samples)
        timeline = build_timeline(samples, 2560, 1440, 6)
        camera = timeline[0]['layout']['camera']
        self.assertTrue(all(section['layout']['camera'] == camera for section in timeline))
        for item in observations:
            for name in ('panel_bbox', 'face_bbox'):
                self.assertTrue(contains(camera, pixels(item['webcam'][name], 2560, 1440)))
        self.assertTrue(contains({'x': 0, 'y': 0, 'w': 2560, 'h': 1440}, camera))
        self.assertEqual(samples, before)

    def test_main_change_does_not_move_camera_or_change_main_and_caption_regions(self):
        left = observation([0, 720, 240, 1000], [60, 740, 130, 920], [[185, 90, 305, 360]])
        right = observation([0, 710, 245, 1000], [80, 730, 160, 940], [[560, 670, 700, 980]])
        samples = [{'time': .05, 'analysis': right}, {'time': 7.9, 'analysis': left}]
        original = [section_layout(item['analysis'], 2560, 1440) for item in samples]
        timeline = build_timeline(samples, 2560, 1440, 30)
        self.assertEqual(len(timeline), 2)
        self.assertEqual(timeline[0]['layout']['camera'], timeline[1]['layout']['camera'])
        for expected, actual in zip(original, timeline):
            self.assertEqual(actual['layout']['content'], expected['layout']['content'])
            self.assertEqual(actual['protected_regions'], expected['protected_regions'])
            self.assertEqual(actual['face'], expected['face'])
        self.assertEqual([(s['start'], s['end']) for s in timeline], [(0, 7.9), (7.9, 30)])

    def test_real_overlay_position_change_starts_a_new_camera_episode(self):
        lower = observation([0, 720, 240, 1000], [60, 740, 130, 920], [[400, 350, 550, 600]])
        upper = observation([750, 0, 1000, 250], [800, 20, 900, 170], [[400, 350, 550, 600]])
        timeline = build_timeline([{'time': .05, 'analysis': lower}, {'time': 3, 'analysis': upper}],
                                  2560, 1440, 6)
        self.assertEqual(len(timeline), 2)
        self.assertNotEqual(timeline[0]['layout']['camera'], timeline[1]['layout']['camera'])
        self.assertEqual(timeline[1]['start'], 3)
        for section, item in zip(timeline, (lower, upper)):
            self.assertTrue(contains(section['layout']['camera'], pixels(item['webcam']['face_bbox'], 2560, 1440)))

    def test_last_single_frame_observation_does_not_create_camera_jitter(self):
        first = observation([0, 650, 250, 1000], [60, 680, 150, 860], [[400, 100, 550, 350]])
        last = observation([0, 645, 256, 1000], [65, 660, 155, 850], [[400, 100, 550, 350]])
        timeline = build_timeline([{'time': .05, 'analysis': first}, {'time': 29.9, 'analysis': last}],
                                  2560, 1440, 29.933333)
        self.assertEqual(timeline[0]['layout']['camera'], timeline[-1]['layout']['camera'])
        self.assertEqual(timeline[-1]['end'], 29.933333)

    def test_oversized_overlay_is_held_instead_of_expanding_camera_across_source(self):
        item = observation([0, 0, 800, 800], [50, 50, 150, 200], [[850, 850, 950, 950]])
        with self.assertRaisesRegex(FramingUncertain, 'begrenzte Overlayregion'):
            stabilize_cameras([{'layout': {}}], [{'analysis': item}], 1920, 1080)

    def test_overlapping_panel_chain_cannot_drift_one_episode_across_source(self):
        items = [observation([x, 600, x+200, 900], [x+40, 650, x+120, 800], [[700, 50, 850, 250]])
                 for x in (0, 60, 120, 180)]
        stable = stabilize_cameras([{'layout': {}} for _ in items],
                                   [{'analysis': item} for item in items], 2560, 1440)
        cameras = [section['layout']['camera'] for section in stable]
        self.assertEqual(cameras[0], cameras[1])
        self.assertNotEqual(cameras[0], cameras[2])
        self.assertEqual(cameras[2], cameras[3])

    def test_episode_union_limit_splits_large_but_individually_valid_overlays(self):
        items = [observation([0, 100, 150, 700], [40, 150, 100, 650], [[700, 50, 850, 250]]),
                 observation([0, 200, 150, 800], [40, 250, 100, 750], [[700, 50, 850, 250]])]
        stable = stabilize_cameras([{'layout': {}} for _ in items],
                                   [{'analysis': item} for item in items], 2560, 1440)
        self.assertNotEqual(stable[0]['layout']['camera'], stable[1]['layout']['camera'])
        for section, item in zip(stable, items):
            self.assertTrue(contains(section['layout']['camera'], pixels(item['webcam']['panel_bbox'], 2560, 1440)))


if __name__ == "__main__":
    unittest.main()
