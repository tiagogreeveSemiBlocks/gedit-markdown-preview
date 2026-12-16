"""Window activatable wiring: panel, actions, debounced re-render."""

import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gedit", "3.0")
from gi.repository import Gedit, Gio, GLib, GObject  # noqa: E402

from . import config
from .preview import create_preview, file_uri  # noqa: E402
from .renderers import get_renderer, render_page  # noqa: E402

MARKDOWN_EXTS = (".md", ".markdown", ".mdown", ".mkd")
ACTION_NAME = "markdown-preview-toggle"


def _is_markdown_tab(tab):
    if tab is None:
        return False
    doc = tab.get_document()
    lang = doc.get_language()
    if lang is not None and lang.get_id() in ("markdown", "pandoc", "md"):
        return True
    location = doc.get_location()
    if location is None:
        return False
    path = location.get_path()
    return bool(path) and path.lower().endswith(MARKDOWN_EXTS)


class WindowHelper(GObject.Object):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.config = config.load_config()
        self._load_renderers()
        self._panel = None
        self._widget = None
        self._is_webkit = False
        self._visible = False
        self._pending_id = None
        self._scroll_handler = None

        self._action = Gio.SimpleAction.new(ACTION_NAME, None)
        self._action.connect("activate", self._on_toggle)
        window.add_action(self._action)
        self._add_accel()

        self._build_widget()
        self._install_panel()

        self._handlers = [
            window.connect("tab-added", self._on_tab_added),
            window.connect("active-tab-changed", self._on_tab_changed),
        ]
        for tab in window.get_documents():
            self._connect_tab(tab)

    # -- setup ------------------------------------------------------------

    def _load_renderers(self):
        config.load_user_renderers()

    def _add_accel(self):
        app = self.window.get_application()
        if app is not None:
            app.set_accels_for_action(
                "win." + ACTION_NAME, ["<Control><Alt>m"])

    def _remove_accel(self):
        app = self.window.get_application()
        if app is not None:
            app.set_accels_for_action("win." + ACTION_NAME, [])

    def _build_widget(self):
        self._widget, self._is_webkit = create_preview()

    def _install_panel(self):
        panel = self.window.get_bottom_panel()
        if panel is None:
            return
        self._panel = panel
        try:
            panel.add_item(
                self._widget, "MarkdownPreview", "Markdown Preview",
                None)
        except TypeError:
            try:
                panel.add_item(self._widget, "Markdown Preview")
            except TypeError:
                panel.add_item(self._widget)

    # -- document tracking -------------------------------------------------

    def _on_tab_added(self, _window, tab):
        self._connect_tab(tab)

    def _on_tab_changed(self, _window, tab):
        self._cancel_pending()
        if self._visible and _is_markdown_tab(tab):
            self.render_soon()

    def _connect_tab(self, tab):
        doc = tab.get_document()
        tab.connect("notify::document", self._on_doc_swapped)
        self._connect_doc(doc)

    def _on_doc_swapped(self, tab, _pspec):
        self._connect_doc(tab.get_document())

    def _connect_doc(self, doc):
        handler_ids = []
        handler_ids.append(doc.connect("changed", self._on_doc_changed))
        handler_ids.append(doc.connect("loaded", self._on_doc_changed))
        doc.set_data("mdp-handler-ids", handler_ids)

    # -- rendering ---------------------------------------------------------

    def _on_doc_changed(self, doc, *args):
        if not self._visible or not _is_markdown_tab(self.window.get_active_tab()):
            return
        self._cancel_pending()
        delay = max(50, int(self.config.get("refresh_ms", 250)))
        self._pending_id = GLib.timeout_add(delay, self._render_timeout, doc)

    def _cancel_pending(self):
        if self._pending_id is not None:
            GLib.source_remove(self._pending_id)
            self._pending_id = None

    def _render_timeout(self, doc):
        self._pending_id = None
        if doc is self.window.get_active_document():
            self.render()
        return GLib.SOURCE_REMOVE

    def render_soon(self):
        doc = self.window.get_active_document()
        if doc is not None:
            self._on_doc_changed(doc)

    def render(self):
        tab = self.window.get_active_tab()
        if not _is_markdown_tab(tab):
            return
        doc = tab.get_document()
        start, end = doc.get_bounds()
        try:
            text = doc.get_text(start, end, True)
        except TypeError:
            text = doc.get_text(start, end)

        renderer = get_renderer(self.config)
        try:
            body = renderer.render(text)
        except Exception:
            body = "<p><strong>Renderer error.</strong> See the console output "
            body += "or switch <code>renderer</code> to <code>fallback</code> "
            body += "in the config file.</p>"

        css = self._resolve_css()
        page = render_page(body, css)
        base_uri = None
        location = doc.get_location()
        if location is not None:
            path = location.get_path()
            if path:
                from pathlib import Path as _Path
                base_uri = file_uri(_Path(path).parent)

        fraction = None
        if self._is_webkit and self.config.get("sync_scroll", True):
            fraction = self._widget.scroll_fraction()
        self._widget.show_html(page, base_uri)
        if fraction is not None:
            GLib.idle_add(self._widget.set_scroll_fraction, fraction)

    def _resolve_css(self):
        theme = self.config.get("theme", "auto")
        if theme == "auto":
            gtk_settings = self.window.get_settings()
            if gtk_settings.get_property("gtk-application-prefer-dark-theme"):
                theme = "dark"
            else:
                theme = "default"
        return config.load_css(theme)

    # -- panel toggle --------------------------------------------------------

    def _on_toggle(self, _action, _param):
        self._visible = not self._visible
        self._set_panel_active(self._visible)
        if self._visible:
            self.render()

    def _set_panel_active(self, active):
        panel = self._panel
        if panel is None:
            return
        try:
            panel.set_active(self._widget, active)
            return
        except (AttributeError, TypeError):
            pass
        if active:
            try:
                panel.activate_item(self._widget)
            except TypeError:
                panel.activate_item(self._widget, True)
        else:
            try:
                panel.set_visible(False)
            except (AttributeError, TypeError):
                pass

    # -- teardown ------------------------------------------------------------

    def deactivate(self):
        self._cancel_pending()
        if self._scroll_handler is not None:
            self._scroll_handler.disconnect()
            self._scroll_handler = None
        for handler in self._handlers:
            self.window.disconnect(handler)
        self._handlers = []
        self._remove_accel()
        self.window.remove_action(ACTION_NAME)
        if self._panel is not None:
            try:
                self._panel.remove_item(self._widget)
            except (AttributeError, TypeError):
                pass


class MarkdownPreviewPlugin(GObject.Object, Gedit.WindowActivatable):
    __gtype_name__ = "MarkdownPreviewPlugin"

    window = GObject.Property(type=Gedit.Window)

    def __init__(self):
        super().__init__()
        self.helper = None

    def do_activate(self):
        self.helper = WindowHelper(self.window)

    def do_deactivate(self):
        if self.helper is not None:
            self.helper.deactivate()
            self.helper = None

    def do_update_state(self):
        pass
