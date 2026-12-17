"""Offscreen UI render + real SerialLink loopback test.
Run: .venv\\Scripts\\python tests\\smoke_ui.py"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.serial_link import SerialLink, list_serial_ports  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import QSS  # noqa: E402

app = QApplication([])
app.setStyleSheet(QSS)

# --- real SerialLink over pyserial loopback: bytes really go through the worker thread
link = SerialLink()
got = []
link.line_received.connect(got.append)
assert link.open("loop://", 115200)
link.send_line("MOVE 1 2 3", "\n")
t0 = time.time()
while not got and time.time() - t0 < 3:
    app.processEvents()
link.close()
assert got == ["MOVE 1 2 3"], got
print("serial loopback OK; ports found:", [p.label for p in list_serial_ports()])

# --- UI renders
win = MainWindow()
win.show()
for _ in range(20):
    app.processEvents()
out = Path(__file__).resolve().parents[1] / "tests" / "ui_screenshot.png"
win.grab().save(str(out))
print("screenshot", out, win.size().width(), win.size().height())
win.close()
