"""Helpers to switch IBus engines and serve live updates to ime_engine.py."""
from __future__ import annotations

import json
import logging
import os
import socket
import subprocess
import threading
from pathlib import Path

log = logging.getLogger("voxpop.ime")

ENGINE = "voxpop"
DEFAULT_ENGINE = "xkb:us::eng"


def current_engine(timeout: float = 2.0) -> str:
    try:
        r = subprocess.run(["ibus", "engine"], capture_output=True, text=True, timeout=timeout)
        if r.returncode == 0:
            return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""


def set_engine(name: str, timeout: float = 3.0) -> bool:
    try:
        r = subprocess.run(["ibus", "engine", name], capture_output=True, text=True, timeout=timeout)
        if r.returncode == 0:
            return True
        if r.stderr.strip():
            log.warning("ibus engine %s failed: %s", name, r.stderr.strip())
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("ibus engine %s failed: %s", name, e)
    return False


def engine_installed(timeout: float = 2.0) -> bool:
    try:
        r = subprocess.run(["ibus", "list-engine"], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0 and ENGINE in r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


def default_socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return os.path.join(runtime, "voxpop-ime.sock")


class ImeServer:
    """Unix-socket server; the IBus engine process connects here as a client."""

    def __init__(self, path: str | None = None, on_focus=None):
        self.path = str(path or default_socket_path())
        self.on_focus = on_focus
        self._sock: socket.socket | None = None
        self._clients: list[socket.socket] = []
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._accept_thread: threading.Thread | None = None
        self._seq = 0
        self._acks: dict[int, threading.Event] = {}
        self._connected_event = threading.Event()
        self._focused_event = threading.Event()
        self.last_error: str | None = None

    # --- lifecycle --------------------------------------------------------
    def start(self) -> None:
        p = Path(self.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            p.unlink()
        except FileNotFoundError:
            pass
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(str(p))
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
        s.listen(4)
        s.settimeout(0.5)
        self._sock = s
        self._stop.clear()
        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True,
                                               name="voxpop-ime-accept")
        self._accept_thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        with self._lock:
            clients = list(self._clients)
            self._clients.clear()
            self._connected_event.clear()
            self._focused_event.clear()
            for ev in self._acks.values():
                ev.set()
            self._acks.clear()
        for c in clients:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=1.0)
            self._accept_thread = None
        try:
            Path(self.path).unlink()
        except FileNotFoundError:
            pass

    # --- accept/read threads ---------------------------------------------
    def _accept_loop(self) -> None:
        s = self._sock
        if s is None:
            return
        while not self._stop.is_set():
            try:
                conn, _ = s.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(0.5)
            with self._lock:
                self._clients.append(conn)
            threading.Thread(target=self._reader_loop, args=(conn,), daemon=True,
                             name="voxpop-ime-client").start()

    def _reader_loop(self, conn: socket.socket) -> None:
        buf = b""
        try:
            while not self._stop.is_set():
                try:
                    data = conn.recv(65536)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line.decode("utf-8", "replace"))
                    except ValueError:
                        continue
                    if isinstance(msg, dict):
                        self._handle_message(msg)
        finally:
            with self._lock:
                try:
                    self._clients.remove(conn)
                except ValueError:
                    pass
                if not self._clients:
                    had_focus = self._focused_event.is_set()
                    self._connected_event.clear()
                    self._focused_event.clear()
                else:
                    had_focus = False
            if had_focus:
                self._notify_focus(False)
            try:
                conn.close()
            except OSError:
                pass

    def _handle_message(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "hello":
            self._connected_event.set()
        elif kind == "focus_in":
            self._connected_event.set()
            self._focused_event.set()
            self._notify_focus(True)
        elif kind == "focus_out":
            self._focused_event.clear()
            self._notify_focus(False)
        elif kind == "reset":
            # IBus sends reset when an input context resets its state (often right
            # after an engine switch). The engine still has focus; only its preedit
            # was hidden, so do not report this as focus loss.
            pass
        elif kind == "ack":
            seq = msg.get("seq")
            with self._lock:
                ev = self._acks.pop(seq, None)
            if ev is not None:
                ev.set()
        elif kind == "error":
            self.last_error = str(msg.get("message") or "engine error")
            log.warning("engine error: %s", self.last_error)

    def _notify_focus(self, focused: bool) -> None:
        cb = self.on_focus
        if cb is not None:
            try:
                cb(focused)
            except Exception:  # noqa: BLE001
                log.exception("focus callback failed")

    # --- state ------------------------------------------------------------
    def is_connected(self) -> bool:
        with self._lock:
            return bool(self._clients)

    def is_focused(self) -> bool:
        return self._connected_event.is_set() and self._focused_event.is_set()

    def expect_focus(self) -> None:
        """Clear any stale focus flag before switching to the engine."""
        self._focused_event.clear()

    def wait_connected(self, timeout: float) -> bool:
        return self._connected_event.wait(timeout)

    def wait_focused(self, timeout: float) -> bool:
        if not self._focused_event.wait(timeout):
            return False
        return self.is_connected()

    # --- sending ----------------------------------------------------------
    def send(self, msg: dict) -> bool:
        data = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            conn = self._clients[-1] if self._clients else None
        if conn is None:
            return False
        try:
            conn.sendall(data)
            return True
        except OSError:
            return False

    def _send_with_seq(self, msg: dict, wait_ack: bool, timeout: float) -> bool:
        with self._lock:
            self._seq += 1
            seq = self._seq
            ev = threading.Event() if wait_ack else None
            if ev is not None:
                self._acks[seq] = ev
        msg = dict(msg)
        msg["seq"] = seq
        sent = self.send(msg)
        if not sent:
            if ev is not None:
                with self._lock:
                    self._acks.pop(seq, None)
            return False
        if ev is not None:
            ok = ev.wait(timeout)
            with self._lock:
                self._acks.pop(seq, None)
            return ok
        return True

    def send_update(self, commit: str = "", preedit: str = "", wait_ack: bool = False,
                    timeout: float = 1.0) -> bool:
        return self._send_with_seq(
            {"type": "update", "commit": commit, "preedit": preedit},
            wait_ack, timeout)

    def send_clear(self, wait_ack: bool = False, timeout: float = 1.0) -> bool:
        return self._send_with_seq({"type": "clear"}, wait_ack, timeout)
