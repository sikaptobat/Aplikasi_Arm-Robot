import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from pathlib import Path
import app.auth as A
a = A.OperatorAuth(Path(tempfile.mkdtemp()) / "op.json")
assert not a.is_configured() and a.check("x@y.co", "pw") != ""
assert a.set_account("bad", "longenough1") and a.set_account("op@mail.com", "short")
assert a.set_account("Op@Mail.com", "rahasia-123") == "" and a.is_configured()
assert "rahasia" not in a.path.read_text()
assert a.check("op@mail.com", "rahasia-123") == "" and a.check(" OP@mail.com ", "rahasia-123") == ""
assert a.check("op@mail.com", "salah") and a.check("other@mail.com", "rahasia-123")
for _ in range(5): a.check("op@mail.com", "salah")
assert "Terlalu banyak" in a.check("op@mail.com", "rahasia-123")   # locked even for the right password
a._locked_until = 0
assert a.check("op@mail.com", "rahasia-123") == ""
print("ALL PASSED")
