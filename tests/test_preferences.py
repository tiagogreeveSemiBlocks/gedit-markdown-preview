"""Tests for the in-gedit preferences dialog and config file handling."""

import json
import os
import tempfile
import unittest

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from gi.repository import Gtk  # noqa: E402

from markdown_preview import config  # noqa: E402
from markdown_preview.preferences import PreferencesDialog  # noqa: E402


class ConfigFileTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MARKDOWN_PREVIEW_CONFIG_DIR")
        os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._tmp.name

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CONFIG_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._old

    def test_load_config_creates_default_file(self):
        path = config.config_path()
        self.assertFalse(path.exists())
        cfg = config.load_config()
        self.assertTrue(path.exists())
        on_disk = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk, cfg)
        self.assertEqual(on_disk["panel_side"], "bottom")

    def test_save_config_round_trip(self):
        cfg = config.load_config()
        cfg["panel_side"] = "side"
        cfg["allow_file_access"] = False
        self.assertTrue(config.save_config(cfg))
        reloaded = config.load_config()
        self.assertEqual(reloaded["panel_side"], "side")
        self.assertIs(reloaded["allow_file_access"], False)


class PreferencesDialogTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MARKDOWN_PREVIEW_CONFIG_DIR")
        os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._tmp.name

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CONFIG_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._old

    def test_dialog_builds_with_current_config(self):
        dialog = PreferencesDialog()
        self.assertTrue(dialog.widgets["allow_file_access"].get_active())
        self.assertEqual(dialog.widgets["panel_side"].get_active_text(),
                         "bottom")
        self.assertEqual(dialog.widgets["refresh_ms"].get_value(), 250.0)

    def test_save_writes_changes(self):
        dialog = PreferencesDialog()
        dialog.widgets["allow_file_access"].set_active(False)
        dialog.widgets["clear_on_non_markdown"].set_active(False)
        dialog.widgets["panel_side"].set_active(1)
        dialog.widgets["theme"].set_active(2)
        dialog.widgets["refresh_ms"].set_value(400)
        dialog.dialog._response = Gtk.ResponseType.OK

        self.assertTrue(dialog.run())
        self.assertTrue(dialog.dialog.destroyed)

        on_disk = json.loads(
            config.config_path().read_text(encoding="utf-8"))
        self.assertIs(on_disk["allow_file_access"], False)
        self.assertIs(on_disk["clear_on_non_markdown"], False)
        self.assertEqual(on_disk["panel_side"], "side")
        self.assertEqual(on_disk["theme"], "dark")
        self.assertEqual(on_disk["refresh_ms"], 400)

    def test_cancel_does_not_write(self):
        dialog = PreferencesDialog()
        dialog.widgets["panel_side"].set_active(1)
        dialog.dialog._response = Gtk.ResponseType.CANCEL

        self.assertFalse(dialog.run())
        on_disk = json.loads(
            config.config_path().read_text(encoding="utf-8"))
        self.assertEqual(on_disk["panel_side"], "bottom")


if __name__ == "__main__":
    unittest.main()
