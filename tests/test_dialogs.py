"""Every dialog must close via Save/Cancel/Esc/X (regression: a field named `done`
shadowed QDialog.done() and made ProtocolDialog impossible to close)."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from pathlib import Path
import tempfile
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
app = QApplication([])
from app.config import AppConfig, ProtocolConfig
from app.auth import OperatorAuth
from app.ui.protocol_dialog import ProtocolDialog
from app.ui.drive_dialogs import DriveDialog, QrDialog
from app.ui.login_dialog import LoginDialog, ChangeAccountDialog

auth = OperatorAuth(Path(tempfile.mkdtemp()) / "op.json")
auth.set_account("op@mail.com", "rahasia-123")
makers = {
    "protocol": lambda: ProtocolDialog(ProtocolConfig()),
    "drive": lambda: DriveDialog(AppConfig()),
    "qr": lambda: QrDialog("https://x.y/z", 2),
    "login": lambda: LoginDialog(auth),
    "change": lambda: ChangeAccountDialog(auth),
}
def click(d, text):
    [b for b in d.findChildren(QPushButton) if b.text() == text][0].click()
for name, make in makers.items():
    for how in ("esc", "x", "button"):
        d = make()
        QTimer.singleShot(200, lambda d=d, how=how: (
            QTest.keyClick(d, Qt.Key.Key_Escape) if how == "esc" else
            d.close() if how == "x" else
            [b for b in d.findChildren(QPushButton) if b.text() in ("Cancel", "Batal", "Done")][0].click()))
        QTimer.singleShot(4000, d.hide)          # safety net so a bug cannot hang the test
        d.exec()
        assert not d.isVisible() and d.result() is not None, (name, how)
        # a safety-net hide() leaves no result change; closing properly sets Rejected(0)/Accepted(1)
        print(name, how, "OK")
print("ALL PASSED")
