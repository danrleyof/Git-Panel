"""Tokens, QSS e paleta do tema Fluent 2 (claro, escuro e sistema)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from ..core.config import THEME_DARK, THEME_LIGHT, THEME_SYSTEM, VALID_THEMES

FONT_FAMILIES = '"Segoe UI Variable", "SF Pro Text", "Inter", "Segoe UI", "Helvetica Neue", sans-serif'
MONO_FAMILIES = '"Cascadia Mono", "SF Mono", Consolas, Menlo, monospace'

# Escala tipografica Fluent 2 (px)
TYPE_SCALE = {"caption": 12, "body": 14, "subtitle": 15, "title": 20, "display": 28}
RADIUS_SMALL = 6
RADIUS_CARD = 8
TOUCH_TARGET = 36

LIGHT: dict[str, str] = {
    # acento
    "accent": "#0F6CBD",
    "accent_hover": "#1975C5",
    "accent_pressed": "#0C5B99",
    "accent_text": "#FFFFFF",
    # superficies
    "bg": "#F3F3F3",
    "surface": "#FFFFFF",
    "surface_alt": "#FAFAFA",
    "border": "#E5E5E5",
    "border_strong": "#D1D1D1",
    "text": "#1B1B1B",
    "muted": "#5F5F5F",
    "hover": "#F2F2F2",
    "input_bg": "#FFFFFF",
    "selection": "#E7F2FB",
    "selection_text": "#1B1B1B",
    "nav_selected": "#E9E9E9",
    "neutral_bg": "#E9E9E9",
    "scroll_handle": "#CFCFCF",
    "scroll_handle_hover": "#A0A0A0",
    # dock flutuante (superficie translucida + sombra)
    "dock_bg": "#FAFAFA",
    "dock_border": "#E0E0E0",
    # estados
    "success": "#0F7B0F",
    "warning": "#9D5D00",
    "error": "#C50F1F",
    "conflict": "#9D5D00",
    "info_bg": "#E8F1FB",
    "success_bg": "#E7F6EC",
    "warn_bg": "#FFF4D6",
    "error_bg": "#FDECEE",
    "switch_off": "#8A8A8A",
    # diff
    "diff_add_bg": "#E7F6EC",
    "diff_add_fg": "#0F7B0F",
    "diff_del_bg": "#FDECEE",
    "diff_del_fg": "#C50F1F",
    "diff_hunk_bg": "#E8F1FB",
    "diff_hunk_fg": "#0F6CBD",
    "diff_meta_fg": "#616161",
    "conflict_bg": "#FFF4D6",
    "conflict_fg": "#9D5D00",
    # icone isometrico do app (plataforma em degraus + glifo de branch)
    "icon_top_hi": "#3A3A3A",
    "icon_top_lo": "#232323",
    "icon_side_hi": "#1E1E1E",
    "icon_side_lo": "#0D0D0D",
    "icon_pad_top_hi": "#464646",
    "icon_pad_top_lo": "#2B2B2B",
    "icon_pad_side_hi": "#222222",
    "icon_pad_side_lo": "#101010",
    "icon_glyph_hi": "#E2E2E2",
    "icon_glyph_lo": "#BEBEBE",
    "icon_glyph_side_hi": "#A6A6A6",
    "icon_glyph_side_lo": "#6E6E6E",
    "icon_ribbon_hi": "#9A9A9A",
    "icon_ribbon_lo": "#646464",
    "icon_shadow": "#000000",
    # brilho espelhado no hover dos botoes
    "sheen_gloss": "#FFFFFF",
    "sheen_metal": "#B7C6D6",
}

DARK: dict[str, str] = {
    "accent": "#479EF5",
    "accent_hover": "#62ABF5",
    "accent_pressed": "#2F8AD6",
    "accent_text": "#0A0A0A",
    "bg": "#202020",
    "surface": "#2B2B2B",
    "surface_alt": "#272727",
    "border": "#3A3A3A",
    "border_strong": "#4A4A4A",
    "text": "#FFFFFF",
    "muted": "#ADADAD",
    "hover": "#333333",
    "input_bg": "#272727",
    "selection": "#263B4F",
    "selection_text": "#FFFFFF",
    "nav_selected": "#363636",
    "neutral_bg": "#3D3D3D",
    "scroll_handle": "#4A4A4A",
    "scroll_handle_hover": "#6E6E6E",
    "dock_bg": "#2C2C2C",
    "dock_border": "#444444",
    "success": "#6CCB5F",
    "warning": "#F2C94C",
    "error": "#F1707B",
    "conflict": "#F2C94C",
    "info_bg": "#1A2B40",
    "success_bg": "#1B3326",
    "warn_bg": "#3D3014",
    "error_bg": "#3D1A1E",
    "switch_off": "#6E6E6E",
    "diff_add_bg": "#1B3326",
    "diff_add_fg": "#6CCB5F",
    "diff_del_bg": "#3D1A1E",
    "diff_del_fg": "#F1707B",
    "diff_hunk_bg": "#1A2B40",
    "diff_hunk_fg": "#479EF5",
    "diff_meta_fg": "#ADADAD",
    "conflict_bg": "#3D3014",
    "conflict_fg": "#F2C94C",
    # icone isometrico do app (mais claro no escuro para nao sumir na bandeja)
    "icon_top_hi": "#606060",
    "icon_top_lo": "#3A3A3A",
    "icon_side_hi": "#343434",
    "icon_side_lo": "#161616",
    "icon_pad_top_hi": "#707070",
    "icon_pad_top_lo": "#464646",
    "icon_pad_side_hi": "#383838",
    "icon_pad_side_lo": "#1A1A1A",
    "icon_glyph_hi": "#F4F4F4",
    "icon_glyph_lo": "#D0D0D0",
    "icon_glyph_side_hi": "#BABABA",
    "icon_glyph_side_lo": "#808080",
    "icon_ribbon_hi": "#AEAEAE",
    "icon_ribbon_lo": "#747474",
    "icon_shadow": "#000000",
    # brilho espelhado no hover dos botoes
    "sheen_gloss": "#FFFFFF",
    "sheen_metal": "#E9EEF4",
}

THEMES: dict[str, dict[str, str]] = {THEME_LIGHT: LIGHT, THEME_DARK: DARK}


def tokens(theme: str) -> dict[str, str]:
    """Tokens do tema resolvido ('light' ou 'dark'); qualquer outro valor cai em light."""
    return THEMES.get(theme, LIGHT)


def system_theme() -> str:
    """Le o esquema de cor do sistema operacional (Qt 6.5+); padrao light."""
    app = QApplication.instance()
    if app is None:
        return THEME_LIGHT
    hints = app.styleHints()
    scheme = getattr(hints, "colorScheme", lambda: None)()
    try:
        from PySide6.QtCore import Qt

        if scheme == Qt.ColorScheme.Dark:
            return THEME_DARK
    except Exception:  # noqa: BLE001 - versao antiga do Qt sem ColorScheme
        pass
    return THEME_LIGHT


def resolve_theme(mode: str) -> str:
    """Converte o modo salvo ('light'/'dark'/'system') no tema efetivo."""
    if mode in (THEME_LIGHT, THEME_DARK):
        return mode
    if mode == THEME_SYSTEM:
        return system_theme()
    return THEME_LIGHT


def build_qss(theme: str) -> str:
    t = tokens(theme)
    return f"""
