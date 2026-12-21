"""Testes dos componentes visuais da v0.4: icones, Card, Badge, ToggleSwitch, InfoBar, segmented e nav."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from git_panel.ui import icons
from git_panel.ui.components import (
    Badge,
    Card,
    DayChip,
    DockItem,
    FloatingDock,
    InfoBar,
    NavDelegate,
    SegmentedControl,
    ToggleSwitch,
)
from git_panel.ui.theme import build_qss

UI_DIR = Path(__file__).resolve().parent.parent / "git_panel" / "ui"
HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b")

REQUIRED_ICONS = (
    "folder-plus", "clone", "refresh", "pull", "push", "github", "search", "branch", "pr",
    "history", "clock", "conflict", "repo", "check", "check-circle", "close", "play", "save",
    "trash", "merge", "external", "info", "warning", "error", "user", "abort", "sun", "moon",
    "monitor", "dot", "dot-filled", "edit",
)


class ComponentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_all_required_svgs_exist_and_render(self) -> None:
        names = icons.icon_names()
        for name in REQUIRED_ICONS:
            self.assertIn(name, names)
            pm = icons.pixmap(name, "#0F6CBD", 16)
            self.assertFalse(pm.isNull(), name)
            self.assertEqual(pm.devicePixelRatio(), 2.0)
            self.assertFalse(icons.icon(name, "#0F6CBD", 16).isNull())

    def test_missing_icon_returns_empty_not_crash(self) -> None:
        self.assertTrue(icons.pixmap("nao-existe", "#000000").isNull())
        self.assertTrue(icons.icon("nao-existe", "#000000").isNull())

    def test_app_and_tray_icons_for_both_themes(self) -> None:
        for theme in ("light", "dark"):
            self.assertFalse(icons.make_app_icon(theme).isNull())
            self.assertFalse(icons.make_tray_icon(theme).isNull())

    def test_no_hardcoded_hex_colors_outside_theme(self) -> None:
        offenders = []
        for path in sorted(UI_DIR.glob("*.py")):
            if path.name == "theme.py":
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if HEX_RE.search(line):
                    offenders.append(f"{path.name}:{lineno}")
        self.assertEqual(offenders, [])

    def test_card_header_and_theme(self) -> None:
        card = Card("Titulo")
        self.assertEqual(card.title_label.text(), "Titulo")
        header = QLabel("extra")
        card.add_header_widget(header)
        self.assertGreaterEqual(card.header.indexOf(header), 0)
        card.set_theme("dark")
        card.set_theme("light")
        body = QLabel("conteudo")
        card.body.addWidget(body)
        self.assertEqual(card.body.indexOf(body), 0)

    def test_badge_updates_text_and_kind(self) -> None:
        badge = Badge("Ligada", "success")
        self.assertEqual(badge.text(), "Ligada")
        self.assertEqual(badge.property("kind"), "success")
        badge.set_badge("Desligada", "neutral")
        self.assertEqual(badge.text(), "Desligada")
        self.assertEqual(badge.property("kind"), "neutral")
        badge.set_kind("error")
        self.assertEqual(badge.property("kind"), "error")

    def test_toggle_switch_toggles_and_paints(self) -> None:
        toggle = ToggleSwitch("Ativar")
        self.assertFalse(toggle.isChecked())
        toggle.setChecked(True)
        self.assertTrue(toggle.isChecked())
        self.assertTrue(toggle.hitButton(toggle.rect().center()))
        self.assertGreaterEqual(toggle.sizeHint().height(), 24)
        toggle.set_theme("dark")
        self.assertFalse(toggle.grab().isNull())

    def test_day_chip_is_checkable(self) -> None:
        chip = DayChip("Seg")
        self.assertTrue(chip.isCheckable())
        self.assertEqual(chip.property("chip"), True)
        chip.setChecked(True)
        self.assertTrue(chip.isChecked())
        self.assertFalse(chip.grab().isNull())

    def test_info_bar_show_clear_and_signal(self) -> None:
        bar = InfoBar()
        self.assertTrue(bar.isHidden())
        emitted: list[bool] = []
        bar.closed.connect(lambda: emitted.append(True))
        bar.show_message("success", "Sincronizado", "Tudo em dia")
        self.assertFalse(bar.isHidden())
        self.assertEqual(bar.level, "success")
        self.assertEqual(bar.title_label.text(), "Sincronizado")
        self.assertEqual(bar.body_label.text(), "Tudo em dia")
        self.assertFalse(bar.body_label.isHidden())
        self.assertFalse(bar.icon_label.pixmap().isNull())

        bar.show_message("bogus", "Titulo")
        self.assertEqual(bar.level, "info")
        self.assertTrue(bar.body_label.isHidden())

        bar.btn_close.click()
        self.assertTrue(bar.isHidden())
        self.assertEqual(emitted, [True])

        bar.set_theme("dark")
        bar.show_message("error", "Falhou", "detalhe")
        self.assertFalse(bar.icon_label.pixmap().isNull())
        bar.clear()

    def test_segmented_control_api_and_signal(self) -> None:
        seg = SegmentedControl()
        self.assertEqual(seg.add_segment("Um"), 0)
        self.assertEqual(seg.add_segment("Dois", "dica"), 1)
        self.assertEqual(seg.count(), 2)
        seen: list[int] = []
        seg.currentChanged.connect(seen.append)
        seg.setCurrentIndex(1)
        self.assertEqual(seg.currentIndex(), 1)
        seg.setCurrentIndex(1)
        self.assertEqual(seen, [1])
        seg.setCurrentIndex(0)
        self.assertEqual(seen, [1, 0])
        self.assertFalse(seg.grab().isNull())

    def test_nav_delegate_sizes_and_paints_items(self) -> None:
        host = QWidget()
        lay = QVBoxLayout(host)
        view = QListWidget()
        view.setItemDelegate(NavDelegate(view))
        view.setUniformItemSizes(True)
        data = {
            "name": "CloudHD", "path": "/tmp/x", "branch": "main",
            "ahead": 2, "behind": 1, "dirty": 3, "schedule": "18:00", "error": "",
        }
        item = QListWidgetItem("CloudHD")
        item.setData(Qt.ItemDataRole.UserRole, data)
        view.addItem(item)
        lay.addWidget(view)
        host.resize(300, 120)
        host.show()
        self.app.processEvents()
        self.assertIsInstance(view.itemDelegate(), NavDelegate)
        self.assertEqual(NavDelegate.HEIGHT, 58)
        view.setCurrentRow(0)
        self.app.processEvents()
        self.assertFalse(view.grab().isNull())
        host.close()

    def test_nav_delegate_paints_selected_and_error_states(self) -> None:
        delegate = NavDelegate()
        delegate.set_theme("dark")
        view = QListWidget()
        view.setItemDelegate(delegate)
        for payload in (
            {"name": "A", "path": "/a", "branch": "main", "ahead": 0, "behind": 0, "dirty": 0, "schedule": "", "error": ""},
            {"name": "B", "path": "/b", "branch": None, "ahead": 1, "behind": 0, "dirty": 0, "schedule": "09:30", "error": "falha"},
        ):
            it = QListWidgetItem(payload["name"])
            it.setData(Qt.ItemDataRole.UserRole, payload)
            view.addItem(it)
        view.resize(300, 200)
        view.setCurrentRow(1)
        view.show()
        self.app.processEvents()
        self.assertFalse(view.grab().isNull())
        view.close()


    def test_dock_item_selection_badge_and_width(self) -> None:
        item = DockItem("Repositório", "repo", "dica")
        self.assertEqual(item.label(), "Repositório")
        self.assertEqual(item.height(), DockItem.HEIGHT)
        base_width = item.width()
        self.assertGreater(base_width, 0)
        item.set_badge("3")
        self.assertEqual(item.badge_text(), "3")
        self.assertGreater(item.width(), base_width)
        item.set_badge("")
        self.assertEqual(item.width(), base_width)
        item.set_selected(True)
        self.assertTrue(item.isCheckable())
        item.set_theme("dark")
        self.assertFalse(item.grab().isNull())

    def test_floating_dock_api_signal_and_reposition(self) -> None:
        host = QWidget()
        host.resize(900, 300)
        dock = FloatingDock(host)
        for i, (label, ic) in enumerate((
            ("Repositório", "repo"), ("Branches", "branch"), ("Pull Requests", "pr"),
            ("Histórico", "history"), ("Conflitos", "conflict"),
        )):
            self.assertEqual(dock.add_item(label, ic, label), i)
        self.assertEqual(dock.count(), 5)

        seen: list[int] = []
        dock.currentChanged.connect(seen.append)
        dock.setCurrentIndex(2)
        self.assertEqual(dock.currentIndex(), 2)
        dock.setCurrentIndex(2)
        self.assertEqual(seen, [2])
        dock.setCurrentIndex(3)
        self.assertEqual(seen, [2, 3])

        dock.set_badge(2, "7")
        self.assertEqual(dock._buttons[2].badge_text(), "7")
        dock.set_badge(99, "x")  # fora do intervalo: ignora sem crash

        host.show()
        self.app.processEvents()
        dock.reposition()
        self.app.processEvents()
        # pilula 100% redonda: altura = 2*raio e centrada na horizontal
        self.assertEqual(dock.height(), DockItem.HEIGHT + 2 * FloatingDock.PADDING)
        self.assertLessEqual(abs((dock.x() + dock.width() // 2) - host.width() // 2), 2)
        self.assertEqual(dock.y() + dock.height() + FloatingDock.BOTTOM_GAP, host.height())
        self.assertGreaterEqual(dock.y(), 0)

        dock.set_theme("dark")
        dock.set_theme("light")
        self.assertFalse(dock.grab().isNull())
        host.close()

    def test_dock_theme_tokens_in_both_themes(self) -> None:
        from git_panel.ui.theme import tokens

        for theme in ("light", "dark"):
            t = tokens(theme)
            for key in ("dock_bg", "dock_border", "nav_selected", "neutral_bg", "border_strong", "scroll_handle"):
                self.assertIn(key, t, f"{theme}:{key}")
            # QSS compila com os novos tokens (sem chave faltando)
            qss = build_qss(theme)
            for key in ("neutral_bg", "border_strong", "scroll_handle"):
                self.assertIn(t[key], qss, f"{theme}:{key}")
            self.assertTrue(t["dock_bg"].startswith("#"))
            self.assertTrue(t["dock_border"].startswith("#"))


    def test_hover_sheen_installs_and_sweeps_on_enter(self) -> None:
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QPushButton

        from git_panel.ui.effects import DURATION_MS, HoverSheen, SWEEP_TO

        ctrl = HoverSheen(self.app, lambda: "light")
        host = QWidget()
        lay = QVBoxLayout(host)
        btn = QPushButton("Test")
        lay.addWidget(btn)
        host.resize(220, 90)
        host.show()
        self.app.processEvents()

        self.assertFalse(ctrl.eventFilter(btn, QEvent(QEvent.Type.Enter)))
        overlay, anim = ctrl._overlays[id(btn)]
        self.assertTrue(overlay.isVisible())
        self.assertEqual(overlay.grab().isNull(), False)
        self.assertEqual(anim.duration(), DURATION_MS)
        self.assertEqual(anim.endValue(), SWEEP_TO)
        self.assertEqual(btn.cursor().shape(), Qt.CursorShape.PointingHandCursor)

        # progresso manual desenha a faixa; a faixa anda da esquerda para a direita
        def band_center(progress: float) -> float:
            overlay.set_progress(progress)
            img = overlay.grab().toImage()
            lum = [img.pixelColor(x, img.height() // 2).lightness() for x in range(img.width())]
            edges = lum[:4] + lum[-4:]
            base = sorted(edges)[len(edges) // 2]  # fundo do botao nas bordas
            weights = [abs(v - base) for v in lum]
            total = sum(weights)
            self.assertGreater(total, 0)
            return sum(i * w for i, w in enumerate(weights)) / total

        early = band_center(0.25)
        late = band_center(0.75)
        self.assertLess(early, late)

        ctrl.eventFilter(btn, QEvent(QEvent.Type.Leave))
        anim.stop()
        overlay.hide()
        host.close()
        # botao de segmento e dock nao recebem sheen
        seg = QPushButton("Seg")
        seg.setProperty("segment", True)
        self.assertNotIn(id(seg), ctrl._overlays)
        self.assertFalse(ctrl._eligible(DockItem("Repo", "repo")))

    def test_sheen_and_radius_tokens_in_both_themes(self) -> None:
        from git_panel.ui.theme import RADIUS_SMALL, THEMES, tokens

        self.assertGreaterEqual(RADIUS_SMALL, 6)
        for theme in ("light", "dark"):
            t = tokens(theme)
            for key in ("sheen_gloss", "sheen_metal"):
                self.assertRegex(t[key], r"^#[0-9a-fA-F]{6}$", f"{theme}:{key}")
        self.assertEqual(set(THEMES["light"].keys()), set(THEMES["dark"].keys()))

if __name__ == "__main__":
    unittest.main()
