"""Preferences UI for the Markdown Preview plugin.

The form is exposed twice, on purpose:

- ``build_form`` builds the settings grid and is used by the plugin's
  ``do_create_configure_widget`` (PeasGtk.Configurable), which is how gedit
  natively hosts plugin preferences: hamburger menu -> Preferences ->
  Plugins -> Markdown Preview -> gear/Preferences button.
- ``PreferencesDialog`` wraps the same form in a standalone dialog, reachable
  from the gear button in the preview or Ctrl+Alt+P.

Any change is saved to config.json immediately and broadcast with
``config.notify_config_changed``, so running windows pick it up live
(panel-side changes need a gedit restart).
"""

import sys

from .compat import GTK4, Gtk, box_pack, show_all  # noqa: F401
from . import config

PANEL_SIDES = ("bottom", "side")
THEMES = ("auto", "default", "dark")
RENDER_MODES = ("auto", "manual")
SPHINX_MODES = ("auto", "off")
CHECK_KEYS = (
    ("allow_file_access", "Load local files (needed for relative images)"),
    ("clear_on_non_markdown", "Empty preview on non-Markdown tabs"),
    ("sync_scroll", "Keep scroll position across re-renders"),
)
TRUE_STRINGS = ("true", "1", "yes", "on")


def _log(message):
    sys.stderr.write("markdown-preview: %s\n" % message)


class SettingsForm:
    """Grid of widgets for the config keys, with a collect() callback."""

    def __init__(self, cfg=None, on_change=None):
        self.config = cfg if cfg is not None else config.load_config()
        self.on_change = on_change
        self.widgets = {}
        self.widget = Gtk.Grid()
        try:
            self.widget.set_row_spacing(8)
            self.widget.set_column_spacing(12)
            self.widget.set_border_width(12)
        except Exception:
            pass
        row = 0
        for key, label in CHECK_KEYS:
            row = self._add_check(row, key, label)
        row = self._add_combo(row, "panel_side", "Panel", PANEL_SIDES)
        row = self._add_combo(row, "render_mode", "Render mode", RENDER_MODES)
        row = self._add_combo(row, "sphinx_mode", "Sphinx", SPHINX_MODES)
        row = self._add_combo(row, "theme", "Theme", THEMES)
        self._add_spin(row, "refresh_ms", "Re-render delay (ms)",
                       50, 5000, 10)
        show_all(self.widget)

    def _attach(self, row, child, label=None):
        try:
            if label is not None:
                self.widget.attach(Gtk.Label(label=label), 0, row, 1, 1)
            self.widget.attach(child, 1, row, 1, 1)
        except Exception:
            pass

    def _emit(self):
        if self.on_change is not None:
            try:
                self.on_change(self.collect())
            except Exception:
                _log("applying settings change failed:")
                import traceback
                traceback.print_exc(file=sys.stderr)

    def _add_check(self, row, key, label):
        widget = Gtk.CheckButton(label=label)
        widget.set_active(bool(self.config.get(key, True)))
        widget.connect("toggled", lambda _w: self._emit())
        self.widgets[key] = widget
        self._attach(row, widget)
        return row + 1

    def _add_combo(self, row, key, label, values):
        widget = Gtk.ComboBoxText()
        for value in values:
            widget.append_text(value)
        current = str(self.config.get(key, values[0]))
        try:
            widget.set_active(list(values).index(current))
        except (ValueError, TypeError):
            widget.set_active(0)
        widget.connect("changed", lambda _w: self._emit())
        self.widgets[key] = widget
        self._attach(row, widget, label)
        return row + 1

    def _add_spin(self, row, key, label, low, high, step):
        widget = Gtk.SpinButton.new_with_range(low, high, step)
        try:
            widget.set_value(float(self.config.get(key, low)))
        except (TypeError, ValueError):
            widget.set_value(float(low))
        widget.connect("value-changed", lambda _w: self._emit())
        self.widgets[key] = widget
        self._attach(row, widget, label)
        return row + 1

    def collect(self):
        cfg = dict(self.config)
        for key, _label in CHECK_KEYS:
            if key in self.widgets:
                cfg[key] = self.widgets[key].get_active()
        for key in ("panel_side", "theme", "render_mode", "sphinx_mode"):
            if key in self.widgets:
                value = self.widgets[key].get_active_text()
                if value:
                    cfg[key] = value
        if "refresh_ms" in self.widgets:
            cfg["refresh_ms"] = int(self.widgets["refresh_ms"].get_value())
        return cfg


def apply_settings(cfg):
    """Persist settings and push them to all running plugin windows."""
    saved = config.save_config(cfg)
    if saved:
        _log("settings saved to %s" % config.config_path())
    else:
        _log("saving settings failed")
    config.notify_config_changed(cfg if saved else None)
    return saved


def build_configure_widget():
    """Widget for gedit's native plugin-preferences area."""
    form = SettingsForm(on_change=apply_settings)
    return form.widget


class PreferencesDialog:
    """Standalone dialog wrapping the settings form."""

    def __init__(self, parent=None):
        self.form = SettingsForm(on_change=apply_settings)
        self.dialog = Gtk.Dialog(title="Markdown Preview Preferences")
        if parent is not None and not GTK4:
            try:
                self.dialog.set_transient_for(parent)
            except Exception:
                pass
        self.dialog.set_default_size(420, -1)
        try:
            self.dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        except Exception:
            pass
        box_pack(self.dialog.get_content_area(), self.form.widget)
        show_all(self.dialog)

    @property
    def widgets(self):
        return self.form.widgets

    def save(self):
        return apply_settings(self.form.collect())

    def run(self):
        if GTK4:
            try:
                self.dialog.present()
                return None
            except Exception:
                return None
        try:
            self.dialog.run()
        except Exception:
            pass
        try:
            self.dialog.destroy()
        except Exception:
            pass
        return None


def show_preferences(parent=None):
    return PreferencesDialog(parent).run()
