"""Annotated-text batch imports: parsing, alignment, preview and atomic undo."""

import re
import unittest

from editor_buffer import EditorBuffer
from phonetic_import import parse_annotated_phonetics, match_draft_phonetics
from tests import test_manual_phonetic as manual_tests


POEM = r'''東(tuŋ˦˨)風(fuŋ˦˨)夜(ja˨˦)放(fɑŋ˧˦)花(xwa˦˨)千(tsʰjɛn˦˨)樹(ʐɥu˨˦)，更(kiˤŋ˧˦)吹(tʂʰyj˦˨)落(lɑk˦)、星(siŋ˦˨)如(ɻjɯ˨˩)雨(ɰɥu˥)。寶(pɑw˥)馬(ma˥)雕(tjɛw˦˨)車(tʂʰja˦˨)香(xjɑŋ˦˨)滿(mwɑn˥)路(lu˨˦)，鳳(vuŋ˨˦)簫(sjɛw˦˨)聲(ʂiŋ˦˨)動(duŋ˨˦)，玉(ŋywk˦)壺(ɣu˨˩)光(kwɑŋ˦˨)轉(tɻɥɛn˧˦)。一(ʔʲit˦)夜(ja˨˦)魚(ŋjɯ˨˩)龍(lywŋ˨˩)舞(ʋu˥)。\
蛾(ŋʌ˨˩)兒(ɻjɨ˨˩)雪(sɥɛt˦)柳(liw˥)黃(ɣwɑŋ˨˩)金(kim˦˨)縷(lɥu˥)。笑(sjɛw˧˦)語(ŋjɯ˥)盈(jiŋ˨˩)盈(jiŋ˨˩)暗(ʔɑm˧˦)香(xjɑŋ˦˨)去(kʰjɯ˧˦)。衆(tʂiwŋ˧˦)裏(li˥)尋(zim˨˩)它(tʰʌ˦˨)千(tsʰjɛn˦˨)百(piˤk˦)度(du˨˦)。驀(miˤk˦)然(ɻjɛn˨˩)迴(ɣuj˨˩)首(ʂiw˥)，那(nʌ˥)人(ɻin˨˩)却(kʰjɑk˦)在(dzaj˨˦)，燈(tɨjŋ˦˨)火(xwʌ˥)闌(lan˨˩)珊(san˦˨)處(tʂʰjɯ˧˦)。'''


LEGACY_POEM = r'''東(tuŋ¹)風(fuŋ¹)夜(jɛ⁴)放(faŋ³)花(xwa¹)千(tsʰjɛn¹)樹(ʂju⁴)，更(kiŋ¹)吹(tʂʰuj¹)落(law⁴ʼ\
lɔ⁴ʼ)、星(siŋ¹)如(ɻju²)雨(ju³)。寶(pwaw³)馬(ma³)雕(tjɛw¹)車(kju¹)香(xjaŋ¹)滿(mɔn³)路(lu⁴)，鳳(fuŋ⁴)簫(sjɛw¹)聲(ʂiŋ¹)動(tuŋ⁴)，玉(ju⁴ʼ)壺(xu²)光(kwaŋ¹)轉(tʂɥɛn³)。一(i³ʼ\
i⁴ʼ)夜(jɛ⁴)魚(ju²)龍(ljuŋ²)舞(ʋu³)。\
蛾(ʌ²)兒(ɻɨ²)雪(sɥɛ³ʼ)柳(liw³)黃(xwaŋ²)金(kim¹)縷(lju³)。笑(sjɛw⁴)語(ju³)盈(iŋ²)盈(iŋ²)暗(am⁴)香(xjaŋ¹)去(kʰju³)。衆(tʂuŋ¹)裏(li³)尋(sim²)它(tʰa¹\
tʰɔ¹)千(tsʰjɛn¹)百(pɛj³ʼ)度(tu⁴)。驀(mɛj⁴ʼ)然(ɻjɛn²)迴(xuj²)首(ʂiw³)，那(nɔ²)人(ɻin²)却(kʰjaw³ʼ\
kʰjɔ³ʼ)在(tsaj⁴)，燈(tɨŋ¹)火(xwɔ³)闌(lan²)珊(san¹)處(tʂʰju³)。'''


