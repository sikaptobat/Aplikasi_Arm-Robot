from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout)

from ..config import JOINT_COUNT, LINE_ENDINGS, ProtocolConfig

HELP = (
    "Describe how YOUR ESP32 firmware talks. Nothing is assumed by the app.\n"
    "• Move template: text sent for one move. Placeholders: {j1}..{j6} (joint "
    "values, use e.g. {j1:.1f} for formatting) and {preset} (preset name).\n"
    "• Done pattern: regular expression; the first received line matching it "
    "means the robot FINISHED moving. The camera only fires after this.\n"
    "• Error pattern (optional): a received line matching it aborts the run."
)


class ProtocolDialog(QDialog):
    def __init__(self, proto: ProtocolConfig, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ESP32 protocol settings")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        info = QLabel(HELP)
        info.setObjectName("muted")
        info.setWordWrap(True)
        lay.addWidget(info)

        form = QFormLayout()
        self.eol = QComboBox()
        self.eol.addItems(list(LINE_ENDINGS))
        self.eol.setCurrentText(proto.line_ending)
        self.move = QLineEdit(proto.move_template)
        self.move.setPlaceholderText("your move command with {j1} ... {j6}")
        self.done_edit = QLineEdit(proto.done_pattern)
        self.done_edit.setPlaceholderText("regex that matches the 'movement finished' reply")
        self.err = QLineEdit(proto.error_pattern)
        self.err.setPlaceholderText("optional regex for error replies")
        self.home = QLineEdit(proto.home_command)
        self.home.setPlaceholderText("order that sends the robot home (confirmed by the same 'done' reply)")
        self.stop = QLineEdit(proto.stop_command)
        self.stop.setPlaceholderText("optional command sent when you press Stop mid-move")
        self.timeout = QDoubleSpinBox()
        self.timeout.setRange(1, 600)
        self.timeout.setSuffix(" s")
        self.timeout.setValue(proto.move_timeout_s)
        self.settle = QSpinBox()
        self.settle.setRange(0, 10000)
        self.settle.setSuffix(" ms")
        self.settle.setValue(proto.settle_ms)
        self.num_mode = QCheckBox("Play sends only a number 1-10 (ESP32 runs the pose)")
        self.num_mode.setChecked(proto.number_mode)
        self.num_random = QCheckBox("Random order 1-10 (each number once per Play)")
        self.num_random.setChecked(proto.number_random)
        self.num_interval = QDoubleSpinBox()
        self.num_interval.setRange(0.5, 600)
        self.num_interval.setSuffix(" s")
        self.num_interval.setValue(proto.number_interval_s)
        form.addRow("Number mode", self.num_mode)
        form.addRow("Order", self.num_random)
        form.addRow("Interval per number", self.num_interval)
        form.addRow("Line ending", self.eol)
        form.addRow("Move command template", self.move)
        form.addRow("Movement done pattern", self.done_edit)
        form.addRow("Error pattern", self.err)
        form.addRow("Home command", self.home)
        form.addRow("Stop command", self.stop)
        form.addRow("Move timeout", self.timeout)
        form.addRow("Settle after done", self.settle)
        lay.addLayout(form)

        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        lay.addWidget(self.preview)
        check = QPushButton("Check settings / preview command")
        check.clicked.connect(self._check)
        lay.addWidget(check)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def result_config(self) -> ProtocolConfig:
        return ProtocolConfig(
            line_ending=self.eol.currentText(),
            move_template=self.move.text(),
            done_pattern=self.done_edit.text(),
            error_pattern=self.err.text(),
            home_command=self.home.text(),
            stop_command=self.stop.text(),
            move_timeout_s=self.timeout.value(),
            settle_ms=self.settle.value(),
            number_mode=self.num_mode.isChecked(),
            number_interval_s=self.num_interval.value(),
            number_random=self.num_random.isChecked(),
        )

    def _check(self) -> None:
        cfg = self.result_config()
        problem = cfg.validate()
        if problem:
            self.preview.setText(f"⚠ {problem}")
        else:
            sample = cfg.format_move([10.0 * (i + 1) for i in range(JOINT_COUNT)], "Example")
            self.preview.setText(f"✓ OK. Sample command: {sample!r}")
