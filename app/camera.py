"""USB camera access (OpenCV) with a background grab thread."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QImage


def list_camera_names() -> list[str]:
    """Camera names as Windows reports them (same order as OpenCV/DirectShow)."""
    try:
        from PySide6.QtMultimedia import QMediaDevices

        names = [d.description() for d in QMediaDevices.videoInputs()]
        if names:
            return names
    except Exception:  # noqa: BLE001
        pass
    # fallback: probe a few indices
    found = []
    for i in range(4):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            found.append(f"Camera {i}")
        cap.release()
    return found


class _GrabThread(QThread):
    frame = Signal(QImage)
    opened = Signal(int, int)
    failed = Signal(str)

    def __init__(self, index: int, width: int, height: int):
        super().__init__()
        self._index, self._w, self._h = index, width, height
        self._running = True
        self._lock = threading.Lock()
        self._last: np.ndarray | None = None
        self._last_time = 0.0

    def stop(self) -> None:
        self._running = False

    def latest(self, max_age_s: float = 1.0) -> np.ndarray | None:
        with self._lock:
            if self._last is None or time.monotonic() - self._last_time > max_age_s:
                return None
            return self._last.copy()

    def run(self) -> None:
        cap = cv2.VideoCapture(self._index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.release()
            self.failed.emit(f"Cannot open camera #{self._index}.")
            return
        if self._w and self._h:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._h)
        self.opened.emit(int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        bad = 0
        last_emit = 0.0
        while self._running:
            ok, frame = cap.read()
            if not ok or frame is None:
                bad += 1
                if bad > 60:
                    self.failed.emit("Camera stopped delivering frames.")
                    break
                time.sleep(0.02)
                continue
            bad = 0
            with self._lock:
                self._last = frame
                self._last_time = time.monotonic()
            now = time.monotonic()
            if now - last_emit >= 1 / 30:
                last_emit = now
                small = frame
                if frame.shape[1] > 960:
                    scale = 960 / frame.shape[1]
                    small = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                h, w, _ = rgb.shape
                self.frame.emit(QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy())
        cap.release()


class CameraController(QObject):
    frame_ready = Signal(QImage)
    state_changed = Signal(bool, str)   # running, status text

    def __init__(self) -> None:
        super().__init__()
        self._thread: _GrabThread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None

    def start(self, index: int, resolution: str) -> None:
        self.stop()
        w = h = 0
        if "x" in resolution:
            try:
                w, h = (int(v) for v in resolution.split("x"))
            except ValueError:
                w = h = 0
        t = _GrabThread(index, w, h)
        t.frame.connect(self.frame_ready)
        t.opened.connect(lambda ww, hh: self.state_changed.emit(True, f"Connected {ww}x{hh}"))
        t.failed.connect(self._on_failed)
        self._thread = t
        self.state_changed.emit(True, "Starting…")
        t.start()

    def stop(self) -> None:
        t, self._thread = self._thread, None
        if t is not None:
            t.stop()
            t.wait(3000)
            self.state_changed.emit(False, "Disconnected")

    def _on_failed(self, msg: str) -> None:
        t, self._thread = self._thread, None
        if t is not None:
            t.stop()
            t.wait(3000)
        self.state_changed.emit(False, msg)

    def capture(self, path: Path, fmt: str) -> tuple[bool, str]:
        """Save the newest camera frame to *path*. Returns (ok, message)."""
        if self._thread is None:
            return False, "Camera is not connected."
        frame = self._thread.latest()
        if frame is None:
            return False, "No fresh camera frame available."
        params = [cv2.IMWRITE_JPEG_QUALITY, 95] if fmt == "jpg" else []
        ok, buf = cv2.imencode("." + fmt, frame, params)
        if not ok:
            return False, "Could not encode the image."
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(buf.tobytes())  # bytes API: safe for non-ASCII paths
        except OSError as e:
            return False, f"Cannot save image: {e}"
        return True, str(path)
