import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from PySide6.QtWidgets import QApplication
app = QApplication([])
from app.customer import normalize_phone, validate
from app.mailer import build_message
from app.ui.theme import QSS
from app.ui.main_window import MainWindow
from app.ui.kiosk import KioskWindow, P_FORM, P_PAY, P_SESSION, P_DONE
app.setStyleSheet(QSS)

assert normalize_phone("0812-3456-7890") == "6281234567890"
assert normalize_phone("+62 812 3456 7890") == "6281234567890"
assert normalize_phone("123") == ""
assert validate("", "0812345678901", "a@b.co")[0] is None
assert validate("Budi", "abc", "a@b.co")[0] is None
assert validate("Budi", "0812345678901", "bad")[0] is None
c0, _ = validate("Budi", "0812345678901", ""); assert c0 and c0.email == ""      # email optional
assert validate("Budi", "0812345678901", "", consent=False)[0] is None          # consent required
c, _ = validate("Budi", "0812345678901", "budi@mail.com"); assert c.phone == "62812345678901"
m = build_message("s@x.com", "Booth", "budi@mail.com", "Budi", "https://l"); assert "https://l" in m.get_content()

mw = MainWindow(); mw.kiosk_active = True
k = KioskWindow(mw); mw._kiosk = k
assert k.stack.currentIndex() == P_FORM
k.form.name.setText("Budi"); k.form.phone.setText("0812345678901"); k.form.email.setText("budi@mail.com")
k.form._submit(); assert k.stack.currentIndex() == P_FORM            # not consented yet
k.form.consent.setChecked(True); k.form._submit(); assert k.stack.currentIndex() == P_PAY and k.customer.name == "Budi"
k.pay._begin_payment(); assert k.stack.currentIndex() == P_SESSION
assert "belum" in k.session.status.text().lower()      # robot not connected -> blocked
sent = []
k.mailer.send = lambda cfg, to, name, link: sent.append((to, link))
k._finalizing = True; k._on_share_ready("https://drive.google.com/x", 3)
assert k.stack.currentIndex() == P_DONE and sent == [("budi@mail.com", "https://drive.google.com/x")]
k.done.again.emit(); assert k.stack.currentIndex() == P_FORM and k.customer is None
# auto-return: after AUTO_RETURN_S ticks the kiosk goes back to the first page
k.customer = c; k.link = "x"; k.stack.setCurrentIndex(P_DONE); k.done.start_auto_return()
assert "20" in k.done.countdown.text()
for _ in range(k.done.AUTO_RETURN_S):
    k.done._tick()
assert k.stack.currentIndex() == P_FORM and k.customer is None and not k.done._timer.isActive()
print("ALL PASSED")
