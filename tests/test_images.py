"""Tests for inlining local images as data: URIs."""

import unittest
import tempfile
from pathlib import Path

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from markdown_preview.images import inline_images


class InlineImagesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        diagrams = self.base / "diagrams"
        diagrams.mkdir()
        (diagrams / "x.svg").write_bytes(b"<svg>fake</svg>")
        (self.base / "pic.png").write_bytes(b"\x89PNG fake")

    def test_relative_svg_is_inlined(self):
        html = '<img alt="d" src="diagrams/x.svg">'
        result = inline_images(html, self.base)
        self.assertIn("data:image/svg+xml;base64,", result)
        self.assertNotIn('src="diagrams/x.svg"', result)

    def test_relative_png_is_inlined(self):
        result = inline_images('<img src="pic.png">', self.base)
        self.assertIn("data:image/png;base64,", result)

    def test_quoted_path_is_decoded(self):
        subdir = self.base / "my dir"
        subdir.mkdir()
        (subdir / "i.png").write_bytes(b"png")
        result = inline_images('<img src="my%20dir/i.png">', self.base)
        self.assertIn("data:image/png;base64,", result)

    def test_image_found_in_parent_directory(self):
        docs = self.base / "docs"
        docs.mkdir()
        result = inline_images('<img src="diagrams/x.svg">', docs)
        self.assertIn("data:image/svg+xml;base64,", result)

    def test_image_found_two_levels_up(self):
        deep = self.base / "a" / "b" / "docs"
        deep.mkdir(parents=True)
        result = inline_images('<img src="diagrams/x.svg">', deep)
        self.assertIn("data:image/svg+xml;base64,", result)

    def test_parent_search_is_bounded(self):
        deep = self.base / "l1" / "l2" / "l3" / "l4" / "docs"
        deep.mkdir(parents=True)
        result = inline_images('<img src="diagrams/x.svg">', deep)
        self.assertEqual(result, '<img src="diagrams/x.svg">')

    def test_remote_sources_untouched(self):
        html = ('<img src="https://x/y.png"><img src="http://x/y.png">'
                '<img src="data:image/png;base64,AAA">')
        self.assertEqual(inline_images(html, self.base), html)

    def test_absolute_and_missing_paths_untouched(self):
        html = '<img src="/etc/passwd"><img src="missing.png">'
        self.assertEqual(inline_images(html, self.base), html)

    def test_disabled_leaves_html_unchanged(self):
        html = '<img src="diagrams/x.svg">'
        self.assertEqual(inline_images(html, self.base,
                                       allow_file_access=False), html)

    def test_no_base_dir_leaves_html_unchanged(self):
        html = '<img src="diagrams/x.svg">'
        self.assertEqual(inline_images(html, None), html)


if __name__ == "__main__":
    unittest.main()


class ImageSuggestionsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_missing_image_logs_close_match(self):
        import io
        import contextlib
        base = Path(self._tmp.name) / "docs"
        base.mkdir()
        (base / "diagrams").mkdir()
        (base / "diagrams" / "fd-multimode-lock.drawio.svg").write_bytes(b"x")
        html = '<img src="diagrams/fd_multimode_locking.drawio.svg">'
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            result = inline_images(html, base)
        self.assertEqual(result, html)
        self.assertIn("did you mean: diagrams/fd-multimode-lock.drawio.svg",
                      err.getvalue())
