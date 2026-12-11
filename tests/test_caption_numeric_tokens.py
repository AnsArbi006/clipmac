import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clipmac import captions
from clipmac.caption_quality import choose_caption_position


class FakeFont:
    def __init__(self, size):
        self.size = size

    def getlength(self, text):
        return len(text) * self.size * .6

    def getbbox(self, text, anchor=None):
        width = self.getlength(text)
        return (-width / 2, -self.size / 2, width / 2, self.size / 2)

    def getmetrics(self):
        return self.size, self.size * .2


def transcript(parts):
    words = [{'word': text, 'start': start, 'end': end, 'probability': .96}
             for text, start, end in parts]
    text = ' '.join(word['word'] for word in words)
    return {'language': 'de', 'text': text, 'segments': [{
        'start': words[0]['start'], 'end': words[-1]['end'], 'text': text,
        'words': words, 'no_speech_prob': .01, 'avg_logprob': -.2,
        'compression_ratio': 1.1}]}


class CaptionNumericTokensTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(captions, 'font', side_effect=FakeFont)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'captions.ass'

    def test_numeric_pair_uses_combined_interval_without_mutating_asr(self):
        value = transcript([('Preis', 0, .4), ('350', .4, .8),
                            ('.000', .8, 1.2), ('Euro', 1.2, 1.6)])
        original = copy.deepcopy(value)
        words = captions.normalized_words(value)
        self.assertEqual([word['word'] for word in words], ['Preis', '350.000', 'Euro'])
        self.assertEqual((words[1]['start'], words[1]['end']), (.4, 1.2))
        self.assertEqual((words[1]['source_start'], words[1]['source_end']), (.4, 1.2))
        self.assertEqual([part['word'] for part in words[1]['numeric_parts']], ['350', '.000'])
        self.assertEqual([(part['start'], part['end']) for part in words[1]['numeric_parts']],
                         [(.4, .8), (.8, 1.2)])
        self.assertFalse(words[1]['timing_adjusted'])
        self.assertEqual(value, original)
        self.assertNotIn('probability', words[1])  # No fabricated combined confidence.

    def test_clear_decimal_and_signed_pairs_join(self):
        for first, second, result in [('1', ',5', '1,5'), ('-12', '.50', '-12.50'),
                                       ('+8', ',25', '+8,25'), ('0', '.001', '0.001')]:
            with self.subTest(first=first, second=second):
                value = transcript([(first, 0, .4), (second, .4, .8)])
                self.assertEqual([word['word'] for word in captions.normalized_words(value)], [result])

    def test_only_short_nonoverlapping_gap_is_joined(self):
        for gap, joined in [(0, True), (.08, True), (.081, False), (.5, False), (-.02, False)]:
            with self.subTest(gap=gap):
                words = captions.normalized_words(transcript([('350', 0, .4), ('.000', .4 + gap, .9)]))
                self.assertEqual(len(words), 1 if joined else 2)
                if joined:
                    self.assertEqual((words[0]['start'], words[0]['end']), (0, .9))

    def test_words_sentence_punctuation_and_ambiguous_numbers_stay_separate(self):
        for parts in [('Baum', '.000'), ('350', 'Euro'), ('350.', '000'),
                      ('350', '.', '000'), ('350', '000'), ('350', '.000!'),
                      ('1,5', ',6'), ('350k', '.000'), ('350', '-000')]:
            with self.subTest(parts=parts):
                value = transcript([(word, i * .4, (i + 1) * .4) for i, word in enumerate(parts)])
                self.assertEqual([word['word'] for word in captions.normalized_words(value)], list(parts))

    def test_ass_srt_and_bounds_share_the_complete_numeric_token(self):
        value = transcript([('350', 0, .4), ('.000', .4, .8), ('Euro', .8, 1.2)])
        info = captions.write_subtitles(self.path, value, max_duration=1.2)
        events = [line for line in self.path.read_text().splitlines() if line.startswith('Dialogue:')]
        self.assertEqual(len(events), 2)
        self.assertTrue(events[0].endswith('}350.000'))
        self.assertIn('0:00:00.00,0:00:00.80', events[0])
        self.assertIn('350.000 Euro', self.path.with_suffix('.srt').read_text())
        bound = info['bounds'][0]
        expected = captions.word_layout({'word': '350.000'})
        self.assertEqual((bound['width'], bound['height']), (expected['width'], expected['height']))
        self.assertGreater(bound['width'], captions.word_layout({'word': '.000'})['width'])
        self.assertEqual([part['word'] for part in bound['numeric_parts']], ['350', '.000'])
        self.assertEqual(info['display_normalization']['joined_numeric_words'], 1)
        self.assertEqual(info['display_normalization']['version'], 1)

    def test_recomputed_positions_and_render_use_the_same_token_count_and_bounds(self):
        value = transcript([('350', 0, .4), ('.000', .4, .8), ('Euro', .8, 1.2)])
        timeline = [{'start': 0, 'end': 1.2, 'mode': 'split', 'face': None,
                     'protected_regions': [], 'layout': {'mode': 'split', 'camera_height': 640,
                     'camera': {'x': 0, 'y': 0, 'w': 400, 'h': 240},
                     'content': {'x': 0, 'y': 0, 'w': 1920, 'h': 1080}}}]
        plan = choose_caption_position(timeline, 1920, 1080, transcript=value)
        self.assertTrue(plan['accepted'], plan)
        self.assertEqual(len(plan['word_centers']), 2)
        info = captions.write_subtitles(self.path, value, center_y=plan['center_y'],
            word_centers=plan['word_centers'], placement_events=plan['placement_events'], max_duration=1.2)
        self.assertEqual(len(plan['time_bounds']), len(info['bounds']))
        for planned, rendered in zip(plan['time_bounds'], info['bounds']):
            self.assertEqual((planned['word'], planned['start'], planned['end']),
                             (rendered['word'], rendered['start'], rendered['end']))
            self.assertEqual((planned['x'], planned['y'], planned['w'], planned['h']),
                             (rendered['x'], rendered['y'], rendered['width'], rendered['height']))

    def test_join_does_not_hide_source_end_outside_clip(self):
        value = transcript([('350', 0, .4), ('.000', .4, 1)])
        with self.assertRaisesRegex(ValueError, 'Clipende'):
            captions.write_subtitles(self.path, value, max_duration=.9)

    def test_wider_joined_number_cannot_bypass_protected_side_regions(self):
        value = transcript([('350', 0, .4), ('.000', .4, .8)])
        separate = transcript([('350', 0, .4), ('.000', .5, .8)])
        regions = [{'x': x, 'y': 640, 'w': width, 'h': 1280,
                    'space': 'output', 'kind': 'content'} for x, width in [(0, 320), (720, 360)]]
        timeline = [{'start': 0, 'end': 1.2, 'mode': 'split', 'face': None,
                     'protected_regions': regions, 'layout': {'mode': 'split', 'camera_height': 640,
                     'camera': {'x': 0, 'y': 0, 'w': 400, 'h': 240},
                     'content': {'x': 0, 'y': 0, 'w': 1920, 'h': 1080}}}]
        self.assertTrue(choose_caption_position(timeline, 1920, 1080, transcript=separate)['accepted'])
        self.assertFalse(choose_caption_position(timeline, 1920, 1080, transcript=value)['accepted'])


if __name__ == '__main__':
    unittest.main()
