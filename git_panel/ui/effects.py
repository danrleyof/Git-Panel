"""Brilho espelhado (sheen) que atravessa botoes ao passar o mouse."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QPropertyAnimation, QRectF, Qt, Property
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from .theme import tokens

BAND_FRACTION = 0.16
MIN_BAND = 14.0
MAX_BAND = 46.0
RADIUS = 6.0
DURATION_MS = 620
SWEEP_FROM = -0.30
SWEEP_TO = 1.30


class SheenOverlay(QWidget):
    """Camada transparente sobre o botao: faixa diagonal clara que anda da esquerda para a direita."""

    def __init__(self, button: QPushButton, band: QColor, round_button: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent or button)
        self._band = QColor(band)
        self._round = round_button
        self._progress = SWEEP_FROM
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(button.rect())
        self.hide()

    def get_progress(self) -> float:
        return self._progress

    def set_progress(self, value: float) -> None:
        self._progress = value
        self.update()

    progress = Property(float, get_progress, set_progress)

    def set_band(self, color: QColor) -> None:
        self._band = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - API Qt
        w, h = float(self.width()), float(self.height())
        if w <= 0 or h <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = min(w, h) / 2.0 if self._round else RADIUS
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0.0, 0.0, w, h), radius, radius)
        p.setClipPath(clip)

        band_w = max(MIN_BAND, min(MAX_BAND, w * BAND_FRACTION))
        slant = h * 0.75
        cx = -band_w - slant + self._progress * (w + 2.0 * band_w + 2.0 * slant)
        top = cx - slant * 0.5
        bottom = cx + slant * 0.5

        poly = QPolygonF(
            [
                QPointF(top - band_w, 0.0),
                QPointF(top + band_w, 0.0),
                QPointF(bottom + band_w, h),
                QPointF(bottom - band_w, h),
            ]
        )
        grad = QLinearGradient(top - band_w, 0.0, top + band_w, 0.0)
        peak = QColor(self._band)
        edge = QColor(self._band)
        edge.setAlpha(0)
        soft = QColor(self._band)
        soft.setAlpha(int(peak.alpha() * 0.45))
        grad.setColorAt(0.0, edge)
        grad.setColorAt(0.34, soft)
        grad.setColorAt(0.55, peak)
        grad.setColorAt(0.76, soft)
        grad.setColorAt(1.0, edge)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawPolygon(poly)
        p.end()


class HoverSheen(QObject):
    """Filtro de eventos: instala o SheenOverlay em todo QPushButton comum e anima no hover."""

    def __init__(self, app: QObject, theme_getter) -> None:
        super().__init__(app)
        self._theme_getter = theme_getter
        self._overlays: dict[int, tuple[SheenOverlay, QPropertyAnimation]] = {}

    def _band_for(self, button: QPushButton) -> QColor:
        t = tokens(self._theme_getter())
        accented = button.isChecked() or button.property("accent") in (True, "true")
        color = QColor(t["sheen_gloss"] if accented else t["sheen_metal"])
        color.setAlpha(72 if accented else 64)
        return color

    @staticmethod
    def _is_round(button: QPushButton) -> bool:
        for prop in ("avatar", "icononly", "chip"):
            if button.property(prop) in (True, "true"):
                return True
        return False

    def _ensure(self, button: QPushButton) -> tuple[SheenOverlay, QPropertyAnimation]:
        key = id(button)
        entry = self._overlays.get(key)
        if entry is not None:
            overlay, anim = entry
            overlay.set_band(self._band_for(button))
            return overlay, anim
        overlay = SheenOverlay(button, self._band_for(button), self._is_round(button))
        if button.cursor().shape() == Qt.CursorShape.ArrowCursor:
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        anim = QPropertyAnimation(overlay, b"progress", overlay)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(overlay.hide)
        button.destroyed.connect(lambda *_: self._overlays.pop(key, None))
        self._overlays[key] = (overlay, anim)
        return overlay, anim

    def _eligible(self, obj: QObject) -> bool:
        if not isinstance(obj, QPushButton):
            return False
        if type(obj) is not QPushButton:
            return False
        if obj.property("segment") or obj.property("noSheen"):
            return False
        return True

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 - API Qt
        kind = event.type()
        if kind == QEvent.Type.Enter and self._eligible(obj):
            button = obj
            if button.isEnabled() and button.isVisible():
                overlay, anim = self._ensure(button)
                overlay.setGeometry(button.rect())
                overlay.raise_()
                overlay.show()
                anim.stop()
                anim.setDuration(DURATION_MS)
                anim.setStartValue(SWEEP_FROM)
                anim.setEndValue(SWEEP_TO)
                anim.start()
        elif kind == QEvent.Type.Hide and isinstance(obj, QPushButton):
            entry = self._overlays.get(id(obj))
            if entry is not None:
                entry[1].stop()
                entry[0].hide()
        elif kind == QEvent.Type.Resize and isinstance(obj, QPushButton):
            entry = self._overlays.get(id(obj))
            if entry is not None:
                entry[0].setGeometry(obj.rect())
        return False


def install_hover_sheen(app: QApplication, theme_getter) -> HoverSheen:
    """Instala o filtro uma unica vez na aplicacao e devolve o controlador."""
    existing = getattr(app, "_hover_sheen", None)
    if isinstance(existing, HoverSheen):
        return existing
    controller = HoverSheen(app, theme_getter)
    app.installEventFilter(controller)
    setattr(app, "_hover_sheen", controller)
    return controller