* {{ font-family: {FONT_FAMILIES}; }}
QMainWindow, QDialog, QWidget#central {{ background: {t["bg"]}; color: {t["text"]}; }}
QWidget {{ color: {t["text"]}; font-size: {TYPE_SCALE["body"]}px; }}
QLabel[muted="true"] {{ color: {t["muted"]}; }}
QLabel[role="caption"] {{ font-size: {TYPE_SCALE["caption"]}px; color: {t["muted"]}; }}
QLabel[role="section"] {{ font-size: {TYPE_SCALE["subtitle"]}px; font-weight: 600; }}
QLabel[role="title"] {{ font-size: {TYPE_SCALE["display"]}px; font-weight: 600; }}
QLabel[role="subtitle"] {{ font-size: {TYPE_SCALE["title"]}px; font-weight: 600; }}
QLabel[mono="true"] {{ font-family: {MONO_FAMILIES}; font-size: {TYPE_SCALE["caption"]}px; }}
QLabel[status="ok"] {{ color: {t["success"]}; }}
QLabel[status="warn"] {{ color: {t["warning"]}; }}
QLabel[status="error"] {{ color: {t["error"]}; }}

QWidget#commandbar {{ background: {t["surface"]}; border-bottom: 1px solid {t["border"]}; }}
QLabel#wordmark {{ font-size: 15px; font-weight: 600; }}

