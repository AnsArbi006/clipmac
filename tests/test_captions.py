import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clipmac import captions
from clipmac.captions import groups, layout, normalized_words, write_subtitles


class CaptionTests(unittest.TestCase):
    def transcript(self, words):
        return {'segments': [{'words': words}]}

    def write(self, transcript):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / 'captions.ass'
        info = write_subtitles(path, transcript)
        return info, path.read_text(), path.with_suffix('.srt').read_text()

    def test_public_group_and_layout_helpers_remain_usable(self):
        t = self.transcript([{'word': w, 'start': a, 'end': b} for w, a, b in
            [('Wirklich?', 0, .4), ('Ja', .5, .8), ('Krankenhausverwaltung', 2, 2.8), ('funktioniert', 2.9, 3.3)]])
        result = groups(t)
        self.assertEqual([len(x) for x in result], [1, 1, 2])
        for group in result:
            placed = layout(group)
            self.assertEqual({p['index'] for p in placed}, set(range(len(group))))
            for p in placed:
                self.assertGreaterEqual(p['x'] - p['width']/2, 80)
                self.assertLessEqual(p['x'] + p['width']/2, 960)

    def test_default_is_single_word_impact_with_preview_animation(self):
        info, ass, srt = self.write(self.transcript([
            {'word': 'Das', 'start': 1, 'end': 1.3}, {'word': 'passt!', 'start': 1.4, 'end': 2}]))
        self.assertEqual((info['version'], info['style']), (3, 'kinetic-word'))
        self.assertEqual(info['font'], {'family': 'Impact', 'file': 'Impact.ttf', 'fallback': False})
        self.assertEqual(info['words'], 2)
        events = [line for line in ass.splitlines() if line.startswith('Dialogue:')]
        self.assertEqual(len(events), 2)
        self.assertTrue(events[0].endswith('}DAS'))
        self.assertTrue(events[1].endswith('}PASST!'))
        self.assertIn('Dialogue: 1,0:00:01.00,0:00:01.40', events[0])
        self.assertIn('Dialogue: 1,0:00:01.40,0:00:02.12', events[1])
        for event in events:
            self.assertIn(r'\move(520,874,520,850,0,90)', event)
            self.assertIn(r'\fs116', event)
            self.assertIn(r'\fscx85\fscy85', event)
            self.assertIn(r'\t(0,80,\fscx104\fscy104\frz0)', event)
            self.assertIn(r'\t(80,140,\fscx100\fscy100)', event)
            self.assertIn(r'\fad(20,35)', event)
        self.assertIn(r'\frz-2.2', events[0])
        self.assertIn(r'\frz2.2', events[1])
        self.assertIn(r'\1c&H00FFFFFF&', events[0])
        self.assertIn(r'\1c&H00A0FFB6&', events[1])
        self.assertIn('Das passt!', srt)
        self.assertNotIn('\\', srt)

    def test_bounds_contain_animated_painted_glyphs_not_just_nominal_text(self):
        words = ['W', 'Äußerst', 'Überraschung!', 'Krankenhausverwaltung', 'W'*65]
        info, _, _ = self.write(self.transcript([
            {'word': text, 'start': i, 'end': i+.8} for i, text in enumerate(words)]))
        for bound in info['bounds']:
            self.assertGreaterEqual(bound['left'], captions.SAFE_LEFT)
            self.assertLessEqual(bound['right'], captions.SAFE_RIGHT)
            self.assertGreaterEqual(bound['top'], captions.SAFE_TOP)
            self.assertLessEqual(bound['bottom'], captions.SAFE_BOTTOM)
            self.assertEqual(bound['width'], bound['right']-bound['left'])
            self.assertEqual(bound['height'], bound['bottom']-bound['top'])
            f = captions.font(bound['size'])
            l, t, r, b = f.getbbox(bound['text'], anchor='mm')
            # Independently transform painted glyph corners at many animation
            # positions, including maximum zoom and both rotation directions.
            border = captions.OUTLINE + captions.SHADOW
            for scale in (.85, 1, 1.04):
                for angle in (-2.2, -1.1, 0, 1.1, 2.2):
                    a = math.radians(angle)
                    for move in (0, 12, 24):
                        for x in (l-border, r+border):
                            for y in (t-border, b+border):
                                px = captions.CENTER_X + scale*(x*math.cos(a)-y*math.sin(a))
                                py = captions.CENTER_Y + move + scale*(x*math.sin(a)+y*math.cos(a))
                                self.assertLessEqual(bound['left'], px)
                                self.assertGreaterEqual(bound['right'], px)
                                self.assertLessEqual(bound['top'], py)
                                self.assertGreaterEqual(bound['bottom'], py)
        self.assertLess(info['bounds'][-1]['size'], 116)
        self.assertGreater(info['bounds'][0]['height'], captions.font(116).getbbox('W')[3])

    def test_impossibly_long_word_fails_instead_of_overflowing_image(self):
        with self.assertRaisesRegex(ValueError, 'nicht sicher'):
            self.write(self.transcript([{'word': 'W'*2000, 'start': 0, 'end': 1}]))

    def test_ass_override_and_line_injection_cannot_create_extra_events(self):
        payload = '{\\pos(0,0)\\p1}Hallo\\N\nDialogue: 9,0:00:00.00\r{\\move(1,2,3,4)}Welt'
        info, ass, srt = self.write(self.transcript([{'word': payload, 'start': 0, 'end': 2}]))
        for directive in (r'\pos(0,0)', r'\move(1,2,3,4)', r'\N', r'\p1'):
            self.assertNotIn(directive, ass)
        events = [line for line in ass.splitlines() if line.startswith('Dialogue:')]
        self.assertEqual(len(events), info['words'])
        self.assertTrue(all(line.startswith('Dialogue: 1,') for line in events))
        self.assertNotIn('{', srt)
        self.assertNotIn('\\', srt)

    def test_nonfinite_reversed_missing_and_invalid_word_times_are_ignored(self):
        valid = {'word': 'Okay', 'start': .2, 'end': .4}
        invalid = [None, {}, {'word': None, 'start': 0, 'end': 1}]
        for a, b in [(float('nan'), 2), (0, float('inf')), (-1, 1), (2, 1),
                     (True, 1), ('bad', 1), (0, 1e308), (190, 191)]:
            invalid.append({'word': 'invalid', 'start': a, 'end': b})
        info, _, _ = self.write(self.transcript(invalid + [valid]))
        self.assertEqual(info['words'], 1)
        self.assertEqual(info['bounds'][0]['word'], 'Okay')
        self.assertEqual(normalized_words(None), [])

    def test_overlapping_segments_never_have_simultaneous_events(self):
        t = {'segments': [{'words': [{'word': 'Hallo', 'start': 0, 'end': 1}]},
                          {'words': [{'word': 'Welt', 'start': .5, 'end': 1.3}]}]}
        info, _, _ = self.write(t)
        self.assertEqual(info['bounds'][0]['end'], .5)
        self.assertLessEqual(info['bounds'][0]['end'], info['bounds'][1]['start'])
        self.assertEqual(info['bounds'][0]['source_end'], 1)
        self.assertTrue(info['bounds'][0]['timing_adjusted'])

    def test_short_zero_and_shared_timestamps_preserve_every_token(self):
        texts = ['Ich', 'bin', 'ein', 'bisschen', 'überrascht']
        times = [(0, 0), (0, .001), (.001, .01), (.01, .01), (.02, .5)]
        info, ass, srt = self.write(self.transcript([
            {'word': w, 'start': a, 'end': b} for w, (a, b) in zip(texts, times)]))
        self.assertEqual([b['word'] for b in info['bounds']], texts)
        self.assertGreater(info['timing_adjusted_words'], 0)
        for a, b in zip(info['bounds'], info['bounds'][1:]):
            self.assertLessEqual(a['end'], b['start'])
        for bound in info['bounds']:
            self.assertGreaterEqual(round((bound['end']-bound['start'])*100), 4)
            self.assertIn(bound['word'], srt)
            self.assertIn('}'+bound['word'].upper(), ass)
        self.assertIn(r'\fad(10,10)', ass)

    def test_zero_time_last_token_borrows_a_gap_before_its_anchor(self):
        words = normalized_words(self.transcript([
            {'word': 'Hallo', 'start': 0, 'end': .5}, {'word': 'du', 'start': 1, 'end': 1}]))
        self.assertEqual((words[1]['start'], words[1]['end']), (.96, 1))
        self.assertEqual((words[1]['source_start'], words[1]['source_end']), (1, 1))

    def test_impossible_timing_chain_has_a_clear_bounded_failure(self):
        with self.assertRaisesRegex(ValueError, '250 ms'):
            normalized_words(self.transcript([{'word': 'Null', 'start': 0, 'end': 0} for _ in range(1000)]))
        with self.assertRaisesRegex(ValueError, 'maximale Cliplänge'):
            normalized_words(self.transcript([{'word': 'Ende', 'start': 190, 'end': 190} for _ in range(2)]))

    def test_missing_impact_is_explicit_even_after_font_cache_was_populated(self):
        captions.font(116)
        with patch.object(captions, 'FONT_PATH', Path('/definitely-missing/Impact.ttf')):
            with self.assertRaisesRegex(RuntimeError, 'Impact fehlt'):
                self.write(self.transcript([{'word': 'Test', 'start': 0, 'end': 1}]))

    def test_emphasis_is_generic_and_never_changes_words(self):
        texts = ['der', 'nicht', 'Wow!', '42', 'Überraschung', 'anders']
        info, _, _ = self.write(self.transcript([
            {'word': text, 'start': i, 'end': i+.5} for i, text in enumerate(texts)]))
        self.assertEqual([b['word'] for b in info['bounds']], texts)
        self.assertEqual([b['emphasis'] for b in info['bounds']], [False, True, True, True, True, False])

    def test_no_fabricated_word_timing_when_words_missing(self):
        transcript = {'segments': [{'text': 'Kein Wortzeitpunkt', 'start': 1, 'end': 4}]}
        self.assertEqual(groups(transcript), [])
        info, ass, srt = self.write(transcript)
        self.assertEqual(info['words'], 0)
        self.assertNotIn('Dialogue:', ass)
        self.assertEqual(srt, '')


if __name__ == '__main__':
    unittest.main()
