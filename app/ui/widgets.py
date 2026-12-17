from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QGridLayout, QLabel,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from .theme import AMBER, GREEN, RED


def card(title: str | None = None) -> tuple[QWidget, QVBoxLayout]:
    w = QWidget()
    w.setObjectName("card")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(10)
    if title:
        h = QLabel(title.upper())
        h.setObjectName("h")
        lay.addWidget(h)
    return w, lay


class StatusPill(QLabel):
    COLORS = {"ok": GREEN, "bad": RED, "warn": AMBER, "off": "#B0809A"}

    def __init__(self, text: str = "", kind: str = "off") -> None:
        super().__init__()
        self.set(text, kind)

    def set(self, text: str, kind: str) -> None:
        c = self.COLORS[kind]
        self.setText(f"●  {text}")
        self.setStyleSheet(
            f"color:{c}; background:#FFFFFF; border:2px solid {c}; "
            "border-radius:11px; padding:3px 12px; font-weight:600;"
        )


class PreviewWidget(QFrame):
    """Camera preview with big countdown overlay."""

    RADIUS = 22   # corner rounding in px

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(420, 260)
        self._img: QImage | None = None
        self._overlay = ""
        self._placeholder = "Camera not connected"

    def set_frame(self, img: QImage) -> None:
        self._img = img
        self.update()

    def clear_frame(self, text: str = "Camera not connected") -> None:
        self._img = None
        self._placeholder = text
        self.update()

    def set_overlay(self, text: str) -> None:
        self._overlay = text
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), self.RADIUS, self.RADIUS)
        p.setClipPath(clip)                      # rounded corners for everything below
        p.fillRect(self.rect(), QColor("#3A1F2E"))
        if self._img is not None:
            scaled = self._img.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            p.drawImage(x, y, scaled)
        else:
            p.setPen(QColor("#E8B4CC"))
            p.setFont(QFont("Segoe UI", 13))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._placeholder)
        if self._overlay:
            capture = not self._overlay.isdigit()
            p.fillRect(self.rect(), QColor(90, 20, 60, 110))
            size = min(self.width(), self.height())
            p.setFont(QFont("Segoe UI", int(size * (0.12 if capture else 0.38) / 1.4), QFont.Weight.Black))
            p.setPen(QPen(QColor(GREEN if capture else "#FFFFFF")))
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, self._overlay)
        p.end()


class FadeStack(QStackedWidget):
    """QStackedWidget whose page changes fade the new page in (subtle, ~220 ms)."""

    DURATION_MS = 220

    def __init__(self) -> None:
        super().__init__()
        self._anim: QPropertyAnimation | None = None

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        if index == self.currentIndex() or not self.isVisible():
            super().setCurrentIndex(index)
            return
        super().setCurrentIndex(index)
        page = self.currentWidget()
        if page is None:
            return
        if self._anim is not None:
            self._anim.stop()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(self.DURATION_MS)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda p=page: p.setGraphicsEffect(None))
        self._anim = anim
        anim.start()


class PhotoGrid(QWidget):
    """Thumbnails of the session photos: 2 columns x 5 rows, filled left to
    right, then down (slot 1, 2 on the first row, 3, 4 on the second ...)."""

    COLS, ROWS = 2, 5
    THUMB = (168, 94)   # base width per column; height follows the available space
    EMPTY_CSS = ("background: rgba(255,255,255,0.55); border: 2px dashed #FFB3D1; "
                 "border-radius: 10px; color: #E8A0C0; font-size: 18px; font-weight: 700;")
    FILLED_CSS = "background: #3A1F2E; border: 2px solid #FF6FA8; border-radius: 10px;"

    def __init__(self) -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self._slots: list[QLabel] = []
        for i in range(self.COLS * self.ROWS):
            lab = QLabel()
            lab.setMinimumSize(80, 45)
            lab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(lab, i // self.COLS, i % self.COLS)
            grid.setRowStretch(i // self.COLS, 1)
            self._slots.append(lab)
        self._paths: list[str] = []
        self.setFixedWidth(self.COLS * self.THUMB[0] + (self.COLS - 1) * 8)
        self.clear()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._render()

    def clear(self) -> None:
        self._paths = []
        self._render()

    def add_photo(self, path: str) -> None:
        self._paths.append(path)
        if len(self._paths) > len(self._slots):   # more than 10: keep the latest 10
            self._paths = self._paths[-len(self._slots):]
        self._render()

    def _render(self) -> None:
        for i, lab in enumerate(self._slots):
            if i < len(self._paths):
                pm = QPixmap(self._paths[i])
                if not pm.isNull():
                    lab.setPixmap(pm.scaled(
                        max(1, lab.width() - 4), max(1, lab.height() - 4),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation))
                    lab.setStyleSheet(self.FILLED_CSS)
                    continue
            lab.clear()
            lab.setText(str(i + 1))
            lab.setStyleSheet(self.EMPTY_CSS)
