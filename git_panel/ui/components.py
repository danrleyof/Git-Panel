"""Componentes visuais Fluent 2: Card, Badge, ToggleSwitch, DayChip, InfoBar, SegmentedControl, FloatingDock, NavigationView."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from .icons import icon, pixmap
from .theme import tokens

LEVELS = ("info", "success", "warn", "error")
_LEVEL_ICON = {"info": "info", "success": "check-circle", "warn": "warning", "error": "error"}
_LEVEL_COLOR = {"info": "accent", "success": "success", "warn": "warning", "error": "error"}


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class Card(QFrame):
    """Card Fluent: superficie elevada, cantos 8px, titulo de secao opcional."""

    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._theme = "light"
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(16)
        self._shadow.setOffset(0, 2)
        self._shadow.setColor(QColor(0, 0, 0, 20))
        self.setGraphicsEffect(self._shadow)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 20)
        outer.setSpacing(14)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "section")
        if title:
            self.header.addWidget(self.title_label)
        self.header.addStretch(1)
        outer.addLayout(self.header)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        outer.addLayout(self.body, 1)

    def add_header_widget(self, widget: QWidget) -> None:
        self.header.insertWidget(self.header.count() - 1, widget)

    def add_header_action(self, widget: QWidget) -> None:
        """Acao de cabecalho alinhada a direita do card."""
        self.header.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._shadow.setColor(QColor(0, 0, 0, 20 if theme == "light" else 80))


class Badge(QLabel):
    """Pilula compacta de estado (branch, ahead/behind, dirty, agenda)."""

    def __init__(self, text: str = "", kind: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("badge")
        self.setProperty("kind", kind)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set_badge(self, text: str, kind: str = "neutral") -> None:
        self.setText(text)
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        self.setProperty("kind", kind)
        _repolish(self)


class ToggleSwitch(QCheckBox):
    """Chave liga/desliga no estilo Fluent (trilho contornado desligado, preenchido ligado)."""

    TRACK_W = 40
    TRACK_H = 20

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._theme = "light"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(28)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        return QSize(self.TRACK_W + 10 + fm.horizontalAdvance(self.text()) + 4, 28)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, pos) -> bool:  # type: ignore[override]
        return self.rect().contains(pos)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = tokens(self._theme)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cy = self.height() / 2.0
        checked = self.isChecked()
        enabled = self.isEnabled()
        track = QRectF(0.6, cy - self.TRACK_H / 2.0 + 0.6, self.TRACK_W - 1.2, self.TRACK_H - 1.2)
        if checked:
            fill = QColor(t["accent"])
            if not enabled:
                fill.setAlpha(110)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(track, track.height() / 2.0, track.height() / 2.0)
            knob_x = self.TRACK_W - 10.5
            p.setBrush(QColor(t["accent_text"]))
        else:
            pen = QPen(QColor(t["muted"]))
            pen.setWidthF(1.4)
            if not enabled:
                pen.setColor(QColor(t["border_strong"]))
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track, track.height() / 2.0, track.height() / 2.0)
            knob_x = 10.5
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["muted"] if enabled else t["border_strong"]))
        p.drawEllipse(QPointF(knob_x, cy), 5.2, 5.2)
        if self.hasFocus():
            pen = QPen(QColor(t["accent"]))
            pen.setWidth(2)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track.adjusted(-2, -2, 2, 2), track.height() / 2.0 + 2, track.height() / 2.0 + 2)
        if self.text():
            font = QFont(self.font())
            font.setPixelSize(14)
            p.setFont(font)
            p.setPen(QColor(t["text"] if enabled else t["muted"]))
            p.drawText(
                QRectF(self.TRACK_W + 10, 0, self.width() - self.TRACK_W - 10, self.height()),
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                self.text(),
            )
        p.end()


class DayChip(QPushButton):
    """Chip selecionavel de dia da semana (Seg..Dom)."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setProperty("chip", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class InfoBar(QFrame):
    """Faixa de aviso dispensavel: info/sucesso/aviso/erro, com icone e botao fechar."""

    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("infobar")
        self.setProperty("level", "info")
        self._theme = "light"
        self._level = "info"
        self._build()
        self._update_icons()
        self.hide()

    def _build(self) -> None:
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 8, 10)
        lay.setSpacing(10)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(20, 20)
        lay.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.title_label = QLabel()
        self.title_label.setObjectName("infobar-title")
        self.title_label.setWordWrap(True)
        self.body_label = QLabel()
        self.body_label.setWordWrap(True)
        self.body_label.setProperty("muted", True)
        text_col.addWidget(self.title_label)
        text_col.addWidget(self.body_label)
        lay.addLayout(text_col, 1)
        self.btn_close = QPushButton()
        self.btn_close.setProperty("subtle", True)
        self.btn_close.setProperty("compact", True)
        self.btn_close.setFixedSize(30, 30)
        self.btn_close.setToolTip("Dispensar")
        self.btn_close.clicked.connect(self.clear)
        lay.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignTop)

    @property
    def level(self) -> str:
        return self._level

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._update_icons()

    def _update_icons(self) -> None:
        t = tokens(self._theme)
        self.icon_label.setPixmap(pixmap(_LEVEL_ICON[self._level], t[_LEVEL_COLOR[self._level]], 20))
        self.btn_close.setIcon(icon("close", t["muted"], 14))

    def show_message(self, level: str, title: str, body: str = "") -> None:
        self._level = level if level in LEVELS else "info"
        self.setProperty("level", self._level)
        _repolish(self)
        self.title_label.setText(title)
        self.body_label.setText(body)
        self.body_label.setVisible(bool(body))
        self._update_icons()
        self.show()

    def clear(self) -> None:
        self.hide()
        self.closed.emit()


