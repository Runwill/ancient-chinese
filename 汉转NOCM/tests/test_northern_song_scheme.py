"""Regression tests for the copied Northern Song phonology scheme."""

import copy
import unittest

from nocm_phonology import parse_syllable
from nocm_transcriber import NocmTranscriber, validate_scheme
from tests.phonology_fixture import make_ipa_scheme


class NorthernSongSchemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scheme = make_ipa_scheme()

    def test_scheme_is_a_copy_with_formal_component_maps(self):
        self.assertEqual(self.scheme['id'], 'ipa_test')
        self.assertEqual(self.scheme['name'], 'IPA 测试')
        self.assertEqual(validate_scheme(self.scheme), [])
        for section, keys in {
                'onset': ('f', 'v', 'z', 'ʐ', 'ɻ', 'ɣ', 'ʋ', 'tʂh'),
                'glide': ('ɥ', 'ʲ'),
                'nucleus': ('ɨ', 'y', 'ɛ', 'ʌ'),
                'coda': ('wŋ', 'jŋ'),
                'tone': ('̀', '́', '̌'),
        }.items():
            for key in keys:
                self.assertIn(key, self.scheme['maps'][section])
                self.assertIn(key, self.scheme['parse_order'][section])
        for key in ('N', 'ᵯ', 'ɲ', 'ɫ', 'tɕh', 'tɕ', 'ɕ', 'dʑ', 'qh', 'qw', 'q', 'ɢ'):
            self.assertIn(key, self.scheme['maps']['residual'])
            self.assertNotIn(key, self.scheme['maps']['onset'])
        for key in ('tʂ', 'ʂ', 'x'):
            self.assertIn(key, self.scheme['maps']['onset'])
            self.assertNotIn(key, self.scheme['maps']['residual'])
        for key in ('ɑ', 'ɨ'):
            self.assertIn(key, self.scheme['maps']['nucleus'])
            self.assertNotIn(key, self.scheme['maps']['residual'])

    def test_ipa_components_and_multi_symbol_coda_are_parsed(self):
        for token in ('ɻjɨ̀', 'tʂʰỳj', 'ʐɥǔ', 'ŋʌ̀', 'lỳwŋ', 'kìˤŋ'):
            with self.subTest(token=token):
                parsed = parse_syllable(token, self.scheme)
                self.assertEqual(parsed.residual, '')
        parsed = parse_syllable('ɻjɨ̀', self.scheme)
        self.assertEqual((parsed.onset, parsed.glide, parsed.nucleus, parsed.tone),
                         ('ɻ', 'j', 'ɨ', '̀'))
        parsed = parse_syllable('lỳwŋ', self.scheme)
        self.assertEqual(parsed.coda, 'wŋ')

    def test_combining_tone_is_emitted_after_the_nucleus(self):
        scheme = copy.deepcopy(self.scheme)
        scheme['maps']['tone']['̀'] = '̀'
        parsed = parse_syllable('ɻjɨ̀', scheme)
        output = NocmTranscriber(scheme).convert_token('ɻjɨ̀', parsed)
        self.assertIn('ừ̀', output)

    def test_new_poem_parses_all_segments_before_ignored_pitch(self):
        from tests.test_phonetic_import import POEM
        from phonetic_import import parse_annotated_phonetics
        transcriber = NocmTranscriber(self.scheme)
        for item in parse_annotated_phonetics(POEM):
            token = item['candidates'][0]
            with self.subTest(char=item['char'], token=token):
                parsed = parse_syllable(token, self.scheme)
                self.assertEqual(parsed.residual, '')
                self.assertNotEqual(parsed.nucleus, '')
                self.assertNotEqual(parsed.tone_contour, '')
                self.assertFalse(any(c in '˥˦˧˨˩' for c in transcriber.convert_token(token)))
        self.assertEqual(transcriber.convert_token('tuŋ˦˨'), 'дუง')
        self.assertEqual(transcriber.convert_token('lɑk˦'), 'лاก')
        self.assertEqual(transcriber.convert_token('ʔʲit˦'), "'ءйიд")
        self.assertEqual(transcriber.convert_token('tɨjŋ˦˨'), 'дừйง')
        self.assertEqual(transcriber.convert_token('ɰɥu˥'), 'ɰüუ')

    def test_pitch_mapping_is_independent_from_stop_ending(self):
        scheme = copy.deepcopy(self.scheme)
        scheme['maps']['tone']['˦'] = '<pitch>'
        scheme['maps']['tone']['k'] = '<stop>'
        parsed = parse_syllable('lɑk˦', scheme)
        self.assertEqual((parsed.nucleus, parsed.tone, parsed.tone_contour), ('ɑ', 'k', '˦'))
        self.assertEqual(NocmTranscriber(scheme).convert_token('lɑk˦'), 'лا<stop><pitch>')

    def test_pitch_mapping_respects_manual_order_and_combined_keys(self):
        scheme = copy.deepcopy(self.scheme)
        scheme['maps']['tone']['k˦'] = '<combined>'
        scheme['parse_order']['tone'].insert(0, 'k˦')
        parsed = parse_syllable('lɑk˦', scheme)
        self.assertEqual((parsed.tone, parsed.tone_contour), ('k˦', ''))
        self.assertEqual(NocmTranscriber(scheme).convert_token('lɑk˦'), 'лا<combined>')
        scheme['parse_order']['tone'].remove('˦')
        scheme['parse_order']['tone'].insert(0, '˦')
        self.assertNotEqual(parse_syllable('tuŋ˨˦', scheme).residual, '')

    def test_unconfigured_pitch_is_not_silently_removed(self):
        scheme = copy.deepcopy(self.scheme)
        scheme['maps']['tone'] = {'k': 'K'}
        parsed = parse_syllable('tuŋ˦˨', scheme)
        self.assertEqual(parsed.tone_contour, '')
        self.assertIn('˦˨', parsed.residual)

    def test_entire_supplied_poem_has_no_unparsed_segments(self):
        tokens = '''tùŋ fùŋ jǎ fɑ́ŋ xwà tsʰjɛ̀n ʐɥǔ kìˤŋ tʂʰỳj lɑk
            sìŋ ɻjɯ̀ wɥú pɑ́w má tjɛ̀w kjɯ̀ xjɑ̀ŋ mwɑ́n lǔ vǔŋ sjɛ̀w ʂìŋ
            dǔŋ ŋywk ɣù kwɑ̀ŋ tɻɥɛ́n ʔʲit jǎ ŋjɯ̀ lỳwŋ ʋú ŋʌ̀ ɻjɨ̀
            sɥɛt líw ɣwɑ̀ŋ kìm lɥú sjɛ̌w ŋjɯ́ ìŋ ìŋ ʔɑ̌m xjɑ̀ŋ kʰjɯ́
            tʂìwŋ lí zìm tʰʌ̀ tsʰjɛ̀n piˤk dǔ miˤk ɻjɛ̀n ɣùj ʂíw
            nʌ̀ ɻìn kʰjɑk dzǎj tɨ̀jŋ xwʌ́ làn sàn tʂʰjɯ́'''.split()
        for token in tokens:
            with self.subTest(token=token):
                parsed = parse_syllable(token, self.scheme)
                self.assertEqual(parsed.residual, '')
                self.assertNotEqual(parsed.nucleus, '')
        self.assertEqual(parse_syllable('tɨ̀jŋ', self.scheme).coda, 'jŋ')
        self.assertEqual(parse_syllable('ŋywk', self.scheme).tone, 'k')

    def test_precomposed_and_combining_vowels_agree(self):
        for accented, combining in [('já', 'já'), ('jǎ', 'jǎ'), ('tùŋ', 'tùŋ')]:
            with self.subTest(accented=accented):
                left, right = (parse_syllable(token, self.scheme)
                               for token in (accented, combining))
                self.assertEqual((left.onset, left.nucleus, left.coda, left.tone),
                                 (right.onset, right.nucleus, right.coda, right.tone))
        self.assertEqual(parse_syllable('ẘa', self.scheme).onset, 'ẘ')

    def test_mapping_order_remains_manual(self):
        scheme = copy.deepcopy(self.scheme)
        self.assertEqual(parse_syllable('tʂha', scheme).onset, 'tʂh')
        order = scheme['parse_order']['onset']
        order.remove('t')
        order.insert(0, 't')
        self.assertEqual(parse_syllable('tʂha', scheme).onset, 't')
        scheme['parse_order']['coda'] = ['ŋ', 'wŋ', 'jŋ', 'w', 'j']
        self.assertEqual(parse_syllable('lywŋ', scheme).coda, 'ŋ')

    def test_voiced_aspirated_retroflex_affricate_is_one_onset(self):
        for token in ('dʐʰja˨˦', 'dʐhja˨˦'):
            with self.subTest(token=token):
                parsed = parse_syllable(token, self.scheme)
                self.assertEqual((parsed.onset, parsed.glide, parsed.nucleus,
                                  parsed.residual, parsed.tone_contour),
                                 ('dʐh', 'j', 'a', '', '˨˦'))
                self.assertTrue(NocmTranscriber(self.scheme).convert_token(token).startswith('džh'))
        scheme = copy.deepcopy(self.scheme)
        scheme['parse_order']['onset'].remove('d')
        scheme['parse_order']['onset'].insert(0, 'd')
        self.assertEqual(parse_syllable('dʐʰja˨˦', scheme).onset, 'd')

    def test_unconfigured_tone_marks_do_not_change_legacy_parsing(self):
        scheme = {'maps': {'onset': {'t': 'T'}, 'nucleus': {'u': 'U'},
                           'coda': {'ŋ': 'N'}, 'tone': {'k': 'K'}}}
        parsed = parse_syllable('tùŋ', scheme)
        self.assertEqual(parsed.tone, '')
        self.assertEqual(parsed.residual, 'ù')

    def test_aspirated_d_retroflex_approximant_is_one_onset(self):
        for token in ('dɻʰja˨˦', 'dɻhja˨˦'):
            with self.subTest(token=token):
                parsed = parse_syllable(token, self.scheme)
                self.assertEqual((parsed.onset, parsed.glide, parsed.nucleus,
                                  parsed.residual, parsed.tone_contour),
                                 ('dɻh', 'j', 'a', '', '˨˦'))
                self.assertTrue(NocmTranscriber(self.scheme).convert_token(token).startswith('drh'))
        scheme = copy.deepcopy(self.scheme)
        scheme['parse_order']['onset'].remove('d')
        scheme['parse_order']['onset'].insert(0, 'd')
        self.assertEqual(parse_syllable('dɻʰja˨˦', scheme).onset, 'd')


if __name__ == '__main__':
    unittest.main()