QFrame#card {{
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: {RADIUS_CARD}px;
}}
QFrame#chip {{
    background: {t["surface_alt"]};
    border: 1px solid {t["border"]};
    border-radius: 16px;
}}

QPushButton {{
    background: {t["surface"]}; color: {t["text"]};
    border: 1px solid {t["border_strong"]}; border-radius: {RADIUS_SMALL}px;
    padding: 0 14px; min-height: 32px; font-weight: 400;
}}
QPushButton:hover {{ background: {t["hover"]}; border-color: {t["muted"]}; }}
QPushButton:pressed {{ background: {t["selection"]}; }}
QPushButton:focus {{ border: 2px solid {t["accent"]}; }}
QPushButton:disabled {{ color: {t["muted"]}; background: {t["surface_alt"]}; border-color: {t["border"]}; }}
QPushButton[accent="true"] {{
    background: {t["accent"]}; color: {t["accent_text"]}; border: 1px solid {t["accent"]}; font-weight: 600;
}}
QPushButton[accent="true"]:hover {{ background: {t["accent_hover"]}; border-color: {t["accent_hover"]}; }}
QPushButton[accent="true"]:pressed {{ background: {t["accent_pressed"]}; border-color: {t["accent_pressed"]}; }}
QPushButton[accent="true"]:disabled {{ background: {t["surface_alt"]}; color: {t["muted"]}; border-color: {t["border"]}; }}
QPushButton[ghost="true"] {{ background: transparent; border: 1px solid transparent; }}
QPushButton[ghost="true"]:hover {{ background: {t["hover"]}; }}
QPushButton[ghost="true"]:pressed {{ background: {t["selection"]}; }}
QPushButton[subtle="true"] {{ background: transparent; border: 1px solid transparent; }}
QPushButton[subtle="true"]:hover {{ background: {t["hover"]}; }}
QPushButton[danger="true"] {{ color: {t["error"]}; }}
QPushButton[danger="true"]:hover {{ background: {t["error_bg"]}; }}
QPushButton[icononly="true"] {{
    padding: 0; min-height: 0; border-radius: 16px;
    background: transparent; border: 1px solid transparent;
}}
QPushButton[icononly="true"]:hover {{ background: {t["hover"]}; border-color: {t["border_strong"]}; }}
QPushButton[icononly="true"]:pressed {{ background: {t["selection"]}; }}
QPushButton[icononly="true"]:checked {{ background: {t["neutral_bg"]}; border: 1px solid {t["border_strong"]}; }}
QPushButton[avatar="true"] {{
    padding: 0; min-height: 0; border-radius: 16px;
    background: transparent; border: 1px solid {t["border_strong"]};
}}
QPushButton[avatar="true"]:hover {{ background: transparent; border-color: {t["accent"]}; }}
QPushButton[compact="true"] {{ min-height: 28px; padding: 0 12px; border-radius: {RADIUS_SMALL}px; font-size: 13px; }}
QPushButton[chip="true"] {{
    min-height: 26px; padding: 0 10px; border-radius: 13px;
    background: transparent; color: {t["muted"]}; border: 1px solid {t["border_strong"]}; font-weight: 400;
}}
QPushButton[chip="true"]:hover {{ color: {t["text"]}; background: {t["hover"]}; }}
QPushButton[chip="true"]:checked {{
    background: {t["accent"]}; color: {t["accent_text"]}; border: 1px solid {t["accent"]}; font-weight: 600;
}}
QPushButton[segment="true"] {{
    background: transparent; border: 1px solid transparent; border-radius: {RADIUS_SMALL}px;
    min-height: 32px; padding: 0 14px; color: {t["muted"]}; font-weight: 400;
}}
QPushButton[segment="true"]:hover {{ color: {t["text"]}; }}
QPushButton[segment="true"]:checked {{
    background: {t["surface"]}; color: {t["text"]}; font-weight: 600; border: 1px solid {t["border"]};
}}
QPushButton[segment="true"]:focus {{ border: 1px solid {t["accent"]}; }}
QWidget#segmented {{
    background: {t["surface_alt"]}; border: 1px solid {t["border"]}; border-radius: {RADIUS_CARD}px;
}}

