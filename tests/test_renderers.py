import os
import unittest

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from markdown_preview import config
from markdown_preview.renderers import (
    RENDERERS, FallbackRenderer, get_renderer, render_page,
    MATHJAX_VENDOR, MATHJAX_PLACEHOLDER, mathjax_inline_script,
)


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


class RstRendererTest(unittest.TestCase):
    def setUp(self):
        from markdown_preview.renderers import RstRenderer
        self.r = RstRenderer()

    def test_docutils_available(self):
        from markdown_preview.renderers import _HAS_DOCUTILS
        self.assertTrue(_HAS_DOCUTILS)

    def test_headings(self):
        out = self.r.render("Title\n=====\n\nSection\n-------")
        self.assertIn("<h1", out)
        self.assertIn("Title", out)
        self.assertIn("Section", out)

    def test_emphasis_and_strong(self):
        out = self.r.render("*it* and **bold**")
        self.assertIn("<em>it</em>", out)
        self.assertIn("<strong>bold</strong>", out)

    def test_directive_code_block(self):
        out = self.r.render(".. code-block:: python\n\n   print('hi')")
        self.assertIn("print", out)

    def test_system_message_on_warning_does_not_crash(self):
        out = self.r.render("`bad reference`_")
        self.assertIsInstance(out, str)

    def test_no_docutils_message(self):
        from markdown_preview.renderers import RstRenderer
        r = RstRenderer()
        r._publish = None
        out = r.render("Title\n=====")
        self.assertIn("docutils is not installed", out)

    def test_get_renderer_auto_rst_format(self):
        cfg = {"renderer": "auto"}
        r = get_renderer(cfg, "rst")
        self.assertEqual(r.NAME, "rst")

    def test_get_renderer_auto_markdown_format(self):
        cfg = {"renderer": "auto"}
        r = get_renderer(cfg, "markdown")
        self.assertIn(r.NAME, ("markdown", "fallback"))

    def test_get_renderer_default_format_backward_compatible(self):
        cfg = {"renderer": "auto"}
        r = get_renderer(cfg)
        self.assertIn(r.NAME, ("markdown", "fallback"))

    def test_get_renderer_explicit_rst_overrides_format(self):
        cfg = {"renderer": "rst"}
        r = get_renderer(cfg, "markdown")
        self.assertEqual(r.NAME, "rst")


class MathJaxInjectionTest(unittest.TestCase):
    MATHML = ('<math xmlns="http://www.w3.org/1998/Math/MathML">'
              '<mfrac><mi>a</mi><mi>b</mi></mfrac></math>')

    def test_math_body_emits_placeholder(self):
        self.assertTrue(MATHJAX_VENDOR.is_file())
        page = render_page("<p>" + self.MATHML + "</p>", "")
        self.assertIn(MATHJAX_PLACEHOLDER, page)
        self.assertNotIn("<script src=", page)

    def test_plain_body_has_no_mathjax(self):
        page = render_page("<p>no math here</p>", "")
        self.assertNotIn(MATHJAX_PLACEHOLDER, page)

    def test_inline_script_contains_vendored_mathjax(self):
        script = mathjax_inline_script()
        self.assertTrue(script.startswith("<script>"))
        self.assertTrue(script.endswith("</script>"))
        self.assertIn("MathJax", script)

    def test_inline_script_fixes_docutils_problematic_math(self):
        script = mathjax_inline_script()
        self.assertIn(".math.problematic", script)
        self.assertIn("begin", script)
        self.assertIn("^", script)


class RstIncludeTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        from pathlib import Path
        self.doc = Path(self._tmp.name) / "doc.rst"
        (Path(self._tmp.name) / "part.txt").write_text("included body")
        from markdown_preview import renderers as rm
        if not rm._HAS_DOCUTILS:
            self.skipTest("docutils not installed")

    def test_include_resolves_relative_to_source_path(self):
        from markdown_preview.renderers import RstRenderer
        body = RstRenderer().render(
            ".. include:: part.txt\n", source_path=str(self.doc))
        self.assertIn("included body", body)
        self.assertNotIn("system-message", body)

    def test_include_without_source_path_reports_error_inline(self):
        from markdown_preview.renderers import RstRenderer
        body = RstRenderer().render(".. include:: part.txt\n")
        self.assertIn("system-message", body)


class RstSvgMathTest(unittest.TestCase):
    """rst math renders to SVG in Python (matplotlib), no JS involved."""

    def setUp(self):
        from markdown_preview import renderers as rm
        if not rm._HAS_DOCUTILS:
            self.skipTest("docutils not installed")

    def test_frac_becomes_svg_img(self):
        from markdown_preview.renderers import RstRenderer
        body = RstRenderer().render(
            ".. math::\n\n   a = \\frac{1}{2} b\n")
        self.assertIn('<img class="math-img"', body)
        self.assertIn("data:image/svg+xml;base64,", body)
        self.assertNotIn("<math", body)
        self.assertNotIn('class="math"', body)

    def test_inline_math_becomes_svg_img(self):
        from markdown_preview.renderers import RstRenderer
        body = RstRenderer().render(
            "Speed: :math:`v = \\frac{s}{t}` km/h.\n")
        self.assertIn('<img class="math-img"', body)
        self.assertNotIn("<math", body)

    def test_environment_and_degree_are_mapped(self):
        from markdown_preview.renderers import RstRenderer
        body = RstRenderer().render(
            ".. math::\n\n   \\begin{equation*}\n"
            "   T = 85\\,°C\n   \\end{equation*}\n")
        self.assertIn('alt="T = 85\\,^{\\circ}C"', body)

    def test_unrenderable_math_stays_visible(self):
        from markdown_preview.renderers import RstRenderer
        body = RstRenderer().render(
            ".. math::\n\n   \\notamathtextcommand{\\bad}\n")
        self.assertIn("class=\"math\"", body)

    def test_no_mathjax_when_svg_rendered(self):
        from markdown_preview import renderers as rm
        from markdown_preview.renderers import RstRenderer
        body = RstRenderer().render(".. math::\n\n   x = 1\n")
        self.assertEqual(rm._mathjax_script(body), "")
