from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from ..auth import OperatorAuth


def _pw() -> QLineEdit:
    e = QLineEdit()
    e.setEchoMode(QLineEdit.EchoMode.Password)
    return e


class LoginDialog(QDialog):
    """Login for the operator; if no account exists yet it creates one."""

    def __init__(self, auth: OperatorAuth, parent=None) -> None:
        super().__init__(parent)
        self.auth = auth
        self.setup = not auth.is_configured()
        self.setWindowTitle("Buat akun operator" if self.setup else "Login operator")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        info = QLabel("Belum ada akun operator. Buat email dan password khusus operator."
                      if self.setup else "Masuk dengan email operator.")
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QFormLayout()
        self.email = QLineEdit(auth.email())
        self.email.setPlaceholderText("email operator")
        self.pw = _pw()
        form.addRow("Email", self.email)
        form.addRow("Password", self.pw)
        self.pw2 = _pw()
        if self.setup:
            form.addRow("Ulangi password", self.pw2)
        lay.addLayout(form)
        self.err = QLabel("")
        self.err.setStyleSheet("color: #FF5470;")
        lay.addWidget(self.err)
        row = QHBoxLayout()
        cancel = QPushButton("Batal")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Simpan & masuk" if self.setup else "Masuk")
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self._submit)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        (self.pw if not self.setup else self.email).setFocus()

    def _submit(self) -> None:
        if self.setup:
            if self.pw.text() != self.pw2.text():
                self.err.setText("Password tidak sama.")
                return
            err = self.auth.set_account(self.email.text(), self.pw.text())
        else:
            err = self.auth.check(self.email.text(), self.pw.text())
        self.pw.clear()
        self.pw2.clear()
        if err:
            self.err.setText(err)
        else:
            self.accept()


class ChangeAccountDialog(QDialog):
    """Replace operator email/password (requires the current password)."""

    def __init__(self, auth: OperatorAuth, parent=None) -> None:
        super().__init__(parent)
        self.auth = auth
        self.setWindowTitle("Ganti akun operator")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.cur = _pw()
        self.email = QLineEdit(auth.email())
        self.pw = _pw()
        self.pw2 = _pw()
        form.addRow("Password saat ini", self.cur)
        form.addRow("Email baru", self.email)
        form.addRow("Password baru", self.pw)
        form.addRow("Ulangi password baru", self.pw2)
        lay.addLayout(form)
        self.err = QLabel("")
        self.err.setStyleSheet("color: #FF5470;")
        lay.addWidget(self.err)
        row = QHBoxLayout()
        cancel = QPushButton("Batal")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Simpan")
        ok.setObjectName("primary")
        ok.clicked.connect(self._submit)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def _submit(self) -> None:
        if self.pw.text() != self.pw2.text():
            self.err.setText("Password baru tidak sama.")
            return
        err = self.auth.check(self.auth.email(), self.cur.text())
        if not err:
            err = self.auth.set_account(self.email.text(), self.pw.text())
        if err:
            self.err.setText(err)
        else:
            self.accept()
