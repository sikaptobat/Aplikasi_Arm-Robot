"""USB serial link. All I/O happens in a worker thread so the UI never blocks."""
from __future__ import annotations

import queue
import time
from dataclasses import dataclass

import serial
from PySide6.QtCore import QObject, QThread, Signal
from serial.tools import list_ports

# USB vendor ids commonly used by ESP32 boards (bridge chips + native USB)
_ESP_VIDS = {0x10C4: "CP210x", 0x1A86: "CH340", 0x303A: "Espressif", 0x0403: "FTDI"}


@dataclass
class PortInfo:
    device: str
    description: str
    likely_esp32: bool

    @property
    def label(self) -> str:
        star = "★ " if self.likely_esp32 else ""
        return f"{star}{self.device} — {self.description}"


def list_serial_ports() -> list[PortInfo]:
    out = []
    for p in sorted(list_ports.comports(), key=lambda x: x.device):
        out.append(PortInfo(p.device, p.description or "Unknown", p.vid in _ESP_VIDS))
    return out


class _Worker(QThread):
    line = Signal(str)
    failed = Signal(str)

    def __init__(self, ser: serial.Serial):
        super().__init__()
        self._ser = ser
        self._tx: "queue.Queue[bytes]" = queue.Queue()
        self._running = True

    def send(self, data: bytes) -> None:
        self._tx.put(data)

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        buf = bytearray()
        last_rx = time.monotonic()
        ser = self._ser
        try:
            while self._running:
                while True:
                    try:
                        ser.write(self._tx.get_nowait())
                    except queue.Empty:
                        break
                chunk = ser.read(ser.in_waiting or 1)
                now = time.monotonic()
                if chunk:
                    last_rx = now
                    buf.extend(chunk)
                    while True:
                        idx = buf.find(b"\n")
                        if idx < 0:
                            break
                        raw = bytes(buf[:idx])
                        del buf[: idx + 1]
                        text = raw.decode("utf-8", errors="replace").strip("\r")
                        if text:
                            self.line.emit(text)
                elif buf and now - last_rx > 0.15:
                    # reply without a terminator: flush it as a line
                    text = bytes(buf).decode("utf-8", errors="replace").strip("\r\n")
                    buf.clear()
                    if text:
                        self.line.emit(text)
        except (serial.SerialException, OSError) as e:
            if self._running:
                self.failed.emit(str(e))


class SerialLink(QObject):
    connected_changed = Signal(bool)
    line_received = Signal(str)
    line_sent = Signal(str)
    error = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._ser: serial.Serial | None = None
        self._worker: _Worker | None = None

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def open(self, port: str, baud: int) -> bool:
        self.close()
        try:
            # serial_for_url handles "COM5" and also pyserial URLs (e.g. loop://)
            ser = serial.serial_for_url(port, do_not_open=True)
            ser.baudrate = baud
            ser.timeout = 0.02
            ser.write_timeout = 1.0
            # keep DTR/RTS low so the ESP32 is not reset when the port opens
            ser.dtr = False
            ser.rts = False
            ser.open()
        except (serial.SerialException, OSError, ValueError) as e:
            self.error.emit(f"Cannot open {port}: {e}")
            return False
        self._ser = ser
        self._worker = _Worker(ser)
        self._worker.line.connect(self.line_received)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()
        self.connected_changed.emit(True)
        return True

    def close(self) -> None:
        was_open = self._ser is not None
        if self._worker is not None:
            self._worker.stop()
            self._worker.wait(1500)
            self._worker = None
        if self._ser is not None:
            try:
                self._ser.close()
            except (serial.SerialException, OSError):
                pass
            self._ser = None
        if was_open:
            self.connected_changed.emit(False)

    def send_line(self, text: str, eol: str) -> bool:
        if not self.is_open or self._worker is None:
            self.error.emit("Serial port is not connected.")
            return False
        self._worker.send((text + eol).encode("utf-8"))
        self.line_sent.emit(text)
        return True

    def _on_failed(self, msg: str) -> None:
        self.error.emit(f"Serial connection lost: {msg}")
        self.close()
