# Markdown Preview (gedit plugin)

Live Markdown and reStructuredText preview for gedit, written in Python.
Toggle a bottom panel (Ctrl+Alt+M) that re-renders your document as you type.

## Features

- Live preview in the bottom or side panel (WebKit2GTK, configurable via
  `panel_side`), re-rendered on every edit with debouncing
- Local images (relative paths, SVG included) are inlined into the preview as
  data URIs, so they render regardless of WebKit's file policy; the document's
  parent directories are also searched, so `docs/*.md` can reference diagrams
  kept at the project root
- Scroll position is restored after each re-render (applied when the page
  finishes loading)
- Preferences from inside gedit: gear button in the preview or Ctrl+Alt+P
- Automatic light/dark theme matching gedit, or pick one in the config
- Keeps your place in the preview across re-renders (scroll fraction is
  preserved)
- Falls back to opening the rendered page in your browser when WebKit is
  unavailable
- Pluggable renderers: the `python3-markdown` renderer by default, a
  docutils-based reStructuredText renderer for `.rst`/`.rest` files, a
  dependency-free fallback renderer when `python3-markdown` is missing, and
  user renderers loaded from a config directory. With `renderer: "auto"` the
  format is picked from the file extension/language.
- User CSS themes: override or add themes from a config directory

## reStructuredText directives

All standard docutils directives (admonitions, tables, figures, `contents`,
`sectnum`, `code`, `math`, `include`, ...) are supported through docutils'
HTML writer. `.. include::` and relative paths resolve against the
document's own location. Directive errors appear inline as system messages
in the preview.

## Math in reStructuredText

`:math:` roles and `.. math::` directives are converted to MathML by
docutils. WebKitGTK has no MathML support, so the preview injects the
MathJax copy bundled in `markdown_preview/vendor/` (SVG output, fonts
embedded) whenever a document contains math. It is loaded from the plugin
directory over `file://` — the preview still makes no network connections.

## Compatibility

Works with gedit 3.36 through 49, on both GTK3 and GTK4 builds — detected at
runtime from the Gtk binding gedit itself depends on. Note the version split:
gedit 44 was the GTK4 port, while gedit 46–49 (the libgedit line, e.g. the
48.x packages in Debian 13 and other recent distros) are GTK3 applications
with Python plugin support.

Panel registration adapts automatically: the `TeplPanel` API (gedit 48+,
both its GTK3 and GTK4 flavors), the classic `GeditPanel.add_item` API on
older releases, and a browser fallback if neither is available.

For the embedded preview, the matching WebKitGTK introspection package must
be installed: `gir1.2-webkit2-4.0`/`-4.1` on GTK3 builds, `gir1.2-webkit-6.0`
on GTK4 builds. Without it the preview opens in your browser instead.

## Requirements

- `python3` and PyGObject (`python3-gi` / `gir1.2-gtk-3.0`), already present
  wherever gedit runs
- Optional: `python3-markdown` for the full Markdown renderer, plus
  `python3-pygments` for `codehilite` syntax colors. Without them the bundled
  fallback renderer is used. `python3-docutils` is needed for reStructuredText
  previews.

## Install

```sh
./install.sh            # user install (also detects a Flatpak gedit)
./install.sh --system   # /usr/local/share/gedit/plugins
./uninstall.sh          # symmetric removal
```

Then restart gedit, enable *Markdown Preview* under
**Preferences -> Plugins**, open a `.md` file and press **Ctrl+Alt+M**.

## Preferences

The plugin uses gedit's native plugin preferences: open **hamburger menu ->
Preferences -> Plugins**, select *Markdown Preview* and click the
**Preferences** button. A gear button in the preview and **Ctrl+Alt+P** open
the same settings. Changes apply immediately to open previews — including the
panel side, which moves without a restart — and are saved to the config file.

## Configuration

Edit `~/.config/gedit/markdown-preview/config.json`. The installer creates it
with the defaults if it does not exist and adds any missing keys to an
existing one (keeping your values); the plugin also creates it on first
start:

```json
{
  "renderer": "auto",
  "markdown_extensions": ["extra", "sane_lists", "toc", "codehilite"],
  "theme": "auto",
  "refresh_ms": 250,
  "sync_scroll": true,
  "open_mode": "panel",
  "panel_side": "bottom",
  "allow_file_access": true
}
```

