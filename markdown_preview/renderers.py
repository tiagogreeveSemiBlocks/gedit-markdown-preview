"""Markdown renderers.

A renderer is any class decorated with ``@register_renderer("name")``
providing ``render(text) -> html``. Third parties can drop new renderers into
``~/.config/gedit/markdown-preview/renderers/*.py``; they are imported at
plugin start and become available through the ``renderer`` config key.
"""

import html as html_mod
import re
from pathlib import Path

RENDERERS = {}


def register_renderer(name):
    def decorator(cls):
        RENDERERS[name] = cls
        return cls
    return decorator


def get_renderer(config, fmt="markdown"):
    name = config.get("renderer", "auto")
    if name in ("auto", ""):
        name = fmt if fmt in RENDERERS else (
            "markdown" if "markdown" in RENDERERS else "fallback")
    cls = RENDERERS.get(name)
    if cls is None:
        cls = RENDERERS["fallback"]
    return cls(config)


PAGE_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Markdown Preview</title>
<style>
{css}
</style>
</head>
<body>
<div id="content">
{body}
</div>
<script>
(function () {{
  var last = 0;
  window.addEventListener('scroll', function () {{
    var now = Date.now();
    if (now - last < 100) return;
    last = now;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    var frac = max > 0 ? window.scrollY / max : 0;
    document.title = 'mdp:' + frac.toFixed(4);
  }});
}})();
</script>
{mathjax}
</body>
</html>
"""


MATHJAX_VENDOR = Path(__file__).parent / "vendor" / "tex-mml-svg.js"
MATHJAX_PLACEHOLDER = "<!--markdown-preview-mathjax-->"

_MATHJAX_SOURCE = None
_MATHJAX_RESOLVED = False

# docutils' LaTeX->MathML converter is limited: unsupported environments
# (equation*, align, ...) and unicode characters (°, µ, ...) make it dump
# the raw LaTeX into elements with class "math problematic". Hand those to
# MathJax's full TeX parser instead: strip the environment wrappers it does
# not need, map common unicode to LaTeX idioms, and re-add the math
# delimiters MathJax scans for. Runs before MathJax startup; PRE elements
# become DIVs because the TeX scanner skips <pre> content.
_MATHJAX_FIXUP_JS = """
(function () {
  var ENV = '\\\\begin\\\\{[A-Za-z]+\\\\*?\\\\}|\\\\end\\\\{[A-Za-z]+\\\\*?\\\\}';
  var TEXT = [[/\u00b0/g, '^\\\\\\\\circ'], [/\u00b5/g, '\\\\\\\\mu '],
              [/\u00d7/g, '\\\\\\\\times '], [/\u2212/g, '-']];
  var nodes = document.querySelectorAll('.math.problematic');
  for (var i = 0; i < nodes.length; i++) {
    var el = nodes[i];
    var tex = el.textContent || '';
    tex = tex.replace(new RegExp(ENV, 'g'), '');
    for (var j = 0; j < TEXT.length; j++) {
      tex = tex.replace(TEXT[j][0], TEXT[j][1]);
    }
    tex = tex.trim();
    if (!tex) { el.parentNode.removeChild(el); continue; }
    var display = el.tagName !== 'SPAN';
    var out = document.createElement(display ? 'div' : 'span');
    out.className = 'math';
    out.textContent = display ? '$$' + tex + '$$' : '\\\\(' + tex + '\\\\)';
    el.parentNode.replaceChild(out, el);
  }
})();
"""


def _log(message):
    import sys
    sys.stderr.write("markdown-preview: %s\n" % message)


def _mathjax_script(body):
    """Placeholder comment marking where bundled MathJax gets inlined.

    A placeholder rather than a <script src> tag: the preview widget swaps
    in the script after every HTML-rewriting pass (reference rewriting
    would corrupt string literals inside the MathJax source). Only when
    the document actually contains math — WebKitGTK has no MathML support,
    so docutils' math output shows up flattened without it.
    """
    if "<math" not in body or not MATHJAX_VENDOR.is_file():
        return ""
    return MATHJAX_PLACEHOLDER


def mathjax_inline_script():
    """The vendored MathJax as one inline <script> element (cached).

    Inlined into the page rather than referenced over file://: WebKitGTK's
    policy on file:// subresources has proven unreliable across versions,
    while an inline script needs no file access at all. The component is
    self-contained (SVG output, fonts embedded) — no network, ever.
    """
    global _MATHJAX_SOURCE, _MATHJAX_RESOLVED
    if not _MATHJAX_RESOLVED:
        _MATHJAX_RESOLVED = True
        try:
            source = MATHJAX_VENDOR.read_text(encoding="utf-8")
        except OSError:
            source = None
        if source is not None:
            _MATHJAX_SOURCE = (
                "<script>%s</script>\n<script>%s</script>"
                % (_MATHJAX_FIXUP_JS.strip(), source))
            _log("math detected; inlining bundled MathJax (%d KB)"
                 % (len(source) // 1024))
    return _MATHJAX_SOURCE


def render_page(body, css):
    return PAGE_TEMPLATE.format(css=css, body=body,
                                mathjax=_mathjax_script(body))


def esc(text):
    return html_mod.escape(text, quote=False)


@register_renderer("fallback")
class FallbackRenderer:
    """Dependency-free renderer covering a common Markdown subset."""

    NAME = "fallback"

    def __init__(self, config=None):
        self.inline_patterns = [
            (re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)"),
             lambda m: '<img alt="%s" src="%s">' % (m.group(1), m.group(2))),
            (re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)"),
             lambda m: '<a href="%s">%s</a>' % (m.group(2), m.group(1))),
            (re.compile(r"\*\*([^*]+)\*\*"), lambda m: "<strong>%s</strong>" % m.group(1)),
            (re.compile(r"__([^_]+)__"), lambda m: "<strong>%s</strong>" % m.group(1)),
            (re.compile(r"\*([^*]+)\*"), lambda m: "<em>%s</em>" % m.group(1)),
            (re.compile(r"_([^_]+)_"), lambda m: "<em>%s</em>" % m.group(1)),
            (re.compile(r"~~([^~]+)~~"), lambda m: "<del>%s</del>" % m.group(1)),
            (re.compile(r"`([^`]+)`"), lambda m: "<code>%s</code>" % m.group(1)),
        ]

    def _inline(self, text):
        out = esc(text)
        for pattern, repl in self.inline_patterns:
            out = pattern.sub(repl, out)
        return out

    def render(self, text):
        lines = text.split("\n")
        out = []
        i = 0
        while i < len(lines):
            line = lines[i]

            fence = re.match(r"^```(\w*)\s*$", line)
            if fence:
                lang = fence.group(1)
                block = []
                i += 1
                while i < len(lines) and not lines[i].startswith("```"):
                    block.append(lines[i])
                    i += 1
                i += 1
                cls = ' class="language-%s"' % esc(lang) if lang else ""
                out.append("<pre><code%s>%s</code></pre>"
                           % (cls, esc("\n".join(block))))
                continue

            heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
            if heading:
                level = len(heading.group(1))
                out.append("<h%d>%s</h%d>"
                           % (level, self._inline(heading.group(2)), level))
                i += 1
                continue

            if re.match(r"^ {0,3}([-*_])\s*(\1\s*){2,}$", line):
                out.append("<hr>")
                i += 1
                continue

            if line.lstrip().startswith(">"):
                quote = []
                while i < len(lines) and lines[i].lstrip().startswith(">"):
                    quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                out.append("<blockquote>%s</blockquote>" % self.render("\n".join(quote)))
                continue

            if re.match(r"^\s*[-+*]\s+", line):
                items = []
                while i < len(lines) and re.match(r"^\s*[-+*]\s+", lines[i]):
                    items.append(re.sub(r"^\s*[-+*]\s+", "", lines[i]))
                    i += 1
                out.append("<ul>%s</ul>"
                           % "".join("<li>%s</li>" % self._inline(it) for it in items))
                continue

            if re.match(r"^\s*\d+[.)]\s+", line):
                items = []
                while i < len(lines) and re.match(r"^\s*\d+[.)]\s+", lines[i]):
                    items.append(re.sub(r"^\s*\d+[.)]\s+", "", lines[i]))
                    i += 1
                out.append("<ol>%s</ol>"
                           % "".join("<li>%s</li>" % self._inline(it) for it in items))
                continue

            if "|" in line and i + 1 < len(lines) \
                    and re.match(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$", lines[i + 1]):
                header = [c.strip() for c in line.strip().strip("|").split("|")]
                aligns = [
                    "center" if c.startswith(":") and c.endswith(":")
                    else "right" if c.endswith(":")
                    else "left"
                    for c in (part.strip() for part in lines[i + 1].strip().strip("|").split("|"))
                ]
                i += 2
                rows = []
                while i < len(lines) and "|" in lines[i] and lines[i].strip():
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                    i += 1

                def _cell(tag, cell, idx):
                    align = aligns[idx] if idx < len(aligns) else "left"
                    style = ' style="text-align: %s"' % align if align != "left" else ""
                    return "<%s%s>%s</%s>" % (tag, style, self._inline(cell), tag)

                head = "<tr>%s</tr>" % "".join(
                    _cell("th", c, idx) for idx, c in enumerate(header))
                body_rows = "".join(
                    "<tr>%s</tr>" % "".join(_cell("td", c, idx) for idx, c in enumerate(row))
                    for row in rows)
                out.append("<table><thead>%s</thead><tbody>%s</tbody></table>"
                           % (head, body_rows))
                continue

            if not line.strip():
                i += 1
                continue

            para = [line]
            i += 1
            while (i < len(lines) and lines[i].strip()
                   and not re.match(r"^(#{1,6}\s|```|[-+*]\s|\d+[.)]\s|>)", lines[i].strip())):
                para.append(lines[i])
                i += 1
            out.append("<p>%s</p>" % "<br>".join(self._inline(p) for p in para))

        return "\n".join(out)


try:
    import importlib.util as _util

    _HAS_MARKDOWN = _util.find_spec("markdown") is not None
except (ImportError, ValueError):
    _HAS_MARKDOWN = False

if _HAS_MARKDOWN:

    @register_renderer("markdown")
    class MarkdownRenderer:
        """Renderer built on the python3-markdown package."""

        NAME = "markdown"

        def __init__(self, config=None):
            import markdown

            extensions = list(config.get("markdown_extensions", [])) if config else []
            self._convert = markdown.Markdown(extensions=extensions).convert

        def render(self, text):
            return self._convert(text)


try:
    import importlib.util as _docutils_util

    _HAS_DOCUTILS = _docutils_util.find_spec("docutils") is not None
except (ImportError, ValueError):
    _HAS_DOCUTILS = False


@register_renderer("rst")
class RstRenderer:
    """reStructuredText renderer built on docutils."""

    NAME = "rst"

    _NO_DOCUTILS = (
        "<p><strong>docutils is not installed.</strong> Install "
        "<code>python3-docutils</code> (or <code>pip install docutils</code>) "
        "to preview reStructuredText documents.</p>"
    )

    def __init__(self, config=None):
        self._publish = None
        if _HAS_DOCUTILS:
            import docutils.core

            def _publish(text, source_path=None):
                for writer in ("html5", "html4"):
                    try:
                        return docutils.core.publish_parts(
                            text, writer_name=writer, source_path=source_path,
                            settings_overrides={
                                # The input string is already decoded; utf-8
                                # still applies to files the include directive
                                # opens ("unicode" here breaks them).
                                "input_encoding": "utf-8",
                                "halt_level": 5,
                            })["html_body"]
                    except Exception:
                        continue
                return self._NO_DOCUTILS

            self._publish = _publish

    def render(self, text, source_path=None):
        """Render rst text; source_path enables include/relative paths."""
        if self._publish is None:
            return self._NO_DOCUTILS
        return self._publish(text, source_path)
