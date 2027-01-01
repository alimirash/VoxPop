"""Meeting capture workers with bounded memory and durable output.

Linux uses PipeWire/PulseAudio's Pulse-compatible command tools.  A selected
application is captured from its playback streams without moving or muting
them.  Windows supports the microphone and, when the optional ``soundcard``
package is present, system loopback.  Windows has no supported per-process
path here; the UI must offer all-system-audio instead of pretending otherwise.

These are deliberately separate from the dictation ``Recorder``.  Meeting audio
is streamed to WAV files, never accumulated as Python chunks.
"""
from __future__ import annotations

import errno
import json
import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .wav import WavWriter

log = logging.getLogger("voxpop.meeting.capture")

RATE = 48000
READ_FRAMES = 4800  # 100 ms: responsive shutdown without callback-sized overhead


class CaptureError(Exception):
    pass


def _run(args: list[str], timeout: float = 2.0) -> str:
    return subprocess.run(
        args, check=True, capture_output=True, text=True, timeout=timeout,
    ).stdout


def _linux_sources() -> list[dict]:
    if os.name == "nt" or shutil.which("pactl") is None:
        return []
    sources: list[dict] = []
    pactl = shutil.which("parecord") is not None
    if not pactl:
        return []
    try:
        default_sink = _run(["pactl", "get-default-sink"]).strip()
    except (OSError, subprocess.SubprocessError, ValueError):
        default_sink = ""
    sources.append({
        "key": "microphone:default", "kind": "microphone", "label": "Microphone",
        "backend": "parecord", "channels": 1,
        "identity": {"device": "@DEFAULT_SOURCE@"},
    })
    if default_sink:
        sources.append({
            "key": "system:default", "kind": "system", "label": "All system audio",
            "backend": "parecord", "channels": 2,
            "identity": {"device": f"{default_sink}.monitor"},
        })
    try:
        inputs = json.loads(_run(["pactl", "-f", "json", "list", "sink-inputs"]) or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        inputs = []
    for item in inputs if isinstance(inputs, list) else []:
        props = item.get("properties") or {}
        app = props.get("application.name") or "Application"
        media = props.get("media.name") or "audio"
        index = item.get("index")
        if index is None:
            continue
        sources.append({
            "key": f"application:{index}",
            "kind": "application",
            "label": f"{app} — {media}",
            "backend": "parecord",
            "channels": 2,
            "identity": {
                "monitor_stream": int(index),
                "sink": item.get("sink"),
                "application": app,
                "process_id": props.get("application.process.id"),
            },
        })
    return sources


def _windows_sources() -> list[dict]:
    sources = [{
        "key": "microphone:default", "kind": "microphone", "label": "Microphone",
        "backend": "sounddevice", "channels": 1, "identity": {},
    }]
    try:
        import soundcard as sc  # optional: only needed for Windows loopback
    except ImportError:
        return sources
    try:
        speaker = sc.default_speaker()
        if speaker is not None:
            sources.append({
                "key": "system:default", "kind": "system", "label": "All system audio",
                "backend": "soundcard", "channels": 2,
                "identity": {"device": str(speaker.name)},
            })
    except Exception:  # noqa: BLE001 - an absent audio service must not crash the UI
        log.exception("could not enumerate Windows loopback")
    return sources


def list_sources() -> list[dict]:
    """Return sources that can actually be captured right now."""
    sources = _linux_sources() if os.name != "nt" else _windows_sources()
    if not any(item.get("kind") == "microphone" for item in sources):
        # Microphone capture through PortAudio does not require pactl/PipeWire
        # tools, so its absence must not hide the only universally available
        # meeting source.
        sources.insert(0, _fallback_microphone())
    return [dict(s) for s in sources]


def _fallback_microphone() -> dict:
    return {
        "key": "microphone:default", "kind": "microphone", "label": "Microphone",
        "backend": "sounddevice", "channels": 1, "identity": {},
    }


class _Worker:
    def __init__(self, capture: "AudioCapture", source: dict, path: Path):
        self.capture = capture
        self.source = source
        self.channels = max(1, int(source.get("channels", 1)))
        self.start_ms = capture.elapsed_ms()
        self.writer = WavWriter(path, self.channels, RATE, on_rotate=self._rotated)
        self.thread: threading.Thread | None = None
        self.proc: subprocess.Popen | None = None
        self.failed = False

    def relative(self) -> str:
        return self.writer.path.relative_to(self.capture.session_path).as_posix()

    def _rotated(self, path: Path) -> None:
        self.capture._register_audio(path.relative_to(self.capture.session_path).as_posix(),
                                     self.capture.elapsed_ms(), self.source.get("kind", "source"))

    def start(self) -> None:
        self.thread = threading.Thread(target=self._run, daemon=True,
                                       name=f"meeting-capture-{self.source.get('kind')}")
        self.thread.start()

    def _command(self) -> list[str] | None:
        backend = self.source.get("backend")
        if backend != "parecord":
            return None
        identity = self.source.get("identity") or {}
        args = ["parecord", "--rate", str(RATE), "--channels", str(self.channels),
                "--format", "s16le"]
        if self.source.get("kind") == "application":
            args.append(f"--monitor-stream={int(identity['monitor_stream'])}")
        elif identity.get("device"):
            args.extend(["--device", str(identity["device"])])
        return args

    def _run(self) -> None:
        try:
            command = self._command()
            if command is not None:
                self._run_command(command)
            elif self.source.get("backend") == "soundcard":
                self._run_soundcard()
            else:
                self._run_sounddevice()
        except Exception as exc:  # noqa: BLE001 - worker must report, not kill the app
            if not self.capture.stopping.is_set():
                self.failed = True
                log.warning("audio source %s failed: %s", self.source.get("label"), exc)
                event = "disk_full" if isinstance(exc, OSError) and exc.errno in (
                    errno.ENOSPC, errno.EDQUOT) else "source_lost"
                self.capture._emit(event, source=self.source.get("key"), message=str(exc))
        finally:
            try:
                self.writer.close()
            except OSError:
                # A full disk can prevent the final header patch. Crash recovery
                # repairs the header from the file length; never hide the event.
                log.warning("could not finalise %s", self.writer.path, exc_info=True)

    def _run_command(self, command: list[str]) -> None:
        self.proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL)
        assert self.proc.stdout is not None
        while not self.capture.stopping.is_set():
            data = self.proc.stdout.read(READ_FRAMES * self.channels * 2)
            if not data:
                break
            self.writer.write(data)
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=1.0)
        if not self.capture.stopping.is_set():
            self.capture._emit("source_lost", source=self.source.get("key"),
                              message="The audio source disconnected.")

    def _run_sounddevice(self) -> None:
        import sounddevice as sd
        with sd.RawInputStream(samplerate=RATE, channels=self.channels, dtype="int16",
                               blocksize=READ_FRAMES) as stream:
            while not self.capture.stopping.is_set():
                data, _overflowed = stream.read(READ_FRAMES)
                if isinstance(data, memoryview):
                    data = data.tobytes()
                self.writer.write(bytes(data))

    def _run_soundcard(self) -> None:
        import numpy as np
        import soundcard as sc
        identity = self.source.get("identity") or {}
        device = sc.get_microphone(id=str(identity.get("device")), include_loopback=True)
        with device.recorder(samplerate=RATE, channels=self.channels) as recorder:
            while not self.capture.stopping.is_set():
                frames = recorder.record(numframes=READ_FRAMES)
                pcm = np.asarray(frames, dtype=np.float32)
                if pcm.ndim == 1:
                    pcm = pcm[:, None]
                if pcm.shape[1] != self.channels:
                    pcm = np.repeat(pcm[:, :1], self.channels, axis=1)
                pcm = np.clip(pcm, -1.0, 1.0)
                self.writer.write((pcm * 32767.0).astype("<i2").tobytes())

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
        if self.thread is not None:
            self.thread.join(timeout=2.0)
        if self.thread is not None and self.thread.is_alive() and self.proc is not None:
            self.proc.kill()
            self.thread.join(timeout=1.0)
        if self.thread is None:
            try:
                self.writer.close()
            except OSError:
                pass


