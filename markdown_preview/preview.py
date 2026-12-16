"""Preview widgets: embedded WebKit panel with a browser fallback."""

import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import pathname2url

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

try:
    gi.require_version("WebKit2", "4.0")
    from gi.repository import WebKit2
    WEBKIT = "webkit2"
except (ImportError, ValueError):
    try:
        gi.require_version("WebKit", "6.0")
        from gi.repository import WebKit as WebKit2  # GTK4 build
        WEBKIT = "webkitgtk6"
    except (ImportError, ValueError):
        WebKit2 = None
        WEBKIT = None


class WebKitPreview(Gtk.Box):
    """Embedded preview using WebKit2GTK (GTK3 branch of gedit)."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.view = WebKit2.WebView()
        settings = self.view.get_settings()
        settings.set_enable_javascript(True)
        self._last_html = ""
        self._base_uri = None
        self.pack_start(self.view, True, True, 0)
        self.show_all()

    def show_html(self, body_html, base_uri):
        self._last_html = body_html
        self._base_uri = base_uri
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
        self.view.run_javascript(
            "window.scrollTo(0, %f * (document.documentElement.scrollHeight "
            "- window.innerHeight));" % frac, None, None)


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
        self.pack_start(label, False, False, 0)
        self.pack_start(self._button, False, False, 0)
        self.show_all()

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


def file_uri(path):
    return "file://" + quote(pathname2url(str(path)))


def create_preview():
    if WEBKIT is not None:
        return WebKitPreview(), True
    return BrowserPreview(), False
