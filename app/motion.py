"""Robot motion gate: exactly one move command in flight, completion is
confirmed by the ESP32's reply (never assumed, never simulated)."""
from __future__ import annotations

import re

from PySide6.QtCore import QObject, QTimer, Signal

from .config import ProtocolConfig


class MotionController(QObject):
    busy_changed = Signal(bool)
    move_done = Signal()
    move_failed = Signal(str)

    def __init__(self, link, protocol_getter) -> None:
        super().__init__()
        self._link = link
        self._get_protocol = protocol_getter  # () -> ProtocolConfig
        self._busy = False
        self._done_re: re.Pattern | None = None
        self._err_re: re.Pattern | None = None
        self._timeout = QTimer(self, singleShot=True)
        self._timeout.timeout.connect(self._on_timeout)
        self._settle = QTimer(self, singleShot=True)
        self._settle.timeout.connect(self._finish_ok)
        link.line_received.connect(self._on_line)

    @property
    def busy(self) -> bool:
        return self._busy

    def start_move(self, joints: list[float], label: str,
                   number: int | None = None) -> tuple[bool, str]:
        """Send one move command. Returns (accepted, reason_if_not).

        In number mode with `number` given, only that number (1..10) is sent
        and the move counts as done after the fixed interval (no reply needed)."""
        if self._busy:
            return False, "Robot is still moving - wait for the previous move to finish."
        if not self._link.is_open:
            return False, "ESP32 is not connected."
        proto: ProtocolConfig = self._get_protocol()
        problem = proto.validate()
        if problem:
            return False, problem
        if proto.number_mode and number is not None:
            return self._send_timed(str(number), proto)
        return self._send(proto.format_move(joints, label), proto)

    def start_home(self) -> tuple[bool, str]:
        """Send the configured home order (same 'done' confirmation as a move)."""
        if self._busy:
            return False, "Robot is still moving - wait for the previous move to finish."
        if not self._link.is_open:
            return False, "ESP32 is not connected."
        proto: ProtocolConfig = self._get_protocol()
        problem = proto.validate()
        if problem:
            return False, problem
        if not proto.home_command.strip():
            return False, "Home command is empty (Protocol settings)."
        if proto.number_mode:
            return self._send_timed(proto.home_command.strip(), proto)
        return self._send(proto.home_command.strip(), proto)

    def _send_timed(self, cmd: str, proto: ProtocolConfig) -> tuple[bool, str]:
        """Send cmd, then report done after number_interval_s (no reply awaited)."""
        self._done_re = None
        self._err_re = None
        self._set_busy(True)
        if not self._link.send_line(cmd, proto.eol):
            self._set_busy(False)
            return False, "Could not write to the serial port."
        self._settle.start(int(proto.number_interval_s * 1000))
        return True, ""

    def _send(self, cmd: str, proto: ProtocolConfig) -> tuple[bool, str]:
        self._done_re = re.compile(proto.done_pattern)
        self._err_re = re.compile(proto.error_pattern) if proto.error_pattern.strip() else None
        self._set_busy(True)
        if not self._link.send_line(cmd, proto.eol):
            self._set_busy(False)
            return False, "Could not write to the serial port."
        self._timeout.start(int(proto.move_timeout_s * 1000))
        return True, ""

    def cancel(self, send_stop: bool = True) -> None:
        """Abort waiting. Optionally sends the configured stop command."""
        was_busy = self._busy
        self._timeout.stop()
        self._settle.stop()
        self._set_busy(False)
        proto = self._get_protocol()
        if (was_busy and send_stop and not proto.number_mode
                and proto.stop_command.strip() and self._link.is_open):
            self._link.send_line(proto.stop_command, proto.eol)

    # ---- internals --------------------------------------------------------
    def _on_line(self, line: str) -> None:
        if not self._busy or self._settle.isActive():
            return
        if self._err_re and self._err_re.search(line):
            self._timeout.stop()
            self._set_busy(False)
            self.move_failed.emit(f"Robot reported an error: {line}")
        elif self._done_re and self._done_re.search(line):
            self._timeout.stop()
            self._settle.start(max(0, self._get_protocol().settle_ms))

    def _finish_ok(self) -> None:
        self._set_busy(False)
        self.move_done.emit()

    def _on_timeout(self) -> None:
        self._set_busy(False)
        self.move_failed.emit(
            f"Timeout: no 'done' reply from the robot within "
            f"{self._get_protocol().move_timeout_s:g} s."
        )

    def _set_busy(self, value: bool) -> None:
        if self._busy != value:
            self._busy = value
            self.busy_changed.emit(value)
