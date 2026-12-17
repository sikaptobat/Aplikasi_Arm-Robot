"""Automatic play state machine.

IDLE -> MOVING -> (wait for robot 'done') -> COUNTDOWN 4..1 -> CAPTURING
     -> save image -> next preset ... -> FINISHED
PAUSED / ERROR can interrupt; the robot never starts the next move before
the photo of the previous preset has been saved.
"""
from __future__ import annotations

import random
import re
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from .config import AppConfig, Preset


class State(Enum):
    IDLE = "Idle"
    MOVING = "Moving robot"
    COUNTDOWN = "Countdown"
    HOMING = "Returning home"
    CAPTURING = "Capturing"
    PAUSED = "Paused"
    FINISHED = "Finished"
    ERROR = "Error"


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "", text.replace(" ", "")) or "Preset"


class Sequencer(QObject):
    state_changed = Signal(object, str)        # State, detail text
    step_changed = Signal(int, int, str)       # index (0-based), total, preset name
    countdown_tick = Signal(int)               # 4..1 ; 0 = CAPTURE! ; -1 = hide
    photo_saved = Signal(str, int, int)        # path, photos done, total
    finished = Signal(int)                     # number of photos
    failed = Signal(str)
    log = Signal(str)

    def __init__(self, cfg: AppConfig, motion, camera) -> None:
        super().__init__()
        self._cfg = cfg
        self._motion = motion
        self._camera = camera
        self.state = State.IDLE
        self._steps: list[Preset] = []
        self._numbers: list[int] = []     # number sent to the ESP32 for each step
        self._i = 0
        self._mode_label = ""
        self._count = 0
        self._pause_requested = False
        self._resume_action = None
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._tick)
        self._post_timer = QTimer(self, singleShot=True)   # silent pause after a photo
        self._post_timer.timeout.connect(self._after_capture)
        motion.move_done.connect(self._on_move_done)
        motion.move_failed.connect(self._on_move_failed)

    # ---- public API -------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.state in (State.MOVING, State.COUNTDOWN, State.CAPTURING,
                              State.HOMING, State.PAUSED)

    def start(self, mode_index: int, link_open: bool) -> tuple[bool, str]:
        if self.running:
            return False, "A play sequence is already running."
        mode = self._cfg.play_modes[mode_index]
        if not link_open:
            return False, "ESP32 is not connected."
        problem = self._cfg.protocol.validate()
        if problem:
            return False, problem
        if not self._camera.running:
            return False, "Camera is not connected."
        if self._cfg.return_home and not self._cfg.protocol.home_command.strip():
            return False, ("Home command is empty (Protocol settings), or turn off "
                           "'Return home when finished'.")
        steps = []
        for pid in mode.steps:
            p = self._cfg.preset_by_id(pid)
            if p is None:
                return False, "A preset in this play mode no longer exists."
            steps.append(p)
        if not steps and self._cfg.protocol.number_mode:
            # number mode: the ESP32 itself stores the poses; just send 1..N
            nums = list(range(1, self._cfg.step_count(mode_index) + 1))
            if self._cfg.protocol.number_random:
                random.shuffle(nums)             # every number once, in random order
            steps = [Preset(f"Foto{n:02d}") for n in nums]
            self._numbers = nums
        else:
            self._numbers = [i % 10 + 1 for i in range(len(steps))]
        if not steps:
            return False, f"{mode.name} has no presets."
        try:
            Path(self._cfg.save_folder).mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return False, f"Cannot use save folder: {e}"

        self._steps = steps
        self._i = 0
        self._mode_label = safe_name(mode.name)
        self._pause_requested = False
        self._resume_action = None
        self.log.emit(f"Start {mode.name}: {len(steps)} presets")
        self._begin_step()
        return True, ""

    def pause(self) -> None:
        if not self.running or self.state in (State.PAUSED, State.HOMING):
            return
        if self.state == State.COUNTDOWN:
            self._timer.stop()
            self._count += 1                      # redo the number we were on
            self._resume_action = self._tick
            self.countdown_tick.emit(-1)
            self._set(State.PAUSED, "Paused during countdown")
        else:
            # MOVING / CAPTURING: finish the atomic step first, then pause
            self._pause_requested = True
            self.log.emit("Pause requested - pausing after the current step")

    def resume(self) -> None:
        if self.state != State.PAUSED:
            return
        action, self._resume_action = self._resume_action, None
        self._pause_requested = False
        if action:
            action()

    def stop(self) -> None:
        if self.state in (State.IDLE, State.FINISHED, State.ERROR):
            return
        self._halt()
        self._set(State.IDLE, "Stopped by user")

    def abort(self, reason: str) -> None:
        """External fatal condition (serial/camera lost)."""
        if self.running:
            self._fail(reason)

    # ---- steps ------------------------------------------------------------
    def _begin_step(self) -> None:
        preset = self._steps[self._i]
        self.step_changed.emit(self._i, len(self._steps), preset.name)
        self._set(State.MOVING, f"Moving to {preset.name}")
        ok, reason = self._motion.start_move(preset.joints, preset.name,
                                            number=self._numbers[self._i])
        if not ok:
            self._fail(reason)

    def _on_move_done(self) -> None:
        if self.state == State.HOMING:
            self._set(State.FINISHED, "All presets captured, robot is home")
            self.finished.emit(len(self._steps))
            return
        if self.state != State.MOVING:
            return
        if self._pause_requested:
            self._pause_requested = False
            self._resume_action = self._start_countdown
            self._set(State.PAUSED, "Paused (robot in position)")
            return
        self._start_countdown()

    def _on_move_failed(self, msg: str) -> None:
        if self.state in (State.MOVING, State.HOMING):
            self._fail(msg)

    def _start_countdown(self) -> None:
        self._count = max(1, int(self._cfg.countdown_start))
        self._set(State.COUNTDOWN, f"Countdown at {self._steps[self._i].name}")
        self._tick()

    def _tick(self) -> None:
        if self.state == State.PAUSED:
            self._set(State.COUNTDOWN, f"Countdown at {self._steps[self._i].name}")
        if self._count >= 1:
            self.countdown_tick.emit(self._count)
            self._count -= 1
            self._timer.start(1000)
        else:
            self.countdown_tick.emit(0)               # CAPTURE!
            self._set(State.CAPTURING, "Capturing photo")
            QTimer.singleShot(300, self._capture)     # let 'CAPTURE!' show

    def _capture(self) -> None:
        if self.state != State.CAPTURING:
            return
        preset = self._steps[self._i]
        fmt = self._cfg.image_format
        folder = Path(self._cfg.save_folder)
        prefix = f"{self._mode_label}_{safe_name(preset.name)}"
        n = 1
        while (folder / f"{prefix}_{n:03d}.{fmt}").exists():
            n += 1
        path = folder / f"{prefix}_{n:03d}.{fmt}"
        ok, msg = self._camera.capture(path, fmt)
        self.countdown_tick.emit(-1)
        if not ok:
            self._fail(f"Photo failed at {preset.name}: {msg}")
            return
        self.photo_saved.emit(str(path), self._i + 1, len(self._steps))
        self.log.emit(f"Saved {path.name}")
        self._i += 1
        # silent pause (no countdown shown) before the robot gets its next command
        delay_ms = int(max(0.0, self._cfg.post_capture_delay_s) * 1000)
        self.log.emit(f"Waiting {delay_ms / 1000:g} s before the next command")
        self._post_timer.start(delay_ms)

    def _after_capture(self) -> None:
        if self.state != State.CAPTURING:
            return
        if self._i >= len(self._steps):
            if self._cfg.return_home:
                self._go_home()
            else:
                self._set(State.FINISHED, "All presets captured")
                self.finished.emit(len(self._steps))
        elif self._pause_requested:
            self._pause_requested = False
            self._resume_action = self._begin_step
            self._set(State.PAUSED, "Paused before next preset")
        else:
            self._begin_step()

    def _go_home(self) -> None:
        self._set(State.HOMING, "Sending robot home")
        ok, reason = self._motion.start_home()
        if not ok:
            self._fail(reason)

    # ---- helpers ----------------------------------------------------------
    def _halt(self) -> None:
        self._timer.stop()
        self._post_timer.stop()
        self._pause_requested = False
        self._resume_action = None
        self._motion.cancel(send_stop=True)
        self.countdown_tick.emit(-1)

    def _fail(self, reason: str) -> None:
        self._halt()
        self._set(State.ERROR, reason)
        self.failed.emit(reason)

    def _set(self, state: State, detail: str) -> None:
        self.state = state
        self.state_changed.emit(state, detail)