class SegmentedControl(QWidget):
    """Controle segmentado com API compativel com QTabWidget (currentIndex/currentChanged)."""

    currentChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("segmented")
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(4, 4, 4, 4)
        self._lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: list[QPushButton] = []
        self._current = -1
        self._group.idClicked.connect(self._on_clicked)

    def add_segment(self, text: str, tooltip: str = "") -> int:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setProperty("segment", True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            btn.setToolTip(tooltip)
        index = len(self._buttons)
        self._buttons.append(btn)
        self._group.addButton(btn, index)
        self._lay.addWidget(btn)
        return index

    def count(self) -> int:
        return len(self._buttons)

    def currentIndex(self) -> int:
        return self._current

    def setCurrentIndex(self, index: int) -> None:
        if index < 0 or index >= len(self._buttons):
            return
        changed = index != self._current
        self._current = index
        self._buttons[index].setChecked(True)
        if changed:
            self.currentChanged.emit(index)

    def _on_clicked(self, index: int) -> None:
        self.setCurrentIndex(index)


def _blend(a: QColor, b: QColor, amount: float) -> QColor:
    """Interpola duas cores (amount 0 = a, 1 = b)."""
    amount = max(0.0, min(1.0, amount))
    return QColor(
        round(a.red() + (b.red() - a.red()) * amount),
        round(a.green() + (b.green() - a.green()) * amount),
        round(a.blue() + (b.blue() - a.blue()) * amount),
    )


class DockItem(QPushButton):
    """Item de dock flutuante: pilula 100% redonda, icone + rotulo, hover animado e selecao no acento."""

    HEIGHT = 36
    ICON = 16
    PAD_L = 12
    PAD_R = 14
    ICON_GAP = 7
    BADGE_GAP = 6

    def __init__(self, label: str, icon_name: str = "", tooltip: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._icon_name = icon_name
        self._badge_text = ""
        self._theme = "light"
        self._selected = False
        self._hover = 0.0
        self._sel = 0.0
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if tooltip:
            self.setToolTip(tooltip)
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(140)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._set_hover_value)
        self._sel_anim = QVariantAnimation(self)
        self._sel_anim.setDuration(180)
        self._sel_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._sel_anim.valueChanged.connect(self._set_sel_value)
        self._sync_width()

    # --- estado -----------------------------------------------------------

    def label(self) -> str:
        return self._label

    def badge_text(self) -> str:
        return self._badge_text

    def set_badge(self, text: str) -> None:
        text = text.strip()
        if text == self._badge_text:
            return
        self._badge_text = text
        self._sync_width()
        self.update()

    def set_selected(self, selected: bool) -> None:
        if selected == self._selected:
            return
        self._selected = selected
        self._animate(self._sel_anim, self._sel, 1.0 if selected else 0.0)
        self._sync_width()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def _set_hover_value(self, value: object) -> None:
        self._hover = float(value)
        self.update()

    def _set_sel_value(self, value: object) -> None:
        self._sel = float(value)
        self.update()

    @staticmethod
    def _animate(anim: QVariantAnimation, current: float, target: float) -> None:
        anim.stop()
        anim.setStartValue(float(current))
        anim.setEndValue(float(target))
        anim.start()

    def _font(self, weight: QFont.Weight) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(weight)
        return font

    def _badge_width(self) -> int:
        if not self._badge_text:
            return 0
        fm = QFontMetrics(self._font(QFont.Weight.DemiBold))
        return self.BADGE_GAP + max(16, fm.horizontalAdvance(self._badge_text) + 10)

    def _sync_width(self) -> None:
        fm = QFontMetrics(self._font(QFont.Weight.DemiBold))
        width = self.PAD_L + (self.ICON + self.ICON_GAP if self._icon_name else 0)
        width += fm.horizontalAdvance(self._label) + self._badge_width() + self.PAD_R
        self.setFixedWidth(width)

    # --- eventos ----------------------------------------------------------

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._animate(self._hover_anim, self._hover, 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._animate(self._hover_anim, self._hover, 0.0)
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = tokens(self._theme)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.height() / 2.0
        sel = self._sel
        hover = max(self._hover, 1.0 if self.hasFocus() else 0.0)
        down = self.isDown()

        p.setPen(Qt.PenStyle.NoPen)
        if hover > 0.001 and sel < 0.999:
            base = QColor(t["selection"] if down else t["hover"])
            base.setAlphaF(hover * (1.0 - sel))
            p.setBrush(base)
            p.drawRoundedRect(rect, radius, radius)
        if sel > 0.001:
            accent = QColor(t["accent_pressed"] if down else t["accent"])
            accent.setAlphaF(sel)
            p.setBrush(accent)
            p.drawRoundedRect(rect, radius, radius)
        if not self.isEnabled():
            p.setBrush(QColor(t["bg"]))
            p.setOpacity(0.45)
            p.drawRoundedRect(rect, radius, radius)
            p.setOpacity(1.0)

        rest_text = _blend(QColor(t["muted"]), QColor(t["text"]), hover)
        fg = _blend(rest_text, QColor(t["accent_text"]), sel)

        # layout horizontal centralizado: icone + rotulo + badge
        font = self._font(QFont.Weight.DemiBold if sel >= 0.5 else QFont.Weight.Medium)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(self._label)
        badge_w = self._badge_width()
        total = (self.ICON + self.ICON_GAP if self._icon_name else 0) + text_w + badge_w
        x = rect.center().x() - total / 2.0
        cy = rect.center().y()
        if self._icon_name:
            glyph = pixmap(self._icon_name, fg.name(), self.ICON)
            p.drawPixmap(QPointF(x, cy - self.ICON / 2.0), glyph)
            x += self.ICON + self.ICON_GAP
        p.setFont(font)
        p.setPen(fg)
        p.drawText(
            QRectF(x, rect.top(), text_w + 2, rect.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self._label,
        )
        x += text_w
        if self._badge_text:
            bfm = QFontMetrics(self._font(QFont.Weight.DemiBold))
            bw = max(16, bfm.horizontalAdvance(self._badge_text) + 10)
            bx = x + self.BADGE_GAP
            pill = QRectF(bx, cy - 8, bw, 16)
            if sel >= 0.5:
                bg, fgc = QColor(t["accent_text"]), QColor(t["accent"])
            else:
                bg, fgc = QColor(t["selection"]), QColor(t["accent"])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(pill, 8, 8)
            bfont = self._font(QFont.Weight.DemiBold)
            bfont.setPixelSize(11)
            p.setFont(bfont)
            p.setPen(fgc)
            p.drawText(pill, int(Qt.AlignmentFlag.AlignCenter), self._badge_text)
        if self.hasFocus():
            pen = QPen(QColor(t["accent"]))
            pen.setWidth(2)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius - 1, radius - 1)
        p.end()


class FloatingDock(QWidget):
    """Barra de opcoes flutuante no rodape: pilula 100% redonda, sombra alta e API de abas."""

    currentChanged = Signal(int)

    PADDING = 6
    SPACING = 2
    BOTTOM_GAP = 14

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = "light"
        self._buttons: list[DockItem] = []
        self._current = -1
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idClicked.connect(self._on_clicked)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(self.PADDING, self.PADDING, self.PADDING, self.PADDING)
        self._lay.setSpacing(self.SPACING)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(44)
        self._shadow.setOffset(0, 12)
        self._apply_shadow()
        self.setGraphicsEffect(self._shadow)

    def _apply_shadow(self) -> None:
        self._shadow.setColor(QColor(0, 0, 0, 55 if self._theme == "light" else 160))

    def add_item(self, label: str, icon_name: str = "", tooltip: str = "") -> int:
        btn = DockItem(label, icon_name, tooltip, self)
        btn.set_theme(self._theme)
        index = len(self._buttons)
        self._buttons.append(btn)
        self._group.addButton(btn, index)
        self._lay.addWidget(btn)
        self.adjustSize()
        return index

    def add_segment(self, text: str, tooltip: str = "") -> int:
        """Compatibilidade com SegmentedControl: item sem icone."""
        return self.add_item(text, "", tooltip)

    def count(self) -> int:
        return len(self._buttons)

    def currentIndex(self) -> int:
        return self._current

    def setCurrentIndex(self, index: int) -> None:
        if index < 0 or index >= len(self._buttons):
            return
        changed = index != self._current
        self._current = index
        for i, btn in enumerate(self._buttons):
            btn.setChecked(i == index)
            btn.set_selected(i == index)
        if changed:
            self.currentChanged.emit(index)

    def set_badge(self, index: int, text: str) -> None:
        if 0 <= index < len(self._buttons):
            self._buttons[index].set_badge(text)
            self.adjustSize()
            self.reposition()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._apply_shadow()
        for btn in self._buttons:
            btn.set_theme(theme)
        self.update()

    def _on_clicked(self, index: int) -> None:
        self.setCurrentIndex(index)

    def reposition(self) -> None:
        """Centraliza no rodape do widget pai, flutuando sobre o conteudo."""
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - self.BOTTOM_GAP
        self.move(max(0, x), max(0, y))
        self.raise_()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self.reposition()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = tokens(self._theme)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.height() / 2.0
        top = QColor(t["surface"])
        bottom = QColor(t["dock_bg"])
        top.setAlpha(248)
        bottom.setAlpha(238)
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, top)
        grad.setColorAt(1.0, bottom)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(rect, radius, radius)
        pen = QPen(QColor(t["dock_border"]))
        pen.setWidth(1)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, radius, radius)
        p.end()


