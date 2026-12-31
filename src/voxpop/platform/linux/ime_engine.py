#!/usr/bin/python3
"""IBus engine that displays live VoxPop preedit and commits finalized text."""
from __future__ import annotations

import json
import os
import socket
import sys
import time
import traceback
from pathlib import Path

import gi

gi.require_version("IBus", "1.0")
from gi.repository import GLib, IBus  # noqa: E402

ENGINE_NAME = "voxpop"
COMPONENT_NAME = "org.freedesktop.IBus.VoxPop"


def _socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return os.path.join(runtime, "voxpop-ime.sock")


def _log_path() -> Path:
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "voxpop"
    return cache / "ime.log"


def log(msg: str) -> None:
    try:
        p = _log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def apply_update(applier, msg: dict) -> None:
    """Apply one daemon update to an applier (pure logic, unit-testable)."""
    commit = msg.get("commit") or ""
    preedit = msg.get("preedit") or ""
    if commit:
        applier.hide_preedit()
        applier.commit_text(commit)
    if preedit:
        applier.show_preedit(preedit)
    elif not commit:
        applier.hide_preedit()


class IBusTextApplier:
    """Adapter from apply_update() to IBus.Engine text methods."""

    def __init__(self, engine):
        self.engine = engine

    def hide_preedit(self) -> None:
        self.engine.hide_preedit_text()

    def commit_text(self, text: str) -> None:
        self.engine.commit_text(IBus.Text.new_from_string(text))

    def show_preedit(self, text: str) -> None:
        t = IBus.Text.new_from_string(text)
        # Cursor at the end of the tentative text.
        self.engine.update_preedit_text(t, len(text), True)


class EngineLink:
    """Connection from the IBus engine to the VoxPop daemon socket."""

    def __init__(self, engine, path: str):
        self.engine = engine
        self.path = path
        self.sock: socket.socket | None = None
        self.buf = b""
        self._watch_id = 0
        self._retry_id = 0
        self._closed = False

    def start(self) -> None:
        self._try_connect()

    def ensure(self) -> None:
        """Reconnect if the daemon was restarted while the engine stayed alive."""
        if not self._closed and self.sock is None and not self._retry_id:
            self._try_connect()

    def send(self, obj: dict) -> bool:
        s = self.sock
        if s is None:
            return False
        try:
            s.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            return True
        except OSError:
            self._disconnect()
            return False

    def _schedule_retry(self) -> None:
        if not self._closed and not self._retry_id:
            self._retry_id = GLib.timeout_add(150, self._try_connect)

    def _try_connect(self):
        self._retry_id = 0
        if self._closed:
            return False
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(self.path)
            s.setblocking(False)
        except OSError:
            try:
                s.close()
            except OSError:
                pass
            self._schedule_retry()
            return False
        self.sock = s
        self.buf = b""
        self._watch_id = GLib.io_add_watch(
            s.fileno(),
            GLib.PRIORITY_DEFAULT,
            GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR,
            self._on_readable,
        )
        self.send({"type": "hello", "pid": os.getpid(), "engine": ENGINE_NAME})
        log("connected to daemon socket")
        return False

    def _disconnect(self) -> None:
        if self._watch_id:
            try:
                GLib.source_remove(self._watch_id)
            except Exception:  # noqa: BLE001
                pass
            self._watch_id = 0
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        self.buf = b""
        log("disconnected from daemon socket")
        self._schedule_retry()

    def _on_readable(self, fd, condition):
        s = self.sock
        if s is None:
            return False
        try:
            data = s.recv(65536)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            self._disconnect()
            return False
        self.buf += data
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            if not line.strip():
                continue
            try:
                msg = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                log(f"bad message: {line[:200]!r}")
                continue
            self._handle(msg)
        return True

    def _handle(self, msg: dict) -> None:
        if not isinstance(msg, dict):
            return
        kind = msg.get("type")
        if kind == "update":
            try:
                apply_update(self.engine.applier(), msg)
            except Exception:  # noqa: BLE001
                log("update failed: " + traceback.format_exc())
            seq = msg.get("seq")
            if seq is not None:
                self.send({"type": "ack", "seq": seq})
        elif kind == "clear":
            try:
                self.engine.applier().hide_preedit()
            except Exception:  # noqa: BLE001
                log("clear failed: " + traceback.format_exc())
            seq = msg.get("seq")
            if seq is not None:
                self.send({"type": "ack", "seq": seq})
        elif kind == "ping":
            self.send({"type": "pong"})

    def close(self) -> None:
        self._closed = True
        if self._retry_id:
            try:
                GLib.source_remove(self._retry_id)
            except Exception:  # noqa: BLE001
                pass
            self._retry_id = 0
        if self._watch_id:
            try:
                GLib.source_remove(self._watch_id)
            except Exception:  # noqa: BLE001
                pass
            self._watch_id = 0
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


class Engine(IBus.Engine):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._applier = IBusTextApplier(self)
        self._link = EngineLink(self, _socket_path())
        self._link.start()
        log("engine initialized")

    def applier(self) -> IBusTextApplier:
        return self._applier

    def do_enable(self):
        log("enable")
        self._link.ensure()

    def do_focus_in(self):
        log("focus_in")
        self._link.ensure()
        self._link.send({"type": "focus_in"})

    def do_focus_out(self):
        log("focus_out")
        try:
            self._applier.hide_preedit()
        except Exception:  # noqa: BLE001
            pass
        self._link.send({"type": "focus_out"})

    def do_reset(self):
        log("reset")
        try:
            self._applier.hide_preedit()
        except Exception:  # noqa: BLE001
            pass
        self._link.send({"type": "reset"})

    def do_disable(self):
        log("disable")
        try:
            self._applier.hide_preedit()
        except Exception:  # noqa: BLE001
            pass
        self._link.send({"type": "focus_out"})


def main() -> int:
    log("engine process starting")
    loop = GLib.MainLoop()
    bus = IBus.Bus()
    if not bus.is_connected():
        log("ibus bus is not connected")
        return 1

    def on_disconnected(*_args):
        log("ibus bus disconnected")
        loop.quit()

    bus.connect("disconnected", on_disconnected)
    conn = bus.get_connection()
    factory = IBus.Factory.new(conn)
    factory.add_engine(ENGINE_NAME, Engine.__gtype__)
    bus.request_name(COMPONENT_NAME, 0)
    log("engine registered")
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
