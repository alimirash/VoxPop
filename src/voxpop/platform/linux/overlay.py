"""Serves status updates to the non-focusable GNOME Shell overlay extension."""
from __future__ import annotations

import json
import logging
import os
import socket
import threading
from pathlib import Path

log = logging.getLogger("voxpop.overlay")


def default_socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return os.path.join(runtime, "voxpop-overlay.sock")


class OverlayServer:
    """Unix-socket server that broadcasts JSON lines to connected overlays."""

    def __init__(self, path: str | None = None):
        self.path = str(path or default_socket_path())
        self._sock: socket.socket | None = None
        self._clients: list[socket.socket] = []
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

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
        self._thread = threading.Thread(target=self._accept_loop, daemon=True,
                                        name="voxpop-overlay-accept")
        self._thread.start()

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
        for c in clients:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        try:
            Path(self.path).unlink()
        except FileNotFoundError:
            pass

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
            # Drain anything the client sends (the overlay currently sends nothing)
            # so a dead peer is noticed and removed.
            threading.Thread(target=self._watch_client, args=(conn,), daemon=True,
                             name="voxpop-overlay-client").start()

    def _watch_client(self, conn: socket.socket) -> None:
        try:
            while not self._stop.is_set():
                try:
                    data = conn.recv(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not data:
                    break
        finally:
            with self._lock:
                try:
                    self._clients.remove(conn)
                except ValueError:
                    pass
            try:
                conn.close()
            except OSError:
                pass

    def send(self, msg: dict) -> bool:
        """Broadcast one JSON message; returns True if at least one client got it."""
        data = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        delivered = False
        with self._lock:
            clients = list(self._clients)
        dead: list[socket.socket] = []
        for c in clients:
            try:
                c.sendall(data)
                delivered = True
            except OSError:
                dead.append(c)
        if dead:
            with self._lock:
                for c in dead:
                    try:
                        self._clients.remove(c)
                    except ValueError:
                        pass
            for c in dead:
                try:
                    c.close()
                except OSError:
                    pass
        return delivered

    # --- convenience helpers ---------------------------------------------
    def show(self, state: str = "recording", message: str = "") -> None:
        self.send({"type": "show", "state": state, "message": message})

    def set_state(self, state: str, message: str = "") -> None:
        self.send({"type": "state", "state": state, "message": message})

    def set_level(self, level: float) -> None:
        self.send({"type": "level", "level": max(0.0, min(1.0, float(level)))})

    def set_offset(self, offset: int) -> None:
        value = max(0, min(240, int(offset)))
        self.send({"type": "offset", "offset": value})

    def error(self, message: str) -> None:
        self.send({"type": "error", "message": message})

    def hide(self) -> None:
        self.send({"type": "hide"})