QFrame#infobar {{ border-radius: {RADIUS_CARD}px; border: 1px solid {t["border"]}; background: {t["info_bg"]}; }}
QFrame#infobar[level="info"] {{ background: {t["info_bg"]}; border-color: {t["accent"]}; }}
QFrame#infobar[level="success"] {{ background: {t["success_bg"]}; border-color: {t["success"]}; }}
QFrame#infobar[level="warn"] {{ background: {t["warn_bg"]}; border-color: {t["warning"]}; }}
QFrame#infobar[level="error"] {{ background: {t["error_bg"]}; border-color: {t["error"]}; }}
QLabel#infobar-title {{ font-weight: 600; }}

QLabel#badge {{
    border-radius: 11px; padding: 2px 9px; font-size: 11px; font-weight: 600;
    background: {t["neutral_bg"]}; color: {t["muted"]}; border: none;
}}
QLabel#badge[kind="accent"] {{ background: {t["info_bg"]}; color: {t["accent"]}; }}
QLabel#badge[kind="success"] {{ background: {t["success_bg"]}; color: {t["success"]}; }}
QLabel#badge[kind="warn"] {{ background: {t["warn_bg"]}; color: {t["warning"]}; }}
QLabel#badge[kind="error"] {{ background: {t["error_bg"]}; color: {t["error"]}; }}

QListWidget {{
    background: {t["surface"]}; color: {t["text"]};
    border: 1px solid {t["border"]}; border-radius: {RADIUS_CARD}px;
    selection-background-color: {t["selection"]}; selection-color: {t["selection_text"]};
    outline: none;
}}
QListWidget[flat="true"] {{ background: transparent; border: none; }}
QListWidget::item {{ padding: 6px 8px; border-radius: {RADIUS_SMALL}px; margin: 1px 0; }}
QListWidget::item:hover {{ background: {t["hover"]}; }}
QListWidget::item:selected {{ background: {t["selection"]}; color: {t["selection_text"]}; }}

