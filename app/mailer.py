"""Send the photo link to the customer by e-mail (SMTP, runs in a thread)."""
from __future__ import annotations

import smtplib
import ssl
import threading
from email.message import EmailMessage

from PySide6.QtCore import QObject, Signal

KEYRING_SERVICE = "RobotArmCapture-SMTP"


def get_password(user: str) -> str:
    try:
        import keyring
        return keyring.get_password(KEYRING_SERVICE, user) or ""
    except Exception:  # noqa: BLE001
        return ""


def set_password(user: str, password: str) -> None:
    import keyring
    keyring.set_password(KEYRING_SERVICE, user, password)


def build_message(sender: str, sender_name: str, to: str, name: str, link: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{sender}>"
    msg["To"] = to
    msg["Subject"] = "Foto Anda dari Photobooth"
    msg.set_content(
        f"Halo {name},\n\nTerima kasih sudah berfoto bersama kami!\n"
        f"Foto Anda bisa dilihat dan diunduh di sini:\n{link}\n\nSampai jumpa lagi!")
    return msg


class Mailer(QObject):
    sent = Signal(str)       # recipient
    failed = Signal(str)

    def send(self, cfg, to: str, name: str, link: str) -> None:
        pw = get_password(cfg.smtp_user)
        if not (cfg.smtp_host and cfg.smtp_user and pw):
            self.failed.emit("Email belum diatur (Operator > Drive / QR / Email…).")
            return
        host, port, user = cfg.smtp_host, int(cfg.smtp_port), cfg.smtp_user
        msg = build_message(user, cfg.smtp_sender_name, to, name, link)

        def work() -> None:
            try:
                ctx = ssl.create_default_context()
                if port == 465:
                    with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as s:
                        s.login(user, pw)
                        s.send_message(msg)
                else:
                    with smtplib.SMTP(host, port, timeout=30) as s:
                        s.starttls(context=ctx)
                        s.login(user, pw)
                        s.send_message(msg)
                self.sent.emit(to)
            except Exception as e:  # noqa: BLE001
                self.failed.emit(f"Gagal kirim email: {e}")
        threading.Thread(target=work, daemon=True, name="mailer").start()
