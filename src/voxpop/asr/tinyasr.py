"""TinyASR bridge client: spawns and talks to the long-lived C bridge process."""
from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
import threading
from pathlib import Path

from ..core.models import LANG_MODELS

log = logging.getLogger("voxpop.tinyasr")


class TinyAsrError(Exception):
    pass


def model_for_language(lang: str, models_dir: str | os.PathLike | None = None) -> str:
    """Return the .tzf model file name/path able to recognize `lang`."""
    lang = (lang or "fa").split("-")[0].strip().lower() or "fa"
    name = LANG_MODELS.get(lang)
    if name is None:
        # Fall back to a model literally named after the language if present.
        name = f"{lang}.tzf"
    if models_dir is not None:
        return str(Path(models_dir) / name)
    return name


class TinyAsrBridge:
    """Spawns and talks to the long-lived C TinyASR bridge process."""

    def __init__(self, binary: str | os.PathLike, on_events=None, on_error=None, on_done=None,
                 on_finish_events=None):
        self.binary = str(binary)
        self.on_events = on_events
        self.on_error = on_error
        self.on_done = on_done
        self.on_finish_events = on_finish_events or on_events
        self.proc: subprocess.Popen | None = None
        self._write_lock = threading.Lock()
        self._preload_event = threading.Event()
        self._preload_error: str | None = None
        self._done_event = threading.Event()
        self._info: dict | None = None
        self._loaded: tuple[str, str] | None = None
        self._alive = False
        self._closing = False
        self._pending_load: tuple[str, str] | None = None
        self._stderr_thread: threading.Thread | None = None
        self._stdout_thread: threading.Thread | None = None

    # --- process lifecycle ------------------------------------------------
    def _alive_check(self) -> bool:
        return self.proc is not None and self.proc.poll() is None and self._alive

    def _spawn(self) -> None:
        if not Path(self.binary).exists():
            raise TinyAsrError(f"TinyASR bridge not found: {self.binary}")
        self._preload_event.clear()
        self._preload_error = None
        self._done_event.clear()
        self._loaded = None
        self._closing = False
        try:
            self.proc = subprocess.Popen(
                [self.binary],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
        except OSError as e:
            raise TinyAsrError(f"Cannot start TinyASR bridge: {e}") from e
        self._alive = True
        self._stdout_thread = threading.Thread(target=self._reader_loop, daemon=True,
                                               name="tinyasr-bridge-out")
        self._stdout_thread.start()
        self._stderr_thread = threading.Thread(target=self._stderr_loop, daemon=True,
                                               name="tinyasr-bridge-err")
        self._stderr_thread.start()

    def _send(self, line: str) -> None:
        if not self._alive_check() or self.proc.stdin is None:
            raise TinyAsrError("TinyASR bridge is not running")
        data = (line + "\n").encode("utf-8")
        with self._write_lock:
            try:
                self.proc.stdin.write(data)
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError) as e:
                raise TinyAsrError("TinyASR bridge stopped") from e

    def _stderr_loop(self) -> None:
        proc = self.proc
        if proc is None or proc.stderr is None:
            return
        try:
            for raw in iter(proc.stderr.readline, b""):
                line = raw.decode("utf-8", "replace").rstrip()
                if line:
                    log.warning("bridge stderr: %s", line)
        except (OSError, ValueError):
            pass

    def _reader_loop(self) -> None:
        proc = self.proc
        if proc is None or proc.stdout is None:
            return
        try:
            for raw in iter(proc.stdout.readline, b""):
                try:
                    msg = json.loads(raw.decode("utf-8", "replace"))
                except ValueError:
                    log.warning("bridge: bad line: %r", raw[:200])
                    continue
                if not isinstance(msg, dict):
                    continue
                kind = msg.get("type")
                if kind == "ready":
                    self._info = msg
                    self._loaded = self._pending_load
                    self._preload_event.set()
                elif kind == "events":
                    if self.on_events is not None:
                        try:
                            self.on_events(msg.get("events") or [])
                        except Exception:  # noqa: BLE001
                            log.exception("on_events callback failed")
                elif kind == "finish_events":
                    if self.on_finish_events is not None:
                        try:
                            self.on_finish_events(msg.get("events") or [])
                        except Exception:  # noqa: BLE001
                            log.exception("on_finish_events callback failed")
                elif kind == "done":
                    self._done_event.set()
                    if self.on_done is not None:
                        try:
                            self.on_done()
                        except Exception:  # noqa: BLE001
                            log.exception("on_done callback failed")
                elif kind == "error":
                    message = str(msg.get("message") or "TinyASR error")
                    self._preload_error = message
                    self._preload_event.set()
                    if self.on_error is not None:
                        try:
                            self.on_error(message)
                        except Exception:  # noqa: BLE001
                            log.exception("on_error callback failed")
                # ignore pong/unknown
        except (OSError, ValueError):
            pass
        finally:
            self._alive = False
            self._preload_event.set()
            self._done_event.set()
            if self.proc is proc and proc is not None:
                # Only report an unexpected exit; normal QUIT sets _closing.
                if not getattr(self, "_closing", False):
                    message = "TinyASR bridge stopped"
                    self._preload_error = message
                    if self.on_error is not None:
                        try:
                            self.on_error(message)
                        except Exception:  # noqa: BLE001
                            log.exception("on_error callback failed")

    # --- commands ---------------------------------------------------------
    @property
    def loaded(self) -> tuple[str, str] | None:
        if not self._alive_check():
            return None
        return self._loaded

    @property
    def info(self) -> dict | None:
        return self._info

    def preload(self, asr_path: str, vad_path: str, timeout: float = 15.0) -> dict:
        """Load (or reload) models. Blocks until the bridge reports ready."""
        if not self._alive_check() or self._loaded != (asr_path, vad_path):
            self.close()
            self._spawn()
            self._pending_load = (asr_path, vad_path)
            self._preload_event.clear()
            self._preload_error = None
            try:
                self._send(f"PRELOAD\t{asr_path}\t{vad_path}")
            except TinyAsrError:
                raise
        else:
            return self._info or {}
        if not self._preload_event.wait(timeout):
            raise TinyAsrError("TinyASR model load timed out")
        if self._preload_error:
            raise TinyAsrError(self._preload_error)
        if not self._alive_check() or self._loaded != (asr_path, vad_path):
            raise TinyAsrError("TinyASR model failed to load")
        return self._info or {}

    def start_session(self, lang: str) -> None:
        self._done_event.clear()
        self._send(f"START\t{lang}")

    def push_audio(self, samples) -> None:
        """Send mono float32 16 kHz samples (numpy array or sequence)."""
        import numpy as np  # lazy so text-unit tests need no numpy

        arr = np.asarray(samples, dtype="<f4").reshape(-1)
        if arr.size == 0:
            return
        b64 = base64.b64encode(arr.tobytes()).decode("ascii")
        self._send("AUDIO\t" + b64)

    def finish_session(self) -> None:
        self._done_event.clear()
        self._send("FINISH")

    def wait_done(self, timeout: float = 30.0) -> bool:
        return self._done_event.wait(timeout)

    def close(self) -> None:
        proc = self.proc
        self._closing = True
        self._alive = False
        if proc is not None:
            try:
                if proc.poll() is None and proc.stdin is not None:
                    proc.stdin.write(b"QUIT\n")
                    proc.stdin.flush()
            except (OSError, ValueError):
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
        self.proc = None
        self._loaded = None