QPlainTextEdit, QLineEdit, QComboBox, QTimeEdit, QSpinBox {{
    background: {t["input_bg"]}; color: {t["text"]};
    border: 1px solid {t["border_strong"]}; border-radius: {RADIUS_SMALL}px;
    selection-background-color: {t["accent"]}; selection-color: {t["accent_text"]};
}}
QPlainTextEdit {{ padding: 6px; }}
QLineEdit {{ padding: 0 10px; min-height: 32px; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QTimeEdit:focus {{ border: 2px solid {t["accent"]}; }}
QPlainTextEdit[mono="true"] {{ font-family: {MONO_FAMILIES}; font-size: {TYPE_SCALE["caption"]}px; }}
QComboBox {{ padding: 0 10px; min-height: 32px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{
    background: {t["surface"]}; color: {t["text"]}; border: 1px solid {t["border"]};
    selection-background-color: {t["selection"]}; selection-color: {t["selection_text"]};
    outline: none;
}}
QTimeEdit {{ padding: 0 8px; min-height: 32px; }}
QTimeEdit::up-button, QTimeEdit::down-button, QSpinBox::up-button, QSpinBox::down-button {{
    width: 14px; border: none; background: transparent;
}}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t["scroll_handle"]}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {t["scroll_handle_hover"]}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t["scroll_handle"]}; border-radius: 3px; min-width: 28px; }}
QScrollBar::handle:horizontal:hover {{ background: {t["scroll_handle_hover"]}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: transparent; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QAbstractScrollArea::corner {{ background: transparent; }}

QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{ width: 0; height: 0; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QToolTip {{ background: {t["surface"]}; color: {t["text"]}; border: 1px solid {t["border"]}; padding: 4px 8px; }}
QMenu {{ background: {t["surface"]}; color: {t["text"]}; border: 1px solid {t["border"]}; padding: 4px; }}
QMenu::item {{ padding: 6px 16px; border-radius: {RADIUS_SMALL}px; }}
QMenu::item:selected {{ background: {t["selection"]}; color: {t["selection_text"]}; }}
QSplitter::handle {{ background: transparent; }}
QStatusBar {{ background: {t["surface"]}; color: {t["muted"]}; }}
"""


def build_palette(theme: str) -> QPalette:
    t = tokens(theme)
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(t["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(t["input_bg"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t["surface_alt"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(t["surface"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t["selection"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(t["selection_text"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["surface"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["muted"]))
    return pal


def apply_theme(app: QApplication | None, mode: str) -> str:
    """Aplica QSS + QPalette para o modo pedido; devolve o tema efetivo ('light'/'dark')."""
    resolved = resolve_theme(mode if mode in VALID_THEMES else THEME_SYSTEM)
    if app is None:
        return resolved
    app.setStyleSheet(build_qss(resolved))
    app.setPalette(build_palette(resolved))
    return resolved


def diff_colors(theme: str) -> dict[str, str]:
    """Cores usadas pelo viewer de diff e pelo editor de conflitos."""
    t = tokens(theme)
    return {
        "add_bg": t["diff_add_bg"],
        "add_fg": t["diff_add_fg"],
        "del_bg": t["diff_del_bg"],
        "del_fg": t["diff_del_fg"],
        "hunk_bg": t["diff_hunk_bg"],
        "hunk_fg": t["diff_hunk_fg"],
        "meta_fg": t["diff_meta_fg"],
        "conflict_bg": t["conflict_bg"],
        "conflict_fg": t["conflict_fg"],
        "text": t["text"],
        "surface": t["surface"],
        "muted": t["muted"],
        "error": t["error"],
        "success": t["success"],
    }


def classify_diff_line(line: str) -> str:
    """Classifica uma linha de diff: add, del, hunk, file, meta, conflict ou plain."""
    if line.startswith("+++ ") or line.startswith("--- ") or line.startswith("diff --git "):
        return "file"
    if line.startswith("@@"):
        return "hunk"
    if line.startswith("index ") or line.startswith("new file") or line.startswith("deleted file") or line.startswith("similarity"):
        return "meta"
    if line.startswith("<<<<<<<") or line.startswith("=======") or line.startswith(">>>>>>>"):
        return "conflict"
    if line.startswith("+"):
        return "add"
    if line.startswith("-"):
        return "del"
    return "plain"


def diff_line_colors(kind: str, colors: dict[str, str]) -> tuple[str | None, str | None]:
    """(fundo, texto) para o tipo de linha; None = cor padrao do editor."""
    if kind == "add":
        return colors["add_bg"], colors["add_fg"]
    if kind == "del":
        return colors["del_bg"], colors["del_fg"]
    if kind == "hunk":
        return colors["hunk_bg"], colors["hunk_fg"]
    if kind == "file":
        return colors["surface"], colors["text"]
    if kind == "meta":
        return None, colors["meta_fg"]
    if kind == "conflict":
        return colors["conflict_bg"], colors["conflict_fg"]
    return None, None
