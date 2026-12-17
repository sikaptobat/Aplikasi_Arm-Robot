import sys

from PySide6.QtWidgets import QApplication

from app.ui.kiosk import KioskWindow
from app.ui.main_window import MainWindow
from app.ui.theme import QSS


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Robot Arm Capture")
    app.setStyleSheet(QSS)
    win = MainWindow()           # operator window (setup: robot, camera, presets, Drive)
    win.kiosk_active = True
    kiosk = KioskWindow(win)     # customer flow
    kiosk.showMaximized()
    win._kiosk = kiosk
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
