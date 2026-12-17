"""Operator login: one dedicated e-mail + password, stored hashed (PBKDF2)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from typing import Optional

from .config import config_dir
from .customer import EMAIL_RE

ITERATIONS = 600_000
MAX_FAILS = 5
LOCK_SECONDS = 30
MIN_PASSWORD = 8


def _hash(password: str, salt: bytes, iters: int = ITERATIONS) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters).hex()


class OperatorAuth:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (config_dir() / "operator.json")
        self._fails = 0
        self._locked_until = 0.0

    def _load(self) -> Optional[dict]:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return d if d.get("email") and d.get("hash") and d.get("salt") else None
        except (OSError, ValueError):
            return None

    def is_configured(self) -> bool:
        return self._load() is not None

    def email(self) -> str:
        d = self._load()
        return d["email"] if d else ""

    def set_account(self, email: str, password: str) -> str:
        """Create/replace the operator account. Returns an error text or ''."""
        email = email.strip()
        if not EMAIL_RE.match(email):
            return "Email tidak valid."
        if len(password) < MIN_PASSWORD:
            return f"Password minimal {MIN_PASSWORD} karakter."
        salt = os.urandom(16)
        data = {"email": email.lower(), "salt": salt.hex(), "iters": ITERATIONS,
                "hash": _hash(password, salt)}
        self.path.write_text(json.dumps(data), encoding="utf-8")
        self._fails, self._locked_until = 0, 0.0
        return ""

    def check(self, email: str, password: str) -> str:
        """Return '' on success, otherwise an error message."""
        now = time.monotonic()
        if now < self._locked_until:
            return f"Terlalu banyak percobaan. Coba lagi dalam {int(self._locked_until - now) + 1} detik."
        d = self._load()
        if d is None:
            return "Akun operator belum dibuat."
        salt = bytes.fromhex(d["salt"])
        ok_pw = hmac.compare_digest(_hash(password, salt, int(d.get("iters", ITERATIONS))), d["hash"])
        ok_email = hmac.compare_digest(email.strip().lower(), d["email"])
        if ok_pw and ok_email:
            self._fails = 0
            return ""
        self._fails += 1
        if self._fails >= MAX_FAILS:
            self._fails = 0
            self._locked_until = now + LOCK_SECONDS
        return "Email atau password salah."
