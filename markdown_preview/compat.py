"""Runtime compatibility layer.

Detects the GTK major version of the running gedit and loads the matching
Gtk/WebKit bindings, plus the Tepl panel API used by gedit 46/48.

The authoritative source is the Gtk version listed in the Gedit typelib's
dependencies — that always matches the app's toolkit. If a different Gtk
version is already loaded in the process (typically by another Python
plugin), embedded previews are impossible and the mismatch is reported.
"""

import sys

import gi

gi.require_version("Gedit", "3.0")
from gi.repository import Gedit, Gio, GLib, GObject  # noqa: E402


def _log(message):
    sys.stderr.write("markdown-preview: %s\n" % message)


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


def _gtk_dependency():
    try:
        deps = gi.Repository.get_default().get_dependencies("Gedit") or []
    except Exception:
        return None
    for dep in deps:
        if dep.startswith("Gtk-"):
            return dep.split("-", 1)[1]
    return None


GTK_DEP = _gtk_dependency()

Gtk = None
GTK4 = False
GTK_SOURCE = None
GTK_MISMATCH = False

try:
    from gi.repository import Gtk
except (ImportError, ValueError):
    Gtk = None

if Gtk is not None:
    GTK_SOURCE = "loaded"
    try:
        GTK4 = Gtk.get_major_version() >= 4
    except Exception:
        GTK4 = False
    if GTK_DEP is not None:
        dep_major = GTK_DEP.split(".")[0]
        if dep_major != ("4" if GTK4 else "3"):
            GTK_MISMATCH = True
            _log(
                "WARNING: gedit requires Gtk-%s but Gtk %s is already loaded "
                "in this process, most likely by another Python plugin (e.g. "
                "an old GTK3 markdown preview). Disable that plugin; until "
                "then only the browser fallback can work."
                % (GTK_DEP, "4" if GTK4 else "3"))
elif GTK_DEP is not None:
    try:
        gi.require_version("Gtk", GTK_DEP)
        from gi.repository import Gtk
        GTK4 = GTK_DEP.startswith("4")
        GTK_SOURCE = "required"
    except (ImportError, ValueError):
        Gtk = None

if Gtk is None:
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

Gdk = None
try:
    from gi.repository import Gdk
except (ImportError, ValueError):
    Gdk = None


Tepl = None
try:
    gi.require_version("Tepl", "6")
    from gi.repository import Tepl
except (ImportError, ValueError):
    Tepl = None

PeasGtk = None
try:
    gi.require_version("PeasGtk", "1.0")
    from gi.repository import PeasGtk
except (ImportError, ValueError):
    PeasGtk = None


def box_pack(box, child, expand=False, fill=True, padding=0):
    if GTK4:
        box.append(child)
    else:
        box.pack_start(child, expand, fill, padding)


def show_all(widget):
    if not GTK4:
        widget.show_all()
