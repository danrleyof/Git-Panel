"""Viewer de diff colorido e editor de conflitos com marcadores destacados."""

from __future__ import annotations

from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from .theme import classify_diff_line, diff_colors, diff_line_colors


def _line_selections(editor: QPlainTextEdit, colors: dict[str, str], only_conflict: bool = False) -> list[str]:
    """Cria ExtraSelections para cada linha conforme o tipo; devolve os tipos em ordem."""
    selections: list[QTextEdit.ExtraSelection] = []
    kinds: list[str] = []
    block = editor.document().begin()
    while block.isValid():
        text = block.text()
        kind = classify_diff_line(text)
        kinds.append(kind)
        if only_conflict and kind != "conflict":
            bg, fg = None, None
        else:
            bg, fg = diff_line_colors(kind, colors)
        if bg:
            # fundo na largura toda da linha
            sel = QTextEdit.ExtraSelection()
            sel.cursor = QTextCursor(block)
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(bg))
            fmt.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.format = fmt
            selections.append(sel)
        if fg:
            cursor = QTextCursor(block)
            cursor.setPosition(block.position())
            cursor.setPosition(block.position() + len(text), QTextCursor.MoveMode.KeepAnchor)
            sel = QTextEdit.ExtraSelection()
            sel.cursor = cursor
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(fg))
            if kind == "file":
                fmt.setFontWeight(600)
            sel.format = fmt
            selections.append(sel)
        block = block.next()
    editor.setExtraSelections(selections)
    return kinds


class DiffView(QPlainTextEdit):
    """Diff somente leitura com fundo verde/vermelho por linha e hunks destacados."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setProperty("mono", True)
        self._colors = diff_colors("light")
        self.line_kinds: list[str] = []
        self.setPlaceholderText("Selecione algo para ver o diff.")

    def set_theme(self, theme: str) -> None:
        self._colors = diff_colors(theme)
        if self.toPlainText():
            self.line_kinds = _line_selections(self, self._colors)

    def set_diff(self, text: str) -> None:
        self.setPlainText(text)
        self.line_kinds = _line_selections(self, self._colors)

    def clear(self) -> None:  # type: ignore[override]
        super().clear()
        self.line_kinds = []


class ConflictEdit(QPlainTextEdit):
    """Editor do arquivo em conflito: marcadores <<<<<<< / ======= / >>>>>>> destacados."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setProperty("mono", True)
        self._colors = diff_colors("light")
        self.line_kinds: list[str] = []
        self.textChanged.connect(self.refresh_highlight)

    def set_theme(self, theme: str) -> None:
        self._colors = diff_colors(theme)
        self.refresh_highlight()

    def refresh_highlight(self) -> None:
        self.line_kinds = _line_selections(self, self._colors, only_conflict=True)

    def set_content(self, text: str) -> None:
        self.setPlainText(text)
        self.refresh_highlight()

    def has_markers(self) -> bool:
        return "conflict" in self.line_kinds
