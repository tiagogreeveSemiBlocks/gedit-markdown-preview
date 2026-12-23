"""Preview widgets: embedded WebKit panel with a browser fallback."""

import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

import gi

from .compat import GLib, GTK4, Gtk, box_pack, show_all
from . import config
from .images import file_uri
from .renderers import MATHJAX_PLACEHOLDER, mathjax_inline_script

if GTK4:
    WEBKIT = None
    WebKit2 = None
    try:
        gi.require_version("WebKit", "6.0")
        from gi.repository import WebKit as WebKit2
        WEBKIT = "webkit6"
    except (ImportError, ValueError):
        pass
else:
    WEBKIT = None
    WebKit2 = None
    for _version in ("4.0", "4.1"):
        try:
            gi.require_version("WebKit2", _version)
            from gi.repository import WebKit2
            WEBKIT = "webkit2"
            break
        except (ImportError, ValueError):
            continue


PAGE_FILE_NAME = ".gedit-markdown-preview.html"


def _log(message):
    sys.stderr.write("markdown-preview: %s\n" % message)


def cache_page_path():
    """Where the rendered page is written: the plugin's cache directory."""
    return config.cache_dir() / PAGE_FILE_NAME


def remove_stale_page(directory):
    """Delete a page file an older plugin version left in the document's
    directory (pre-1.3.1 releases wrote it there)."""
    try:
        (directory / PAGE_FILE_NAME).unlink()
    except OSError:
        pass


_REL_REF_RE = re.compile(r'\b(src|href)="([^"]+)"', re.IGNORECASE)


def _is_remote_ref(value):
    if value.startswith("//"):
        return True
    return urlparse(value).scheme not in ("", "file")


def absolutize_refs(html, directory):
    """Rewrite relative src/href targets to absolute file:// URIs.

    The rendered page lives in the plugin's cache directory, not next to
    the document, so references that were not inlined (images the resolver
    could not find, links to sibling documents) must be pointed back at
    the document's directory explicitly.
    """
    if directory is None:
        return html

    def replace(match):
        attr, value = match.group(1), match.group(2)
        if value.startswith(("#", "/")) or _is_remote_ref(value):
            return match.group(0)
        return '%s="%s"' % (attr, file_uri(directory / unquote(value)))

    return _REL_REF_RE.sub(replace, html)


def base_uri_dir(base_uri):
    """The filesystem directory a file:// base URI points at, or None."""
    if not base_uri or not base_uri.startswith("file://"):
        return None
    try:
        return Path(url2pathname(urlparse(base_uri).path))
    except Exception:
        return None


def _header_button(icon_name, fallback_label, tooltip, callback):
    button = Gtk.Button()
    try:
        icon = Gtk.Image.new_from_icon_name(
            icon_name,
            getattr(Gtk.IconSize, "BUTTON", Gtk.IconSize.MENU)
            if hasattr(Gtk, "IconSize") else None)
        button.set_image(icon)
    except Exception:
        try:
            button.set_label(fallback_label)
        except Exception:
            pass
    try:
        button.set_tooltip_text(tooltip)
    except Exception:
        pass
    button.connect("clicked", lambda _b: callback())
    return button


def _gear_button(on_preferences):
    return _header_button(
        "preferences-system-symbolic", "Preferences",
        "Markdown Preview preferences (Ctrl+Alt+P)", on_preferences)


def _refresh_button(on_refresh):
    return _header_button(
        "view-refresh-symbolic", "Refresh",
        "Re-render the preview now", on_refresh)


