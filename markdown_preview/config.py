import importlib.util
import json
import os
from pathlib import Path


PLUGIN_NAME = "markdown-preview"

DEFAULTS = {
    "renderer": "auto",
    "render_mode": "auto",
    "markdown_extensions": ["extra", "sane_lists", "toc", "codehilite"],
    "theme": "auto",
    "refresh_ms": 250,
    "sync_scroll": True,
    "open_mode": "panel",
    "panel_side": "bottom",
    "allow_file_access": True,
    "clear_on_non_markdown": True,
    "sphinx_mode": "auto",
    "sphinx_build_cmd": "",
}


def config_dir():
    override = os.environ.get("MARKDOWN_PREVIEW_CONFIG_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    return Path(xdg) / "gedit" / PLUGIN_NAME


def cache_dir():
    """Directory for plugin-generated files (rendered preview pages).

    Kept out of the document's directory so the rendered page never shows
    up in the user's git status.
    """
    override = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
    return Path(xdg) / "gedit" / PLUGIN_NAME


def user_renderers_dir():
    return config_dir() / "renderers"


def user_styles_dir():
    return config_dir() / "styles"


def config_path():
    return config_dir() / "config.json"


def save_config(cfg):
    """Write cfg (merged over DEFAULTS) to config.json, creating the dir."""
    directory = config_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        data = {key: cfg.get(key, default)
                for key, default in DEFAULTS.items()}
        with open(config_path(), "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        return True
    except OSError:
        return False


_LISTENERS = []


def on_config_change(callback):
    """Register a callback(cfg) fired whenever settings change at runtime."""
    _LISTENERS.append(callback)
    return callback


def forget_config_change(callback):
    try:
        _LISTENERS.remove(callback)
    except ValueError:
        pass


def notify_config_changed(cfg=None):
    cfg = cfg if cfg is not None else load_config()
    for callback in list(_LISTENERS):
        try:
            callback(cfg)
        except Exception:
            continue
    return cfg


def load_config():
    cfg = dict(DEFAULTS)
    path = config_path()
    if not path.exists():
        save_config(cfg)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            for key, value in data.items():
                if key in DEFAULTS:
                    cfg[key] = value
    except (OSError, ValueError):
        pass
    return cfg


def load_user_renderers():
    """Import every *.py in the user renderers dir.

    Files call ``register_renderer`` at import time to contribute renderers.
    """
    directory = user_renderers_dir()
    if not directory.is_dir():
        return []
    loaded = []
    for path in sorted(directory.glob("*.py")):
        name = "mdp_user_" + path.stem.replace("-", "_")
        try:
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            loaded.append(path.name)
        except Exception:
            continue
    return loaded


def load_css(name):
    """Return CSS text for a theme name.

    ``auto`` resolves to the default theme; user styles dir wins over the
    bundled one so users can override any theme by name.
    """
    if name in ("auto", ""):
        name = "default"
    for directory in (user_styles_dir(), Path(__file__).parent / "styles"):
        candidate = directory / (name + ".css")
        if candidate.is_file():
            try:
                return candidate.read_text(encoding="utf-8")
            except OSError:
                continue
    bundled = Path(__file__).parent / "styles" / "default.css"
    try:
        return bundled.read_text(encoding="utf-8")
    except OSError:
        return ""
