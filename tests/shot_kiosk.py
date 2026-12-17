import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from PySide6.QtWidgets import QApplication
app = QApplication([])
from app.ui.theme import QSS
from app.ui.main_window import MainWindow
from app.ui.kiosk import KioskWindow
app.setStyleSheet(QSS)
mw = MainWindow(); mw.kiosk_active = True
k = KioskWindow(mw); mw._kiosk = k
k.resize(1280, 800); k.show()
out = os.path.dirname(__file__)
def snap(n):
    app.processEvents(); k.grab().save(os.path.join(out, f"shot_{n}.png"))
snap("1_form")
k.form.name.setText("Budi"); k.form.phone.setText("0812345678901"); k.form.email.setText("b@x.com"); k.form._submit(); snap("2_pay")
k.pay._begin_payment(); snap("3_session")
k._finalizing = True; k.mailer.send = lambda *a: None
k._on_share_ready("https://drive.google.com/drive/folders/abc", 3); snap("4_done")
mw.resize(1500, 880); mw.show(); app.processEvents(); mw.grab().save(os.path.join(out, "shot_5_operator.png"))