| Key | Values | Meaning |
| --- | --- | --- |
| `renderer` | `auto`, `markdown`, `rst`, `fallback`, or any registered renderer name | Which renderer renders the document; `auto` picks by file type |
| `markdown_extensions` | list of names | Extensions passed to `python3-markdown` |
| `theme` | `auto`, `default`, `dark`, or a CSS file name | Preview stylesheet; `auto` follows gedit's dark preference |
| `refresh_ms` | milliseconds | Debounce before re-rendering after an edit |
| `sync_scroll` | boolean | Keep the preview scroll position across re-renders |
| `open_mode` | `panel` | Reserved for future use; panel is the only embedded mode |
| `panel_side` | `bottom` or `side` | Which panel hosts the preview (applies immediately) |
| `allow_file_access` | boolean | Let the preview load local files (relative images, etc.). Set to `false` to forbid the preview from reading any file from disk; relative images then appear broken |
| `render_mode` | `auto` or `manual` | `auto` re-renders as you type; `manual` renders only on the preview's refresh button, tab switches and the toggle shortcut |
| `clear_on_non_markdown` | boolean | Empty the preview when you switch to a non-Markdown tab (default `true`) |
| `sphinx_mode` | `auto` or `off` | `auto`: when the document lives in a Sphinx project (a `conf.py` in its directory or an ancestor), build the project and show the built page instead of rendering the single file; `off`: always use the single-file renderer |
| `sphinx_build_cmd` | string | Override the sphinx command, e.g. `/path/to/venv/bin/sphinx-build`. Default: find `sphinx-build` on PATH (a virtualenv active when gedit is launched is used), then `python -m sphinx` |

## Sphinx projects

When you open a document inside a Sphinx project, the plugin detects the
nearest `conf.py`, runs an incremental `sphinx-build -b html` into its cache
directory, and shows the built page for the current document. That means:

- **Multiple files and a real TOC**: the built page carries the project's
  toctree, sidebar and cross-references; clicking a link navigates the
  preview to that page.
- **Your `conf.py` is used as-is**: theme, extensions, `html_theme_options`,
  math settings — whatever the build produces is what you preview.
- **Incremental builds**: only changed files rebuild, so re-renders stay
  fast on small edits.

Two things to know:

- **Sphinx builds from disk**, so the preview shows the last *saved* state
  of the file, not unsaved keystrokes (unlike the single-file renderer).
  Save (`Ctrl+S`) to update the preview.
- The build runs with gedit's environment. If you launch gedit from a
  terminal with your project's virtualenv active, its `sphinx-build` and
  extensions are found automatically; otherwise point `sphinx_build_cmd`
  at the venv's binary.

Set `sphinx_mode` to `off` to always use the single-file renderer. When
detection fails for a specific file (no page built, e.g. a partial included
via `.. include::`, or the build errors), the plugin falls back to rendering
the single file with docutils.

## Extending

### Custom renderer

Drop a Python file into
`~/.config/gedit/markdown-preview/renderers/`:

```python
from markdown_preview.renderers import register_renderer

@register_renderer("myrenderer")
class MyRenderer:
    def __init__(self, config=None):
        pass

    def render(self, text):
        return "<p>hello</p>"
```

Restart gedit and set `"renderer": "myrenderer"` in the config. Files in that
directory are imported at plugin start, in alphabetical order, and any
`register_renderer` calls take effect. `MARKDOWN_PREVIEW_CONFIG_DIR` overrides
the config directory (useful for testing).

### Custom theme

Drop a `.css` file into `~/.config/gedit/markdown-preview/styles/` (e.g.
`solarized.css`) and set `"theme": "solarized"`. Files there shadow the
bundled themes in `markdown_preview/styles/`, so you can also override
`default.css` or `dark.css` completely.

The rendered page is a plain HTML document (`markdown_preview/renderers.py`:
`PAGE_TEMPLATE`) written to the plugin's cache directory
(`$XDG_CACHE_HOME/gedit/markdown-preview/`, override with
`MARKDOWN_PREVIEW_CACHE_DIR`) — never the document's directory, so it does
not show up in `git status`. With `allow_file_access` on (the default),
images referenced with relative paths are read from the document's directory
(and up to three parent directories) and inlined as base64 `data:` URIs
(`markdown_preview/images.py`); references that cannot be inlined are
rewritten to absolute `file://` URIs. Themes and renderers can rely on
standard CSS.

## Development

```sh
python3 -m unittest discover -s tests -v   # renderer tests, no gedit needed
```

The plugin code is split so the GTK layer is thin:

- `markdown_preview/renderers.py` — pure-Python rendering and the
  `@register_renderer` extension point
- `markdown_preview/config.py` — config file, user renderer/theme loading
- `markdown_preview/images.py` — local image inlining as data URIs
- `markdown_preview/preferences.py` — the preferences dialog
- `markdown_preview/preview.py` — WebKit panel and the browser fallback
- `markdown_preview/plugin.py` — gedit window activatable, signals, panel

## License

MIT. See [LICENSE](LICENSE).
