"""Icones SVG no estilo Fluent (traco 1.5px, grade 20px) e icones do app/bandeja."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer

from .theme import tokens

ICONS_DIR = Path(__file__).resolve().parent.parent / "resources" / "icons"


def icon_names() -> list[str]:
    """Nomes de todos os SVGs disponiveis em resources/icons."""
    return sorted(p.stem for p in ICONS_DIR.glob("*.svg"))


@lru_cache(maxsize=512)
def _render_pixmap(name: str, color: str, size: int) -> QPixmap:
    path = ICONS_DIR / f"{name}.svg"
    if not path.exists():
        return QPixmap()
    svg = path.read_text(encoding="utf-8").replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        return QPixmap()
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size * 2, size * 2))
    painter.end()
    pix.setDevicePixelRatio(2.0)
    return pix


def icon(name: str, color: str, size: int = 16) -> QIcon:
    """QIcon a partir do SVG tintado com a cor pedida."""
    pix = _render_pixmap(name, color, size)
    return QIcon(pix) if not pix.isNull() else QIcon()


def pixmap(name: str, color: str, size: int = 16) -> QPixmap:
    return _render_pixmap(name, color, size)


def _mix(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        round(c1.red() + (c2.red() - c1.red()) * t),
        round(c1.green() + (c2.green() - c1.green()) * t),
        round(c1.blue() + (c2.blue() - c1.blue()) * t),
        round(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def _rounded_square(h: float, r: float, steps: int) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    corners = (
        (h - r, -h + r, -90.0, 0.0),
        (h - r, h - r, 0.0, 90.0),
        (-h + r, h - r, 90.0, 180.0),
        (-h + r, -h + r, 180.0, 270.0),
    )
    for cx, cy, a0, a1 in corners:
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


# Projecao isometrica: eixo x desce para a direita, y desce para a esquerda, z sobe.
_ISO_A, _ISO_B, _ISO_C = 1.0, 0.55, 0.62


def _iso_pt(ox: float, oy: float, scale: float, x: float, y: float, z: float) -> QPointF:
    return QPointF(
        ox + (x - y) * _ISO_A * scale,
        oy + ((x + y) * _ISO_B - z * _ISO_C) * scale,
    )


def _visible_face_run(per: list[tuple[float, float]]) -> list[int]:
    """Indices de segmentos do perimetro com normal voltada para a camera (+x/+y)."""
    n = len(per)
    flags = []
    for i in range(n):
        x0, y0 = per[i]
        x1, y1 = per[(i + 1) % n]
        nx, ny = y1 - y0, -(x1 - x0)
        length = math.hypot(nx, ny) or 1.0
        flags.append((nx / length + ny / length) > 0.06)
    if not any(flags):
        return []
    start = next(i for i in range(n) if flags[i] and not flags[i - 1])
    chain: list[int] = []
    i = start
    while flags[i % n] and len(chain) < n:
        chain.append(i % n)
        i += 1
    return chain


def _draw_slab(
    p: QPainter,
    ox: float,
    oy: float,
    scale: float,
    cx: float,
    cy: float,
    h: float,
    r: float,
    z_top: float,
    z_bot: float,
    top_hi: QColor,
    top_lo: QColor,
    side_hi: QColor,
    side_lo: QColor,
    *,
    steps: int = 6,
    outline: bool = True,
) -> None:
    per = [(cx + dx, cy + dy) for dx, dy in _rounded_square(h, r, steps)]
    run = _visible_face_run(per)
    top = [_iso_pt(ox, oy, scale, x, y, z_top) for x, y in per]
    bot = [_iso_pt(ox, oy, scale, x, y, z_bot) for x, y in per]
    if run:
        idx = run + [(run[-1] + 1) % len(per)]
        poly = QPolygonF([top[i] for i in idx] + [bot[i] for i in reversed(idx)])
        rect = poly.boundingRect()
        grad = QLinearGradient(rect.bottomLeft(), rect.bottomRight())
        grad.setColorAt(0.0, side_lo)
        grad.setColorAt(0.5, _mix(side_lo, side_hi, 0.5))
        grad.setColorAt(1.0, side_hi)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawPolygon(poly)
    poly = QPolygonF(top)
    rect = poly.boundingRect()
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, top_hi)
    grad.setColorAt(1.0, top_lo)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    p.drawPolygon(poly)
    if outline:
        pen = QPen(QColor(255, 255, 255, 14))
        pen.setWidthF(max(0.7, scale * 0.025))
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(poly)


def _stroked_path(points: list[QPointF], width: float) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(points[0])
    for pt in points[1:]:
        path.lineTo(pt)
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(path)


def _render_app_pixmap(theme: str, size: int) -> QPixmap:
    t = tokens(theme)
    top_hi, top_lo = QColor(t["icon_top_hi"]), QColor(t["icon_top_lo"])
    side_hi, side_lo = QColor(t["icon_side_hi"]), QColor(t["icon_side_lo"])
    pad_top_hi, pad_top_lo = QColor(t["icon_pad_top_hi"]), QColor(t["icon_pad_top_lo"])
    pad_side_hi, pad_side_lo = QColor(t["icon_pad_side_hi"]), QColor(t["icon_pad_side_lo"])
    glyph_hi, glyph_lo = QColor(t["icon_glyph_hi"]), QColor(t["icon_glyph_lo"])
    glyph_side_hi, glyph_side_lo = QColor(t["icon_glyph_side_hi"]), QColor(t["icon_glyph_side_lo"])
    ribbon_hi, ribbon_lo = QColor(t["icon_ribbon_hi"]), QColor(t["icon_ribbon_lo"])
    shadow = QColor(t["icon_shadow"])
    shadow.setAlpha(85 if theme == "light" else 105)

    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # em tamanhos pequenos a plataforma vira sujeira: so o glifo, em contraste pleno
    small = size <= 32
    if small:
        text = QColor(t["text"])
        shade = QColor(t["surface"])
        glyph_hi = text
        glyph_lo = _mix(text, shade, 0.22)
        glyph_side_hi = _mix(text, shade, 0.38)
        glyph_side_lo = _mix(text, shade, 0.62)
        ribbon_hi = _mix(text, shade, 0.18)
        ribbon_lo = _mix(text, shade, 0.50)
        wmin_x, wmax_x = -2.15, 2.15
        wmin_y, wmax_y = -4.10, -1.02
    else:
        wmin_x, wmax_x = -4.10, 4.10
        wmin_y, wmax_y = -3.85, 2.45
    margin = size * 0.04
    scale = min((size - 2 * margin) / (wmax_x - wmin_x), (size - 2 * margin) / (wmax_y - wmin_y))
    ox = size / 2 - (wmin_x + wmax_x) / 2 * scale
    oy = size / 2 - (wmin_y + wmax_y) / 2 * scale

    if not small:
        # plataforma em tres degraus
        slab_kind = (top_hi, top_lo, side_hi, side_lo)
        _draw_slab(p, ox, oy, scale, 0.0, 0.0, 2.05, 0.24, 1.50, 0.00, *slab_kind)
        _draw_slab(p, ox, oy, scale, 0.0, 0.0, 1.70, 0.22, 2.40, 1.50, *slab_kind)
        _draw_slab(p, ox, oy, scale, 0.0, 0.0, 1.38, 0.20, 3.15, 2.40, *slab_kind)

        # blocos elevados nos cantos do topo (atras, direita e esquerda)
        pad_kind = (pad_top_hi, pad_top_lo, pad_side_hi, pad_side_lo)
        for cx, cy in ((-0.92, -0.92), (0.92, -0.92), (-0.92, 0.92)):
            _draw_slab(p, ox, oy, scale, cx, cy, 0.42, 0.10, 3.70, 3.15, *pad_kind, steps=4, outline=False)

    # glifo: no de branch em isometria (tres cubos ligados por fitas)
    cube = 0.36
    z_top = 4.85
    dz_cube = 0.80
    c1 = (-1.25, -0.62)
    c2 = (1.25, -0.08)
    c3 = (0.02, 1.02)
    elbow1 = (c3[0], c1[1] + (c3[0] - c1[0]) * (_ISO_B / _ISO_A))
    elbow2 = (c3[0], c2[1] + (c2[0] - c3[0]) * (_ISO_B / _ISO_A))
    ribbon_w = 0.36 * scale
    ribbon_z = z_top - 0.10
    ribbon_dz = 0.40

    def sp(sx: float, sy0: float, z: float) -> QPointF:
        return QPointF(ox + sx * _ISO_A * scale, oy + (sy0 - z * _ISO_C) * scale)

    def ribbon(points: list[tuple[float, float]], zt: float, dz: float) -> None:
        top_path = _stroked_path([sp(x, y, zt) for x, y in points], ribbon_w)
        side_path = _stroked_path([sp(x, y, zt - dz) for x, y in points], ribbon_w)
        rect = side_path.boundingRect()
        g_side = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g_side.setColorAt(0.0, ribbon_hi)
        g_side.setColorAt(1.0, ribbon_lo)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g_side)
        p.drawPath(side_path)
        rect = top_path.boundingRect()
        g_top = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g_top.setColorAt(0.0, glyph_hi)
        g_top.setColorAt(1.0, glyph_lo)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g_top)
        p.drawPath(top_path)

    # sombra do glifo projetada no topo da plataforma
    if not small:
        sh_dx, sh_dy = 0.14, 0.28
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shadow)
        for sx, sy0 in (c1, c2, c3):
            px = ((sx + sh_dx) / _ISO_A + (sy0 + sh_dy) / _ISO_B) / 2.0
            py = ((sy0 + sh_dy) / _ISO_B - (sx + sh_dx) / _ISO_A) / 2.0
            per = [(px + dx, py + dy) for dx, dy in _rounded_square(cube * 0.96, 0.08, 3)]
            p.drawPolygon(QPolygonF([_iso_pt(ox, oy, scale, x, y, 3.15) for x, y in per]))
        for pts in ((c1, elbow1, c3), (c2, elbow2)):
            p.drawPath(_stroked_path([sp(x + sh_dx, y + sh_dy, 3.15) for x, y in pts], ribbon_w * 0.96))

    # fitas antes dos cubos (cubos por cima das juntas)
    ribbon([c1, elbow1, c3], ribbon_z, ribbon_dz)
    ribbon([c2, elbow2], ribbon_z, ribbon_dz)
    cube_kind = (glyph_hi, glyph_lo, glyph_side_hi, glyph_side_lo)
    for sx, sy0 in (c1, c2, c3):
        px = (sx / _ISO_A + sy0 / _ISO_B) / 2.0
        py = (sy0 / _ISO_B - sx / _ISO_A) / 2.0
        _draw_slab(p, ox, oy, scale, px, py, cube, 0.055, z_top, z_top - dz_cube, *cube_kind, steps=4, outline=False)

    p.end()
    return pix


@lru_cache(maxsize=16)
def _app_pixmap(theme: str, size: int) -> QPixmap:
    return _render_app_pixmap(theme, size)


def make_app_icon(theme: str = "light") -> QIcon:
    """Icone isometrico do app: plataforma em degraus com o glifo de branch em blocos."""
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        result.addPixmap(_app_pixmap(theme, size))
    return result


def make_tray_icon(theme: str = "light") -> QIcon:
    """Icone monocromatico da bandeja: no de branch no traco do tema."""
    t = tokens(theme)
    size = 64
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(t["text"]))
    pen.setWidth(5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(20, 16, 20, 48)
    p.drawLine(20, 30, 44, 30)
    p.drawLine(44, 30, 44, 40)
    p.setBrush(QColor(t["text"]))
    for cx, cy in ((20, 14), (20, 50), (44, 46)):
        p.drawEllipse(cx - 6, cy - 6, 12, 12)
    p.end()
    return QIcon(pix)
