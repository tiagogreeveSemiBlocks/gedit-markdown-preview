"""Tests for the WebKit preview widget (file access for local images)."""

import importlib
import tempfile
import unittest
from pathlib import Path

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from gi_stub import add_webkit

add_webkit()

import markdown_preview.preview as preview_mod  # noqa: E402

preview_mod = importlib.reload(preview_mod)


class WebKitPreviewTest(unittest.TestCase):
    def test_webkit_widget_selected(self):
        preview, is_webkit = preview_mod.create_preview()
        self.assertTrue(is_webkit)
        self.assertTrue(hasattr(preview, "view"))

    def test_file_access_from_file_urls_enabled(self):
        preview, _ = preview_mod.create_preview()
        applied = preview.view.settings.applied
        self.assertTrue(applied.get("set_enable_file_access_from_file_urls"))
        self.assertTrue(applied.get("set_enable_universal_access_from_file_urls"))
        self.assertTrue(applied.get("set_enable_javascript"))

    def test_file_access_can_be_disabled(self):
        preview, _ = preview_mod.create_preview({"allow_file_access": False})
        applied = preview.view.settings.applied
        self.assertNotIn("set_enable_file_access_from_file_urls", applied)
        self.assertNotIn("set_enable_universal_access_from_file_urls", applied)
        self.assertTrue(applied.get("set_enable_javascript"))

    def test_show_html_loads_with_base_uri(self):
        preview, _ = preview_mod.create_preview()
        preview.show_html("<p>hi</p>", "file:///tmp/doc-dir")
        content, base_uri = preview.view.last_load
        self.assertIn("<p>hi</p>", content)
        self.assertEqual(base_uri, "file:///tmp/doc-dir")

    def test_show_html_loads_page_file_for_local_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            preview, _ = preview_mod.create_preview()
            preview.show_html("<p>local</p>", preview_mod.file_uri(tmp))
            content, target = preview.view.last_load
            self.assertIsNone(content)
            expected = Path(tmp) / preview_mod.PAGE_FILE_NAME
            self.assertEqual(target, preview_mod.file_uri(expected))
            self.assertIn("<p>local</p>",
                          expected.read_text(encoding="utf-8"))
            preview.cleanup()
            self.assertFalse(expected.exists())

    def test_load_html_fallback_when_file_access_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            preview, _ = preview_mod.create_preview(
                {"allow_file_access": False})
            preview.show_html("<p>safe</p>", preview_mod.file_uri(tmp))
            content, target = preview.view.last_load
            self.assertEqual(content, "<p>safe</p>")
            self.assertEqual(target, preview_mod.file_uri(tmp))
            self.assertFalse(
                (Path(tmp) / preview_mod.PAGE_FILE_NAME).exists())

    def test_file_uri_quotes_spaces_once(self):
        self.assertEqual(preview_mod.file_uri("/tmp/my dir"),
                         "file:///tmp/my%20dir")


if __name__ == "__main__":
    unittest.main()
