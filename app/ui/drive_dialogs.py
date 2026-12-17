from __future__ import annotations

import threading

import qrcode
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout)

from .. import drive_share, mailer


def qr_pixmap(text: str, size: int = 420) -> QPixmap:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0)
    qr.add_data(text)
    qr.make(fit=True)
    m = qr.get_matrix()
    n, quiet = len(m), 4
    cell = max(1, size // (n + 2 * quiet))
    dim = cell * (n + 2 * quiet)
    img = QImage(dim, dim, QImage.Format.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("black"))
    for y, row in enumerate(m):
        for x, on in enumerate(row):
            if on:
                p.drawRect((x + quiet) * cell, (y + quiet) * cell, cell, cell)
    p.end()
    return QPixmap.fromImage(img)


class QrDialog(QDialog):
    def __init__(self, link: str, count: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Scan to get your photo")
        lay = QVBoxLayout(self)
        title = QLabel("Scan the QR code to get your photo" if count == 1
                       else f"Scan the QR code to get your {count} photos")
        title.setObjectName("big")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        qr = QLabel()
        qr.setPixmap(qr_pixmap(link))
        qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(qr)
        url = QLineEdit(link)
        url.setReadOnly(True)
        lay.addWidget(url)
        row = QHBoxLayout()
        copy = QPushButton("Copy link")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(link))
        close = QPushButton("Done")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        row.addWidget(copy)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)


class DriveDialog(QDialog):
    _signed = Signal(str)  # error text, "" = success

    def __init__(self, cfg, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Google Drive, QR code and e-mail")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        info = QLabel(
            "After each capture the photos are uploaded to your Google Drive and a QR "
            "code is shown for the customer.\n\nFirst-time setup: in Google Cloud Console "
            "create an OAuth client of type 'Desktop app' (enable the Google Drive API), "
            "download its JSON file and pick it below. Photos are shared as 'anyone with "
            "the link can view'.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        lay.addWidget(info)
        self.chk = QCheckBox("Upload photos to Google Drive and show QR code")
        self.chk.setChecked(cfg.drive_enabled)
        lay.addWidget(self.chk)
        row = QHBoxLayout()
        self.secret = QLineEdit(cfg.drive_client_secret)
        self.secret.setPlaceholderText("client_secret.json")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.secret, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        self.status = QLabel()
        self.btn_sign = QPushButton("Sign in to Google")
        self.btn_sign.clicked.connect(self._sign_in)
        self.btn_out = QPushButton("Sign out")
        self.btn_out.clicked.connect(self._sign_out)
        row2.addWidget(self.status, 1)
        row2.addWidget(self.btn_sign)
        row2.addWidget(self.btn_out)
        lay.addLayout(row2)
        form = QFormLayout()
        self.parent_id = QLineEdit(cfg.drive_parent_id)
        form.addRow("Drive folder ID (customer folders go here)", self.parent_id)
        self.smtp_host = QLineEdit(cfg.smtp_host)
        self.smtp_port = QLineEdit(str(cfg.smtp_port))
        self.smtp_user = QLineEdit(cfg.smtp_user)
        self.smtp_pass = QLineEdit()
        self.smtp_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.smtp_pass.setPlaceholderText("(unchanged)" if mailer.get_password(cfg.smtp_user) else "")
        self.smtp_name = QLineEdit(cfg.smtp_sender_name)
        form.addRow("SMTP server", self.smtp_host)
        form.addRow("SMTP port (465 = SSL, 587 = STARTTLS)", self.smtp_port)
        form.addRow("Email account (sender)", self.smtp_user)
        form.addRow("Password / App password", self.smtp_pass)
        form.addRow("Sender name", self.smtp_name)
        lay.addLayout(form)
        row3 = QHBoxLayout()
        ok = QPushButton("Save")
        ok.setObjectName("primary")
        ok.clicked.connect(self._save)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row3.addStretch(1)
        row3.addWidget(cancel)
        row3.addWidget(ok)
        lay.addLayout(row3)
        self._signed.connect(self._after_sign_in)
        self._refresh()

    def _refresh(self) -> None:
        on = drive_share.is_signed_in()
        self.status.setText("Signed in ✔" if on else "Not signed in")
        self.btn_out.setEnabled(on)

    def _browse(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "OAuth client JSON", "", "JSON (*.json)")
        if f:
            self.secret.setText(f)

    def _sign_in(self) -> None:
        path = self.secret.text().strip()
        if not path:
            self.status.setText("Pick the client_secret.json first")
            return
        self.btn_sign.setEnabled(False)
        self.status.setText("Complete the sign-in in your browser…")

        def work() -> None:
            try:
                drive_share.sign_in(path)
                self._signed.emit("")
            except Exception as e:  # noqa: BLE001
                self._signed.emit(str(e) or type(e).__name__)
        threading.Thread(target=work, daemon=True).start()

    def _after_sign_in(self, err: str) -> None:
        self.btn_sign.setEnabled(True)
        self._refresh()
        if err:
            self.status.setText(f"Sign-in failed: {err}")

    def _sign_out(self) -> None:
        drive_share.sign_out()
        self._refresh()

    def _save(self) -> None:
        self.cfg.drive_enabled = self.chk.isChecked()
        self.cfg.drive_client_secret = self.secret.text().strip()
        self.cfg.drive_parent_id = self.parent_id.text().strip()
        self.cfg.smtp_host = self.smtp_host.text().strip()
        self.cfg.smtp_port = int(self.smtp_port.text() or 465) if self.smtp_port.text().isdigit() else 465
        self.cfg.smtp_user = self.smtp_user.text().strip()
        self.cfg.smtp_sender_name = self.smtp_name.text().strip() or "Photobooth"
        if self.smtp_pass.text() and self.cfg.smtp_user:
            mailer.set_password(self.cfg.smtp_user, self.smtp_pass.text())
        self.cfg.save()
        self.accept()
