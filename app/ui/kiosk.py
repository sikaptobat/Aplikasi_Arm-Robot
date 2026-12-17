"""Customer-facing kiosk flow:

  1. Data pelanggan (nama, WhatsApp, email - opsional)
  2. Pembayaran            (placeholder - payment gateway is added later)
  3. Sesi foto             (robot arm runs Play 1 / 2 / 3, auto photos)
  4. Hasil                 (upload to Drive, QR code, e-mail + WhatsApp)

It reuses the controllers of the operator MainWindow (serial, camera,
sequencer, Drive), which stays available through the "Operator" button.
"""
from __future__ import annotations

import urllib.parse

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from .. import drive_share
from ..auth import OperatorAuth
from ..customer import Customer, validate
from ..mailer import Mailer
from ..sequencer import State
from .drive_dialogs import qr_pixmap
from .login_dialog import LoginDialog
from .decor import DecorWidget
from .widgets import FadeStack, PhotoGrid, PreviewWidget

P_FORM, P_PAY, P_SESSION, P_DONE = range(4)


def _big(text: str, name: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setMinimumHeight(64)
    b.setStyleSheet("font-size: 18px; border-radius: 24px;")
    if name:
        b.setObjectName(name)
    return b


def _title(text: str) -> QLabel:
    t = QLabel(text)
    t.setObjectName("kioskTitle")
    t.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return t


def _title_row(title: QLabel, left: str = "teddy", right: str = "girl", size: int = 84) -> QHBoxLayout:
    """Title flanked by two small illustrations."""
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(DecorWidget(left, size))
    row.addWidget(title)
    row.addWidget(DecorWidget(right, size, phase=0.5))
    row.addStretch(1)
    return row


# --------------------------------------------------------------------------
class FormPage(QWidget):
    submitted = Signal(object)  # Customer

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addStretch(1)
        lay.addLayout(_title_row(_title("🎀 Hai, selamat datang! 🎀"), size=110))
        sub = QLabel("Isi data kamu dulu ya, foto lucumu akan dikirim ke WhatsApp & email 💌")
        sub.setObjectName("kioskSub")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(sub)
        box = QVBoxLayout()
        self.name = QLineEdit(); self.name.setPlaceholderText("👤  Nama")
        self.phone = QLineEdit(); self.phone.setPlaceholderText("💬  No. WhatsApp (contoh 0812xxxxxxxx)")
        self.email = QLineEdit(); self.email.setPlaceholderText("💌  Email (opsional)")
        for f in (self.name, self.phone, self.email):
            f.setMinimumHeight(58)
            f.setStyleSheet("font-size: 18px; border-radius: 20px; padding-left: 16px;")
            f.returnPressed.connect(self._submit)
            box.addWidget(f)
        self.consent = QCheckBox(
            "Saya setuju data yang saya isi (nama, nomor WhatsApp, dan email)\n"
            "hanya dipakai untuk mengirimkan hasil foto saya.")
        self.consent.setStyleSheet("font-size: 15px; spacing: 10px;")
        box.addWidget(self.consent)
        self.error = QLabel("")
        self.error.setStyleSheet("color: #FF5470; font-size: 14px;")
        self.error.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.error)
        self.btn = _big("LANJUT ✨", "primary")
        self.btn.clicked.connect(self._submit)
        box.addWidget(self.btn)
        wrap = QHBoxLayout()
        wrap.addStretch(1)
        inner = QWidget(); inner.setLayout(box); inner.setFixedWidth(600)
        wrap.addWidget(inner)
        wrap.addStretch(1)
        lay.addLayout(wrap)
        lay.addStretch(2)

    def reset(self) -> None:
        for f in (self.name, self.phone, self.email):
            f.clear()
        self.consent.setChecked(False)
        self.error.clear()
        self.name.setFocus()

    def _submit(self) -> None:
        cust, err = validate(self.name.text(), self.phone.text(), self.email.text(),
                             self.consent.isChecked())
        self.error.setText(err)
        if cust:
            self.submitted.emit(cust)


