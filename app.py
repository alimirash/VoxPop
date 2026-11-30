#!/usr/bin/env python3
"""VoxPop daemon: floating dictation pill for GNOME Wayland."""
import argparse
import logging
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication

import config
import inserter
from recorder import Recorder
from transcriber import TranscribeError, transcribe
from ui import ERROR, PROCESSING, SUCCESS, Pill, SettingsDialog

SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "voxpop.sock")
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "voxpop"
MIN_SECONDS = 0.4
log = logging.getLogger("voxpop")


class Controller(QObject):
    got_text = Signal(str)
    got_error = Signal(str)
    paste_failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.pill, self.rec = Pill(), Recorder()
        self.state, self.wav, self.can_retry, self.dialog = "idle", None, False, None
        self.pill.dismissed.connect(self.dismiss)
        self.pill.retry.connect(self.toggle)
        self.got_text.connect(self.on_text)
        self.got_error.connect(self.on_error)
        self.paste_failed.connect(self.on_paste_failed)
        self.meter = QTimer(self)
        self.meter.setInterval(40)
        self.meter.timeout.connect(lambda: self.pill.push_level(self.rec.level))

    def handle(self, cmd: str):
        if cmd == "toggle":
            self.toggle()
        elif cmd == "settings":
            self.dialog = SettingsDialog()
            self.dialog.show()
        elif cmd == "quit":
            QApplication.quit()

    def toggle(self):
        if self.state == "idle":
            self.start()
        elif self.state == "recording":
            self.stop()
        elif self.state == "error":
            self.process() if self.can_retry and self.wav else self.dismiss()

    def start(self):
        try:
            self.rec.start()
        except Exception:  # noqa: BLE001
            log.exception("microphone start failed")
            self.pill.begin()
            self.can_retry = False
            self.state = "error"
            self.pill.set_error("Microphone unavailable", retryable=False)
            return
        self.state = "recording"
        self.pill.begin()
        self.meter.start()

    def stop(self):
        self.meter.stop()
        wav, dur = self.rec.stop()
        if dur < MIN_SECONDS:
            return self.dismiss()
        self.wav = wav
        try:  # never silently lose a recording
            CACHE.mkdir(parents=True, exist_ok=True)
            (CACHE / "last.wav").write_bytes(wav)
        except OSError:
            pass
        self.process()

    def process(self):
        self.state = "processing"
        self.pill.set_state(PROCESSING)
        url, wav = config.load()["api_url"], self.wav

        def work():
            try:
                self.got_text.emit(transcribe(wav, url))
            except TranscribeError as e:
                self.got_error.emit(str(e))
            except Exception:  # noqa: BLE001
                log.exception("transcription failed")
                self.got_error.emit("Transcription failed")
        threading.Thread(target=work, daemon=True).start()

    def on_text(self, text: str):
        if not text.strip():
            return self.on_error("No speech detected")
        try:  # set clipboard while our window still holds focus (Mutter needs a focused client)
            prev = inserter.snapshot()
            inserter.set_clipboard(text)
        except Exception:  # noqa: BLE001
            log.exception("clipboard failed")
            return self.on_error("Clipboard failed")
        self.state = "success"
        self.pill.set_state(SUCCESS)
        QTimer.singleShot(450, lambda: self.finish(prev))

    def finish(self, prev):
        self.pill.hide_pill()  # focus returns to the previous window
        self.state = "idle"

        def work():
            try:
                time.sleep(0.2)
                inserter.paste()
                time.sleep(0.4)
                inserter.restore(prev)
            except Exception:  # noqa: BLE001
                log.exception("paste failed")
                self.paste_failed.emit("Paste failed - text is on clipboard")
        threading.Thread(target=work, daemon=True).start()

    def on_error(self, msg: str):
        self.state, self.can_retry = "error", True
        self.pill.set_error(msg)

    def on_paste_failed(self, msg: str):
        self.state, self.can_retry = "error", False
        self.pill.set_error(msg, retryable=False)

    def dismiss(self):
        if self.state == "recording":
            self.rec.stop()
        self.meter.stop()
        self.state = "idle"
        self.pill.hide_pill()


def running_instance(cmd: str) -> bool:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(1)
    try:
        s.connect(SOCK)
        s.sendall(cmd.encode() + b"\n")
        return True
    except OSError:
        return False
    finally:
        s.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cmd", default="")
    args = ap.parse_args()
    if running_instance(args.cmd or "ping"):
        return 0
    CACHE.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=CACHE / "voxpop.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("VoxPop")
    app.setDesktopFileName("voxpop")
    ctl = Controller()

    QLocalServer.removeServer(SOCK)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(SOCK):
        log.error("cannot listen on %s", SOCK)
        return 1

    def on_conn():
        c = server.nextPendingConnection()
        def read():
            ctl.handle(bytes(c.readAll()).decode(errors="ignore").strip())
            c.disconnectFromServer()
        c.readyRead.connect(read)
    server.newConnection.connect(on_conn)

    if args.cmd:
        QTimer.singleShot(0, lambda: ctl.handle(args.cmd))
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wake = QTimer(); wake.start(500); wake.timeout.connect(lambda: None)  # let Python handle signals
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
