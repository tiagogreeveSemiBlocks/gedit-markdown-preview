"""Preview widgets: embedded WebKit panel with a browser fallback."""

import subprocess
import tempfile
from pathlib import Path
from urllib.request import pathname2url

import gi

from .compat import GTK4, Gtk, box_pack, show_all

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


def file_uri(path):
    return "file://" + pathname2url(str(path))


if WEBKIT is not None:

    class WebKitPreview(Gtk.Box):
        """Embedded preview using WebKitGTK."""

        def __init__(self, config=None):
            super().__init__(orientation=Gtk.Orientation.VERTICAL)
            self._config = config or {}
            self.view = WebKit2.WebView()
            self._configure_settings()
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
            self.view.load_html(body_html, base_uri)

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


class BrowserPreview(Gtk.Box):
    """Fallback: render to a temp file and open it in the default browser.

    The browser tab shows the state at the last manual refresh.
    """

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._path = Path(tempfile.gettempdir()) / "gedit-markdown-preview.html"
        label = Gtk.Label(
            label="WebKit is not available. Preview opens in your browser.")
        self._button = Gtk.Button(label="Open / Refresh in browser")
        self._button.connect("clicked", self._on_clicked)
        box_pack(self, label)
        box_pack(self, self._button)
        self.set_size_request(-1, 80)
        show_all(self)

    def _on_clicked(self, _button):
        if self._path.exists():
            self._open()

    def show_html(self, body_html, base_uri=None):
        self._path.write_text(body_html, encoding="utf-8")
        self._open()

    def _open(self):
        subprocess.Popen(["xdg-open", str(self._path)])

    def scroll_fraction(self):
        return None

    def set_scroll_fraction(self, frac):
        pass


def create_preview(config=None):
    if WEBKIT is not None:
        return WebKitPreview(config), True
    return BrowserPreview(), False