if WEBKIT is not None:

    class WebKitPreview(Gtk.Box):
        """Embedded preview using WebKitGTK."""

        def __init__(self, config=None, on_preferences=None, on_refresh=None):
            super().__init__(orientation=Gtk.Orientation.VERTICAL)
            self._config = config or {}
            self._last_page_path = None
            self._pending_fraction = None
            self._has_math = False
            self.view = WebKit2.WebView()
            self._configure_settings()
            try:
                self.view.connect("load-changed", self._on_load_changed)
            except Exception:
                pass
            self.refresh_button = None
            buttons = []
            if on_preferences is not None:
                buttons.append(_gear_button(on_preferences))
            if on_refresh is not None:
                self.refresh_button = _refresh_button(on_refresh)
                buttons.append(self.refresh_button)
            if buttons:
                header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
                for button in buttons:
                    try:
                        header.pack_end(button, False, False, 0)
                    except Exception:
                        box_pack(header, button)
                box_pack(self, header, expand=False)
            box_pack(self, self.view, expand=True)
            self.set_size_request(-1, 150)
            show_all(self)

        def _configure_settings(self):
            try:
                settings = self.view.get_settings()
            except Exception:
                return
            options = [("set_enable_javascript", True)]
            if self._config.get("allow_file_access", True):
                options += [
                    ("set_enable_file_access_from_file_urls", True),
                    ("set_enable_universal_access_from_file_urls", True),
                ]
            for setter, value in options:
                try:
                    getattr(settings, setter)(value)
                except Exception:
                    pass

        def show_html(self, body_html, base_uri):
            # The rendered page is written to the plugin's cache directory
            # (never the document's directory, where it would pollute the
            # user's git status) and loaded through a real file:// URL so
            # WebKit's file-access settings apply. References that were
            # not inlined are rewritten to absolute file:// URIs because
            # the page no longer sits next to the document. Leftovers from
            # older versions are removed while we are at it. The MathJax
            # placeholder is replaced last, after reference rewriting,
            # with the script inlined: an inline script needs no file
            # access, so WebKit's file policy cannot block it.
            self._has_math = MATHJAX_PLACEHOLDER in body_html
            directory = base_uri_dir(base_uri)
            if directory is not None:
                remove_stale_page(directory)
            if self._config.get("allow_file_access", True):
                if directory is not None and directory.is_dir():
                    try:
                        page = cache_page_path()
                        page.parent.mkdir(parents=True, exist_ok=True)
                        html = absolutize_refs(body_html, directory)
                        page.write_text(
                            html.replace(MATHJAX_PLACEHOLDER,
                                         mathjax_inline_script() or ""),
                            encoding="utf-8")
                        self._last_page_path = page
                        self.view.load_uri(file_uri(page))
                        return
                    except Exception:
                        pass
            script = mathjax_inline_script() or ""
            self.view.load_html(
                body_html.replace(MATHJAX_PLACEHOLDER, script), base_uri)

        def show_file(self, path):
            """Load an externally generated page (Sphinx build output).

            The page belongs to its build directory, not to the plugin, so
            it is not registered for cleanup; the webview navigates it
            directly and relative links (toctree, _static assets, sibling
            pages) resolve inside the build directory.
            """
            self._last_page_path = None
            self.view.load_uri(file_uri(path))

        def cleanup(self):
            if self._last_page_path is None:
                return
            try:
                self._last_page_path.unlink()
            except Exception:
                pass
            self._last_page_path = None

        def scroll_fraction(self):
            title = self.view.get_title() or ""
            if title.startswith("mdp:"):
                try:
                    return float(title[4:])
                except ValueError:
                    return None
            return None

        def set_scroll_fraction(self, frac):
            if frac is None:
                return
            self._pending_fraction = frac
            self._apply_fraction(frac)
            # Re-apply once the page has had time to lay out fully (images
            # included); the load-finished handler covers the normal case.
            GLib.timeout_add(350, self._apply_fraction, frac)

        def _on_load_changed(self, view, event):
            try:
                finished = WebKit2.LoadEvent.FINISHED
            except Exception:
                return
            if event != finished:
                return
            frac = self._pending_fraction
            if frac is not None:
                self._pending_fraction = None
                self._apply_fraction(frac)
            if self._has_math:
                GLib.timeout_add(1200, self._report_mathjax_status)

        def _report_mathjax_status(self):
            """Force typesetting if MathJax's startup pass did not run,
            then log whether MathJax actually executed in the webview."""
            force = (
                "if (typeof MathJax !== 'undefined' && MathJax.startup && "
                "MathJax.startup.document && "
                "!document.body.hasAttribute('data-mdp-forced')) {"
                "document.body.setAttribute('data-mdp-forced', '1');"
                "MathJax.typesetPromise()['catch'](function () {});}")
            try:
                if GTK4:
                    self.view.evaluate_javascript(
                        force, -1, None, None, None, None, None)
                else:
                    self.view.run_javascript(force, None, None, None)
            except Exception:
                pass
            status = (
                "(typeof MathJax === 'undefined' ? 'nojax' : 'jax') + ':' + "
                "document.querySelectorAll('mjx-container').length + ':' + "
                "document.querySelectorAll('math').length")
            GLib.timeout_add(400, self._read_mathjax_status, status)
            return False

        def _read_mathjax_status(self, script):
            try:
                if GTK4:
                    self.view.evaluate_javascript(
                        script, -1, None, None, None,
                        self._on_mathjax_status, None)
                else:
                    self.view.run_javascript(
                        script, None, self._on_mathjax_status, None)
            except Exception as exc:
                _log("mathjax status check failed: %s" % exc)
            return False

        def _on_mathjax_status(self, view, result, user_data=None):
            try:
                text = result.get_js_value().to_string()
            except Exception as exc:
                text = "unavailable (%s)" % exc
            _log("mathjax status: %s" % text)
            return False

        def _apply_fraction(self, frac):
            if frac is None:
                return False
            script = (
                "window.scrollTo(0, %f * (document.documentElement.scrollHeight "
                "- window.innerHeight));" % frac
            )
            try:
                if GTK4:
                    self.view.evaluate_javascript(script, -1, None, None, None, None, None)
                else:
                    self.view.run_javascript(script, None, None)
            except Exception:
                pass
            return False


class BrowserPreview(Gtk.Box):
    """Fallback: render to a temp file and open it in the default browser.

    The browser tab shows the state at the last manual refresh.
    """

    def __init__(self, on_preferences=None, on_refresh=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._path = Path(tempfile.gettempdir()) / "gedit-markdown-preview.html"
        label = Gtk.Label(
            label="WebKit is not available. Preview opens in your browser.")
        self._button = Gtk.Button(label="Open / Refresh in browser")
        self._button.connect("clicked", self._on_clicked)
        box_pack(self, label)
        box_pack(self, self._button)
        self.refresh_button = None
        if on_refresh is not None:
            self.refresh_button = _refresh_button(on_refresh)
            box_pack(self, self.refresh_button, expand=False)
        if on_preferences is not None:
            box_pack(self, _gear_button(on_preferences), expand=False)
        self.set_size_request(-1, 80)
        show_all(self)

    def _on_clicked(self, _button):
        if self._path.exists():
            self._open()

    def show_html(self, body_html, base_uri=None):
        self._path.write_text(body_html, encoding="utf-8")
        self._open()

    def show_file(self, path):
        subprocess.Popen(["xdg-open", str(path)])

    def _open(self):
        subprocess.Popen(["xdg-open", str(self._path)])

    def scroll_fraction(self):
        return None

    def set_scroll_fraction(self, frac):
        pass


def create_preview(config=None, on_preferences=None, on_refresh=None):
    if WEBKIT is not None:
        return WebKitPreview(config, on_preferences, on_refresh), True
    return BrowserPreview(on_preferences, on_refresh), False
