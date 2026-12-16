"""Minimal gi stub so tests can import plugin modules without PyGObject."""

import sys
import types


def _simple(**attrs):
    return types.SimpleNamespace(**attrs)


def install():
    if "gi" in sys.modules:
        return

    class _Object:
        pass

    gobject = _simple(
        Object=_Object,
        Property=lambda **kw: None,
    )
    glib = _simple(
        SOURCE_REMOVE=0,
        SOURCE_CONTINUE=1,
        timeout_add=lambda *a, **k: 0,
        source_remove=lambda *a, **k: None,
        idle_add=lambda *a, **k: 0,
    )
    gio = _simple(SimpleAction=type("SimpleAction", (), {}))
    gtk = _simple(
        Box=type("Box", (), {}),
        Orientation=_simple(VERTICAL=0, HORIZONTAL=1),
        Label=type("Label", (), {}),
        Button=type("Button", (), {}),
        Image=type("Image", (), {}),
        get_major_version=lambda: 4,
    )
    gedit = _simple(
        Window=object,
        Document=object,
        WindowActivatable=type("WindowActivatable", (), {}),
        get_major_version=lambda: 48,
        get_minor_version=lambda: 1,
    )

    gi_mod = types.ModuleType("gi")
    gi_mod.require_version = lambda *a, **k: None
    repository = types.ModuleType("gi.repository")
    for name, mod in (("GObject", gobject), ("GLib", glib), ("Gio", gio),
                      ("Gtk", gtk), ("Gedit", gedit)):
        setattr(repository, name, mod)
    gi_mod.repository = repository

    sys.modules["gi"] = gi_mod
    sys.modules["gi.repository"] = repository
