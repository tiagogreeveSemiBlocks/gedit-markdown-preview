"""Runtime compatibility layer.

Detects the GTK major version of the running gedit and loads the matching
Gtk/WebKit bindings, plus the Tepl panel API used by gedit 46/48.

The GTK version is derived from the Gtk namespace that gedit's own typelib
pulled in (its dependency matches the app's toolkit), so no gedit version
scheme guessing is involved.
"""

import gi

gi.require_version("Gedit", "3.0")
from gi.repository import Gedit, Gio, GLib, GObject  # noqa: E402


def _gedit_version(names):
    for name in names:
        fn = getattr(Gedit, name, None)
        if fn is None:
            continue
        try:
            return fn()
        except Exception:
            continue
    return None


GEDIT_MAJOR = _gedit_version(("get_major_version", "major_version"))
GEDIT_MINOR = _gedit_version(("get_minor_version", "minor_version"))

Gtk = None
GTK4 = False
GTK_SOURCE = None

try:
    from gi.repository import Gtk
    GTK_SOURCE = "gedit-dependency"
except (ImportError, ValueError):
    Gtk = None

if Gtk is not None:
    try:
        GTK4 = Gtk.get_major_version() >= 4
    except Exception:
        GTK4 = False
else:
    prefer4 = GEDIT_MAJOR is not None and (
        GEDIT_MAJOR > 3 or (GEDIT_MAJOR == 3 and (GEDIT_MINOR or 0) >= 44))
    order = [("4.0", True), ("3.0", False)] if prefer4 else [("3.0", False), ("4.0", True)]
    for version, is4 in order:
        try:
            gi.require_version("Gtk", version)
            from gi.repository import Gtk
            GTK4 = is4
            GTK_SOURCE = "heuristic"
            break
        except (ImportError, ValueError):
            continue

Tepl = None
if GTK4:
    try:
        gi.require_version("Tepl", "6")
        from gi.repository import Tepl
    except (ImportError, ValueError):
        Tepl = None


def box_pack(box, child, expand=False, fill=True, padding=0):
    if GTK4:
        box.append(child)
    else:
        box.pack_start(child, expand, fill, padding)


def show_all(widget):
    if not GTK4:
        widget.show_all()