class PaymentPage(QWidget):
    paid = Signal()
    back = Signal()

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addStretch(1)
        lay.addLayout(_title_row(_title("💳 Pembayaran"), size=96))
        self.summary = QLabel("")
        self.summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.summary.setObjectName("kioskText")
        lay.addWidget(self.summary)
        note = QLabel("Payment gateway belum dipasang.\n"
                      "Halaman ini disiapkan untuk integrasi pembayaran.")
        note.setObjectName("muted")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(note)
        row = QHBoxLayout()
        row.addStretch(1)
        b_back = _big("KEMBALI"); b_back.setFixedWidth(220)
        b_back.clicked.connect(self.back)
        self.btn_pay = _big("LANJUT (lewati pembayaran)", "primary"); self.btn_pay.setFixedWidth(320)
        self.btn_pay.clicked.connect(self._begin_payment)
        row.addWidget(b_back); row.addWidget(self.btn_pay); row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(2)

    def show_for(self, c: Customer) -> None:
        self.summary.setText("  ·  ".join(x for x in (c.name, f"+{c.phone}", c.email) if x))

    def _begin_payment(self) -> None:
        # TODO(payment gateway): call the gateway here and emit `paid` only
        # after it confirms the payment. For now the step is skipped.
        self.paid.emit()


class SessionPage(QWidget):
    start_requested = Signal(list)   # list of play-mode indexes

    def __init__(self, mw) -> None:
        super().__init__()
        self.mw = mw
        outer = QHBoxLayout(self)
        outer.setSpacing(16)
        self.title = _title("📸 Pilih mode foto")
        self.preview = PreviewWidget()
        self.preview.setMinimumHeight(360)
        self.photos = PhotoGrid()
        # left column: title, camera, mode buttons, status, progress
        # right column: photo grid, full height down to the bottom of the page
        left = QVBoxLayout()
        left.addLayout(_title_row(self.title, size=72))
        left.addWidget(self.preview, 1)
        self.modes = QHBoxLayout()
        self.mode_btns: list[QPushButton] = []
        for label, idxs in (("🌸 Play 1", [0]), ("🍓 Play 2", [1]), ("🦄 Play 3", [2]),
                            ("🎉 Semua (1 → 2 → 3)", [0, 1, 2])):
            b = _big(label, "primary")
            b.clicked.connect(lambda _=False, i=idxs: self.start_requested.emit(i))
            self.modes.addWidget(b)
            self.mode_btns.append(b)
        left.addLayout(self.modes)
        self.status = QLabel("")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setObjectName("kioskText")
        left.addWidget(self.status)
        self.progress = QProgressBar()
        left.addWidget(self.progress)
        outer.addLayout(left, 1)
        outer.addWidget(self.photos)

    def set_running(self, running: bool) -> None:
        for b in self.mode_btns:
            b.setEnabled(not running)


class DonePage(QWidget):
    AUTO_RETURN_S = 20      # seconds before the kiosk goes back to the first page

    again = Signal()
    auto_return = Signal()
    resend_email = Signal()
    open_whatsapp = Signal()

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        self.title = _title("🎉 Foto kamu sudah jadi! 🎉")
        lay.addLayout(_title_row(self.title, "girl", "teddy", size=96))
        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.qr, 1)
        self.hint = QLabel("Scan QR code untuk ambil fotomu 💕")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setObjectName("kioskText")
        lay.addWidget(self.hint)
        self.mail_status = QLabel("")
        self.mail_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mail_status.setObjectName("kioskSub")
        lay.addWidget(self.mail_status)
        self.countdown = QLabel("")
        self.countdown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdown.setObjectName("muted")
        lay.addWidget(self.countdown)
        self._left = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        row = QHBoxLayout()
        self.b_mail = _big("💌 Kirim ulang email")
        self.b_mail.clicked.connect(self.resend_email)
        self.b_wa = _big("💬 Buka WhatsApp")
        self.b_wa.clicked.connect(self.open_whatsapp)
        self.b_next = _big("SELESAI ✨ pelanggan berikutnya", "success")
        self.b_next.clicked.connect(self.again)
        for b in (self.b_mail, self.b_wa, self.b_next):
            row.addWidget(b)
        lay.addLayout(row)

    def start_auto_return(self) -> None:
        self._left = self.AUTO_RETURN_S
        self._update_countdown()
        self._timer.start(1000)

    def stop_auto_return(self) -> None:
        self._timer.stop()
        self.countdown.clear()

    def _update_countdown(self) -> None:
        self.countdown.setText(f"Kembali ke halaman awal dalam {self._left} detik…")

    def _tick(self) -> None:
        self._left -= 1
        if self._left <= 0:
            self.stop_auto_return()
            self.auto_return.emit()
        else:
            self._update_countdown()

    def show_link(self, link: str, count: int) -> None:
        self.qr.setPixmap(qr_pixmap(link, 380))
        self.hint.setText("Scan QR code untuk ambil fotomu 💕"
                          + ("" if count != 1 else ""))
        self.b_mail.setEnabled(True)
        self.b_wa.setEnabled(True)

    def show_no_link(self, text: str) -> None:
        self.qr.clear()
        self.hint.setText(text)
        self.b_mail.setEnabled(False)
        self.b_wa.setEnabled(False)


