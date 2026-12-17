"""Real-display check: opens the window, starts the real camera, saves one
photo, grabs a screenshot. Run: .venv\\Scripts\\python tests\\smoke_real.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import QSS  # noqa: E402

app = QApplication([])
app.setStyleSheet(QSS)
win = MainWindow()
win.show()


def pump(sec):
    t = time.time()
    while time.time() - t < sec:
        app.processEvents()


pump(1)
print("cameras:", [win.cam_combo.itemText(i) for i in range(win.cam_combo.count())])
if win.cam_combo.currentData() is not None and win.cam_combo.currentData() >= 0:
    win.btn_cam.click()
    pump(4)
    print("camera status:", win.cam_status.text())
    out = Path(win.cfg.save_folder) / "smoke_test.jpg"
    ok, msg = win.camera.capture(out, "jpg")
    print("capture:", ok, msg, out.stat().st_size if ok else "")
    win.camera.stop()
shot = Path(__file__).resolve().parent / "ui_real.png"
win.grab().save(str(shot))
print("screenshot", shot)
win.close()
