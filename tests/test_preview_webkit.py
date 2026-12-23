"""Tests for the WebKit preview widget (file access for local images)."""

import importlib
import os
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
        with tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as doc:
            old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = cache
            self.addCleanup(self._restore_cache_dir, old)
            preview, _ = preview_mod.create_preview()
            preview.show_html("<p>local</p>", preview_mod.file_uri(doc))
            content, target = preview.view.last_load
            self.assertIsNone(content)
            expected = Path(cache) / preview_mod.PAGE_FILE_NAME
            self.assertEqual(target, preview_mod.file_uri(expected))
            self.assertIn("<p>local</p>",
                          expected.read_text(encoding="utf-8"))
            preview.cleanup()
            self.assertFalse(expected.exists())

    def _restore_cache_dir(self, old):
        if old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CACHE_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = old

    def test_page_file_never_lands_in_the_document_directory(self):
        with tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as doc:
            old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = cache
            self.addCleanup(self._restore_cache_dir, old)
            preview, _ = preview_mod.create_preview()
            preview.show_html("<p>x</p>", preview_mod.file_uri(doc))
            self.assertFalse(
                (Path(doc) / preview_mod.PAGE_FILE_NAME).exists())
            self.assertTrue(
                (Path(cache) / preview_mod.PAGE_FILE_NAME).exists())

    def test_relative_refs_are_absolutized(self):
        with tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as doc:
            old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = cache
            self.addCleanup(self._restore_cache_dir, old)
            preview, _ = preview_mod.create_preview()
            html = ('<img src="diagrams/x.svg">'
                    '<a href="other.md">next</a>'
                    '<a href="#section">jump</a>'
                    '<img src="data:image/png;base64,AAA">'
                    '<a href="https://example.com">web</a>')
            preview.show_html(html, preview_mod.file_uri(doc))
            content, _target = preview.view.last_load
            page = Path(cache) / preview_mod.PAGE_FILE_NAME
            written = page.read_text(encoding="utf-8")
            self.assertIn('src="%s"'
                          % preview_mod.file_uri(Path(doc) / "diagrams/x.svg"),
                          written)
            self.assertIn('href="%s"'
                          % preview_mod.file_uri(Path(doc) / "other.md"),
                          written)
            self.assertIn('href="#section"', written)
            self.assertIn('src="data:image/png;base64,AAA"', written)
            self.assertIn('href="https://example.com"', written)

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

    def test_stale_page_file_in_document_directory_is_removed(self):
        with tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as doc:
            old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = cache
            self.addCleanup(self._restore_cache_dir, old)
            stale = Path(doc) / preview_mod.PAGE_FILE_NAME
            stale.write_text("<p>old render</p>", encoding="utf-8")
            preview, _ = preview_mod.create_preview()
            preview.show_html("<p>new</p>", preview_mod.file_uri(doc))
            self.assertFalse(stale.exists())
            self.assertTrue(
                (Path(cache) / preview_mod.PAGE_FILE_NAME).exists())


if __name__ == "__main__":
    unittest.main()

    def test_mathjax_placeholder_replaced_with_inline_script(self):
        from markdown_preview.renderers import (
            MATHJAX_PLACEHOLDER, render_page,
        )
        with tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as doc:
            old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = cache
            self.addCleanup(self._restore_cache_dir, old)
            mathml = ('<math xmlns="http://www.w3.org/1998/Math/MathML">'
                      '<mfrac><mi>a</mi><mi>b</mi></mfrac></math>')
            preview, _ = preview_mod.create_preview()
            preview.show_html(
                render_page("<p>" + mathml + "</p>", ""),
                preview_mod.file_uri(doc))
            written = (Path(cache) / preview_mod.PAGE_FILE_NAME).read_text(
                encoding="utf-8")
            self.assertNotIn(MATHJAX_PLACEHOLDER, written)
            self.assertIn("MathJax", written)
            self.assertNotIn("<script src=", written)
            self.assertNotIn("https://www.mathjax.org", written)

    def test_math_page_sends_mathjax_status_scripts(self):
        from markdown_preview.renderers import (
            MATHJAX_PLACEHOLDER, render_page,
        )
        with tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as doc:
            old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = cache
            self.addCleanup(self._restore_cache_dir, old)
            mathml = ('<math xmlns="http://www.w3.org/1998/Math/MathML">'
                      '<mfrac><mi>a</mi><mi>b</mi></mfrac></math>')
            preview, _ = preview_mod.create_preview()
            preview.show_html(
                render_page("<p>" + mathml + "</p>", ""),
                preview_mod.file_uri(doc))
            self.assertTrue(preview._has_math)
            preview._report_mathjax_status()
            joined = "\n".join(preview.view.scripts)
            self.assertIn("typesetPromise", joined)
            self.assertIn("mjx-container", joined)

    def test_page_without_math_skips_mathjax_status(self):
        with tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as doc:
            old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = cache
            self.addCleanup(self._restore_cache_dir, old)
            preview, _ = preview_mod.create_preview()
            preview.show_html("<p>plain</p>", preview_mod.file_uri(doc))
            self.assertFalse(preview._has_math)