class AudioCapture:
    """Owns one set of source workers for a single meeting."""

    def __init__(self, session_path: str | os.PathLike, on_event=None):
        self.session_path = Path(session_path)
        self.on_event = on_event
        self.workers: list[_Worker] = []
        self.stopping = threading.Event()
        self.started = 0.0
        self._lock = threading.Lock()

    def start(self, sources: list[dict]) -> None:
        if not sources:
            raise CaptureError("Choose at least one audio source")
        self.stopping.clear()
        self.started = time.monotonic()
        audio_dir = self.session_path / "Audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        try:
            for index, source in enumerate(sources):
                kind = source.get("kind", "source")
                safe_kind = "".join(c for c in kind if c.isalnum()) or "source"
                path = audio_dir / f"{index + 1:02d}-{safe_kind}.wav"
                worker = _Worker(self, dict(source), path)
                self.workers.append(worker)
                # Publish the manifest before the worker can report an early
                # disconnect; otherwise an EOF signal could arrive first.
                self._register_audio(path.relative_to(self.session_path), worker.start_ms,
                                     source.get("kind", "source"))
                worker.start()
        except Exception:
            # Never leave an earlier capture worker orphaned when a later source
            # cannot be opened.
            self.stop()
            raise

    def _register_audio(self, relative: Path, start_ms: int, source_kind: str) -> None:
        self._emit("audio_file", path=Path(relative).as_posix(), start_ms=int(start_ms), source=source_kind)

    def _emit(self, event: str, **data) -> None:
        if self.on_event is not None:
            try:
                self.on_event(event, data)
            except Exception:  # noqa: BLE001
                log.exception("meeting capture event handler failed")

    def elapsed_ms(self) -> int:
        if not self.started:
            return 0
        return int((time.monotonic() - self.started) * 1000)

    def stop(self) -> int:
        self.stopping.set()
        for worker in self.workers:
            worker.stop()
        self.workers.clear()
        self.started = 0.0
        return 0

    def active(self) -> bool:
        return bool(self.workers) and not self.stopping.is_set()
