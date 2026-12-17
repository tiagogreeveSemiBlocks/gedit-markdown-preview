"""Tests for the settings form, the native configure widget and the dialog."""

import json
import os
import tempfile
import unittest

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from markdown_preview import config  # noqa: E402
from markdown_preview.preferences import (  # noqa: E402
    PreferencesDialog, SettingsForm, apply_settings, build_configure_widget)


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


class SettingsFormTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MARKDOWN_PREVIEW_CONFIG_DIR")
        os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._tmp.name
        config.load_config()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CONFIG_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._old

    def test_form_reflects_current_config(self):
        form = SettingsForm()
        self.assertTrue(form.widgets["allow_file_access"].get_active())
        self.assertEqual(form.widgets["panel_side"].get_active_text(),
                         "bottom")
        self.assertEqual(form.widgets["refresh_ms"].get_value(), 250.0)

    def test_changed_values_are_collected(self):
        form = SettingsForm()
        form.widgets["allow_file_access"].set_active(False)
        form.widgets["panel_side"].set_active(1)
        form.widgets["theme"].set_active(2)
        form.widgets["refresh_ms"].set_value(400)
        cfg = form.collect()
        self.assertIs(cfg["allow_file_access"], False)
        self.assertEqual(cfg["panel_side"], "side")
        self.assertEqual(cfg["theme"], "dark")
        self.assertEqual(cfg["refresh_ms"], 400)

    def test_apply_settings_writes_and_notifies(self):
        seen = []
        config.on_config_change(seen.append)
        self.addCleanup(config.forget_config_change, seen.append)

        form = SettingsForm()
        form.widgets["allow_file_access"].set_active(False)
        form.widgets["panel_side"].set_active(1)
        form.widgets["refresh_ms"].set_value(400)
        self.assertTrue(apply_settings(form.collect()))

        on_disk = json.loads(
            config.config_path().read_text(encoding="utf-8"))
        self.assertIs(on_disk["allow_file_access"], False)
        self.assertEqual(on_disk["panel_side"], "side")
        self.assertEqual(on_disk["refresh_ms"], 400)
        self.assertEqual(seen[-1]["panel_side"], "side")

    def test_native_configure_widget_builds(self):
        widget = build_configure_widget()
        self.assertIsNotNone(widget)


class PreferencesDialogTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("MARKDOWN_PREVIEW_CONFIG_DIR")
        os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._tmp.name
        config.load_config()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CONFIG_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = self._old

    def test_dialog_shares_the_form(self):
        dialog = PreferencesDialog()
        self.assertIn("allow_file_access", dialog.widgets)
        dialog.widgets["clear_on_non_markdown"].set_active(False)
        dialog.save()
        on_disk = json.loads(
            config.config_path().read_text(encoding="utf-8"))
        self.assertIs(on_disk["clear_on_non_markdown"], False)


if __name__ == "__main__":
    unittest.main()

    def test_render_mode_default_and_collected(self):
        form = SettingsForm()
        self.assertEqual(form.widgets["render_mode"].get_active_text(),
                         "auto")
        form.widgets["render_mode"].set_active(1)
        cfg = form.collect()
        self.assertEqual(cfg["render_mode"], "manual")
