"""Upload captured photos to Google Drive and produce a share link for a QR code.

Scope `drive` is used so photos can go into an existing Drive folder (parent id).
Uploaded items are shared as "anyone with the link can view" so a customer can
open them after scanning the QR code.

All network work runs on one background thread (FIFO job queue), so the UI and
the robot sequence never block. Because the queue is FIFO, the "share ready"
event for a session is emitted only after all of its photos have uploaded.
"""
from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

from .config import config_dir

SCOPES = ["https://www.googleapis.com/auth/drive"]  # needed to write into an existing shared folder
TOKEN_FILE = "drive_token.json"
FOLDER_MIME = "application/vnd.google-apps.folder"


def token_path() -> Path:
    return config_dir() / TOKEN_FILE


def is_signed_in() -> bool:
    import json
    try:
        data = json.loads(token_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return set(SCOPES) <= set(data.get("scopes") or [])


def sign_in(client_secret_file: str) -> None:
    """Interactive OAuth (opens the browser). Blocking: call from a thread."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(client_secret_file, SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    token_path().write_text(creds.to_json(), encoding="utf-8")


def sign_out() -> None:
    try:
        token_path().unlink()
    except OSError:
        pass


def _build_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(str(token_path()), SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path().write_text(creds.to_json(), encoding="utf-8")
        else:
            raise RuntimeError("Google Drive sign-in expired. Sign in again (Drive… button).")
    return build("drive", "v3", credentials=creds, cache_discovery=False)


class DriveShare(QObject):
    share_ready = Signal(str, int)     # link, number of photos
    failed = Signal(str)
    log = Signal(str)

    def __init__(self, service_factory: Optional[Callable] = None) -> None:
        super().__init__()
        self._factory = service_factory or _build_service
        self._svc = None
        self._q: "queue.Queue[tuple]" = queue.Queue()
        self._folder_id: Optional[str] = None
        self._folder_link = ""
        self._count = 0
        self._thread = threading.Thread(target=self._run, daemon=True, name="drive-upload")
        self._thread.start()

    # ---- public API (UI thread) -----------------------------------------
    def begin_session(self, label: str, parent_id: str = "") -> None:
        self._q.put(("begin", f"{label}_{time.strftime('%Y%m%d_%H%M%S')}", parent_id))

    def upload_photo(self, path: str) -> None:
        self._q.put(("upload", path))

    def end_session(self) -> None:
        """Emit share_ready(folder link) once every queued upload is done."""
        self._q.put(("end",))

    def cancel_session(self) -> None:
        self._q.put(("cancel",))

    def share_single(self, path: str) -> None:
        """Upload one photo on its own and emit share_ready(file link)."""
        self._q.put(("single", path))

    def shutdown(self) -> None:
        self._q.put(("quit",))

    # ---- worker ----------------------------------------------------------
    def _service(self):
        if self._svc is None:
            self._svc = self._factory()
        return self._svc

    def _make_public(self, file_id: str) -> None:
        self._service().permissions().create(
            fileId=file_id, body={"type": "anyone", "role": "reader"}).execute()

    def _upload(self, path: str, parent: Optional[str]) -> dict:
        from googleapiclient.http import MediaFileUpload
        meta = {"name": Path(path).name}
        if parent:
            meta["parents"] = [parent]
        media = MediaFileUpload(path, resumable=False)
        return self._service().files().create(
            body=meta, media_body=media, fields="id,webViewLink").execute()

    def _run(self) -> None:
        while True:
            job = self._q.get()
            kind = job[0]
            if kind == "quit":
                return
            try:
                if kind == "begin":
                    body = {"name": job[1], "mimeType": FOLDER_MIME}
                    if job[2]:
                        body["parents"] = [job[2]]
                    f = self._service().files().create(
                        body=body, fields="id,webViewLink").execute()
                    self._make_public(f["id"])
                    self._folder_id, self._folder_link, self._count = f["id"], f["webViewLink"], 0
                    self.log.emit(f"Drive folder created: {job[1]}")
                elif kind == "upload":
                    r = self._upload(job[1], self._folder_id)
                    self._count += 1
                    self.log.emit(f"Uploaded to Drive: {Path(job[1]).name}")
                elif kind == "end":
                    if self._folder_id and self._count:
                        self.share_ready.emit(self._folder_link, self._count)
                    elif self._folder_id:
                        self.failed.emit("No photo reached Google Drive.")
                    self._folder_id = None
                elif kind == "cancel":
                    self._folder_id = None
                elif kind == "single":
                    r = self._upload(job[1], None)
                    self._make_public(r["id"])
                    self.log.emit(f"Uploaded to Drive: {Path(job[1]).name}")
                    self.share_ready.emit(r["webViewLink"], 1)
            except Exception as e:  # noqa: BLE001 - report any network/auth error
                self.failed.emit(f"Google Drive: {e}")
