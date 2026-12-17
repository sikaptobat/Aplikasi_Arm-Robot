"""Persistent configuration (presets, play modes, protocol, capture settings)."""
from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

JOINT_COUNT = 6
JOINT_NAMES = [f"J{i}" for i in range(1, JOINT_COUNT + 1)]
DEFAULT_MOVE_TEMPLATE = "j1 {j1:g} j2 {j2:g} j3 {j3:g} j4 {j4:g} j5 {j5:g} j6 {j6:g}"
DEFAULT_HOME_COMMAND = "home"      # number mode: after the last photo the ESP32 gets "home"
DEFAULT_DONE_PATTERN = "(?i)finish"  # robot replies "Finish" when a move is done
DEFAULT_DRIVE_FOLDER = "140kwLYrBeDyLxr0m_hohRSToYIh-opy0"
LINE_ENDINGS = {"LF": "\n", "CRLF": "\r\n", "CR": "\r", "NONE": ""}


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / "RobotArmCapture"
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_photo_dir() -> str:
    return str(Path.home() / "Pictures" / "RobotArmCapture")


@dataclass
class ProtocolConfig:
    """ESP32 serial protocol. Intentionally EMPTY by default: the real
    protocol must be entered by the user (Protocol settings dialog)."""

    line_ending: str = "LF"            # key of LINE_ENDINGS
    move_template: str = DEFAULT_MOVE_TEMPLATE  # placeholders {j1}..{j6}, {preset}
    home_command: str = DEFAULT_HOME_COMMAND  # home = all joints 0
    done_pattern: str = DEFAULT_DONE_PATTERN  # regex matched against each received line
    error_pattern: str = ""            # regex; optional
    stop_command: str = ""             # optional, sent on Stop while moving
    move_timeout_s: float = 30.0
    settle_ms: int = 500               # wait after "done" before countdown
    # Number mode (Play): instead of joint angles, send only the step number
    # 1..10 and wait a fixed time; the ESP32 itself runs the pose for that number.
    number_mode: bool = True
    number_interval_s: float = 5.0
    number_random: bool = True         # Play without app presets: send 1..10 in shuffled order

    @property
    def eol(self) -> str:
        return LINE_ENDINGS.get(self.line_ending, "\n")

    def validate(self) -> Optional[str]:
        """Return a human-readable problem, or None if usable."""
        if self.number_mode:
            if self.number_interval_s <= 0:
                return "Number interval must be greater than 0 (Protocol settings)."
            return None
        if not self.move_template.strip():
            return "Move command template is empty (Protocol settings)."
        if not self.done_pattern.strip():
            return "'Movement done' pattern is empty (Protocol settings)."
        try:
            re.compile(self.done_pattern)
            if self.error_pattern.strip():
                re.compile(self.error_pattern)
        except re.error as e:
            return f"Invalid regular expression: {e}"
        try:
            self.format_move([0.0] * JOINT_COUNT, "test")
        except Exception as e:  # noqa: BLE001
            return f"Move template error: {e}"
        return None

    def format_move(self, joints: list[float], label: str) -> str:
        values = {f"j{i + 1}": float(v) for i, v in enumerate(joints)}
        return self.move_template.format(preset=label, **values)


@dataclass
class Preset:
    name: str
    joints: list[float] = field(default_factory=lambda: [0.0] * JOINT_COUNT)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


@dataclass
class PlayMode:
    name: str
    steps: list[str] = field(default_factory=list)  # preset ids, in order


@dataclass
class AppConfig:
    serial_port: str = ""
    baud: int = 115200
    protocol: ProtocolConfig = field(default_factory=ProtocolConfig)
    presets: list[Preset] = field(default_factory=list)
    play_modes: list[PlayMode] = field(
        default_factory=lambda: [PlayMode(f"Play {i}") for i in (1, 2, 3)]
    )
    save_folder: str = field(default_factory=default_photo_dir)
    image_format: str = "jpg"          # jpg | png
    camera_index: int = 0
    resolution: str = "1280x720"       # "auto" or WxH
    countdown_start: int = 5
    post_capture_delay_s: float = 3.0  # silent pause after each photo (nothing shown on screen)
    sound_enabled: bool = True         # spoken countdown + shutter sound
    return_home: bool = True           # send home order after the last photo
    drive_enabled: bool = False        # upload to Google Drive + show QR
    drive_client_secret: str = ""      # path to OAuth client JSON
    drive_parent_id: str = DEFAULT_DRIVE_FOLDER  # Drive folder that receives customer folders
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_user: str = ""                # password lives in Windows Credential Manager (keyring)
    smtp_sender_name: str = "Photobooth"

    # ---- helpers ----------------------------------------------------------
    def preset_by_id(self, pid: str) -> Optional[Preset]:
        return next((p for p in self.presets if p.id == pid), None)

    NUMBER_MODE_SHOTS = 10   # photos per Play in number mode when no presets are listed

    def step_count(self, mode_index: int) -> int:
        """Photos a Play will take. In number mode the ESP32 holds the poses, so a Play
        without app-side presets still runs NUMBER_MODE_SHOTS steps (numbers 1..10)."""
        n = len(self.play_modes[mode_index].steps)
        if n == 0 and self.protocol.number_mode:
            return self.NUMBER_MODE_SHOTS
        return n

    def delete_preset(self, pid: str) -> None:
        self.presets = [p for p in self.presets if p.id != pid]
        for m in self.play_modes:
            m.steps = [s for s in m.steps if s != pid]

    # ---- persistence ------------------------------------------------------
    @staticmethod
    def path() -> Path:
        return config_dir() / "config.json"

    def save(self) -> None:
        tmp = self.path().with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(self.path())

    @classmethod
    def load(cls) -> "AppConfig":
        cfg = cls()
        try:
            raw = json.loads(cls.path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cfg
        try:
            p = raw.get("protocol", {})
            known = ProtocolConfig.__dataclass_fields__
            cfg.protocol = ProtocolConfig(**{k: v for k, v in p.items() if k in known})
            if not cfg.protocol.home_command.strip():
                cfg.protocol.home_command = DEFAULT_HOME_COMMAND
            if not cfg.protocol.done_pattern.strip():
                cfg.protocol.done_pattern = DEFAULT_DONE_PATTERN
            if not cfg.protocol.move_template.strip():
                cfg.protocol.move_template = DEFAULT_MOVE_TEMPLATE
            cfg.presets = [
                Preset(
                    name=str(d["name"]),
                    joints=[float(x) for x in d["joints"]][:JOINT_COUNT]
                    + [0.0] * max(0, JOINT_COUNT - len(d["joints"])),
                    id=str(d.get("id") or uuid.uuid4().hex[:8]),
                )
                for d in raw.get("presets", [])
            ]
            modes = [
                PlayMode(str(d.get("name", f"Play {i + 1}")), [str(s) for s in d.get("steps", [])])
                for i, d in enumerate(raw.get("play_modes", []))
            ]
            while len(modes) < 3:
                modes.append(PlayMode(f"Play {len(modes) + 1}"))
            cfg.play_modes = modes[:3]
            for key in ("serial_port", "baud", "save_folder", "image_format",
                        "camera_index", "resolution", "countdown_start", "post_capture_delay_s", "return_home", "sound_enabled",
                        "drive_enabled", "drive_client_secret", "drive_parent_id",
                        "smtp_host", "smtp_port", "smtp_user", "smtp_sender_name"):
                if key in raw:
                    setattr(cfg, key, raw[key])
        except (KeyError, TypeError, ValueError):
            pass
        return cfg