class NavDelegate(QStyledItemDelegate):
    """NavigationView lateral: icone, nome, branch e badges (ahead/behind/dirty) + pilula de acento."""

    HEIGHT = 58

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = "light"

    def set_theme(self, theme: str) -> None:
        self._theme = theme

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # type: ignore[override]
        return QSize(option.rect.width(), self.HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:  # type: ignore[override]
        data = index.data(Qt.ItemDataRole.UserRole) or {}
        t = tokens(self._theme)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect.adjusted(4, 2, -4, -2)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t["nav_selected"] if selected else t["hover"]))
            painter.drawRoundedRect(rect, 8, 8)
        if selected:
            painter.setBrush(QColor(t["accent"]))
            painter.drawRoundedRect(QRectF(rect.left() + 2, rect.center().y() - 9, 3, 18), 1.5, 1.5)

        glyph = pixmap("repo", t["accent"] if selected else t["muted"], 18)
        painter.drawPixmap(QPointF(rect.left() + 14, rect.top() + 9), glyph)

        left = rect.left() + 40
        right_pad = 12
        schedule = data.get("schedule")
        title_font = QFont(option.font)
        title_font.setPixelSize(13)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        title_right = rect.right() - right_pad
        if schedule:
            sched_font = QFont(option.font)
            sched_font.setPixelSize(11)
            painter.setFont(sched_font)
            painter.setPen(QColor(t["muted"]))
            sched_w = painter.fontMetrics().horizontalAdvance(schedule) + 18
            clock = pixmap("clock", t["muted"], 13)
            painter.drawPixmap(QPointF(title_right - sched_w + 2, rect.top() + 12), clock)
            painter.drawText(
                QRectF(title_right - sched_w + 18, rect.top() + 8, sched_w - 18, 20),
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight),
                schedule,
            )
            title_right -= sched_w + 6
        painter.setFont(title_font)
        painter.setPen(QColor(t["text"]))
        name = str(data.get("name", ""))
        title = painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, max(40, title_right - left))
        painter.drawText(QRectF(left, rect.top() + 7, title_right - left, 19), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), title)

        sub_font = QFont(option.font)
        sub_font.setPixelSize(11)
        painter.setFont(sub_font)
        fm = painter.fontMetrics()
        y = rect.top() + 30
        x = float(left)
        branch = str(data.get("branch") or "HEAD")
        painter.setPen(QColor(t["accent"] if selected else t["muted"]))
        painter.drawText(QRectF(x, y, 140, 15), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), branch)
        x += fm.horizontalAdvance(branch) + 6
        pills: list[tuple[str, str, str]] = []
        if data.get("ahead"):
            pills.append((f"↑{data['ahead']}", t["accent"], t["info_bg"]))
        if data.get("behind"):
            pills.append((f"↓{data['behind']}", t["warning"], t["warn_bg"]))
        if data.get("dirty"):
            pills.append((f"●{data['dirty']}", t["error"], t["error_bg"]))
        limit = rect.right() - right_pad
        for text, fg, bg in pills:
            w = fm.horizontalAdvance(text) + 11
            if x + w > limit:
                break
            pill_rect = QRectF(x, y + 1, w, 14)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(bg))
            painter.drawRoundedRect(pill_rect, 7, 7)
            painter.setPen(QColor(fg))
            painter.drawText(pill_rect, int(Qt.AlignmentFlag.AlignCenter), text)
            x += w + 4
        if data.get("error"):
            painter.setPen(QColor(t["error"]))
            painter.drawText(QRectF(left, y, limit - left, 15), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), "pasta inválida")
        painter.restore()
