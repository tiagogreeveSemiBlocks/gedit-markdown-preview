"""Tests for the WebKit preview widget (file access for local images)."""

import importlib
import unittest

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

    def test_file_uri_quotes_spaces_once(self):
        self.assertEqual(preview_mod.file_uri("/tmp/my dir"),
                         "file:///tmp/my%20dir")


if __name__ == "__main__":
    unittest.main()
