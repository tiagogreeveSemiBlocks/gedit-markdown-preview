"""Runtime compatibility layer.

Imports the right GTK major version for the running gedit (GTK3 up to
gedit 42, GTK4 from gedit 44 on, which includes libgedit-gedit based
gedit 46/48) and detects the Tepl panel API used by newer releases.
"""

import gi

gi.require_version("Gedit", "3.0")
from gi.repository import Gedit  # noqa: E402

try:
    GEDIT_MAJOR = Gedit.major_version()
    GEDIT_MINOR = Gedit.minor_version()
except AttributeError:
    GEDIT_MAJOR, GEDIT_MINOR = 3, 40

GTK4 = GEDIT_MAJOR > 3 or (GEDIT_MAJOR == 3 and GEDIT_MINOR >= 44)

if GTK4:
    gi.require_version("Gtk", "4.0")
else:
    gi.require_version("Gtk", "3.0")

from gi.repository import Gio, GLib, GObject, Gtk  # noqa: E402, F401

__all__ = ["Gedit", "Gio", "GLib", "GObject", "Gtk", "Tepl",
           "GTK4", "box_pack", "show_all"]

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
