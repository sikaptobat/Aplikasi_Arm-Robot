"""Fake Drive service: checks upload order, public sharing, QR rendering."""
import os, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from PySide6.QtWidgets import QApplication
app = QApplication([])
from app.drive_share import DriveShare
from app.ui.drive_dialogs import qr_pixmap, QrDialog

calls = []
class Exec:
    def __init__(s, v): s.v = v
    def execute(s): return s.v
class Files:
    def create(s, body=None, media_body=None, fields=None):
        calls.append(("file", body.get("name"), body.get("mimeType"), body.get("parents")))
        return Exec({"id": "ID" + str(len(calls)), "webViewLink": f"https://drive.google.com/x/{len(calls)}"})
class Perms:
    def create(s, fileId, body): calls.append(("perm", fileId, body["type"], body["role"])); return Exec({})
class Svc:
    def files(s): return Files()
    def permissions(s): return Perms()

d = DriveShare(lambda: Svc())
got = []; d.share_ready.connect(lambda l, n: got.append((l, n))); d.failed.connect(print)
tmp = tempfile.mkdtemp(); f1 = os.path.join(tmp, "a.jpg"); f2 = os.path.join(tmp, "b.jpg")
for f in (f1, f2): open(f, "wb").write(b"x")
d.begin_session("Play1"); d.upload_photo(f1); d.upload_photo(f2); d.end_session()
t = time.time()
while not got and time.time() - t < 5: app.processEvents(); time.sleep(0.05)
assert got == [("https://drive.google.com/x/1", 2)], got
assert calls[0][2] == "application/vnd.google-apps.folder"
assert ("perm", "ID1", "anyone", "reader") in calls
assert calls[2][3] == ["ID1"] and calls[3][3] == ["ID1"]
d.share_single(f1)
while len(got) < 2 and time.time() - t < 8: app.processEvents(); time.sleep(0.05)
assert got[1][1] == 1
pm = qr_pixmap(got[0][0]); assert pm.width() > 100
QrDialog(got[0][0], 2); 
print("ALL PASSED")
