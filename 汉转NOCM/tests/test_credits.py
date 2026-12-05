"""Credit links open externally on both hosts without widening URL access."""
import unittest
from pathlib import Path
from unittest.mock import patch

from web_api import WebApi


class CreditTests(unittest.TestCase):
    def test_bilibili_tester_link_opens_externally(self):
        api = WebApi.__new__(WebApi)
        with patch('webbrowser.open') as opened:
            self.assertTrue(api.open_source_url('https://b23.tv/NT5725B')['ok'])
            opened.assert_called_once_with('https://b23.tv/NT5725B')
            with self.assertRaises(ValueError):
                api.open_source_url('https://b23.tv/untrusted')
            self.assertEqual(opened.call_count, 1)

    def test_credit_and_android_allowlist_include_exact_link(self):
        root = Path(__file__).resolve().parents[1]
        self.assertIn('href="https://b23.tv/NT5725B" data-external-url>Bilibili-@I_H_S_</a>',
                      (root / 'web/app.js').read_text(encoding='utf-8'))
        android = root / 'android/app/src/main/java/com/runwill/hantonom/MainActivity.kt'
        self.assertIn('"https://b23.tv/NT5725B",', android.read_text(encoding='utf-8'))
