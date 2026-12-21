"""Testes dos tokens de tema, QSS, classificacao de diff e persistencia do tema."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from git_panel.core.config import THEME_DARK, THEME_LIGHT, THEME_SYSTEM, ConfigStore
from git_panel.ui import theme as th

REQUIRED_KEYS = (
    "bg", "surface", "surface_alt", "border", "text", "muted", "accent", "accent_text",
    "selection", "diff_add_bg", "diff_add_fg", "diff_del_bg", "diff_del_fg",
    "diff_hunk_bg", "diff_hunk_fg", "conflict_bg", "conflict_fg", "success", "warning", "error",
)


class ThemeTokenTests(unittest.TestCase):
    def test_both_themes_have_all_tokens(self) -> None:
        for name in (THEME_LIGHT, THEME_DARK):
            t = th.tokens(name)
            for key in REQUIRED_KEYS:
                self.assertIn(key, t, f"{name}:{key}")
                self.assertRegex(t[key], r"^#[0-9a-fA-F]{6}$", f"{name}:{key}")

    def test_qss_uses_theme_colors(self) -> None:
        light = th.build_qss(THEME_LIGHT)
        dark = th.build_qss(THEME_DARK)
        self.assertIn(th.LIGHT["accent"], light)
        self.assertIn(th.LIGHT["bg"], light)
        self.assertIn(th.DARK["accent"], dark)
        self.assertIn(th.DARK["bg"], dark)
        self.assertNotEqual(light, dark)

    def test_palette_matches_theme(self) -> None:
        from PySide6.QtGui import QPalette

        pal = th.build_palette(THEME_DARK)
        self.assertEqual(pal.color(QPalette.ColorRole.Window).name().lower(), th.DARK["bg"].lower())
        self.assertEqual(pal.color(QPalette.ColorRole.Text).name().lower(), th.DARK["text"].lower())

    def test_resolve_theme_modes(self) -> None:
        self.assertEqual(th.resolve_theme(THEME_LIGHT), THEME_LIGHT)
        self.assertEqual(th.resolve_theme(THEME_DARK), THEME_DARK)
        self.assertEqual(th.resolve_theme("bogus"), THEME_LIGHT)

    def test_resolve_system_reads_color_scheme(self) -> None:
        from PySide6.QtCore import Qt

        fake_hints = mock.Mock()
        fake_app = mock.Mock()
        fake_app.styleHints.return_value = fake_hints
        with mock.patch.object(th.QApplication, "instance", return_value=fake_app):
            fake_hints.colorScheme.return_value = Qt.ColorScheme.Dark
            self.assertEqual(th.resolve_theme(THEME_SYSTEM), THEME_DARK)
            fake_hints.colorScheme.return_value = Qt.ColorScheme.Light
            self.assertEqual(th.resolve_theme(THEME_SYSTEM), THEME_LIGHT)

    def test_diff_colors_and_classification(self) -> None:
        colors = th.diff_colors(THEME_DARK)
        self.assertEqual(colors["add_bg"], th.DARK["diff_add_bg"])
        self.assertEqual(th.classify_diff_line("+nova linha"), "add")
        self.assertEqual(th.classify_diff_line("-velha linha"), "del")
        self.assertEqual(th.classify_diff_line("+++ b/arquivo"), "file")
        self.assertEqual(th.classify_diff_line("--- a/arquivo"), "file")
        self.assertEqual(th.classify_diff_line("@@ -1,2 +1,2 @@"), "hunk")
        self.assertEqual(th.classify_diff_line("diff --git a/x b/x"), "file")
        self.assertEqual(th.classify_diff_line("index 123..456 100644"), "meta")
        self.assertEqual(th.classify_diff_line("<<<<<<< HEAD"), "conflict")
        self.assertEqual(th.classify_diff_line("======="), "conflict")
        self.assertEqual(th.classify_diff_line(">>>>>>> feat"), "conflict")
        self.assertEqual(th.classify_diff_line(" contexto"), "plain")
        self.assertEqual(th.diff_line_colors("add", colors), (colors["add_bg"], colors["add_fg"]))
        self.assertEqual(th.diff_line_colors("plain", colors), (None, None))


class ThemeConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-theme-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_and_persistence(self) -> None:
        file = self.tmp / "config.json"
        store = ConfigStore(file)
        self.assertEqual(store.theme, THEME_SYSTEM)
        self.assertEqual(store.set_theme(THEME_DARK), THEME_DARK)
        self.assertEqual(ConfigStore(file).theme, THEME_DARK)
        store.set_theme(THEME_LIGHT)
        self.assertEqual(ConfigStore(file).theme, THEME_LIGHT)

    def test_invalid_theme_falls_back_to_system(self) -> None:
        file = self.tmp / "config.json"
        file.write_text('{"version": 1, "theme": "neon", "repos": []}', encoding="utf-8")
        self.assertEqual(ConfigStore(file).theme, THEME_SYSTEM)
        store = ConfigStore(file)
        self.assertEqual(store.set_theme("neon"), THEME_SYSTEM)

    def test_theme_save_keeps_repos(self) -> None:
        file = self.tmp / "config.json"
        repo = self.tmp / "repo"
        repo.mkdir()
        store = ConfigStore(file)
        store.add_repo(str(repo), name="RepoX")
        store.set_theme(THEME_DARK)
        reloaded = ConfigStore(file)
        self.assertEqual(reloaded.theme, THEME_DARK)
        self.assertIsNotNone(reloaded.get(str(repo)))
        self.assertEqual(reloaded.get(str(repo)).name, "RepoX")


if __name__ == "__main__":
    unittest.main()
