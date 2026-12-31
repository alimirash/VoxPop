"""VoxPop daemon entry point: Qt event loop + local control channel."""
from __future__ import annotations

import argparse
import logging
import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication

from . import platform as plat
from .controller import Controller
from .core import config

ipc = plat.control_ipc()
log = logging.getLogger("voxpop")


def running_instance(cmd: str) -> bool:
    return ipc.send_command(cmd)


def main() -> int:
    ap = argparse.ArgumentParser(prog="voxpop-daemon")
    ap.add_argument("--cmd", default="")
    args = ap.parse_args()
    if running_instance(args.cmd or "ping"):
        return 0
    config.CACHE.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=config.CACHE / "voxpop.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("VoxPop")
    app.setDesktopFileName("voxpop")
    ctl = Controller()
    app.aboutToQuit.connect(ctl.shutdown)

    if plat.is_windows():
        from .platform.windows import ipc as win_ipc
        from .platform.windows.shortcut import WinHotkey, set_default_callback

        set_default_callback(ctl.ev_hotkey.emit)
        try:
            WinHotkey(callback=ctl.ev_hotkey.emit).apply(config.load()["shortcut"])
        except Exception:  # noqa: BLE001 - settings can fix a conflicting shortcut
            log.exception("could not register the global shortcut")
        handle = win_ipc.create_server(ctl.handle)
        app.aboutToQuit.connect(handle.stop)
    else:
        sock = ipc.control_socket_path()
        QLocalServer.removeServer(sock)
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.UserAccessOption)
        if not server.listen(sock):
            log.error("cannot listen on %s", sock)
            ctl.shutdown()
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
    for name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, lambda *_: app.quit())
        except (OSError, ValueError):
            pass
    wake = QTimer()
    wake.start(500)
    wake.timeout.connect(lambda: None)  # let Python handle signals
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
