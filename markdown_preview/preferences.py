"""Preferences dialog for the Markdown Preview plugin.

Edits the plugin's config.json from inside gedit: a gear button in the
preview (or Ctrl+Alt+P) opens it. Uses only widgets available in both GTK3
and GTK4; saving writes the config file, and panel changes take effect after
restarting gedit.
"""

import sys

from .compat import GTK4, Gtk, box_pack, show_all  # noqa: F401
from . import config

TRUE_STRINGS = ("true", "1", "yes", "on")


def _as_bool(value, default):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in TRUE_STRINGS
    return default


PANEL_SIDES = ("bottom", "side")
THEMES = ("auto", "default", "dark")


def _log(message):
    sys.stderr.write("markdown-preview: %s\n" % message)


class PreferencesDialog:
    """Build, run and apply the preferences dialog."""

    def __init__(self, parent=None):
        self.config = config.load_config()
        self.widgets = {}
        self.dialog = Gtk.Dialog(title="Markdown Preview Preferences")
        if parent is not None and not GTK4:
            try:
                self.dialog.set_transient_for(parent)
            except Exception:
                pass
        self.dialog.set_default_size(420, -1)
        self._add_buttons()
        self._build_form()

    def _add_buttons(self):
        try:
            self.dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
            self.dialog.add_button("Save", Gtk.ResponseType.OK)
        except Exception:
            pass

    def _build_form(self):
        area = self.dialog.get_content_area()
        try:
            area.set_border_width(12)
        except Exception:
            pass
        grid = Gtk.Grid()
        try:
            grid.set_row_spacing(8)
            grid.set_column_spacing(12)
        except Exception:
            pass
        box_pack(area, grid)

        row = 0
        row = self._add_check(grid, row, "allow_file_access",
                              "Load local files (needed for relative images)")
        row = self._add_check(grid, row, "clear_on_non_markdown",
                              "Empty preview on non-Markdown tabs")
        row = self._add_check(grid, row, "sync_scroll",
                              "Keep scroll position across re-renders")
        row = self._add_combo(grid, row, "panel_side", "Panel",
                              PANEL_SIDES)
        row = self._add_combo(grid, row, "theme", "Theme", THEMES)
        row = self._add_spin(grid, row, "refresh_ms",
                             "Re-render delay (ms)", 50, 5000, 10)
        show_all(self.dialog)

    def _next_row(self, grid, row, label):
        try:
            grid.attach(Gtk.Label(label=label), 0, row, 1, 1)
        except Exception:
            pass
        return row + 1

    def _add_check(self, grid, row, key, label):
        self._next_row(grid, row, "")
        widget = Gtk.CheckButton(label=label)
        widget.set_active(bool(self.config.get(key, True)))
        self.widgets[key] = widget
        try:
            grid.attach(widget, 1, row, 1, 1)
        except Exception:
            pass
        return row + 1

    def _add_combo(self, grid, row, key, label, values):
        self._next_row(grid, row, label)
        widget = Gtk.ComboBoxText()
        for value in values:
            widget.append_text(value)
        current = str(self.config.get(key, values[0]))
        try:
            widget.set_active(list(values).index(current))
        except (ValueError, TypeError):
            widget.set_active(0)
        self.widgets[key] = widget
        try:
            grid.attach(widget, 1, row, 1, 1)
        except Exception:
            pass
        return row + 1

    def _add_spin(self, grid, row, key, label, low, high, step):
        self._next_row(grid, row, label)
        widget = Gtk.SpinButton.new_with_range(low, high, step)
        try:
            widget.set_value(float(self.config.get(key, low)))
        except (TypeError, ValueError):
            widget.set_value(float(low))
        self.widgets[key] = widget
        try:
            grid.attach(widget, 1, row, 1, 1)
        except Exception:
            pass
        return row + 1

    def collect(self):
        """Read the form back into a config dict."""
        cfg = dict(self.config)
        for key in ("allow_file_access", "clear_on_non_markdown",
                    "sync_scroll"):
            if key in self.widgets:
                cfg[key] = self.widgets[key].get_active()
        for key in ("panel_side", "theme"):
            if key in self.widgets:
                value = self.widgets[key].get_active_text()
                if value:
                    cfg[key] = value
        if "refresh_ms" in self.widgets:
            cfg["refresh_ms"] = int(self.widgets["refresh_ms"].get_value())
        return cfg

    def save(self):
        saved = config.save_config(self.collect())
        if saved:
            _log("preferences saved to %s" % config.config_path())
        else:
            _log("saving preferences failed")
        return saved

    def run(self):
        if GTK4:
            try:
                self.dialog.present()
                return None
            except Exception:
                return None
        try:
            response = self.dialog.run()
        except Exception:
            response = None
        saved = False
        if response == Gtk.ResponseType.OK:
            saved = self.save()
        try:
            self.dialog.destroy()
        except Exception:
            pass
        return saved


def show_preferences(parent=None):
    return PreferencesDialog(parent).run()
