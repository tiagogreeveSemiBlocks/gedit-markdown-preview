"""Window activatable wiring: panel, actions, debounced re-render."""

import inspect
import sys
import traceback

from .compat import GEDIT_MAJOR, GEDIT_MINOR, GTK4, GTK_DEP, GTK_MISMATCH, GTK_SOURCE, Gdk, Gedit, Gio, GLib, GObject, Gtk, PeasGtk, Tepl  # noqa: F401
from . import config, sphinx as sphinx_mod
from .images import inline_images
from .preferences import show_preferences
from .preview import WEBKIT, BrowserPreview, create_preview, file_uri
from .renderers import get_renderer, render_page

MARKDOWN_EXTS = (".md", ".markdown", ".mdown", ".mkd")
RST_EXTS = (".rst", ".rest")
ACTION_NAME = "markdown-preview-toggle"
PREFS_ACTION_NAME = "markdown-preview-preferences"
PANEL_ITEM_NAME = "markdown-preview"
PLUGIN_VERSION = "1.6.0"


def _log(message):
    sys.stderr.write("markdown-preview: %s\n" % message)


def _doc_location(doc):
    """Get the document's GFile across gedit versions.

    Old gedit exposes GeditDocument.get_location(); libgedit-gedit
    (gedit 46+) is Tepl-based and exposes get_file().get_location().
    """
    getter = getattr(doc, "get_location", None)
    if getter is not None:
        try:
            return getter()
        except Exception:
            pass
    file_getter = getattr(doc, "get_file", None)
    if file_getter is not None:
        try:
            file_obj = file_getter()
            if file_obj is not None and hasattr(file_obj, "get_location"):
                return file_obj.get_location()
        except Exception:
            pass
    try:
        return doc.get_property("location")
    except Exception:
        return None


def _tab_format(tab):
    """Return the preview format of the tab's document: 'rst' or 'markdown'."""
    if tab is None:
        return "markdown"
    doc = tab.get_document()
    location = _doc_location(doc)
    if location is not None:
        try:
            path = location.get_path()
        except Exception:
            path = None
        if path and path.lower().endswith(RST_EXTS):
            return "rst"
    try:
        lang = doc.get_language()
    except Exception:
        lang = None
    if lang is not None and lang.get_id() in ("rst", "restructuredtext"):
        return "rst"
    return "markdown"


def _accepts_source_path(renderer):
    """Whether renderer.render takes a source_path kwarg (rst does)."""
    try:
        params = inspect.signature(renderer.render).parameters
    except (TypeError, ValueError):
        return False
    return "source_path" in params


def _is_markdown_tab(tab):
    """True when the tab is previewable (Markdown or reStructuredText)."""
    if tab is None:
        return False
    doc = tab.get_document()
    location = _doc_location(doc)
    if location is not None:
        try:
            path = location.get_path()
        except Exception:
            path = None
        if path and (path.lower().endswith(MARKDOWN_EXTS)
                     or path.lower().endswith(RST_EXTS)):
            return True
    try:
        lang = doc.get_language()
    except Exception:
        lang = None
    return lang is not None and lang.get_id() in (
        "markdown", "pandoc", "md", "rst", "restructuredtext")


