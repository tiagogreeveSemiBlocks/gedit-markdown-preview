"""Tests for Sphinx project detection, building, and preview integration."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import gi  # noqa: F401
except ImportError:
    from gi_stub import install
    install()

from gi_stub import add_webkit

add_webkit()

try:
    import sphinx  # noqa: F401
    HAS_SPHINX = True
except ImportError:
    HAS_SPHINX = False

from markdown_preview import config  # noqa: E402
from markdown_preview import preview as preview_mod  # noqa: E402
from markdown_preview import renderers as renderers_mod  # noqa: E402
from markdown_preview import sphinx as sphinx_mod  # noqa: E402

from test_plugin_lifecycle import (  # noqa: E402
    FakeDocument, FakeTeplPanel, FakeWindow, rendered_html)


CONF_PY = """\
project = "demo-project"
extensions = []
root_doc = "index"
"""

INDEX_RST = """\
Demo Project
============

.. toctree::

   chapter
"""

CHAPTER_RST = """\
Chapter One
-----------

Body of chapter one.
"""


class SphinxProjectMixin:
    def setUp(self):
        if not HAS_SPHINX:
            self.skipTest("sphinx not installed")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._cache_old = os.environ.get("MARKDOWN_PREVIEW_CACHE_DIR")
        os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = str(
            Path(self._tmp.name) / "cache")
        self.addCleanup(self._restore_cache_env)
        self.project = Path(self._tmp.name) / "project"
        self.project.mkdir()
        (self.project / "conf.py").write_text(CONF_PY)
        (self.project / "index.rst").write_text(INDEX_RST)
        (self.project / "chapter.rst").write_text(CHAPTER_RST)
        self._markdown_renderer = renderers_mod.RENDERERS.pop("markdown", None)
        self.addCleanup(self._restore_markdown_renderer)

    def _restore_cache_env(self):
        if self._cache_old is None:
            os.environ.pop("MARKDOWN_PREVIEW_CACHE_DIR", None)
        else:
            os.environ["MARKDOWN_PREVIEW_CACHE_DIR"] = self._cache_old

    def _restore_markdown_renderer(self):
        if self._markdown_renderer is not None:
            renderers_mod.RENDERERS["markdown"] = self._markdown_renderer


class FindProjectTest(unittest.TestCase):
    def test_finds_conf_py_in_document_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "conf.py").write_text("")
            doc = Path(tmp) / "chapter.rst"
            self.assertEqual(sphinx_mod.find_project(str(doc)), tmp)

    def test_finds_conf_py_in_ancestor(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "conf.py").write_text("")
            doc = Path(tmp) / "guide" / "deep" / "page.rst"
            doc.parent.mkdir(parents=True)
            self.assertEqual(sphinx_mod.find_project(str(doc)), tmp)

    def test_none_outside_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "loose.rst"
            self.assertIsNone(sphinx_mod.find_project(str(doc)))


class BuildCommandTest(unittest.TestCase):
    def test_config_override_wins(self):
        command = sphinx_mod.build_command({"sphinx_build_cmd": "/venv/bin/sphinx-build"})
        self.assertEqual(command, ["/venv/bin/sphinx-build"])

    def test_available_with_sphinx_installed(self):
        command = sphinx_mod.build_command({})
        self.assertIsNotNone(command)
        self.assertTrue(command)


class BuildTest(SphinxProjectMixin, unittest.TestCase):
    def test_build_produces_current_page(self):
        out_dir = sphinx_mod.build_dir_for(str(self.project))
        self.assertEqual(sphinx_mod.build(str(self.project), out_dir), 0)
        page = sphinx_mod.output_page(
            str(self.project / "chapter.rst"), str(self.project), out_dir)
        self.assertIsNotNone(page)
        html = Path(page).read_text(encoding="utf-8")
        self.assertIn("Chapter One", html)
        self.assertIn('href="index.html"', html)

    def test_build_dir_is_stable_and_cached(self):
        first = sphinx_mod.build_dir_for(str(self.project))
        second = sphinx_mod.build_dir_for(str(self.project))
        self.assertEqual(first, second)
        self.assertTrue(str(first).startswith(str(config.cache_dir())))

    def test_output_page_none_for_file_outside_project(self):
        out_dir = sphinx_mod.build_dir_for(str(self.project))
        self.assertIsNone(sphinx_mod.output_page(
            str(Path(self._tmp.name) / "elsewhere.rst"),
            str(self.project), out_dir))

    def test_build_runs_from_source_directory(self):
        project = Path(self._tmp.name) / "cwdext"
        project.mkdir()
        (project / "conf.py").write_text(
            "import sys\n"
            "sys.path.insert(0, '.')\n"
            "project = 'cwdext'\n"
            "extensions = ['myext']\n"
            "root_doc = 'index'\n")
        (project / "myext.py").write_text(
            "def setup(app):\n"
            "    return {'version': '0.1'}\n")
        (project / "index.rst").write_text("Title\n=====\n\nBody.\n")
        out_dir = sphinx_mod.build_dir_for(str(project))
        self.assertEqual(sphinx_mod.build(str(project), out_dir), 0)


class SphinxRenderTest(SphinxProjectMixin, unittest.TestCase):
    def test_render_loads_built_sphinx_page(self):
        doc = FakeDocument(CHAPTER_RST, path=str(self.project / "chapter.rst"))
        window = FakeWindow([doc], FakeTeplPanel())
        from markdown_preview.plugin import WindowHelper
        helper = WindowHelper(window)
        helper.render()
        html = rendered_html(window._panel.items[0].widget)
        self.assertIn("Chapter One", html)
        self.assertIn('href="index.html"', html)
        helper.deactivate()

    def test_sphinx_mode_off_falls_back_to_single_file_render(self):
        cfg_dir = Path(self._tmp.name) / "cfg"
        os.environ["MARKDOWN_PREVIEW_CONFIG_DIR"] = str(cfg_dir)
        self.addCleanup(self._restore_config_env)
        config.save_config(dict(config.DEFAULTS, sphinx_mode="off"))
        doc = FakeDocument(CHAPTER_RST, path=str(self.project / "chapter.rst"))
        window = FakeWindow([doc], FakeTeplPanel())
        from markdown_preview.plugin import WindowHelper
        helper = WindowHelper(window)
        helper.render()
        html = rendered_html(window._panel.items[0].widget)
        self.assertIn("Chapter One", html)
        self.assertNotIn('href="index.html"', html)
        helper.deactivate()

    def _restore_config_env(self):
        os.environ.pop("MARKDOWN_PREVIEW_CONFIG_DIR", None)


class ShowFileTest(unittest.TestCase):
    def test_show_file_loads_uri_and_cleanup_keeps_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "built.html"
            page.write_text("<html><body>built</body></html>")
            preview, is_webkit = preview_mod.create_preview()
            if not is_webkit:
                self.skipTest("webkit fake unavailable")
            preview.show_file(page)
            content, target = preview.view.last_load
            self.assertIsNone(content)
            self.assertEqual(target, preview_mod.file_uri(page))
            preview.cleanup()
            self.assertTrue(page.exists())
