import unittest

from clipmac.scenes import classify_faces, timeline_from_samples


CORNER = {"cx": .88, "cy": .75, "w": .10, "h": .22, "score": .95}
FULL = {"cx": .49, "cy": .59, "w": .13, "h": .26, "score": .95}


def samples(frames):
    return [{"t": i / 2, "faces": faces} for i, faces in enumerate(frames)]


class SceneTests(unittest.TestCase):
    def test_game_face_does_not_override_corner_camera(self):
        self.assertEqual(classify_faces([FULL, CORNER])[0], "split")

    def test_fullcam_between_gameplay_sections(self):
        seq = samples([[CORNER]] * 8 + [[FULL]] * 8 + [[CORNER]] * 8)
        result = timeline_from_samples(seq, 12)
        self.assertEqual([(s["start"], s["end"], s["mode"]) for s in result],
                         [(0, 4, "split"), (4, 8, "fullcam"), (8, 12, "split")])

    def test_occlusion_and_one_bad_frame_do_not_flicker(self):
        seq = samples([[CORNER]] * 4 + [[]] * 3 + [[FULL]] + [[CORNER]] * 4)
        result = timeline_from_samples(seq, 6)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["mode"], "split")

    def test_large_fullcam_face_not_rejected_as_non_webcam(self):
        huge = {**FULL, "w": .4, "h": .65}
        result = timeline_from_samples(samples([[huge]] * 4), 2)
        self.assertEqual(result[0]["mode"], "fullcam")

    def test_no_detected_faces_uses_main_content(self):
        result = timeline_from_samples(samples([[]] * 8), 4)
        self.assertEqual(result[0]["mode"], "portrait")
        self.assertIsNone(result[0]["face"])

    def test_looking_down_does_not_change_layout(self):
        result = timeline_from_samples(samples([[CORNER]] * 4 + [[]] * 16 + [[CORNER]] * 4), 12)
        self.assertEqual([s["mode"] for s in result], ["split"])

    def test_existing_reaction_video_face_is_not_a_fullcam_switch(self):
        content = {"cx": .507, "cy": .453, "w": .205, "h": .45, "score": .91}
        webcam = {"cx": .90, "cy": .11, "w": .044, "h": .105, "score": .91}
        drifted_content = {**content, "cx": .510, "w": .209}
        seq = samples([[content, webcam]] * 6 + [[drifted_content]] * 20)
        result = timeline_from_samples(seq, 13)
        self.assertEqual([s["mode"] for s in result], ["split"])
        # Main-content detections must never become the camera crop.
        self.assertGreater(result[0]["face"]["x"], .8)

    def test_new_fullcam_geometry_after_reaction_remains_a_scene_switch(self):
        content = {**FULL, "cx": .35, "w": .15, "h": .3}
        fullcam = {**FULL, "w": .4, "h": .65}
        seq = samples([[CORNER, content]] * 4 + [[fullcam]] * 4)
        result = timeline_from_samples(seq, 4)
        self.assertEqual([(s["start"], s["end"], s["mode"]) for s in result],
                         [(0, 2, "split"), (2, 4, "fullcam")])

    def test_content_face_is_not_carried_across_a_verified_fullcam_scene(self):
        content = {**FULL, "cx": .35, "w": .15, "h": .3}
        fullcam = {**FULL, "w": .4, "h": .65}
        seq = samples([[CORNER, content]] * 4 + [[fullcam]] * 4
                      + [[CORNER]] * 4 + [[content]] * 4)
        result = timeline_from_samples(seq, 8)
        self.assertEqual([s["mode"] for s in result],
                         ["split", "fullcam", "split", "fullcam"])
