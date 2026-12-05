"""Portable document round trips use temporary directories, never user drafts."""
import copy
import json
import os
import tempfile
import sys
from types import SimpleNamespace
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import draft_exchange
import draft_io
import web_api


class DraftExchangeTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = self.stack.enter_context(tempfile.TemporaryDirectory())
        for key, value in {
                'DRAFTS_DIR': self.root,
                '_DRAFTS_ORDER_FILE': os.path.join(self.root, '_order.json'),
                '_DRAFTS_RECENT_FILE': os.path.join(self.root, '_recent.json'),
                '_DRAFT_HISTORY_DIR': os.path.join(self.root, '_history')}.items():
            self.stack.enter_context(patch.object(draft_io, key, value))
        for name, value in {
                '_load_ui_preferences': {}, '_set_ui_state_value': None,
                'get_current_data_revision': '2026-12-06 00:00:00',
                'get_reading_change_events': {}, 'load_preferred_scheme_id': None,
                'list_schemes': [], 'get_groups': [], 'get_theme': 'light'}.items():
            self.stack.enter_context(patch.object(web_api, name, return_value=value))
        self.api = web_api.WebApi({'甲': [{'phonetic': 'tuk'}, {'phonetic': 'tu'}]})
        self.api.buf.insert_chars_raw('[Verse]\n甲\t甲')
        self.api.buf.cell_info[1][0].update(manual_phonetic='dɻʰja˨˦', manual_hl=True)
        self.api.buf.cell_info[1][2].update(selected='manual', phonetic='tu')
        self.api._changed()
        self.source = self.api.current_draft
        draft_io.set_draft_dialect_options(self.source, {'dialect_xitu': True}, 'masters')
        self.api.dialect_options = {'dialect_xitu': True}
        self.api.dialect_options_mode = 'masters'

    def export(self, author='原作者'):
        return self.api.export_draft_file(self.source, author)['content']

    def test_roundtrip_retains_content_and_author_without_overwriting_source(self):
        before = Path(self.root, self.source).read_bytes()
        payload = self.export()
        result = self.api.import_draft_file(payload)
        imported = self.api.current_draft
        self.assertNotEqual(imported, self.source)
        self.assertEqual(Path(self.root, self.source).read_bytes(), before)
        self.assertEqual(self.api.buf.copy_raw(), '[Verse]\n甲\t甲')
        self.assertEqual(self.api.buf.cell_info[1][0]['manual_phonetic'], 'dɻʰja˨˦')
        self.assertTrue(self.api.buf.cell_info[1][0]['manual_hl'])
        self.assertEqual(self.api.buf.cell_info[1][2]['selected'], 'manual')
        self.assertEqual((self.api.dialect_options_mode, self.api.dialect_options),
                         ('masters', {'dialect_xitu': True}))
        self.assertEqual(next(d for d in result['drafts'] if d['filename'] == imported)['source_author'], '原作者')
        self.assertEqual(draft_io.load_draft_data(imported)['source_author'], '原作者')
        self.assertTrue(any(d['filename'] == imported and d['source_author'] == '原作者'
                            for d in result['recent_drafts']))
        self.assertEqual(self.api.buf.undo_stack, [])

    def test_author_survives_edits_rename_history_and_reexport(self):
        self.api.import_draft_file(self.export())
        imported = self.api.current_draft
        self.api.set_manual_phonetic(1, 0, 'new')
        self.api.rename_draft(imported, '新名称')
        self.api.set_draft_completed(imported, True)
        self.api.save_current()
        data = draft_io.load_draft_data(imported)
        self.assertEqual(data['source_author'], '原作者')
        self.assertTrue(data['manually_completed'])
        self.assertIn(imported, draft_io.search_drafts('原作者'))
        exported = self.api.export_draft_file(imported, data['source_author'])
        self.assertEqual(json.loads(exported['content'])['author'], '原作者')

    def test_multiple_imports_always_get_new_local_identities(self):
        payload = self.export()
        names = []
        for _ in range(2):
            self.api.import_draft_file(payload)
            names.append(self.api.current_draft)
        self.assertEqual(len(set([self.source, *names])), 3)

    def test_unsigned_export_and_explicit_file_save(self):
        payload = self.export('')
        self.assertEqual(draft_exchange.parse_exchange(payload)['source_author'], '')
        target = os.path.join(self.root, '分享')
        saved = self.api.export_draft_file(self.source, '署名', target)
        self.assertEqual(saved['path'], target + '.pboc.json')
        self.assertEqual(draft_exchange.parse_exchange(Path(saved['path']).read_text(encoding='utf-8'))['source_author'], '署名')

    def test_import_rejects_invalid_data_before_mutating_anything(self):
        original = json.loads(self.export())
        malformed = ['not json', '{}', json.dumps({'format': 'other'}), '[' * 2000]
        for update in ({'version': 99}, {'author': 'a' * 81}, {'author': 'a\u202eb'},
                       {'document': {'buffer': []}}, {'document': {'schema_version': 999}}):
            item = copy.deepcopy(original); item.update(update)
            malformed.append(json.dumps(item))
        item = copy.deepcopy(original); item['document']['cell_info'][1].pop()
        malformed.append(json.dumps(item))
        before = set(os.listdir(self.root))
        for payload in malformed:
            with self.subTest(payload=payload[:50]), self.assertRaises(ValueError):
                self.api.import_draft_file(payload)
            self.assertEqual(self.api.current_draft, self.source)
            self.assertEqual(set(os.listdir(self.root)), before)

    def test_untrusted_identity_history_and_markup_never_become_local_paths(self):
        item = json.loads(self.export('<作者>'))
        item['filename'] = '../../victim.json'
        item['document']['filename'] = '../../victim.json'
        item['document']['history'] = ['secret']
        item['document']['source_author'] = '伪造字段'
        self.api.import_draft_file(json.dumps(item))
        self.assertRegex(self.api.current_draft, r'^imported_[0-9a-f]{32}\.json$')
        data = draft_io.load_draft_data(self.api.current_draft)
        self.assertNotIn('filename', data)
        self.assertNotIn('history', data)
        self.assertEqual(data['source_author'], '<作者>')

    def test_size_limit_applies_to_import_and_export(self):
        payload = self.export()
        with patch.object(draft_exchange, 'MAX_BYTES', 100):
            with self.assertRaises(ValueError): self.api.import_draft_file(payload)
            with self.assertRaises(ValueError): self.export()

    def test_export_current_buffer_includes_pending_manual_edit(self):
        self.api.buf.cell_info[1][0]['manual_phonetic'] = 'pending'
        package = json.loads(self.export())
        self.assertEqual(package['document']['cell_info'][1][0]['manual_phonetic'], 'pending')
        self.assertNotIn('source_author', package['document'])

    def test_native_export_cancel_and_save(self):
        window = SimpleNamespace(create_file_dialog=lambda *a, **k: None)
        with patch.object(web_api, '_APP_WINDOW', window), patch.dict(
                sys.modules, {'webview': SimpleNamespace(SAVE_DIALOG=1)}):
            self.assertTrue(self.api.export_draft_file(self.source, '作者')['cancelled'])
            path = os.path.join(self.root, 'native.pboc.json')
            window.create_file_dialog = lambda *a, **k: [path]
            result = self.api.export_draft_file(self.source, '作者')
            self.assertEqual(result['path'], path)
            self.assertEqual(json.loads(Path(path).read_text(encoding='utf-8'))['author'], '作者')


if __name__ == '__main__':
    unittest.main()
