from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDoubleSpinBox, QFileDialog,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QVBoxLayout, QWidget, QCheckBox)

from ..camera import CameraController, list_camera_names
from .. import drive_share
from ..drive_share import DriveShare
from ..config import JOINT_COUNT, JOINT_NAMES, AppConfig, Preset
from ..motion import MotionController
from ..sequencer import Sequencer, State
from ..serial_link import SerialLink, list_serial_ports
from .drive_dialogs import DriveDialog, QrDialog
from ..sound import CountdownVoice
from .protocol_dialog import ProtocolDialog
from .widgets import PreviewWidget, StatusPill, card

BAUDS = ["9600", "19200", "38400", "57600", "74880", "115200", "230400", "460800", "921600"]
RESOLUTIONS = [("Auto", "auto"), ("640 x 480", "640x480"), ("1280 x 720", "1280x720"),
               ("1920 x 1080", "1920x1080")]


def button(text: str, name: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if tip:
        b.setToolTip(tip)
    return b


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Robot Arm Capture")
        avail = self.screen().availableGeometry()
        self.resize(min(1560, avail.width()), min(900, avail.height()))

        self.cfg = AppConfig.load()
        self.link = SerialLink()
        self.motion = MotionController(self.link, lambda: self.cfg.protocol)
        self.camera = CameraController()
        self.seq = Sequencer(self.cfg, self.motion, self.camera)
        self.drive = DriveShare()
        self.voice = CountdownVoice(self.cfg.sound_enabled)
        self.seq.countdown_tick.connect(self.voice.on_tick)
        self.kiosk_active = False  # kiosk window handles Drive/QR/dialogs
        self.mode_index = 0
        self._loading_form = False

        root = QWidget()
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(12)
        v.addWidget(self._build_connection())

        mid = QHBoxLayout()
        mid.setSpacing(12)
        mid.addWidget(self._build_presets(), 3)
        center = QVBoxLayout()
        center.setSpacing(12)
        center.addWidget(self._build_camera(), 5)
        center.addWidget(self._build_status(), 0)
        mid.addLayout(center, 5)
        mid.addWidget(self._build_play(), 3)
        v.addLayout(mid, 1)
        v.addWidget(self._build_console(), 0)

        self._wire()
        self._reload_preset_list()
        self._reload_steps()
        self._refresh_cameras()
        self._refresh_ports()
        self._port_timer = QTimer(self)
        self._port_timer.timeout.connect(self._refresh_ports)
        self._port_timer.start(2000)
        self._refresh_controls()
        self._log("Ready. Configure the ESP32 protocol (button 'Protocol…') before moving the robot.")

    # ======================================================================
    # Panels
    # ======================================================================
    def _build_connection(self) -> QWidget:
        w, lay = card()
        lay.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(10)
        title = QLabel("🎀 ROBOT ARM CAPTURE")
        title.setObjectName("big")
        self.pill = StatusPill("ESP32 Disconnected", "bad")
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(300)
        self.btn_refresh_ports = button("🔄", tip="Refresh COM ports")
        self.btn_refresh_ports.setFixedWidth(38)
        self.baud_combo = QComboBox()
        self.baud_combo.setEditable(True)
        self.baud_combo.addItems(BAUDS)
        self.baud_combo.setCurrentText(str(self.cfg.baud))
        self.baud_combo.setFixedWidth(110)
        self.btn_connect = button("Connect", "primary")
        self.btn_protocol = button("Protocol…", tip="ESP32 command / reply format")
        row.addWidget(title)
        row.addSpacing(16)
        row.addWidget(self.pill)
        row.addStretch(1)
        row.addWidget(QLabel("Port"))
        row.addWidget(self.port_combo)
        row.addWidget(self.btn_refresh_ports)
        row.addWidget(QLabel("Baud"))
        row.addWidget(self.baud_combo)
        row.addWidget(self.btn_connect)
        row.addWidget(self.btn_protocol)
        self.btn_drive = button("Drive / QR / Email…", tip="Google Drive upload and QR code")
        row.addWidget(self.btn_drive)
        self.btn_account = button("Akun operator…", tip="Ganti email / password operator")
        row.addWidget(self.btn_account)
        lay.addLayout(row)
        return w

    def _build_presets(self) -> QWidget:
        w, lay = card("Presets")
        self.preset_list = QListWidget()
        lay.addWidget(self.preset_list, 1)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Preset name (e.g. Preset A)")
        lay.addWidget(self.name_edit)

        grid = QGridLayout()
        grid.setSpacing(6)
        self.joint_spins: list[QDoubleSpinBox] = []
        for i in range(JOINT_COUNT):
            sp = QDoubleSpinBox()
            sp.setRange(-9999, 9999)
            sp.setDecimals(2)
            sp.setSingleStep(1.0)
            self.joint_spins.append(sp)
            grid.addWidget(QLabel(JOINT_NAMES[i]), (i // 3) * 2, i % 3)
            grid.addWidget(sp, (i // 3) * 2 + 1, i % 3)
        lay.addLayout(grid)

        r1 = QHBoxLayout()
        self.btn_save_new = button("Save as new", "primary")
        self.btn_update = button("Update")
        self.btn_delete = button("Delete")
        r1.addWidget(self.btn_save_new)
        r1.addWidget(self.btn_update)
        r1.addWidget(self.btn_delete)
        lay.addLayout(r1)
        r2 = QHBoxLayout()
        self.btn_move_preset = button("Move to preset", tip="Send the selected preset to the robot")
        self.btn_move_values = button("Move to values", tip="Send the J1–J6 values above")
        r2.addWidget(self.btn_move_preset)
        r2.addWidget(self.btn_move_values)
        self.btn_home = button("🏠 Home", tip="Send the home order to the robot")
        r2.addWidget(self.btn_home)
        lay.addLayout(r2)
        return w

    def _build_camera(self) -> QWidget:
        w, lay = card("Camera")
        row = QHBoxLayout()
        self.cam_combo = QComboBox()
        self.cam_combo.setMinimumWidth(220)
        self.btn_refresh_cams = button("🔄", tip="Refresh cameras")
        self.btn_refresh_cams.setFixedWidth(38)
        self.res_combo = QComboBox()
        for label, val in RESOLUTIONS:
            self.res_combo.addItem(label, val)
        idx = max(0, self.res_combo.findData(self.cfg.resolution))
        self.res_combo.setCurrentIndex(idx)
        self.btn_cam = button("Connect camera", "primary")
        self.cam_status = QLabel("Disconnected")
        self.cam_status.setObjectName("muted")
        row.addWidget(self.cam_combo, 1)
        row.addWidget(self.btn_refresh_cams)
        row.addWidget(self.res_combo)
        row.addWidget(self.btn_cam)
        lay.addLayout(row)

        self.preview = PreviewWidget()
        lay.addWidget(self.preview, 1)

        row2 = QHBoxLayout()
        self.btn_capture = button("📷  Capture now")
        self.folder_label = QLabel()
        self.folder_label.setObjectName("muted")
        self.btn_folder = button("Folder…")
        self.fmt_combo = QComboBox()
        self.fmt_combo.addItems(["jpg", "png"])
        self.fmt_combo.setCurrentText(self.cfg.image_format)
        row2.addWidget(self.cam_status)
        row2.addStretch(1)
        row2.addWidget(self.btn_capture)
        row2.addWidget(self.fmt_combo)
        row2.addWidget(self.btn_folder)
        lay.addLayout(row2)
        lay.addWidget(self.folder_label)
        self._update_folder_label()
        return w

    def _build_status(self) -> QWidget:
        w, lay = card("Capture status")
        row = QHBoxLayout()
        row.setSpacing(18)
        self.count_label = QLabel("–")
        self.count_label.setStyleSheet("font-size:54px; font-weight:800;")
        self.count_label.setFixedWidth(150)
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info = QGridLayout()
        info.setHorizontalSpacing(14)
        self.lbl_process = QLabel("Idle")
        self.lbl_preset = QLabel("–")
        self.lbl_step = QLabel("0 / 0")
        self.lbl_photos = QLabel("0 / 0")
        for r, (k, val) in enumerate([("Process", self.lbl_process), ("Current preset", self.lbl_preset),
                                      ("Preset", self.lbl_step), ("Photos captured", self.lbl_photos)]):
            key = QLabel(k)
            key.setObjectName("muted")
            info.addWidget(key, r, 0)
            info.addWidget(val, r, 1)
        info.setColumnStretch(1, 1)
        self.thumb = QLabel("No photo yet")
        self.thumb.setObjectName("muted")
        self.thumb.setFixedSize(150, 100)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet("background:#FFFFFF; border:2px solid #FFC2DA; border-radius:14px;")
        row.addWidget(self.count_label)
        row.addLayout(info, 1)
        row.addWidget(self.thumb)
        lay.addLayout(row)
        return w

    def _build_play(self) -> QWidget:
        w, lay = card("Automatic play")
        modes = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        for i in range(3):
            b = button(f"Play {i + 1}", "mode")
            b.setCheckable(True)
            self.mode_group.addButton(b, i)
            modes.addWidget(b)
        self.mode_group.button(0).setChecked(True)
        lay.addLayout(modes)

        self.step_list = QListWidget()
        lay.addWidget(self.step_list, 1)

        add = QHBoxLayout()
        self.add_combo = QComboBox()
        self.btn_add_step = button("Add")
        add.addWidget(self.add_combo, 1)
        add.addWidget(self.btn_add_step)
        lay.addLayout(add)
        ed = QHBoxLayout()
        self.btn_step_up = button("▲")
        self.btn_step_down = button("▼")
        self.btn_step_remove = button("Remove")
        self.btn_step_clear = button("Clear")
        for b in (self.btn_step_up, self.btn_step_down, self.btn_step_remove, self.btn_step_clear):
            ed.addWidget(b)
        lay.addLayout(ed)

        self.chk_home = QCheckBox("Return robot home when finished")
        self.chk_home.setChecked(self.cfg.return_home)
        lay.addWidget(self.chk_home)
        self.btn_play = button("▶  PLAY", "success")
        self.btn_play.setMinimumHeight(44)
        ctl = QHBoxLayout()
        self.btn_pause = button("Pause")
        self.btn_stop = button("Stop", "danger")
        ctl.addWidget(self.btn_pause)
        ctl.addWidget(self.btn_stop)
        lay.addWidget(self.btn_play)
        lay.addLayout(ctl)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        lay.addWidget(self.progress)
        return w

    def _build_console(self) -> QWidget:
        w, lay = card("Serial monitor (ESP32)")
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(2000)
        self.console.setFixedHeight(130)
        lay.addWidget(self.console)
        row = QHBoxLayout()
        self.raw_edit = QLineEdit()
        self.raw_edit.setPlaceholderText("Send raw text to the ESP32 (useful to discover its protocol)")
        self.btn_raw = button("Send")
        self.btn_clear_log = button("Clear")
        row.addWidget(self.raw_edit, 1)
        row.addWidget(self.btn_raw)
        row.addWidget(self.btn_clear_log)
        lay.addLayout(row)
        return w

    # ======================================================================
    # Wiring
    # ======================================================================
    def _wire(self) -> None:
        self.btn_refresh_ports.clicked.connect(self._refresh_ports)
        self.btn_connect.clicked.connect(self._toggle_serial)
        self.btn_protocol.clicked.connect(self._edit_protocol)
        self.btn_account.clicked.connect(self._change_account)
        self.btn_drive.clicked.connect(lambda: DriveDialog(self.cfg, self).exec())
        self.drive.share_ready.connect(self._show_qr)
        self.drive.failed.connect(lambda m: (self._log(f"⚠ {m}"),
                                             self.kiosk_active or QMessageBox.warning(self, "Google Drive", m)))
        self.drive.log.connect(self._log)
        self.link.connected_changed.connect(self._on_serial_state)
        self.link.line_received.connect(lambda s: self._log(f"← {s}"))
        self.link.line_sent.connect(lambda s: self._log(f"→ {s}"))
        self.link.error.connect(lambda s: self._log(f"⚠ {s}"))
        self.btn_raw.clicked.connect(self._send_raw)
        self.raw_edit.returnPressed.connect(self._send_raw)
        self.btn_clear_log.clicked.connect(self.console.clear)

        self.preset_list.currentRowChanged.connect(self._load_preset_form)
        self.btn_save_new.clicked.connect(self._save_new_preset)
        self.btn_update.clicked.connect(self._update_preset)
        self.btn_delete.clicked.connect(self._delete_preset)
        self.btn_move_preset.clicked.connect(self._move_to_selected)
        self.btn_move_values.clicked.connect(self._move_to_values)
        self.btn_home.clicked.connect(self._go_home)
        self.chk_home.toggled.connect(self._on_return_home)
        self.motion.busy_changed.connect(lambda _b: self._refresh_controls())
        self.motion.move_failed.connect(self._on_manual_move_failed)

        self.btn_refresh_cams.clicked.connect(self._refresh_cameras)
        self.btn_cam.clicked.connect(self._toggle_camera)
        self.camera.frame_ready.connect(self.preview.set_frame)
        self.camera.state_changed.connect(self._on_camera_state)
        self.btn_capture.clicked.connect(self._manual_capture)
        self.btn_folder.clicked.connect(self._choose_folder)
        self.fmt_combo.currentTextChanged.connect(self._on_format)
        self.res_combo.currentIndexChanged.connect(self._on_resolution)
        self.cam_combo.currentIndexChanged.connect(self._on_camera_choice)

        self.mode_group.idToggled.connect(self._on_mode)
        self.btn_add_step.clicked.connect(self._add_step)
        self.btn_step_remove.clicked.connect(self._remove_step)
        self.btn_step_up.clicked.connect(lambda: self._move_step(-1))
        self.btn_step_down.clicked.connect(lambda: self._move_step(1))
        self.btn_step_clear.clicked.connect(self._clear_steps)
        self.btn_play.clicked.connect(self._play)
        self.btn_pause.clicked.connect(self._pause_resume)
        self.btn_stop.clicked.connect(lambda: (self.drive.cancel_session(), self.seq.stop()))

        s = self.seq
        s.state_changed.connect(self._on_seq_state)
        s.step_changed.connect(self._on_step)
        s.countdown_tick.connect(self._on_tick)
        s.photo_saved.connect(self._on_photo)
        s.finished.connect(self._on_finished)
        s.failed.connect(self._on_failed)
        s.log.connect(self._log)

    # ======================================================================
    # Serial
    # ======================================================================
    def _refresh_ports(self) -> None:
        if self.link.is_open:
            return
        ports = list_serial_ports()
        current = self.port_combo.currentData() or self.cfg.serial_port
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        for p in ports:
            self.port_combo.addItem(p.label, p.device)
        if not ports:
            self.port_combo.addItem("No COM port found", "")
        i = self.port_combo.findData(current)
        if i >= 0:
            self.port_combo.setCurrentIndex(i)
        else:
            esp = next((k for k, p in enumerate(ports) if p.likely_esp32), 0)
            self.port_combo.setCurrentIndex(esp)
        self.port_combo.blockSignals(False)
        self._refresh_controls()

    def _toggle_serial(self) -> None:
        if self.link.is_open:
            if self.seq.running:
                self.seq.abort("ESP32 disconnected by user")
            self.link.close()
            return
        port = self.port_combo.currentData()
        if not port:
            QMessageBox.warning(self, "Serial", "Select a COM port first.")
            return
        try:
            baud = int(self.baud_combo.currentText())
        except ValueError:
            QMessageBox.warning(self, "Serial", "Invalid baud rate.")
            return
        self.cfg.serial_port, self.cfg.baud = port, baud
        self.cfg.save()
        self.link.open(port, baud)

    def _on_serial_state(self, connected: bool) -> None:
        if connected:
            self.pill.set(f"ESP32 Connected · {self.cfg.serial_port}", "ok")
            self._log(f"Connected to {self.cfg.serial_port} @ {self.cfg.baud}")
        else:
            self.pill.set("ESP32 Disconnected", "bad")
            self._log("Serial disconnected")
            self.motion.cancel(send_stop=False)
            if self.seq.running:
                self.seq.abort("ESP32 connection lost")
            self._refresh_ports()
        self.btn_connect.setText("Disconnect" if connected else "Connect")
        self._refresh_controls()

    def _change_account(self) -> None:
        from ..auth import OperatorAuth
        from .login_dialog import ChangeAccountDialog
        kiosk = getattr(self, "_kiosk", None)
        auth = kiosk.auth if kiosk else OperatorAuth()
        if ChangeAccountDialog(auth, self).exec():
            QMessageBox.information(self, "Akun operator", "Akun operator diperbarui.")

    def _edit_protocol(self) -> None:
        dlg = ProtocolDialog(self.cfg.protocol, self)
        if dlg.exec():
            self.cfg.protocol = dlg.result_config()
            self.cfg.save()
            problem = self.cfg.protocol.validate()
            self._log("Protocol saved." if not problem else f"Protocol saved, but: {problem}")
            self._refresh_controls()

    def _send_raw(self) -> None:
        text = self.raw_edit.text()
        if not text:
            return
        if self.link.send_line(text, self.cfg.protocol.eol):
            self.raw_edit.clear()

    # ======================================================================
    # Presets
    # ======================================================================
    def _reload_preset_list(self, select_id: str | None = None) -> None:
        self.preset_list.blockSignals(True)
        self.preset_list.clear()
        for p in self.cfg.presets:
            it = QListWidgetItem(f"{p.name}    ·    " + "  ".join(f"{v:g}" for v in p.joints))
            it.setData(Qt.ItemDataRole.UserRole, p.id)
            self.preset_list.addItem(it)
            if p.id == select_id:
                self.preset_list.setCurrentItem(it)
        self.preset_list.blockSignals(False)
        self.add_combo.clear()
        for p in self.cfg.presets:
            self.add_combo.addItem(p.name, p.id)
        self._load_preset_form(self.preset_list.currentRow())
        self._refresh_controls()

    def _selected_preset(self) -> Preset | None:
        it = self.preset_list.currentItem()
        return self.cfg.preset_by_id(it.data(Qt.ItemDataRole.UserRole)) if it else None

    def _load_preset_form(self, _row: int) -> None:
        p = self._selected_preset()
        if p:
            self.name_edit.setText(p.name)
            for sp, val in zip(self.joint_spins, p.joints):
                sp.setValue(val)
        self._refresh_controls()

    def _form_values(self) -> list[float]:
        return [sp.value() for sp in self.joint_spins]

    def _save_new_preset(self) -> None:
        name = self.name_edit.text().strip() or f"Preset {len(self.cfg.presets) + 1}"
        p = Preset(name=name, joints=self._form_values())
        self.cfg.presets.append(p)
        self.cfg.save()
        self._reload_preset_list(p.id)
        self._reload_steps()

    def _update_preset(self) -> None:
        p = self._selected_preset()
        if not p:
            return
        p.name = self.name_edit.text().strip() or p.name
        p.joints = self._form_values()
        self.cfg.save()
        self._reload_preset_list(p.id)
        self._reload_steps()

    def _delete_preset(self) -> None:
        p = self._selected_preset()
        if not p:
            return
        if QMessageBox.question(self, "Delete preset", f"Delete '{p.name}'? It is also removed "
                                "from every play mode.") != QMessageBox.StandardButton.Yes:
            return
        self.cfg.delete_preset(p.id)
        self.cfg.save()
        self._reload_preset_list()
        self._reload_steps()

    def _move_to_selected(self) -> None:
        p = self._selected_preset()
        if p:
            self._start_manual_move(p.joints, p.name)

    def _move_to_values(self) -> None:
        self._start_manual_move(self._form_values(), "manual")

    def _start_manual_move(self, joints: list[float], label: str) -> None:
        ok, reason = self.motion.start_move(joints, label)
        if not ok:
            QMessageBox.warning(self, "Robot", reason)
        else:
            self.lbl_process.setText(f"Moving to {label}")

    def _go_home(self) -> None:
        ok, reason = self.motion.start_home()
        if not ok:
            QMessageBox.warning(self, "Robot", reason)
        else:
            self.lbl_process.setText("Sending robot home")

    def _on_return_home(self, on: bool) -> None:
        self.cfg.return_home = on
        self.cfg.save()

    def _on_manual_move_failed(self, msg: str) -> None:
        self._log(f"⚠ {msg}")
        if not self.seq.running:   # sequencer shows its own error
            QMessageBox.warning(self, "Robot", msg)

    # ======================================================================
    # Camera
    # ======================================================================
    def _refresh_cameras(self) -> None:
        if self.camera.running:
            return
        names = list_camera_names()
        self.cam_combo.blockSignals(True)
        self.cam_combo.clear()
        for i, n in enumerate(names):
            self.cam_combo.addItem(f"{i}: {n}", i)
        if not names:
            self.cam_combo.addItem("No camera found", -1)
        j = self.cam_combo.findData(self.cfg.camera_index)
        self.cam_combo.setCurrentIndex(max(0, j))
        self.cam_combo.blockSignals(False)

    def _on_camera_choice(self) -> None:
        idx = self.cam_combo.currentData()
        if idx is not None and idx >= 0:
            self.cfg.camera_index = idx
            self.cfg.save()

    def _on_resolution(self) -> None:
        self.cfg.resolution = self.res_combo.currentData()
        self.cfg.save()

    def _toggle_camera(self) -> None:
        if self.camera.running:
            if self.seq.running:
                self.seq.abort("Camera disconnected by user")
            self.camera.stop()
            return
        idx = self.cam_combo.currentData()
        if idx is None or idx < 0:
            QMessageBox.warning(self, "Camera", "No camera selected.")
            return
        self.camera.start(idx, self.res_combo.currentData())

    def _on_camera_state(self, running: bool, text: str) -> None:
        self.cam_status.setText(text)
        self.btn_cam.setText("Disconnect camera" if running else "Connect camera")
        if not running:
            self.preview.clear_frame("Camera not connected" if text == "Disconnected" else text)
            if self.seq.running:
                self.seq.abort(f"Camera error: {text}")
        self._refresh_controls()

    def _manual_capture(self) -> None:
        stamp = time.strftime("%Y%m%d_%H%M%S")
        fmt = self.cfg.image_format
        path = Path(self.cfg.save_folder) / f"Manual_{stamp}.{fmt}"
        ok, msg = self.camera.capture(path, fmt)
        if ok:
            self._show_thumb(msg)
            self._log(f"Saved {path.name}")
            if self._drive_on():
                self.drive.share_single(msg)
        else:
            QMessageBox.warning(self, "Capture", msg)

    def _choose_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Photo folder", self.cfg.save_folder)
        if d:
            self.cfg.save_folder = d
            self.cfg.save()
            self._update_folder_label()

    def _update_folder_label(self) -> None:
        self.folder_label.setText(f"Saving to: {self.cfg.save_folder}")

    def _on_format(self, fmt: str) -> None:
        self.cfg.image_format = fmt
        self.cfg.save()

    def _show_thumb(self, path: str) -> None:
        pm = QPixmap(path)
        if not pm.isNull():
            self.thumb.setPixmap(pm.scaled(self.thumb.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))
            self.thumb.setToolTip(path)

    # ======================================================================
    # Play modes
    # ======================================================================
    @property
    def mode(self):
        return self.cfg.play_modes[self.mode_index]

    def _on_mode(self, idx: int, checked: bool) -> None:
        if checked:
            self.mode_index = idx
            self._reload_steps()

    def _reload_steps(self, select_row: int | None = None) -> None:
        self.step_list.clear()
        for n, pid in enumerate(self.mode.steps, 1):
            p = self.cfg.preset_by_id(pid)
            self.step_list.addItem(f"{n}.  {p.name if p else '(missing preset)'}")
        if select_row is not None and 0 <= select_row < self.step_list.count():
            self.step_list.setCurrentRow(select_row)
        self.progress.setMaximum(max(1, len(self.mode.steps)))
        self.progress.setValue(0)
        self.lbl_step.setText(f"0 / {len(self.mode.steps)}")
        self.lbl_photos.setText(f"0 / {len(self.mode.steps)}")
        self._refresh_controls()

    def _add_step(self) -> None:
        pid = self.add_combo.currentData()
        if pid:
            self.mode.steps.append(pid)
            self.cfg.save()
            self._reload_steps(len(self.mode.steps) - 1)

    def _remove_step(self) -> None:
        r = self.step_list.currentRow()
        if r >= 0:
            del self.mode.steps[r]
            self.cfg.save()
            self._reload_steps(min(r, len(self.mode.steps) - 1))

    def _move_step(self, d: int) -> None:
        r = self.step_list.currentRow()
        n = r + d
        if r >= 0 and 0 <= n < len(self.mode.steps):
            s = self.mode.steps
            s[r], s[n] = s[n], s[r]
            self.cfg.save()
            self._reload_steps(n)

    def _clear_steps(self) -> None:
        self.mode.steps.clear()
        self.cfg.save()
        self._reload_steps()

    # ---- run -------------------------------------------------------------
    def _play(self) -> None:
        ok, reason = self.seq.start(self.mode_index, self.link.is_open)
        if not ok:
            QMessageBox.warning(self, "Cannot start", reason)
            return
        if self._drive_on():
            self.drive.begin_session(self.mode.name.replace(" ", ""))
        total = self.cfg.step_count(self.mode_index)
        self.progress.setMaximum(total)
        self.progress.setValue(0)
        self.lbl_photos.setText(f"0 / {total}")

    def _pause_resume(self) -> None:
        if self.seq.state == State.PAUSED:
            self.seq.resume()
        else:
            self.seq.pause()

    def _on_seq_state(self, state: State, detail: str) -> None:
        self.lbl_process.setText(f"{state.value} — {detail}" if detail else state.value)
        self.btn_pause.setText("Resume" if state == State.PAUSED else "Pause")
        self._refresh_controls()

    def _on_step(self, i: int, total: int, name: str) -> None:
        self.lbl_preset.setText(name)
        self.lbl_step.setText(f"{i + 1} / {total}")

    def _on_tick(self, n: int) -> None:
        if n < 0:
            self.preview.set_overlay("")
            self.count_label.setText("–")
        elif n == 0:
            self.preview.set_overlay("CAPTURE!")
            self.count_label.setText("📷")
        else:
            self.preview.set_overlay(str(n))
            self.count_label.setText(str(n))

    def _on_photo(self, path: str, done: int, total: int) -> None:
        self.progress.setValue(done)
        self.lbl_photos.setText(f"{done} / {total}")
        self._show_thumb(path)
        if self._drive_on():
            self.drive.upload_photo(path)

    def _drive_on(self) -> bool:
        if self.kiosk_active or not self.cfg.drive_enabled:
            return False
        if not drive_share.is_signed_in():
            self._log("⚠ Drive upload is on but you are not signed in (Drive / QR… button).")
            return False
        return True

    def _show_qr(self, link: str, count: int) -> None:
        if self.kiosk_active:
            return
        QrDialog(link, count, self).exec()

    def _on_finished(self, total: int) -> None:
        if self.kiosk_active:
            return
        if self._drive_on():
            self.drive.end_session()
        QMessageBox.information(self, "Capture complete",
                                f"All {total} presets were captured.\n\nSaved in:\n{self.cfg.save_folder}")

    def _on_failed(self, reason: str) -> None:
        self._log(f"⚠ {reason}")
        if self.kiosk_active:
            return
        self.drive.cancel_session()
        QMessageBox.critical(self, "Automatic play stopped", reason)

    # ======================================================================
    # Misc
    # ======================================================================
    def _refresh_controls(self) -> None:
        running = self.seq.running
        connected = self.link.is_open
        busy = self.motion.busy
        free = connected and not busy and not running
        has_sel = self._selected_preset() is not None
        has_steps = self.cfg.step_count(self.mode_index) > 0

        self.port_combo.setEnabled(not connected)
        self.baud_combo.setEnabled(not connected)
        self.btn_refresh_ports.setEnabled(not connected)
        self.btn_protocol.setEnabled(not running)
        self.btn_move_preset.setEnabled(free and has_sel)
        self.btn_move_values.setEnabled(free)
        self.btn_home.setEnabled(free)
        self.chk_home.setEnabled(not running)
        for b in (self.btn_update, self.btn_delete):
            b.setEnabled(has_sel and not running)
        self.btn_save_new.setEnabled(not running)

        cam = self.camera.running
        self.cam_combo.setEnabled(not cam)
        self.res_combo.setEnabled(not cam)
        self.btn_refresh_cams.setEnabled(not cam)
        self.btn_capture.setEnabled(cam and not running)
        self.btn_folder.setEnabled(not running)
        self.fmt_combo.setEnabled(not running)

        edit = not running
        for b in (self.btn_add_step, self.btn_step_up, self.btn_step_down,
                  self.btn_step_remove, self.btn_step_clear):
            b.setEnabled(edit)
        for b in self.mode_group.buttons():
            b.setEnabled(edit)
        self.btn_play.setEnabled(not running and has_steps)
        self.btn_pause.setEnabled(running)
        self.btn_stop.setEnabled(running)
        self.raw_edit.setEnabled(connected and not running and not busy)
        self.btn_raw.setEnabled(connected and not running and not busy)

    def _log(self, text: str) -> None:
        self.console.appendPlainText(f"{time.strftime('%H:%M:%S')}  {text}")

    def closeEvent(self, event) -> None:  # noqa: N802
        if getattr(self, "_kiosk", None) is not None and not getattr(self, "_quitting", False):
            event.ignore()      # operator window only hides; the kiosk owns the app lifetime
            self.hide()
            return
        self._port_timer.stop()
        self.seq.stop()
        self.camera.stop()
        self.link.close()
        self.drive.shutdown()
        self.cfg.save()
        super().closeEvent(event)
