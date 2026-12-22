"""Headless lifecycle tests: run the plugin against fakes of the gedit 48 API.

These simulate window signals (including the argument-less gedit 48
variants), the TeplPanel/legacy panel APIs, documents and actions, so the
wiring bugs that previously only surfaced in a real gedit are caught here.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse
from urllib.request import url2pathname

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from markdown_preview import config  # noqa: E402
from markdown_preview import preview as preview_mod  # noqa: E402
from markdown_preview import renderers as renderers_mod  # noqa: E402
from markdown_preview.plugin import WindowHelper  # noqa: E402


def rendered_html(widget):
    """The HTML the widget last displayed, whichever preview backend ran."""
    if hasattr(widget, "view"):
        view = widget.view
        if view.last_load is None:
            return ""
        content, target = view.last_load
        if content is not None:
            return content
        if target and target.startswith("file://"):
            page = Path(url2pathname(urlparse(target).path))
            return page.read_text(encoding="utf-8")
        return ""
    return widget._path.read_text(encoding="utf-8")


class FakeSignalEmitter:
    def __init__(self):
        self._handlers = {}

    def connect(self, signal, callback):
        self._handlers.setdefault(signal, []).append(callback)
        return len(self._handlers[signal])

    def disconnect(self, handler_id):
        pass

    def emit(self, signal, *args):
        for callback in list(self._handlers.get(signal, [])):
            callback(self, *args)


class FakeDocument(FakeSignalEmitter):
    def __init__(self, text="# Hello\n\nSome *text*.\n", path="/tmp/test.md"):
        super().__init__()
        self._text = text
        self._location = FakeLocation(path) if path else None

    def get_language(self):
        if self._location and self._location.get_path().endswith(".md"):
            return FakeLanguage("markdown")
        return None

    def get_location(self):
        return self._location

    def get_bounds(self):
        return (None, None)

    def get_text(self, start, end, include_hidden=True):
        return self._text

    def set_text(self, text):
        self._text = text


class FakeTeplFile:
    """Mimics TeplFile: holds a GFile-ish location."""

    def __init__(self, location):
        self._location = location

    def get_location(self):
        return self._location


class FakeTeplStyleDocument(FakeSignalEmitter):
    """Document speaking the libgedit-gedit API (get_file, no get_location)."""

    def __init__(self, text="# Hello\n\nSome *text*.\n", path="/tmp/test.md"):
        super().__init__()
        self._text = text
        self._location = FakeLocation(path) if path else None

    def get_language(self):
        return None

    def get_file(self):
        if self._location is None:
            return None
        return FakeTeplFile(self._location)

    def get_bounds(self):
        return (None, None)

    def get_text(self, start, end, include_hidden=True):
        return self._text

    def set_text(self, text):
        self._text = text


class FakeLanguage:
    def __init__(self, lang_id):
        self._id = lang_id

    def get_id(self):
        return self._id


class FakeLocation:
    def __init__(self, path):
        self._path = path

    def get_path(self):
        return self._path


class FakeTab(FakeSignalEmitter):
    def __init__(self, document):
        super().__init__()
        self._document = document

    def get_document(self):
        return self._document


class FakeTeplPanel(FakeSignalEmitter):
    """Panel speaking the gedit 48 TeplPanel API."""

    def __init__(self):
        super().__init__()
        self.items = []
        self.active = "unset"
        self._visible = True
        self.active_item_name = None

    def add(self, item):
        self.items.append(item)

    def set_active(self, item):
        self.active = item
        self.active_item_name = item.name if item is not None else None

    def remove(self, item):
        self.items.remove(item)

    def get_visible(self):
        return self._visible

    def set_visible(self, visible):
        self._visible = visible

    def get_property(self, name):
        if name == "active-item-name":
            return self.active_item_name
        raise TypeError("Unknown property %s" % name)


class FakeLegacyPanel(FakeSignalEmitter):
    """Panel speaking the classic GeditPanel.add_item API."""

    def __init__(self):
        super().__init__()
        self.items = []
        self.active = "unset"
        self._visible = True

    def add_item(self, widget, *args):
        self.items.append(widget)

    def set_active(self, widget, active):
        self.active = widget if active else None

    def remove_item(self, widget):
        self.items.remove(widget)

    def get_visible(self):
        return self._visible

    def set_visible(self, visible):
        self._visible = visible


class FakeDumbPanel(FakeSignalEmitter):
    """Panel with no usable API at all."""


class FakeWindow(FakeSignalEmitter):
    def __init__(self, documents, panel, side_panel=None):
        super().__init__()
        self._documents = documents
        self._tabs = [FakeTab(doc) for doc in documents]
        self._active_tab = self._tabs[0] if self._tabs else None
        self._panel = panel
        self._side_panel = side_panel
        self.actions = {}

    def get_bottom_panel(self):
        return self._panel

    def get_side_panel(self):
        return self._side_panel

    def switch_tab(self, tab):
        self._active_tab = tab
        self.emit("active-tab-changed")

    def get_documents(self):
        return self._documents

    def get_active_tab(self):
        return self._active_tab

    def get_active_document(self):
        tab = self.get_active_tab()
        if tab is not None:
            return tab.get_document()
        return self._documents[0] if self._documents else None

    def add_action(self, action):
        self.actions[action.name] = action

    def remove_action(self, name):
        self.actions.pop(name, None)

    def get_application(self):
        return None

    def trigger_toggle(self):
        self.actions["markdown-preview-toggle"].emit("activate", None)


class FakeStartupWindow(FakeWindow):
    """gedit 48 at startup: the file's tab opens after plugin activation and
    only the argument-less active-tab-changed signal is emitted."""

    def __init__(self, panel):
        super().__init__([], panel)

    def open_tab(self, document):
        self._tabs = [FakeTab(document)]
        self._active_tab = self._tabs[0]
        self.emit("active-tab-changed")


class PluginLifecycleTest(unittest.TestCase):
    def setUp(self):
        import markdown_preview.preview as preview_mod
        patcher = mock.patch.object(preview_mod.subprocess, "Popen")
        patcher.start()
        self.addCleanup(patcher.stop)
        # Rendered-HTML assertions are written against the fallback
        # renderer; pin it so the tests do not depend on whether
        # python3-markdown happens to be installed.
        self._markdown_renderer = renderers_mod.RENDERERS.pop("markdown", None)
        self.addCleanup(self._restore_markdown_renderer)

    def _restore_markdown_renderer(self):
        if self._markdown_renderer is not None:
            renderers_mod.RENDERERS["markdown"] = self._markdown_renderer

    def test_tepl_panel_full_lifecycle(self):
        doc = FakeDocument()
        panel = FakeTeplPanel()
        window = FakeWindow([doc], panel)

        helper = WindowHelper(window)
        self.assertEqual(helper._panel_mode, "tepl")
        self.assertEqual(len(panel.items), 1)

        window.trigger_toggle()
        self.assertTrue(helper._visible)
        self.assertIs(panel.active, panel.items[0])
        self.assertEqual(panel.active_item_name, "markdown-preview")
        self.assertTrue(panel.get_visible())

        window.trigger_toggle()
        self.assertFalse(helper._visible)
        self.assertFalse(panel.get_visible())

        window.trigger_toggle()
        self.assertTrue(helper._visible)
        self.assertTrue(panel.get_visible())

        helper.deactivate()
        self.assertEqual(panel.items, [])

    def test_edit_renders_without_toggle(self):
        doc = FakeDocument()
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        widget = window._panel.items[0].widget
        doc.set_text("# Auto heading\n")
        doc.emit("changed", None)

        self.assertIn("<h1>Auto heading</h1>",
                      rendered_html(widget))
        helper.deactivate()

    def test_startup_tab_renders_on_edit_without_tab_added(self):
        doc = FakeTeplStyleDocument("# Startup doc\n")
        panel = FakeTeplPanel()
        window = FakeStartupWindow(panel)
        helper = WindowHelper(window)

        window.open_tab(doc)
        widget = panel.items[0].widget
        self.assertIn("<h1>Startup doc</h1>",
                      rendered_html(widget))

        doc.set_text("# Edited after startup\n")
        doc.emit("changed")

        self.assertIn("<h1>Edited after startup</h1>",
                      rendered_html(widget))
        helper.deactivate()

    def test_initial_render_on_activate(self):
        doc = FakeDocument("# First\n")
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        widget = window._panel.items[0].widget
        self.assertIn("<h1>First</h1>",
                      rendered_html(widget))
        helper.deactivate()

    def test_legacy_panel_fallback(self):
        window = FakeWindow([FakeDocument()], FakeLegacyPanel())
        helper = WindowHelper(window)
        self.assertEqual(helper._panel_mode, "legacy")
        self.assertEqual(len(window._panel.items), 1)
        helper.deactivate()

    def test_dumb_panel_falls_back_to_browser(self):
        window = FakeWindow([FakeDocument()], FakeDumbPanel())
        helper = WindowHelper(window)
        self.assertEqual(helper._panel_mode, "browser")
        window.trigger_toggle()
        helper.deactivate()

    def test_argumentless_signals_are_tolerated(self):
        doc = FakeDocument()
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        window.emit("tab-added")
        window.emit("active-tab-changed")
        window.emit("active-tab-changed", None)
        window.emit("tab-added", FakeTab(doc))
        helper.deactivate()

    def test_tepl_style_document_is_detected_and_rendered(self):
        doc = FakeTeplStyleDocument("# Via get_file\n")
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        widget = window._panel.items[0].widget
        self.assertIn("<h1>Via get_file</h1>",
                      rendered_html(widget))
        helper.deactivate()

    def test_toggle_action_registered(self):
        window = FakeWindow([FakeDocument()], FakeTeplPanel())
        helper = WindowHelper(window)
        self.assertIn("markdown-preview-toggle", window.actions)
        helper.deactivate()

    def test_side_panel_setting_uses_side_panel(self):
        panel = FakeTeplPanel()
        window = FakeWindow([FakeDocument()], FakeTeplPanel(),
                            side_panel=panel)
        helper = WindowHelper(window, {"panel_side": "side"})
        self.assertEqual(helper._panel_side, "side")
        self.assertIs(helper._panel, panel)
        self.assertEqual(len(panel.items), 1)
        helper.deactivate()

    def test_side_panel_setting_falls_back_to_bottom(self):
        window = FakeWindow([FakeDocument()], FakeTeplPanel())
        helper = WindowHelper(window, {"panel_side": "side"})
        self.assertEqual(helper._panel_side, "bottom")
        self.assertEqual(len(window._panel.items), 1)
        helper.deactivate()

    def test_bottom_panel_is_default(self):
        panel = FakeTeplPanel()
        window = FakeWindow([FakeDocument()], panel,
                            side_panel=FakeTeplPanel())
        helper = WindowHelper(window)
        self.assertEqual(helper._panel_side, "bottom")
        self.assertIs(helper._panel, panel)
        helper.deactivate()

    def test_switch_to_non_markdown_clears_preview(self):
        md = FakeDocument("# Keep me\n")
        txt = FakeDocument("plain text", path="/tmp/notes.txt")
        window = FakeWindow([md, txt], FakeTeplPanel())
        helper = WindowHelper(window)

        widget = window._panel.items[0].widget
        self.assertIn("<h1>Keep me</h1>", rendered_html(widget))

        window.switch_tab(window._tabs[1])
        self.assertNotIn("<h1>", rendered_html(widget))

        window.switch_tab(window._tabs[0])
        self.assertIn("<h1>Keep me</h1>", rendered_html(widget))
        helper.deactivate()

    def test_relative_images_are_inlined(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            diagrams = Path(tmp) / "diagrams"
            diagrams.mkdir()
            (diagrams / "fd.svg").write_bytes(b"<svg>diagram</svg>")
            doc = FakeDocument(
                "# Doc\n\n![D](diagrams/fd.svg)\n", path=str(Path(tmp) / "t.md"))
            window = FakeWindow([doc], FakeTeplPanel())
            helper = WindowHelper(window)

            widget = window._panel.items[0].widget
            html = rendered_html(widget)
            self.assertIn("data:image/svg+xml;base64,", html)
            self.assertNotIn('src="diagrams/fd.svg"', html)
            helper.deactivate()

    def test_config_change_propagates_to_helper(self):
        doc = FakeDocument()
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        config.notify_config_changed(dict(helper.config,
                                          allow_file_access=False))
        self.assertIs(helper.config["allow_file_access"], False)
        helper.deactivate()

    def test_panel_side_change_moves_the_panel(self):
        doc = FakeDocument()
        bottom = FakeTeplPanel()
        side = FakeTeplPanel()
        window = FakeWindow([doc], bottom, side_panel=side)
        helper = WindowHelper(window, {"panel_side": "bottom"})
        self.assertIs(helper._panel, bottom)
        self.assertEqual(len(bottom.items), 1)

        config.notify_config_changed({"panel_side": "side"})

        self.assertIs(helper._panel, side)
        self.assertEqual(helper._panel_side, "side")
        self.assertEqual(len(side.items), 1)
        self.assertEqual(bottom.items, [])
        helper.deactivate()

    def test_native_configure_widget(self):
        from markdown_preview.plugin import MarkdownPreviewPlugin
        plugin = MarkdownPreviewPlugin()
        widget = plugin.do_create_configure_widget()
        self.assertIsNotNone(widget)

    def test_relative_image_in_parent_dir_is_inlined(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            docs.mkdir()
            diagrams = Path(tmp) / "diagrams"
            diagrams.mkdir()
            (diagrams / "fd.svg").write_bytes(b"<svg>d</svg>")
            doc = FakeDocument("![D](diagrams/fd.svg)\n",
                               path=str(docs / "t.md"))
            window = FakeWindow([doc], FakeTeplPanel())
            helper = WindowHelper(window)

            html = rendered_html(window._panel.items[0].widget)
            self.assertIn("data:image/svg+xml;base64,", html)
            helper.deactivate()

    def test_scroll_fraction_is_restored_after_rerender(self):
        doc = FakeDocument("# First\n")
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)
        widget = window._panel.items[0].widget

        widget.view._title = "mdp:0.5000"
        doc.set_text("# First edited\n")
        doc.emit("changed")

        self.assertTrue(any("scrollTo(0, 0.500000" in script
                            for script in widget.view.scripts))
        helper.deactivate()


if __name__ == "__main__":
    unittest.main()


class ManualRenderModeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MARKDOWN_PREVIEW_CONFIG_DIR")
        os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._tmp.name
        self.addCleanup(self._restore_env)
        cfg = config.load_config()
        cfg["render_mode"] = "manual"
        cfg["allow_file_access"] = False
        config.save_config(cfg)

        self._markdown_renderer = renderers_mod.RENDERERS.pop("markdown", None)
        self.addCleanup(self._restore_markdown_renderer)

    def _restore_env(self):
        if self._old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CONFIG_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._old

    def _restore_markdown_renderer(self):
        if self._markdown_renderer is not None:
            renderers_mod.RENDERERS["markdown"] = self._markdown_renderer

    def test_edit_does_not_rerender_in_manual_mode(self):
        doc = FakeDocument()
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        widget = window._panel.items[0].widget
        doc.set_text("# Manual heading\n")
        doc.emit("changed", None)
        self.assertNotIn("Manual heading", rendered_html(widget))
        helper.deactivate()

    def test_refresh_button_rerenders_in_manual_mode(self):
        doc = FakeDocument()
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        widget = window._panel.items[0].widget
        doc.set_text("# Manual heading\n")
        self.assertIsNotNone(widget.refresh_button)
        widget.refresh_button.emit("clicked")
        self.assertIn("Manual heading", rendered_html(widget))
        helper.deactivate()

    def test_loaded_still_renders_in_manual_mode(self):
        doc = FakeDocument()
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        widget = window._panel.items[0].widget
        doc.set_text("# Loaded doc\n")
        doc.emit("loaded")
        self.assertIn("Loaded doc", rendered_html(widget))
        helper.deactivate()


class CachePageLocationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
        os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = str(
            Path(self._tmp.name) / "cache")
        self.addCleanup(self._restore_cache_env)
        self._markdown_renderer = renderers_mod.RENDERERS.pop("markdown", None)
        self.addCleanup(self._restore_markdown_renderer)

    def _restore_cache_env(self):
        if self._old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CACHE_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = self._old

    def _restore_markdown_renderer(self):
        if self._markdown_renderer is not None:
            renderers_mod.RENDERERS["markdown"] = self._markdown_renderer

    def test_render_leaves_document_directory_clean(self):
        doc_dir = Path(self._tmp.name) / "docs"
        (doc_dir / "sub").mkdir(parents=True)
        (doc_dir / "sub" / "pic.svg").write_text("<svg/>")
        doc = FakeDocument(
            "# Hello\n\n![pic](sub/pic.svg)\n",
            path=str(doc_dir / "test.md"))
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        helper.render()
        widget = window._panel.items[0].widget
        html = rendered_html(widget)
        self.assertIn("<h1>Hello</h1>", html)
        self.assertIn("data:image/svg+xml", html)
        leftovers = [p.name for p in doc_dir.rglob("*")]
        self.assertNotIn(preview_mod.PAGE_FILE_NAME, leftovers)
        self.assertTrue(
            (Path(self._tmp.name) / "cache"
             / preview_mod.PAGE_FILE_NAME).exists())
        helper.deactivate()


class RstIncludeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
        os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = str(
            Path(self._tmp.name) / "cache")
        self.addCleanup(self._restore_cache_env)
        self._markdown_renderer = renderers_mod.RENDERERS.pop("markdown", None)
        self.addCleanup(self._restore_markdown_renderer)
        from markdown_preview import renderers as rm
        if not rm._HAS_DOCUTILS:
            self.skipTest("docutils not installed")

    def _restore_cache_env(self):
        if self._old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CACHE_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = self._old

    def _restore_markdown_renderer(self):
        if self._markdown_renderer is not None:
            renderers_mod.RENDERERS["markdown"] = self._markdown_renderer

    def test_rst_include_resolves_against_document_path(self):
        doc_dir = Path(self._tmp.name) / "docs"
        doc_dir.mkdir()
        (doc_dir / "part.txt").write_text("included body")
        doc = FakeDocument(
            ".. include:: part.txt\n",
            path=str(doc_dir / "main.rst"))
        window = FakeWindow([doc], FakeTeplPanel())
        helper = WindowHelper(window)

        helper.render()
        html = rendered_html(window._panel.items[0].widget)
        self.assertIn("included body", html)
        helper.deactivate()
