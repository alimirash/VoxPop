"""Tiny stdlib-only client: voxpop [toggle|settings|meetings|quit|start].

Sends the command to the running daemon, or starts the daemon if needed.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import platform as plat
from .core import config

ipc = plat.control_ipc()


def _daemon_command(cmd: str) -> tuple[list[str], dict]:
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        return [sys.executable, "--cmd", cmd], env
    app_dir = config.APP_DIR
    if os.name == "nt":
        venv_python = app_dir / "venv" / "Scripts" / "python.exe"
    else:
        venv_python = app_dir / "venv" / "bin" / "python"
    python = str(venv_python) if venv_python.exists() else sys.executable
    src_dir = str(Path(__file__).resolve().parents[1])
    old = env.get("PYTHONPATH")
    env["PYTHONPATH"] = src_dir + (os.pathsep + old if old else "")
    return [python, "-m", "voxpop.daemon", "--cmd", cmd], env


def _spawn(command: list[str], env: dict) -> None:
    kwargs = dict(
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(command, **kwargs)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args[0] if args else "toggle"
    if ipc.send_command(cmd) or cmd == "quit":
        return
    command, env = _daemon_command(cmd)
    _spawn(command, env)


if __name__ == "__main__":
    main()
