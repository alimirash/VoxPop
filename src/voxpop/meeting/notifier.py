"""Best-effort desktop notifications; notification failure never blocks output."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess

log = logging.getLogger("voxpop.meeting.notify")


def notify(title: str, body: str) -> None:
    if os.name != "nt" and shutil.which("notify-send"):
        try:
            subprocess.Popen(
                ["notify-send", "--app-name=VoxPop", str(title), str(body)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, start_new_session=True,
            )
            return
        except OSError:
            pass
    try:
        from PySide6.QtWidgets import QApplication, QSystemTrayIcon
        app = QApplication.instance()
        if app is not None and QSystemTrayIcon.isSystemTrayAvailable():
            # Reuse one tray icon for the daemon's lifetime.  Creating a new
            # parented tray per meeting would accumulate hidden windows/icons.
            tray = getattr(app, "_voxpop_notify_tray", None)
            if tray is None:
                tray = QSystemTrayIcon(parent=app)
                tray.show()
                app._voxpop_notify_tray = tray
            tray.showMessage(str(title), str(body), QSystemTrayIcon.MessageIcon.Information, 8000)
            return
    except Exception:  # noqa: BLE001
        log.exception("desktop notification failed")
    log.info("notification: %s — %s", title, body)
