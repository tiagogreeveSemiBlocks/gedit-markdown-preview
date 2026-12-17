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


class _FakeDialog(_FakeWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._buttons = []
        self._response = None
        self.destroyed = False

    def add_button(self, label, response_id):
        self._buttons.append((label, response_id))

    def get_content_area(self):
        return _FakeBox()

    def set_transient_for(self, parent):
        self.parent = parent

    def set_default_size(self, width, height):
        self.size = (width, height)

    def run(self):
        return self._response

    def destroy(self):
        self.destroyed = True


class _FakeCheckButton(_FakeWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.active = False

    def set_active(self, active):
        self.active = bool(active)

    def get_active(self):
        return self.active


class _FakeComboBoxText(_FakeWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = []
        self.index = -1

    def append_text(self, text):
        self.items.append(text)

    def set_active(self, index):
        self.index = index

    def get_active(self):
        return self.index

    def get_active_text(self):
        if 0 <= self.index < len(self.items):
            return self.items[self.index]
        return None


class _FakeSpinButton(_FakeWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.value = 0.0

    @classmethod
    def new_with_range(cls, low, high, step):
        return cls(min=low, max=high, step=step)

    def set_value(self, value):
        self.value = float(value)

    def get_value(self):
        return self.value


class _FakeGrid(_FakeWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cells = []

    def attach(self, child, left, top, width, height):
        self.cells.append((child, left, top, width, height))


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


class _FakeWebKitSettings:
    def __init__(self):
        self.applied = {}

    def __getattr__(self, name):
        if name.startswith("set_"):
            def _setter(value):
                self.applied[name] = value
            return _setter
        raise AttributeError(name)


class _FakeWebKitView(_FakeWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.settings = _FakeWebKitSettings()
        self.last_load = None
        self._title = None
        self.scripts = []

    def get_settings(self):
        return self.settings

    def load_html(self, content, base_uri):
        self.last_load = (content, base_uri)

    def load_uri(self, uri):
        self.last_load = (None, uri)

    def get_title(self):
        return self._title

    def run_javascript(self, script, *args):
        self.scripts.append(script)


def add_webkit():
    """Register WebKit/WebKit2 fakes into the already-installed gi stub."""
    repository = sys.modules.get("gi.repository")
    if repository is None:
        return
    for name in ("WebKit2", "WebKit"):
        webkit = types.ModuleType("gi.repository." + name)
        webkit.WebView = _FakeWebKitView
        setattr(repository, name, webkit)


def install():
    if "gi" in sys.modules:
        return

    class _Object:
        pass

    gobject = _simple(
        Object=_Object,
        Property=lambda **kw: None,
    )
    _timer_ids = [0]

    def _timeout_add(*args):
        if len(args) > 1 and callable(args[1]):
            callback, rest = args[1], args[2:]
        else:
            callback, rest = args[0], args[1:]
        _timer_ids[0] += 1
        callback(*rest)
        return _timer_ids[0]

    glib = _simple(
        SOURCE_REMOVE=0,
        SOURCE_CONTINUE=1,
        timeout_add=_timeout_add,
        source_remove=lambda *a, **k: None,
        idle_add=_timeout_add,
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

    gdk = _simple(
        keyval_from_name=lambda name: 109,
        ModifierType=_simple(CONTROL_MASK=1, MOD1_MASK=4),
    )
    gtk = _simple(
        Box=_FakeBox,
        Orientation=_simple(VERTICAL=0, HORIZONTAL=1),
        Label=_FakeLabel,
        Button=_FakeButton,
        Image=_FakeWidget,
        Settings=_FakeSettings,
        Dialog=_FakeDialog,
        CheckButton=_FakeCheckButton,
        ComboBoxText=_FakeComboBoxText,
        SpinButton=_FakeSpinButton,
        Grid=_FakeGrid,
        ResponseType=_simple(OK=-3, CANCEL=-6),
        get_major_version=lambda: 3,
    )
    gedit = _simple(
        Window=object,
        Document=object,
        WindowActivatable=type("WindowActivatable", (), {}),
        get_major_version=lambda: 48,
        get_minor_version=lambda: 1,
    )
    peasgtk = _simple(Configurable=type("Configurable", (), {}))

    gi_mod = types.ModuleType("gi")
    gi_mod.require_version = lambda *a, **k: None
    repository = types.ModuleType("gi.repository")
    for name, mod in (("GObject", gobject), ("GLib", glib), ("Gio", gio),
                      ("Gtk", gtk), ("Gedit", gedit), ("Tepl", tepl),
                      ("Gdk", gdk), ("PeasGtk", peasgtk)):
        setattr(repository, name, mod)
    gi_mod.repository = repository

    sys.modules["gi"] = gi_mod
    sys.modules["gi.repository"] = repository
