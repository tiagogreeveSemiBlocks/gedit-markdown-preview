"""Fakes for the gedit/PyGObject API surface, so the plugin lifecycle can be
exercised headlessly (no real gedit, GTK or WebKit in the sandbox)."""

import sys
import types


def _simple(**attrs):
    return types.SimpleNamespace(**attrs)


class _FakeWidget:
    def __init__(self, *args, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key.replace("-", "_"), value)
        self._handlers = {}

    def connect(self, signal, callback):
        self._handlers.setdefault(signal, []).append(callback)
        return len(self._handlers[signal])

    def disconnect(self, handler_id):
        pass

    def emit(self, signal, *args):
        for callback in list(self._handlers.get(signal, [])):
            callback(self, *args)

    def show_all(self):
        pass

    def set_size_request(self, *args):
        pass

    def set_visible(self, visible):
        self.visible = visible


class _FakeBox(_FakeWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.children = []

    def pack_start(self, child, expand, fill, padding):
        self.children.append(child)

    def append(self, child):
        self.children.append(child)


class _FakeLabel(_FakeWidget):
    pass


class _FakeButton(_FakeWidget):
    def connect(self, signal, callback):
        return _FakeWidget.connect(self, signal, callback)


class _FakeSettings(_FakeWidget):
    def get_property(self, name):
        return False

    @classmethod
    def get_default(cls):
        if cls._default is None:
            cls._default = cls()
        return cls._default


_FakeSettings._default = None


class _FakeSimpleAction(_FakeWidget):
    @classmethod
    def new(cls, name, param_type):
        action = cls()
        action.name = name
        return action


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
    gio = _simple(SimpleAction=_FakeSimpleAction)

    class _FakePanelItem:
        @staticmethod
        def new(widget, name, title, icon_name, position):
            item = _simple(widget=widget, name=name, title=title,
                           icon_name=icon_name, position=position)
            return item

    class _FakeTeplPanel:
        @staticmethod
        def do_add(panel, item):
            panel.add(item)

        @staticmethod
        def do_set_active(panel, item):
            panel.set_active(item)

        @staticmethod
        def do_remove(panel, item):
            panel.remove(item)

    tepl = _simple(PanelItem=_FakePanelItem, Panel=_FakeTeplPanel)

    gtk = _simple(
        Box=_FakeBox,
        Orientation=_simple(VERTICAL=0, HORIZONTAL=1),
        Label=_FakeLabel,
        Button=_FakeButton,
        Image=_FakeWidget,
        Settings=_FakeSettings,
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
                      ("Gtk", gtk), ("Gedit", gedit), ("Tepl", tepl)):
        setattr(repository, name, mod)
    gi_mod.repository = repository

    sys.modules["gi"] = gi_mod
    sys.modules["gi.repository"] = repository
