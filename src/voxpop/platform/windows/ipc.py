"""Local loopback IPC for the Windows CLI/daemon (stdlib client, Qt server).

The daemon listens on 127.0.0.1 with an ephemeral port and writes a random
token + port to `%LOCALAPPDATA%\\VoxPop\\control.json`. The stdlib-only CLI
reads that file and sends `token command\\n`; the server validates the token
before dispatching to the controller on the Qt main thread.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import socket
from pathlib import Path

log = logging.getLogger("voxpop.ipc")


def runtime_dir() -> Path:
    override = os.environ.get("VOXPOP_RUNTIME_DIR")
    if override:
        return Path(override)
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "VoxPop"
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
    return base / "voxpop"


def control_file() -> Path:
    return runtime_dir() / "control.json"


def read_control() -> tuple[int, str] | None:
    try:
        data = json.loads(control_file().read_text(encoding="utf-8"))
        return int(data["port"]), str(data["token"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def send_command(cmd: str, timeout: float = 1.0) -> bool:
    info = read_control()
    if info is None:
        return False
    port, token = info
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(("127.0.0.1", port))
        s.sendall(f"{token} {cmd}\n".encode("utf-8"))
        return True
    except OSError:
        return False
    finally:
        s.close()


def create_server(handler):
    """Create a loopback control server; `handler(command)` runs on the Qt loop."""
    from PySide6.QtNetwork import QHostAddress, QTcpServer

    token = secrets.token_hex(24)
    server = QTcpServer()
    if not server.listen(QHostAddress.LocalHost, 0):
        raise RuntimeError(f"cannot listen on loopback: {server.errorString()}")
    port = int(server.serverPort())
    path = control_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"port": port, "token": token}), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass

    def on_connection() -> None:
        sock = server.nextPendingConnection()
        if sock is None:
            return
        state = {"buf": bytearray(), "handled": False}

        def process() -> None:
            if state["handled"] or b"\n" not in state["buf"]:
                return
            line = bytes(state["buf"]).split(b"\n", 1)[0].decode("utf-8", "ignore").strip()
            state["handled"] = True
            sock.disconnectFromHost()
            parts = line.split(" ", 1)
            if len(parts) != 2 or not hmac.compare_digest(parts[0], token):
                return
            cmd = parts[1].strip()
            if cmd:
                try:
                    handler(cmd)
                except Exception:  # noqa: BLE001 - keep the daemon alive
                    log.exception("control command failed: %s", cmd)

        def on_ready() -> None:
            state["buf"].extend(bytes(sock.readAll()))
            process()

        def on_disconnected() -> None:
            process()
            sock.deleteLater()

        sock.readyRead.connect(on_ready)
        sock.disconnected.connect(on_disconnected)

    server.newConnection.connect(on_connection)

    class _Handle:
        def start(self) -> None:
            """Already listening; satisfies the platform.base.IPC lifecycle."""

        def stop(self) -> None:
            server.close()
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    return _Handle()
