"""Sphinx project support: build the project, preview the current page.

When the active document lives inside a Sphinx project (a conf.py in the
document's directory or an ancestor), the plugin builds the project with
sphinx-build and shows the built HTML for the current document instead of
rendering the single file with docutils. This gives multi-file navigation,
the real toctree, and the project's conf.py (theme, extensions) — Sphinx
builds from disk, so the preview reflects the saved file.
"""

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from . import config


def _log(message):
    sys.stderr.write("markdown-preview: %s\n" % message)


def find_project(doc_path):
    """The Sphinx source directory containing doc_path, or None.

    Walks up from the document's directory to the nearest conf.py; works
    for both flat layouts (conf.py next to the documents) and separated
    layouts (conf.py inside a source/ directory).
    """
    current = Path(doc_path).parent
    while True:
        if (current / "conf.py").is_file():
            return str(current)
        if current.parent == current:
            return None
        current = current.parent


def build_command(cfg=None):
    """The sphinx-build command as a list, or None when unavailable.

    Prefers the sphinx-build binary on PATH (so an active virtualenv is
    used), then the Python running the plugin, then a config override.
    """
    cfg = cfg if cfg is not None else config.load_config()
    override = str(cfg.get("sphinx_build_cmd", "") or "").strip()
    if override:
        parts = override.split()
        if parts:
            return parts
    binary = shutil.which("sphinx-build")
    if binary:
        return [binary]
    try:
        import sphinx  # noqa: F401
        return [sys.executable, "-m", "sphinx"]
    except ImportError:
        return None


def build_dir_for(source_dir):
    """A stable per-project build directory under the plugin cache."""
    digest = hashlib.sha1(source_dir.encode("utf-8")).hexdigest()[:12]
    return config.cache_dir() / "sphinx" / digest


def build(source_dir, out_dir, cfg=None):
    """Run an incremental sphinx-build; returns its exit code."""
    command = build_command(cfg)
    if command is None:
        return 1
    try:
        completed = subprocess.run(
            command + ["-b", "html", "-q", str(source_dir), str(out_dir)],
            capture_output=True, text=True, timeout=120, cwd=source_dir)
    except (OSError, subprocess.TimeoutExpired) as exc:
        _log("sphinx build error: %s" % exc)
        return 1
    if completed.returncode != 0:
        tail = (completed.stderr or completed.stdout or "").strip()
        _log("sphinx build failed (rc=%s): %s"
             % (completed.returncode, tail[-500:]))
    return completed.returncode


def output_page(doc_path, source_dir, out_dir):
    """The built HTML page for doc_path, or None when not built."""
    try:
        relative = Path(doc_path).relative_to(source_dir)
    except ValueError:
        return None
    page = (Path(out_dir) / relative).with_suffix(".html")
    if page.is_file():
        return page
    return None