class WindowHelper(GObject.Object):
    def __init__(self, window, config_override=None):
        super().__init__()
        self.window = window
        self.config = (config_override if config_override is not None
                       else config.load_config())
        self._load_renderers()
        self._panel = None
        self._panel_item = None
        self._panel_mode = None
        self._panel_side = None
        self._widget = None
        self._is_webkit = False
        self._visible = False
        self._pending_id = None
        self._accel_group = None
        self._connected_docs = set()
        self._connected_tabs = set()

        self._action = Gio.SimpleAction.new(ACTION_NAME, None)
        self._action.connect("activate", self._on_toggle)
        window.add_action(self._action)
        self._prefs_action = Gio.SimpleAction.new(PREFS_ACTION_NAME, None)
        self._prefs_action.connect("activate", self._on_preferences)
        window.add_action(self._prefs_action)
        self._add_accel()

        self._build_widget()
        self._install_panel()
        config.on_config_change(self._on_config_changed)

        self._handlers = []
        for signal, callback in (
            ("tab-added", self._on_tab_added),
            ("active-tab-changed", self._on_tab_changed),
        ):
            try:
                self._handlers.append(window.connect(signal, callback))
            except (AttributeError, TypeError):
                pass
        for doc in window.get_documents():
            self._connect_doc(doc)

        _log("plugin v%s | gedit=%s.%s gtk=%s(%s dep=%s%s) tepl=%s "
             "panel=%s panel_mode=%s webkit=%s"
             % (PLUGIN_VERSION,
                GEDIT_MAJOR, GEDIT_MINOR, 4 if GTK4 else 3, GTK_SOURCE, GTK_DEP,
                " MISMATCH" if GTK_MISMATCH else "",
                "yes" if Tepl is not None else "no",
                self._panel_side or "none", self._panel_mode or "none",
                WEBKIT or "unavailable"))

        GLib.idle_add(self._initial_render)

    # -- setup ------------------------------------------------------------

    def _load_renderers(self):
        config.load_user_renderers()

    def _add_accel(self):
        if not GTK4 and Gdk is not None:
            try:
                group = Gtk.AccelGroup()
                self.window.add_accel_group(group)
                mods = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK
                group.connect(Gdk.keyval_from_name("m"), mods, 0,
                              self._on_accel_activated)
                group.connect(Gdk.keyval_from_name("p"), mods, 0,
                              self._on_prefs_accel_activated)
                self._accel_group = group
                _log("shortcuts Ctrl+Alt+M (toggle) and Ctrl+Alt+P "
                     "(preferences) registered via window AccelGroup")
                return
            except Exception:
                self._accel_group = None
        app = self.window.get_application()
        if app is not None:
            app.set_accels_for_action(
                "win." + ACTION_NAME, ["<Control><Alt>m"])
            app.set_accels_for_action(
                "win." + PREFS_ACTION_NAME, ["<Control><Alt>p"])
            _log("shortcuts registered via application accels")
        else:
            _log("no application object; shortcuts not registered "
                 "(preview still renders; use the panel tab)")

    def _on_accel_activated(self, group, acceleratable, keyval, modifier):
        self._on_toggle(None, None)
        return True

    def _on_prefs_accel_activated(self, group, acceleratable, keyval,
                                  modifier):
        self._on_preferences()
        return True

    def _remove_accel(self):
        if self._accel_group is not None:
            try:
                self.window.remove_accel_group(self._accel_group)
            except Exception:
                pass
            self._accel_group = None
        else:
            app = self.window.get_application()
            if app is not None:
                app.set_accels_for_action("win." + ACTION_NAME, [])

    def _build_widget(self):
        self._widget, self._is_webkit = create_preview(
            self.config, on_preferences=self._on_preferences,
            on_refresh=self.render)

    def _on_preferences(self, *args):
        app = self.window.get_application()
        if app is not None:
            try:
                app.activate_action("preferences", None)
                return
            except Exception:
                pass
        try:
            show_preferences(self.window)
        except Exception:
            _log("could not open preferences:")
            traceback.print_exc(file=sys.stderr)

    def _pick_panel(self):
        """Return (panel, side) honouring the panel_side config setting."""
        if str(self.config.get("panel_side", "bottom")).lower() == "side":
            getter = getattr(self.window, "get_side_panel", None)
            if getter is not None:
                try:
                    panel = getter()
                except Exception:
                    panel = None
                if panel is not None:
                    return panel, "side"
        getter = getattr(self.window, "get_bottom_panel", None)
        if getter is None:
            return None, None
        try:
            return getter(), "bottom"
        except Exception:
            return None, None

    def _install_panel(self):
        panel, side = self._pick_panel()
        self._panel = panel
        self._panel_side = side
        if panel is None:
            self._fallback_to_browser()
            return

        item = None
        if Tepl is not None and hasattr(Tepl, "PanelItem") \
                and hasattr(Tepl.PanelItem, "new"):
            try:
                item = Tepl.PanelItem.new(
                    self._widget, PANEL_ITEM_NAME, "Markdown Preview",
                    None, 0)
            except Exception:
                item = None

        if item is not None:
            for add, mode in (
                (lambda: panel.add(item), "tepl"),
                (lambda: Tepl.Panel.do_add(panel, item), "tepl-vfunc"),
            ):
                try:
                    add()
                    self._panel_item = item
                    self._panel_mode = mode
                    return
                except Exception:
                    continue

        for args, mode in (
            ((self._widget, PANEL_ITEM_NAME, "Markdown Preview", None), "legacy"),
            ((self._widget, "Markdown Preview"), "legacy"),
            ((self._widget,), "legacy"),
            ((self._widget, "markdown-preview", "Markdown Preview", None), "legacy-vfunc"),
            ((self._widget, "Markdown Preview"), "legacy-vfunc"),
        ):
            try:
                if mode == "legacy":
                    panel.add_item(*args)
                else:
                    Gedit.Panel.do_add_item(panel, *args)
                self._panel_mode = mode
                return
            except Exception:
                continue

        self._fallback_to_browser()

    def _fallback_to_browser(self):
        self._widget = BrowserPreview()
        self._is_webkit = False
        self._panel_mode = "browser"

    # -- document tracking -------------------------------------------------

    def _on_tab_added(self, *args):
        tab = self.window.get_active_tab()
        if tab is not None:
            self._connect_tab(tab)
            self.render_soon()

    def _on_tab_changed(self, *args):
        self._cancel_pending()
        tab = self.window.get_active_tab()
        if tab is None:
            return
        self._connect_tab(tab)
        if _is_markdown_tab(tab):
            self.render_soon()
        elif self.config.get("clear_on_non_markdown", True):
            self._show_empty()

    def _show_empty(self):
        try:
            self._widget.show_html(render_page("", self._resolve_css()), None)
        except Exception:
            traceback.print_exc(file=sys.stderr)

    def _connect_tab(self, tab):
        if tab is None or tab in self._connected_tabs:
            return
        self._connected_tabs.add(tab)
        try:
            tab.connect("notify::document", self._on_doc_swapped)
        except (AttributeError, TypeError):
            pass
        self._connect_doc(tab.get_document())

    def _on_doc_swapped(self, tab, _pspec):
        self._connect_doc(tab.get_document())

    def _connect_doc(self, doc):
        if doc is None or doc in self._connected_docs:
            return
        self._connected_docs.add(doc)
        try:
            doc.connect("changed", self._on_doc_edited)
            doc.connect("loaded", self._on_doc_changed)
        except (AttributeError, TypeError):
            self._connected_docs.discard(doc)

    # -- rendering ---------------------------------------------------------

    def _manual_render_mode(self):
        return str(self.config.get("render_mode", "auto")).lower() == "manual"

    def _on_doc_edited(self, doc, *args):
        if self._manual_render_mode():
            return
        self._on_doc_changed(doc)

    def _on_doc_changed(self, doc, *args):
        if not _is_markdown_tab(self.window.get_active_tab()):
            return
        self._auto_render(doc)

    def _auto_render(self, doc):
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
        if tab is None:
            return
        self.config = config.load_config()
        if not _is_markdown_tab(tab):
            _log("active document is not Markdown or reStructuredText; not rendering")
            return
        try:
            self._render_tab(tab)
        except Exception:
            _log("render failed:")
            traceback.print_exc(file=sys.stderr)

    def _render_tab(self, tab):
        doc = tab.get_document()
        start, end = doc.get_bounds()
        try:
            text = doc.get_text(start, end, True)
        except TypeError:
            text = doc.get_text(start, end)

        doc_path = None
        location = _doc_location(doc)
        if location is not None:
            try:
                doc_path = location.get_path()
            except Exception:
                doc_path = None

        if self._sphinx_enabled() and self._render_sphinx_page(doc_path):
            return

        renderer = get_renderer(self.config, _tab_format(tab))
        try:
            if doc_path and _accepts_source_path(renderer):
                body = renderer.render(text, source_path=doc_path)
            else:
                body = renderer.render(text)
        except Exception:
            body = "<p><strong>Renderer error.</strong> See the console output "
            body += "or switch <code>renderer</code> to <code>fallback</code> "
            body += "in the config file.</p>"

        css = self._resolve_css()
        page = render_page(body, css)
        base_uri = None
        doc_dir = None
        if doc_path:
            from pathlib import Path as _Path
            doc_dir = _Path(doc_path).parent
            base_uri = file_uri(doc_dir)

        if doc_dir is not None:
            page = inline_images(
                page, doc_dir,
                allow_file_access=self.config.get("allow_file_access", True))
        fraction = None
        if self._is_webkit and self.config.get("sync_scroll", True):
            fraction = self._widget.scroll_fraction()
        self._widget.show_html(page, base_uri)
        if fraction is not None:
            GLib.idle_add(self._widget.set_scroll_fraction, fraction)

    def _sphinx_enabled(self):
        return str(self.config.get("sphinx_mode", "auto")).lower() != "off"

    def _render_sphinx_page(self, doc_path):
        """Build the surrounding Sphinx project and show the current page.

        Returns False when doc_path is not part of a Sphinx project, sphinx
        is unavailable, the build produced no page for this document, or the
        display failed — the caller then falls back to the single-file
        renderer. Sphinx builds from disk, so the preview shows the saved
        file, not unsaved buffer edits.
        """
        if not doc_path:
            return False
        try:
            source_dir = sphinx_mod.find_project(doc_path)
            if source_dir is None:
                return False
            out_dir = sphinx_mod.build_dir_for(source_dir)
            rc = sphinx_mod.build(source_dir, out_dir)
            if rc != 0:
                _log("sphinx build failed (rc=%s); showing last good page "
                     "if one exists" % rc)
            page = sphinx_mod.output_page(doc_path, source_dir, out_dir)
            if page is None:
                return False
            fraction = None
            if self._is_webkit and self.config.get("sync_scroll", True):
                fraction = self._widget.scroll_fraction()
            self._widget.show_file(page)
            if fraction is not None:
                GLib.idle_add(self._widget.set_scroll_fraction, fraction)
            return True
        except Exception:
            _log("sphinx rendering failed; falling back to single-file render")
            traceback.print_exc(file=sys.stderr)
            return False

    def _resolve_css(self):
        theme = self.config.get("theme", "auto")
        if theme == "auto":
            settings = Gtk.Settings.get_default()
            if settings is not None and settings.get_property(
                    "gtk-application-prefer-dark-theme"):
                theme = "dark"
            else:
                theme = "default"
        return config.load_css(theme)

    # -- panel toggle --------------------------------------------------------

    def _initial_render(self, *args):
        self._connect_tab(self.window.get_active_tab())
        self.render_soon()
        return GLib.SOURCE_REMOVE

    def _on_toggle(self, _action, _param):
        self.render()
        if self._panel_mode == "browser":
            return
        if self._preview_front():
            _log("toggle -> hide (panel_mode=%s)" % self._panel_mode)
            self._hide_panel()
        else:
            _log("toggle -> show (panel_mode=%s)" % self._panel_mode)
            self._show_panel()

    def _preview_front(self):
        panel = self._panel
        if panel is None:
            return False
        try:
            if not panel.get_visible():
                return False
        except Exception:
            return self._visible
        if self._panel_item is not None:
            try:
                return panel.get_property("active-item-name") == PANEL_ITEM_NAME
            except Exception:
                pass
        return self._visible

    def _show_panel(self):
        panel = self._panel
        if panel is None:
            return
        try:
            panel.set_visible(True)
        except Exception:
            pass
        self._set_panel_active()
        self._visible = True

    def _hide_panel(self):
        panel = self._panel
        if panel is None:
            return
        try:
            panel.set_visible(False)
        except Exception:
            pass
        self._visible = False

    def _set_panel_active(self):
        panel = self._panel
        if panel is None:
            return
        if self._panel_mode in ("tepl", "tepl-vfunc") and self._panel_item is not None:
            try:
                panel.set_active(self._panel_item)
            except Exception:
                try:
                    Tepl.Panel.do_set_active(panel, self._panel_item)
                except Exception:
                    pass
            try:
                self._widget.set_visible(True)
            except Exception:
                pass
            return
        if self._panel_mode not in ("legacy", "legacy-vfunc"):
            return
        try:
            panel.set_active(self._widget, True)
            return
        except Exception:
            pass
        try:
            panel.activate_item(self._widget)
        except TypeError:
            panel.activate_item(self._widget, True)

    # -- teardown ------------------------------------------------------------

    def _remove_panel_item(self):
        if self._panel is None:
            return
        if self._panel_mode in ("tepl", "tepl-vfunc") and self._panel_item is not None:
            try:
                self._panel.remove(self._panel_item)
            except Exception:
                try:
                    Tepl.Panel.do_remove(self._panel, self._panel_item)
                except Exception:
                    pass
        elif self._panel_mode in ("legacy", "legacy-vfunc"):
            try:
                self._panel.remove_item(self._widget)
            except Exception:
                try:
                    Gedit.Panel.do_remove_item(self._panel, self._widget)
                except Exception:
                    pass

    def _reinstall_panel(self):
        """Move the preview to the panel the current panel_side asks for."""
        self._remove_panel_item()
        self._panel_item = None
        self._panel_mode = None
        self._panel_side = None
        self._panel = None
        self._install_panel()
        _log("panel moved to %s (panel_mode=%s)"
             % (self._panel_side, self._panel_mode))
        self.render()

    def _on_config_changed(self, cfg):
        old_side = self.config.get("panel_side", "bottom")
        self.config = dict(cfg)
        if self.config.get("panel_side", "bottom") != old_side:
            try:
                self._reinstall_panel()
            except Exception:
                _log("moving the panel failed; restart gedit to apply")
                traceback.print_exc(file=sys.stderr)

    def deactivate(self):
        self._cancel_pending()
        config.forget_config_change(self._on_config_changed)
        cleanup = getattr(self._widget, "cleanup", None)
        if cleanup is not None:
            try:
                cleanup()
            except Exception:
                pass
        for handler in self._handlers:
            try:
                self.window.disconnect(handler)
            except Exception:
                pass
        self._handlers = []
        self._remove_accel()
        self.window.remove_action(ACTION_NAME)
        self.window.remove_action(PREFS_ACTION_NAME)
        self._remove_panel_item()


_PLUGIN_BASES = (GObject.Object, Gedit.WindowActivatable)
if PeasGtk is not None:
    _PLUGIN_BASES = _PLUGIN_BASES + (PeasGtk.Configurable,)


class MarkdownPreviewPlugin(*_PLUGIN_BASES):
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

    def do_create_configure_widget(self):
        from .preferences import build_configure_widget
        return build_configure_widget()
