from __future__ import annotations

import re
from dataclasses import dataclass

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


@dataclass
class Customer:
    name: str
    phone: str   # international digits only, e.g. 6281234567890
    email: str   # optional: "" when the customer left it empty


def normalize_phone(raw: str) -> str:
    """Indonesian numbers: 0812… / +62812… / 62812… -> 62812…; '' if invalid."""
    d = re.sub(r"[^\d+]", "", raw.strip())
    d = d.lstrip("+")
    if d.startswith("0"):
        d = "62" + d[1:]
    elif d.startswith("8"):
        d = "62" + d
    return d if d.isdigit() and 10 <= len(d) <= 15 else ""


def validate(name: str, phone: str, email: str,
             consent: bool = True) -> tuple[Customer | None, str]:
    name, email = name.strip(), email.strip()
    if len(name) < 2:
        return None, "Nama wajib diisi."
    p = normalize_phone(phone)
    if not p:
        return None, "Nomor WhatsApp tidak valid (contoh: 0812xxxxxxxx)."
    if email and not EMAIL_RE.match(email):
        return None, "Email tidak valid (boleh dikosongkan)."
    if not consent:
        return None, "Centang persetujuan data dulu ya."
    return Customer(name, p, email), ""
