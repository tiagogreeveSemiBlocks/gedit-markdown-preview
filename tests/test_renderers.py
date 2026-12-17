import os
import unittest

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from markdown_preview import config
from markdown_preview.renderers import RENDERERS, FallbackRenderer, get_renderer, render_page


class FallbackRendererTest(unittest.TestCase):
    def setUp(self):
        self.r = FallbackRenderer()

    def test_headings(self):
        out = self.r.render("# Title\n\n## Sub")
        self.assertIn("<h1>Title</h1>", out)
        self.assertIn("<h2>Sub</h2>", out)

    def test_emphasis_and_code(self):
        out = self.r.render("**bold** and *it* and `code` and ~~gone~~")
        self.assertIn("<strong>bold</strong>", out)
        self.assertIn("<em>it</em>", out)
        self.assertIn("<code>code</code>", out)
        self.assertIn("<del>gone</del>", out)

    def test_link_and_image(self):
        out = self.r.render("[site](https://x.y) ![pic](img.png)")
        self.assertIn('<a href="https://x.y">site</a>', out)
        self.assertIn('<img alt="pic" src="img.png">', out)

    def test_html_escaped(self):
        out = self.r.render("<script>alert(1)</script>")
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)

    def test_fenced_code_preserves_text(self):
        out = self.r.render("```python\nx < y\n```")
        self.assertIn("<pre><code", out)
        self.assertIn("x &lt; y", out)

    def test_lists(self):
        out = self.r.render("- a\n- b\n\n1. one\n2. two")
        self.assertIn("<ul><li>a</li><li>b</li></ul>", out)
        self.assertIn("<ol><li>one</li><li>two</li></ol>", out)

    def test_blockquote_and_hr(self):
        out = self.r.render("> quoted\n\n---")
        self.assertIn("<blockquote>", out)
        self.assertIn("<hr>", out)

    def test_pipe_table(self):
        out = self.r.render("| A | B |\n| --- | ---: |\n| 1 | 2 |")
        self.assertIn("<table>", out)
        self.assertIn("<th>A</th>", out)
        self.assertIn('<td style="text-align: right">2</td>', out)

    def test_paragraph_joins_lines(self):
        out = self.r.render("line one\nline two")
        self.assertIn("<p>line one<br>line two</p>", out)


class RendererSelectionTest(unittest.TestCase):
    def setUp(self):
        self._markdown = RENDERERS.pop("markdown", None)
        self.addCleanup(self._restore_markdown)

    def _restore_markdown(self):
        if self._markdown is not None:
            RENDERERS["markdown"] = self._markdown

    def test_fallback_available_without_markdown(self):
        cfg = {"renderer": "auto"}
        r = get_renderer(cfg)
        self.assertIsInstance(r, FallbackRenderer)

    def test_registry_has_expected(self):
        self.assertIn("fallback", RENDERERS)

    def test_page_template_contains_body_and_css(self):
        page = render_page("<p>x</p>", "body{color:red}")
        self.assertIn("<p>x</p>", page)
        self.assertIn("body{color:red}", page)
        self.assertIn("mdp:", page)


class ConfigTest(unittest.TestCase):
    def test_load_config_defaults(self):
        cfg = config.load_config()
        self.assertEqual(cfg["refresh_ms"], 250)
        self.assertEqual(cfg["theme"], "auto")
        self.assertEqual(cfg["panel_side"], "bottom")
        self.assertIs(cfg["allow_file_access"], True)
        self.assertIs(cfg["clear_on_non_markdown"], True)

    def test_load_css_bundled(self):
        css = config.load_css("dark")
        self.assertIn("#161b22", css)
        self.assertTrue(config.load_css("nonexistent-theme"))

    def test_user_theme_shadows_bundled(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("MARKDOWN_PREVIEW_CONFIG_DIR")
            os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = tmp
            try:
                styles = config.user_styles_dir()
                os.makedirs(styles, exist_ok=True)
                (styles / "dark.css").write_text("body{background:lime}")
                self.assertIn("lime", config.load_css("dark"))
                self.assertIn("#ffffff", config.load_css("default"))
            finally:
                if old is None:
                    del os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"]
                else:
                    os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = old


if __name__ == "__main__":
    unittest.main()
