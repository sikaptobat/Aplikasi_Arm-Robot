"""Cute decorations for the kiosk, drawn in code (original artwork, no image files):
a teddy bear and a kawaii girl, with a very gentle bobbing animation."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


def _c(hex_: str, alpha: int = 255) -> QColor:
    c = QColor(hex_)
    c.setAlpha(alpha)
    return c


def _ell(p: QPainter, cx: float, cy: float, rx: float, ry: float | None = None) -> None:
    ry = rx if ry is None else ry
    p.drawEllipse(QRectF(cx - rx, cy - ry, 2 * rx, 2 * ry))


def _star(p: QPainter, cx: float, cy: float, r: float, color: QColor) -> None:
    path = QPainterPath()
    path.moveTo(cx, cy - r)
    path.quadTo(cx, cy, cx + r, cy)
    path.quadTo(cx, cy, cx, cy + r)
    path.quadTo(cx, cy, cx - r, cy)
    path.quadTo(cx, cy, cx, cy - r)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPath(path)


def _heart(p: QPainter, cx: float, cy: float, s: float, color: QColor) -> None:
    path = QPainterPath()
    path.moveTo(cx, cy + s)
    path.cubicTo(cx - 2.2 * s, cy - 0.2 * s, cx - 0.9 * s, cy - 1.6 * s, cx, cy - 0.5 * s)
    path.cubicTo(cx + 0.9 * s, cy - 1.6 * s, cx + 2.2 * s, cy - 0.2 * s, cx, cy + s)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPath(path)


def draw_teddy(p: QPainter) -> None:
    brown, dark, light = _c("#C68B59"), _c("#8A5A34"), _c("#F6DDBF")
    p.setPen(QPen(dark, 2))
    p.setBrush(brown)
    _ell(p, 22, 26, 14); _ell(p, 78, 26, 14)
    p.setBrush(_c("#F0B9A0")); p.setPen(Qt.PenStyle.NoPen)
    _ell(p, 22, 26, 7); _ell(p, 78, 26, 7)
    # bow tie
    p.setBrush(_c("#FF6FA8")); p.setPen(QPen(_c("#E04888"), 1.5))
    p.drawPolygon(QPolygonF([QPointF(50, 90), QPointF(31, 80), QPointF(31, 99)]))
    p.drawPolygon(QPolygonF([QPointF(50, 90), QPointF(69, 80), QPointF(69, 99)]))
    _ell(p, 50, 90, 5)
    # head
    p.setBrush(brown); p.setPen(QPen(dark, 2))
    _ell(p, 50, 54, 38, 33)
    p.setBrush(light); p.setPen(Qt.PenStyle.NoPen)
    _ell(p, 50, 66, 17, 12.5)
    p.setBrush(_c("#FF8DB8", 120))
    _ell(p, 25, 62, 6.5, 4.2); _ell(p, 75, 62, 6.5, 4.2)
    p.setBrush(_c("#3A2418"))
    _ell(p, 50, 59.5, 5.5, 3.8)
    _ell(p, 35, 47, 4.6); _ell(p, 65, 47, 4.6)
    p.setBrush(QColor("white"))
    _ell(p, 33.5, 45.4, 1.6); _ell(p, 63.5, 45.4, 1.6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_c("#3A2418"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    mouth = QPainterPath()
    mouth.moveTo(50, 63); mouth.lineTo(50, 67)
    mouth.moveTo(43.5, 68.5); mouth.quadTo(47, 73, 50, 67)
    mouth.moveTo(50, 67); mouth.quadTo(53, 73, 56.5, 68.5)
    p.drawPath(mouth)
    _star(p, 90, 10, 6, _c("#FFD166"))
    _heart(p, 8, 14, 4, _c("#FF8DB8"))


def draw_girl(p: QPainter) -> None:
    hair, hair_hi = _c("#5B3A57"), _c("#7A5176")
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(hair)
    _ell(p, 17, 26, 13); _ell(p, 83, 26, 13)          # buns
    _ell(p, 50, 52, 41, 40)                           # back hair
    p.setBrush(_c("#FF6FA8"))
    _ell(p, 20, 38, 5.5); _ell(p, 80, 38, 5.5)        # ribbons
    # dress
    dress = QPainterPath()
    dress.moveTo(20, 100); dress.quadTo(50, 80, 80, 100); dress.closeSubpath()
    p.setBrush(_c("#FF8DB8")); p.drawPath(dress)
    p.setBrush(QColor("white")); _ell(p, 50, 91, 3.2)
    # face
    p.setBrush(_c("#FFE3D0"))
    _ell(p, 50, 58, 30, 28.5)
    # bangs
    bangs = QPainterPath()
    bangs.moveTo(19, 52); bangs.quadTo(26, 20, 50, 22); bangs.quadTo(74, 20, 81, 52)
    bangs.quadTo(70, 38, 60, 42); bangs.quadTo(50, 30, 40, 42); bangs.quadTo(30, 38, 19, 52)
    p.setBrush(hair); p.drawPath(bangs)
    p.setBrush(hair_hi); p.setOpacity(0.5)
    _ell(p, 38, 29, 7, 3); p.setOpacity(1)
    # eyes
    p.setBrush(_c("#3A2A4A"))
    _ell(p, 38, 60, 5.2, 7.2); _ell(p, 62, 60, 5.2, 7.2)
    p.setBrush(QColor("white"))
    _ell(p, 36.4, 57, 2.3); _ell(p, 60.4, 57, 2.3)
    _ell(p, 39.5, 63, 1.1); _ell(p, 63.5, 63, 1.1)
    # blush + smile
    p.setBrush(_c("#FF8DB8", 130))
    _ell(p, 28, 69, 6, 3.6); _ell(p, 72, 69, 6, 3.6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_c("#C0506E"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    smile = QPainterPath(); smile.moveTo(45, 72); smile.quadTo(50, 78, 55, 72)
    p.drawPath(smile)
    _star(p, 92, 62, 6, _c("#FFD166"))
    _heart(p, 6, 70, 4, _c("#FF8DB8"))


class DecorWidget(QWidget):
    """Draws one illustration on a 100x100 canvas, bobbing gently up and down."""

    DRAWERS = {"teddy": draw_teddy, "girl": draw_girl}

    def __init__(self, kind: str, size: int = 96, phase: float = 0.0) -> None:
        super().__init__()
        self._draw = self.DRAWERS[kind]
        self._bob = 0.0
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(2400)
        self._anim.setEasingCurve(QEasingCurve.Type.Linear)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._on_bob)
        self._phase_ms = int(phase * 2400)

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self._anim.state() != QVariantAnimation.State.Running:
            self._anim.start()
            self._anim.setCurrentTime(self._phase_ms)

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        self._anim.pause()

    def _on_bob(self, v) -> None:
        self._bob = math.sin(2 * math.pi * float(v))   # seamless loop
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = min(self.width(), self.height()) / 100.0
        p.translate(0, self._bob * 3)
        p.scale(s, s)
        self._draw(p)
        p.end()