# --------------------------------------------------------------------------
class KioskWindow(QWidget):
    def __init__(self, mw) -> None:
        super().__init__()
        self.mw = mw
        self.customer: Customer | None = None
        self.link = ""
        self._queue: list[int] = []
        self._photos = 0
        self._running = False
        self._finalizing = False
        self._failed = False
        self.mailer = Mailer()
        self.auth = OperatorAuth()
        self.setWindowTitle("Photobooth")
        self.setObjectName("kiosk")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 16, 40, 32)
        root.setSpacing(14)
        top = QHBoxLayout()
        top.addStretch(1)
        self.btn_op = QPushButton("Operator")
        self.btn_op.setFixedWidth(110)
        self.btn_op.clicked.connect(self._open_operator)
        top.addWidget(self.btn_op)
        root.addLayout(top)
        self.stack = FadeStack()
        root.addWidget(self.stack, 1)

        self.form = FormPage()
        self.pay = PaymentPage()
        self.session = SessionPage(mw)
        self.done = DonePage()
        for p in (self.form, self.pay, self.session, self.done):
            self.stack.addWidget(p)

        self.form.submitted.connect(self._on_customer)
        self.pay.back.connect(lambda: self.stack.setCurrentIndex(P_FORM))
        self.pay.paid.connect(self._on_paid)
        self.session.start_requested.connect(self._start)
        self.done.again.connect(self._reset)
        self.done.auto_return.connect(self._reset)
        self.done.resend_email.connect(self._send_email)
        self.done.open_whatsapp.connect(self._open_whatsapp)

        mw.camera.frame_ready.connect(self.session.preview.set_frame)
        s = mw.seq
        s.countdown_tick.connect(self._on_tick)
        s.photo_saved.connect(self._on_photo)
        s.finished.connect(self._on_finished)
        s.failed.connect(self._on_failed)
        s.state_changed.connect(self._on_state)
        mw.drive.share_ready.connect(self._on_share_ready)
        mw.drive.failed.connect(self._on_drive_failed)
        self.mailer.sent.connect(lambda to: self._mail(f"Email terkirim ke {to} ✔"))
        self.mailer.failed.connect(self._mail)
        # keep the readiness line live (robot/camera may be connected after this page opened)
        self._ready_timer = QTimer(self)
        self._ready_timer.timeout.connect(self._refresh_ready)
        self._ready_timer.start(1000)
        self._reset()

    def _refresh_ready(self) -> None:
        if (self.stack.currentIndex() != P_SESSION or self._running or self._finalizing
                or self._failed or self.mw.seq.running):
            return
        self.session.status.setText(self._readiness() or "Siap. Pilih mode foto.")

    # ---- navigation ------------------------------------------------------
    def _reset(self) -> None:
        self.customer, self.link = None, ""
        self._queue, self._running, self._finalizing = [], False, False
        self.done.stop_auto_return()
        self.form.reset()
        self.stack.setCurrentIndex(P_FORM)

    def _open_operator(self) -> None:
        if LoginDialog(self.auth, self).exec() != LoginDialog.DialogCode.Accepted:
            return
        self.mw.show()
        self.mw.raise_()

    def _on_customer(self, c: Customer) -> None:
        self.customer = c
        self.pay.show_for(c)
        self.stack.setCurrentIndex(P_PAY)

    def _on_paid(self) -> None:
        self._failed = False
        self.session.status.setText(self._readiness() or "Siap. Pilih mode foto.")
        self.session.progress.setValue(0)
        self.session.photos.clear()
        self.session.set_running(False)
        self.stack.setCurrentIndex(P_SESSION)

    def _readiness(self) -> str:
        if not self.mw.link.is_open:
            return "Robot belum terhubung - hubungi operator."
        if not self.mw.camera.running:
            return "Kamera belum terhubung - hubungi operator."
        if not (self.mw.cfg.drive_enabled and drive_share.is_signed_in()):
            return "Google Drive belum aktif - hasil foto tidak bisa dikirim (operator)."
        return ""

    # ---- run -------------------------------------------------------------
    def _start(self, idxs: list[int]) -> None:
        problem = self._readiness()
        if problem:
            QMessageBox.warning(self, "Belum siap", problem)
            return
        self._queue = list(idxs)
        self._photos = 0
        self._finalizing = False
        total = sum(self.mw.cfg.step_count(i) for i in idxs)
        self.session.progress.setMaximum(max(total, 1))
        self.session.progress.setValue(0)
        self.session.photos.clear()
        self._failed = False
        cfg = self.mw.cfg
        self.mw.drive.begin_session(self.customer.name.replace(" ", "_"), cfg.drive_parent_id)
        if not self._start_next():
            self.mw.drive.cancel_session()

    def _start_next(self) -> bool:
        idx = self._queue.pop(0)
        ok, reason = self.mw.seq.start(idx, self.mw.link.is_open)
        if not ok:
            self._fail(reason)
            return False
        self._running = True
        self.session.set_running(True)
        return True

    def _on_state(self, state: State, detail: str) -> None:
        # also when the operator started the Play: the customer screen mirrors it
        if self._running or self.mw.seq.running:
            self._failed = False
            self.session.status.setText(f"{state.value}  {detail}".strip())

    def _on_tick(self, n: int) -> None:
        # countdown overlay always shows on the customer's camera view
        self.session.preview.set_overlay("" if n < 0 else ("CAPTURE!" if n == 0 else str(n)))

    def _on_photo(self, path: str, done: int, total: int) -> None:
        if not self._running:
            # Play started from the operator window: just mirror it on this screen
            if done == 1:
                self.session.photos.clear()
            self.session.progress.setMaximum(max(total, 1))
            self.session.progress.setValue(done)
            self.session.photos.add_photo(path)
            return
        self._photos += 1
        self.session.progress.setValue(self.session.progress.value() + 1)
        self.session.photos.add_photo(path)
        self.mw.drive.upload_photo(path)

    def _on_finished(self, total: int) -> None:
        if not self._running:
            return
        if self._queue:
            self._start_next()
            return
        self._running = False
        self._finalizing = True
        self.session.status.setText("Sedang mengunggah foto… tunggu sebentar ya 💖")
        self.mw.drive.end_session()

    def _on_failed(self, reason: str) -> None:
        if self._running:
            self._fail(reason)

    def _fail(self, reason: str) -> None:
        self._running = False
        self._queue = []
        self.mw.drive.cancel_session()
        self.session.set_running(False)
        self._failed = True
        self.session.status.setText(f"Gagal: {reason}")
        QMessageBox.critical(self, "Sesi foto berhenti", f"{reason}\n\nHubungi operator.")

    # ---- result ----------------------------------------------------------
    def _on_share_ready(self, link: str, count: int) -> None:
        if not self._finalizing:
            return
        self._finalizing = False
        self.link = link
        self.done.show_link(link, count)
        self.done.b_mail.setEnabled(bool(self.customer and self.customer.email))
        self.stack.setCurrentIndex(P_DONE)
        self.done.start_auto_return()
        self._send_email()

    def _on_drive_failed(self, msg: str) -> None:
        if self._finalizing:
            self._finalizing = False
            self.done.show_no_link(f"Foto tersimpan di komputer, tetapi upload gagal.\n{msg}")
            self.done.mail_status.setText("")
            self.stack.setCurrentIndex(P_DONE)
            self.done.start_auto_return()

    def _mail(self, text: str) -> None:
        self.done.mail_status.setText(text)

    def _send_email(self) -> None:
        if self.customer and self.link and not self.customer.email:
            self._mail("Email tidak diisi - ambil foto lewat QR code atau WhatsApp.")
        elif self.customer and self.link:
            self._mail(f"Mengirim email ke {self.customer.email}…")
            self.mailer.send(self.mw.cfg, self.customer.email, self.customer.name, self.link)

    def _open_whatsapp(self) -> None:
        if not (self.customer and self.link):
            return
        text = (f"Halo {self.customer.name}, terima kasih sudah berfoto! "
                f"Foto Anda: {self.link}")
        url = f"https://wa.me/{self.customer.phone}?text={urllib.parse.quote(text)}"
        QDesktopServices.openUrl(QUrl(url))

    def closeEvent(self, event) -> None:  # noqa: N802
        self.mw._quitting = True
        self.mw.close()
        super().closeEvent(event)
        from PySide6.QtWidgets import QApplication
        QApplication.quit()
