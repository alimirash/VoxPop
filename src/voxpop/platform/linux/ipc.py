"""Control-socket helpers shared by the CLI and daemon (stdlib only)."""
from __future__ import annotations

import os
import socket


def control_socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return os.path.join(runtime, "voxpop.sock")


def send_command(cmd: str, timeout: float = 1.0) -> bool:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    try:
        s.connect(control_socket_path())
        s.sendall(cmd.encode() + b"\n")
        return True
    except OSError:
        return False
    finally:
        s.close()


def running_instance(cmd: str) -> bool:
    return send_command(cmd)