class AnnotationParserTests(unittest.TestCase):
    def test_poem_preserves_tone_letters_and_all_single_candidates(self):
        items = parse_annotated_phonetics(POEM)
        self.assertEqual(len(items), 67)
        self.assertTrue(all(len(item['candidates']) == 1 for item in items))
        readings = {item['char']: item['candidates'][0] for item in items}
        for char, phonetic in {'東': 'tuŋ˦˨', '雨': 'ɰɥu˥', '兒': 'ɻjɨ˨˩',
                               '一': 'ʔʲit˦', '燈': 'tɨjŋ˦˨', '車': 'tʂʰja˦˨'}.items():
            self.assertEqual(readings[char], phonetic)
        self.assertEqual([i['char'] for i in items].count('盈'), 2)

    def test_legacy_superscripts_apostrophes_and_all_four_alternatives(self):
        items = parse_annotated_phonetics(LEGACY_POEM)
        alternatives = {item['char']: item['candidates'] for item in items
                        if len(item['candidates']) > 1}
        self.assertEqual(alternatives, {
            '落': ['law⁴ʼ', 'lɔ⁴ʼ'], '一': ['i³ʼ', 'i⁴ʼ'],
            '它': ['tʰa¹', 'tʰɔ¹'], '却': ['kʰjaw³ʼ', 'kʰjɔ³ʼ']})
        self.assertEqual(items[0]['candidates'], ['tuŋ¹'])
        self.assertEqual([i['char'] for i in items].count('盈'), 2)

    def test_fullwidth_parentheses_and_control_lines(self):
        result = parse_annotated_phonetics('[Verse 1]\n甲（ti[ŋ]）乙(lə́n / lən)')
        self.assertEqual(result[0]['candidates'], ['ti[ŋ]'])
        self.assertEqual(result[1]['candidates'], ['lə́n', 'lən'])

    def test_malformed_input_is_not_silently_ignored(self):
        for text in ('', '甲', '甲()', '甲(ti', '甲(ti)乙', '甲(ti)foo',
                     '甲(乙)', '甲(a\x00b)', '[未闭合', '甲(' + 'a' * 129 + ')'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_annotated_phonetics(text)

    def test_alignment_ignores_only_punctuation_spacing_and_bracket_contents(self):
        rows = [list('[甲]甲，'), list('乙！甲')]
        result = match_draft_phonetics('甲(ti)乙(lə)甲(tu)', rows)
        self.assertEqual([(i['line'], i['column']) for i in result], [(0, 3), (1, 0), (1, 2)])
        self.assertEqual([i['candidates'] for i in result], [['ti'], ['lə'], ['tu']])
        for text in ('甲(ti)甲(lə)乙(tu)', '甲(ti)', '甲(ti)乙(lə)甲(tu)甲(ta)'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                match_draft_phonetics(text, rows)


class BatchManualPhoneticTests(unittest.TestCase):
    setUp = manual_tests.ManualPhoneticTests.setUp
    save = manual_tests.ManualPhoneticTests.save

    def test_preview_does_not_edit_and_apply_is_one_undo_step(self):
        text = '甲(ti˦˨)甲(tu˨˩)乙(lə˥)'
        preview = self.api.preview_manual_phonetics(text)
        self.assertEqual(self.saved, [])
        self.assertEqual(self.api.buf.undo_stack, [])
        self.assertEqual(preview['items'][0]['before'], 'tuʔ')
        result = self.api.apply_manual_phonetics(text, preview['token'], ['ti˦˨', 'tu˨˩', 'lə˥'])
        self.assertEqual(result['count'], 3)
        self.assertEqual(len(self.api.buf.undo_stack), 1)
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(self.api.export_text('raw'), '甲甲乙')
        self.assertEqual(self.api.export_text('phon'), 'ti˦˨ tu˨˩ lə˥')
        self.assertEqual(self.api.export_text('suno'), 'ti˦˨ tu˨˩ lə˥')
        self.assertEqual(self.api.mapping['甲'][0]['phonetic'], 'tuk')
        undo = self.api.editor_action('undo')
        self.assertTrue(all(not c['manual_phonetic'] for c in undo['lines'][0]))
        redo = self.api.editor_action('redo')
        self.assertEqual(redo['lines'][0][1]['effective_phonetic'], 'tu˨˩')
        image = self.api.get_image_export_data()['lines'][0]['cells']
        self.assertEqual([c['phonetic'] for c in image], ['ti˦˨', 'tu˨˩', 'lə˥'])

    def test_choices_are_required_and_can_be_skipped(self):
        text = '甲(ti/tu)甲(ta)乙(lə)'
        preview = self.api.preview_manual_phonetics(text)
        for choices in (['', 'ta', 'lə'], ['bad', 'ta', 'lə'], ['ti']):
            with self.subTest(choices=choices), self.assertRaises(ValueError):
                self.api.apply_manual_phonetics(text, preview['token'], choices)
        self.assertEqual(self.api.buf.undo_stack, [])
        result = self.api.apply_manual_phonetics(text, preview['token'], [None, 'ta', 'lə'])
        self.assertEqual(result['count'], 2)
        self.assertEqual(result['editor']['lines'][0][0]['manual_phonetic'], '')

    def test_stale_preview_rejects_changes_even_at_identical_characters(self):
        text = '甲(ti)甲(tu)乙(lə)'
        preview = self.api.preview_manual_phonetics(text)
        self.api.set_manual_phonetic(0, 1, 'new')
        with self.assertRaisesRegex(ValueError, '重新预览'):
            self.api.apply_manual_phonetics(text, preview['token'], ['ti', 'tu', 'lə'])
        self.assertEqual(self.api.get_editor()['lines'][0][1]['manual_phonetic'], 'new')
        self.assertEqual(len(self.api.buf.undo_stack), 1)

    def test_draft_switch_and_wrong_text_cannot_reuse_preview(self):
        text = '甲(ti)甲(tu)乙(lə)'
        preview = self.api.preview_manual_phonetics(text)
        self.api.current_draft = 'other.json'
        with self.assertRaisesRegex(ValueError, '重新预览'):
            self.api.apply_manual_phonetics(text, preview['token'], ['ti', 'tu', 'lə'])
        self.assertEqual(self.api.buf.undo_stack, [])

    def test_full_poem_import_with_reflowed_original_text(self):
        raw = re.sub(r'\([^)]*\)', '', POEM).replace('\\', '').replace('\n', '')
        raw = '[副歌]\n' + '\n'.join(raw[i:i + 18] for i in range(0, len(raw), 18))
        self.api.buf = EditorBuffer(self.api.mapping)
        self.api.buf.insert_chars_raw(raw)
        preview = self.api.preview_manual_phonetics(POEM)
        self.assertEqual(preview['multiple'], 0)
        choices = [item['candidates'][0] for item in preview['items']]
        result = self.api.apply_manual_phonetics(POEM, preview['token'], choices)
        self.assertEqual(result['count'], len(choices))
        self.assertEqual(self.api.export_text('raw'), raw)
        self.assertEqual(self.api.buf.cell_info[0][1].get('manual_phonetic'), None)

    def test_noop_does_not_add_history(self):
        text = '甲(ti)甲(tu)乙(lə)'
        p = self.api.preview_manual_phonetics(text)
        self.api.apply_manual_phonetics(text, p['token'], ['ti', 'tu', 'lə'])
        p = self.api.preview_manual_phonetics(text)
        self.assertEqual(self.api.apply_manual_phonetics(text, p['token'], ['ti', 'tu', 'lə'])['count'], 0)
        self.assertEqual(len(self.api.buf.undo_stack), 1)

    def test_new_poem_batch_import_and_real_northern_song_export(self):
        from tests.phonology_fixture import make_ipa_scheme
        self.scheme = make_ipa_scheme()
        raw = re.sub(r'\([^)]*\)', '', POEM).replace('\\', '')
        self.api.buf = EditorBuffer(self.api.mapping)
        self.api.buf.insert_chars_raw(raw)
        preview = self.api.preview_manual_phonetics(POEM)
        choices = [item['candidates'][0] for item in preview['items']]
        self.api.apply_manual_phonetics(POEM, preview['token'], choices)
        self.assertEqual(self.api.export_text('raw'), raw)
        self.assertIn('tuŋ˦˨ fuŋ˦˨', self.api.export_text('phon'))
        suno = self.api.export_text('suno')
        self.assertTrue(suno.startswith('дუง fუง'))
        for fragment in ('лاก', "'ءйიд", 'ɰüუ', 'дừйง'):
            self.assertIn(fragment, suno)
        self.assertFalse(any(char in '˥˦˧˨˩' for char in suno))
        image_cells = self.api.get_image_export_data()['lines'][0]['cells']
        self.assertEqual(image_cells[0]['phonetic'], 'tuŋ˦˨')


if __name__ == '__main__':
    unittest.main()
