#!/usr/bin/python3
"""Tiny stdlib-only client: voxpop [toggle|settings|quit|start].
Sends the command to the running daemon, or starts the daemon if needed."""
import os
import socket
import subprocess
import sys

APP_DIR = os.path.dirname(os.path.realpath(__file__))
SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "voxpop.sock")


def send(cmd: str) -> bool:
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


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "toggle"
    if send(cmd) or cmd == "quit":
        return
    d = subprocess.DEVNULL
    subprocess.Popen(
        [os.path.join(APP_DIR, "venv", "bin", "python"), os.path.join(APP_DIR, "app.py"), "--cmd", cmd],
        stdin=d, stdout=d, stderr=d, start_new_session=True,
    )


if __name__ == "__main__":
    main()
