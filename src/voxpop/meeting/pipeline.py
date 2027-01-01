"""Bounded-memory, disk-backed transcription pipeline for meetings.

Capture never waits for this module.  Workers tail completed WAV data, detect
speech, and transcribe one bounded utterance at a time.  If recognition is
slower than real time the files grow and transcription lags; audio is not held
in an unbounded Python queue and is never dropped to keep up.
"""
from __future__ import annotations

import hashlib
import io
import logging
import struct
import threading
import time
import wave
from collections import deque
from pathlib import Path

import numpy as np

from ..asr.cloud import TranscribeError, transcribe
from ..asr.tinyasr import TinyAsrBridge, model_for_language
from ..core.models import MODELS_DIR
from ..core.transcript import join_words
from .diarization import SpeakerClusterer

log = logging.getLogger("voxpop.meeting.transcription")

ASR_RATE = 16000
FRAME = 320                 # 20 ms at 16 kHz
PRE_ROLL_FRAMES = 15
END_SILENCE_FRAMES = 40
MAX_UTTERANCE_FRAMES = 1500   # 30 s: bounds memory even without a pause
READ_SECONDS = 0.5


class TranscriptionError(Exception):
    pass


def segment_id_for(source_path: str, start_sample: int, end_sample: int) -> str:
    digest = hashlib.sha1(f"{source_path}:{start_sample}:{end_sample}".encode()).hexdigest()[:16]
    return f"seg_{digest}"


def _wav_format(path: Path) -> tuple[int, int, int]:
    with path.open("rb") as handle:
        header = handle.read(44)
    if len(header) < 44 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
        raise TranscriptionError("Not a PCM WAV file")
    channels = struct.unpack_from("<H", header, 22)[0]
    rate = struct.unpack_from("<I", header, 24)[0]
    if channels < 1 or rate < 1:
        raise TranscriptionError("Invalid WAV format")
    return channels, rate, struct.unpack_from("<H", header, 34)[0] // 8


def _to_16k(mono: np.ndarray, rate: int) -> np.ndarray:
    if rate == ASR_RATE or mono.size == 0:
        return mono.astype(np.float32, copy=False)
    if rate % ASR_RATE == 0:
        # Exact integer decimation (48 kHz is the normal capture rate).  Average
        # each group of samples as a cheap anti-alias filter; picking every third
        # sample would fold high-frequency speech and noise into the speech band.
        factor = rate // ASR_RATE
        usable = (mono.size // factor) * factor
        if usable == 0:
            return mono[:1].astype(np.float32, copy=False)
        return mono[:usable].reshape(-1, factor).mean(axis=1).astype(np.float32)
    count = max(1, int(round(mono.size * ASR_RATE / rate)))
    source = np.linspace(0, mono.size - 1, num=mono.size, endpoint=True)
    target = np.linspace(0, mono.size - 1, num=count, endpoint=True)
    return np.interp(target, source, mono).astype(np.float32)


class _FileReader:
    """Reads one growing WAV and yields bounded speech utterances."""

    def __init__(self, path: Path, source: str, start_ms: int):
        self.path = path
        self.source = source
        self.start_ms = max(0, int(start_ms))
        self.channels, self.rate, self.width = _wav_format(path)
        self.position = 44
        self.pending = np.zeros(0, dtype=np.float32)
        self._raw_pending = np.zeros(0, dtype=np.float32)
        self.samples_seen = 0
        self.initial_byte = 44
        self.initial_samples = 0
        self.pre: deque[np.ndarray] = deque(maxlen=PRE_ROLL_FRAMES)
        self.speech: list[np.ndarray] = []
        self.speech_start_frame = 0
        self.speech_end_frame = 0
        self.silence = 0
        self.active = False
        self.noise = 0.01
        self.frame_number = 0
        self.finished = False

    def _resample(self, mono: np.ndarray) -> np.ndarray:
        if self.rate == ASR_RATE:
            return mono
        if self.rate % ASR_RATE == 0:
            # Carry incomplete decimation groups across reads so a long file
            # keeps exact sample timing and length even for small tails.
            factor = self.rate // ASR_RATE
            combined = np.concatenate((self._raw_pending, mono)) if self._raw_pending.size else mono
            usable = (combined.size // factor) * factor
            self._raw_pending = combined[usable:].copy()
            if usable <= 0:
                return np.zeros(0, dtype=np.float32)
            return combined[:usable].reshape(-1, factor).mean(axis=1).astype(np.float32)
        # Rare non-integer source rates use linear interpolation.  Capture
        # itself always writes 48 kHz, so this path never runs for meetings.
        resampled = _to_16k(mono, self.rate)
        return resampled

    def read_available(self, finishing: bool) -> list[tuple[int, int, np.ndarray]]:
        """Read newly appended complete frames.  Never reads the whole file."""
        utterances: list[tuple[int, int, np.ndarray]] = []
        size = self.path.stat().st_size
        block = self.channels * self.width
        available = max(0, (size - self.position) // block)
        # Bound work per turn so a very lagging source cannot starve other sources.
        wanted_frames = int(self.rate * READ_SECONDS)
        available = min(available, wanted_frames)
        if available <= 0:
            if finishing:
                utterances.extend(self._finish(finishing))
            return utterances
        samples = available * self.channels
        with self.path.open("rb") as handle:
            handle.seek(self.position)
            raw = handle.read(samples * self.width)
        usable = len(raw) - (len(raw) % block)
        self.position += usable
        if usable <= 0:
            if finishing and not self.has_unread():
                utterances.extend(self._finish(True))
            return utterances
        if self.width == 2:
            pcm = np.frombuffer(raw[:usable], dtype="<i2").astype(np.float32) / 32768.0
        elif self.width == 1:
            pcm = (np.frombuffer(raw[:usable], dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        else:
            # 24-bit conversion: keep the top 16 bits rather than loading a
            # Python object per sample.
            b = np.frombuffer(raw[:usable], dtype=np.uint8).reshape(-1, 3)
            pcm = (b[:, 1].astype(np.int32) | (b[:, 2].astype(np.int32) << 8)).astype(np.float32)
            pcm = (pcm - 32768.0) / 32768.0
        pcm = pcm.reshape(-1, self.channels).mean(axis=1)
        self.samples_seen += pcm.size
        mono = self._resample(pcm)
        if self.pending.size and mono.size:
            mono = np.concatenate((self.pending, mono))
        elif not mono.size:
            if finishing and not self.has_unread():
                utterances.extend(self._finish(True))
            return utterances
        count = mono.size // FRAME
        if count:
            frames = mono[:count * FRAME].reshape(count, FRAME)
            for frame in frames:
                utterances.extend(self._feed(frame))
            self.pending = mono[count * FRAME:].copy()
        else:
            self.pending = mono.copy()
        # Only flush the open utterance once the file truly has no unread
        # complete frames.  Flushing after each read would split a backlogged
        # file into artificial 0.5 second segments.
        if finishing and not self.has_unread():
            utterances.extend(self._finish(True))
        return utterances

    def has_unread(self) -> bool:
        if self.finished:
            return False
        try:
            size = self.path.stat().st_size
        except OSError:
            return False
        block = self.channels * self.width
        return size - self.position >= block

    def _emit(self) -> tuple[int, int, np.ndarray] | None:
        if not self.speech:
            return None
        data = np.concatenate(self.speech).astype(np.float32)
        end_frame = max(self.speech_end_frame, self.speech_start_frame + 1)
        start_ms = self.start_ms + int(self.speech_start_frame * 20)
        end_ms = self.start_ms + int(end_frame * 20)
        self.speech = []
        self.active = False
        self.silence = 0
        return start_ms, end_ms, data

    def _feed(self, frame: np.ndarray) -> list[tuple[int, int, np.ndarray]]:
        out = []
        rms = float(np.sqrt(np.mean(frame * frame)))
        threshold = max(0.012, self.noise * 3.0)
        speech = rms >= threshold
        if not speech and not self.active:
            self.noise = self.noise * 0.995 + rms * 0.005
        if speech:
            if not self.active:
                self.active = True
                self.speech_start_frame = max(0, self.frame_number - len(self.pre))
                self.speech = [f.copy() for f in self.pre]
                self.silence = 0
            self.speech.append(frame.copy())
            self.speech_end_frame = self.frame_number + 1
            self.silence = 0
            if len(self.speech) >= MAX_UTTERANCE_FRAMES:
                item = self._emit()
                if item:
                    out.append(item)
                # The forced split consumed this frame.  Start the continuation
                # with the next frame so no boundary word is transcribed twice.
                self.pre.clear()
                self.frame_number += 1
                return out
        elif self.active:
            self.speech.append(frame.copy())
            self.silence += 1
            if self.silence >= END_SILENCE_FRAMES:
                item = self._emit()
                if item:
                    out.append(item)
        self.pre.append(frame.copy())
        self.frame_number += 1
        return out

    def _finish(self, finishing: bool) -> list[tuple[int, int, np.ndarray]]:
        if not finishing:
            return []
        self.finished = True
        if not self.active:
            return []
        item = self._emit()
        return [item] if item else []


class LocalBackend:
    """One TinyASR bridge, reused utterance by utterance to keep memory low."""

    def __init__(self, language: str):
        self.language = language
        self.bridge: TinyAsrBridge | None = None
        self._events: list = []
        self._finish_events: list = []
        self._error = ""
        self._lock = threading.Lock()

    def open(self) -> None:
        model = model_for_language(self.language, MODELS_DIR)
        if not Path(model).is_file():
            raise TranscriptionError(f"TinyASR model for '{self.language}' is not installed")
        vad = str(Path(MODELS_DIR) / "silero_vad.onnx")
        if not Path(vad).is_file():
            raise TranscriptionError("TinyASR VAD model is not installed")
        self.bridge = TinyAsrBridge(
            _bridge_path(), on_events=self._on_events,
            on_finish_events=self._on_finish, on_error=self._on_error,
        )
        info = self.bridge.preload(model, vad, timeout=20.0)
        langs = [str(x).lower() for x in (info.get("langs") or [])]
        if langs and self.language not in langs:
            raise TranscriptionError(f"TinyASR does not support language '{self.language}'")

    def _on_events(self, events) -> None:
        with self._lock:
            self._events.extend(events or [])

    def _on_finish(self, events) -> None:
        with self._lock:
            self._finish_events.extend(events or [])

    def _on_error(self, message: str) -> None:
        self._error = message or "TinyASR error"

    def transcribe(self, samples: np.ndarray) -> str:
        if self.bridge is None:
            self.open()
        assert self.bridge is not None
        with self._lock:
            self._events, self._finish_events = [], []
        self._error = ""
        self.bridge.start_session(self.language)
        for offset in range(0, samples.size, 16000):
            self.bridge.push_audio(samples[offset:offset + 16000])
        self.bridge.finish_session()
        if not self.bridge.wait_done(timeout=max(30.0, samples.size / ASR_RATE + 20.0)):
            self.close()
            raise TranscriptionError("TinyASR did not finish in time")
        if self._error:
            message = self._error
            self.close()
            raise TranscriptionError(message)
        with self._lock:
            events = list(self._events) + list(self._finish_events)
        words: list[str] = []
        partial: list[str] = []
        for event in events:
            if not isinstance(event, dict):
                continue
            if event.get("type") == "commit":
                for word in event.get("words") or []:
                    text = word.get("text", "") if isinstance(word, dict) else str(word)
                    if text.strip():
                        words.append(text.strip())
            elif event.get("type") == "partial":
                partial = []
                for word in (event.get("open") or []) + (event.get("tail") or []):
                    text = word.get("text", "") if isinstance(word, dict) else str(word)
                    if text.strip():
                        partial.append(text.strip())
        return join_words(words or partial)

    def close(self) -> None:
        if self.bridge is not None:
            self.bridge.close()
            self.bridge = None


def _bridge_path() -> Path:
    from ..core import config
    return config.BRIDGE


class CloudBackend:
    def __init__(self, language: str, url: str | None = None, model: str | None = None):
        self.language = language
        from ..core import config as core_config
        # Meeting transcription deliberately reuses Dictation's cloud
        # endpoint/model/key rather than maintaining a second provider config.
        self.url = url or str(core_config.load().get("api_url", "") or "")
        self.model = model

    def open(self) -> None:
        if not self.url:
            raise TranscriptionError("Cloud transcription URL is not configured")

    def transcribe(self, samples: np.ndarray) -> str:
        if not self.url:
            raise TranscriptionError("Cloud transcription URL is not configured")
        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(ASR_RATE)
            handle.writeframes(pcm.tobytes())
        try:
            return transcribe(buf.getvalue(), self.url, language=self.language,
                              model=self.model, timeout=120)
        except TranscribeError as exc:
            raise TranscriptionError(str(exc)) from exc

    def close(self) -> None:
        return None


class MeetingTranscriber(threading.Thread):
    """Tails session audio files and emits stable, timestamped raw segments."""

    def __init__(self, session_path: Path, language: str, backend: str,
                 sources: list[dict], known_ids: set[str], on_segment, on_error,
                 cloud_url: str | None = None, cloud_model: str | None = None,
                 on_done=None):
        super().__init__(daemon=True, name="meeting-transcriber")
        self.session_path = Path(session_path)
        self.language = language
        self.backend_name = backend
        self.sources = list(sources)
        self.known_ids = set(known_ids)
        self.on_segment = on_segment
        self.on_error = on_error
        self.cloud_url = cloud_url
        self.cloud_model = cloud_model
        self.on_done = on_done
        self.finish_requested = threading.Event()
        self.stop_requested = threading.Event()
        self.done = threading.Event()
        self.failed = threading.Event()
        self._lock = threading.Lock()
        self._readers: dict[str, _FileReader] = {}
        self.clusterer = SpeakerClusterer()

    def add_source(self, item: dict) -> None:
        with self._lock:
            self.sources.append(dict(item))

    def request_finish(self) -> None:
        self.finish_requested.set()

    def request_stop(self) -> None:
        self.stop_requested.set()
        self.finish_requested.set()

    def run(self) -> None:
        backend = None
        try:
            backend = (LocalBackend(self.language) if self.backend_name == "tinyasr"
                       else CloudBackend(self.language, self.cloud_url, self.cloud_model))
            backend.open()
            while not self.stop_requested.is_set():
                finished = self.finish_requested.is_set()
                todo, pending = self._scan(backend, finished)
                if todo:
                    for key, path, item in todo:
                        if self.stop_requested.is_set():
                            break
                        self._transcribe_one(backend, key, path, item)
                    continue
                if finished:
                    if not pending:
                        break
                    continue
                time.sleep(0.15)
        except Exception as exc:  # noqa: BLE001 - preserve the session and report
            if not self.stop_requested.is_set():
                log.exception("meeting transcription failed")
                self.failed.set()
                try:
                    self.on_error(str(exc) or "Transcription failed")
                except Exception:  # noqa: BLE001
                    log.exception("transcription error callback failed")
        finally:
            if backend is not None:
                backend.close()
            if not self.stop_requested.is_set() and self.on_done is not None:
                try:
                    self.on_done()
                except Exception:  # noqa: BLE001
                    log.exception("transcription done callback failed")
            self.done.set()

    def _scan(self, backend, finished: bool) -> tuple[list[tuple[str, Path, dict]], bool]:
        """Read one bounded increment per source and report unread work."""
        todo: list[tuple[str, Path, dict]] = []
        pending = False
        with self._lock:
            sources = [dict(s) for s in self.sources]
        for source in sources:
            path = self.session_path / source["path"]
            if not path.is_file():
                continue
            key = source["path"]
            reader = self._readers.get(key)
            if reader is None:
                try:
                    reader = _FileReader(path, source.get("source", "microphone"),
                                         source.get("start_ms", 0))
                except (OSError, ValueError, TranscriptionError) as exc:
                    log.warning("cannot read audio file %s: %s", path, exc)
                    continue
                self._readers[key] = reader
            try:
                utterances = reader.read_available(finished)
            except OSError as exc:
                log.warning("audio read failed: %s", exc)
                continue
            if finished and not reader.finished:
                pending = True
            for start_ms, end_ms, samples in utterances:
                todo.append((key, path, {
                    "source": reader.source,
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                    "samples": samples,
                    "file_start_sample": reader.initial_samples +
                    int(ASR_RATE * max(0, start_ms - reader.start_ms) / 1000),
                }))
        return todo, pending

    def _transcribe_one(self, backend, key: str, path: Path, item: dict) -> None:
        start, end = item["start_ms"], item["end_ms"]
        segment_id = segment_id_for(key, item["file_start_sample"], item["file_start_sample"] + item["samples"].size)
        if segment_id in self.known_ids:
            # Replay the same feature stream on retry so later cluster numbers
            # line up with the cluster-to-speaker map saved in the session.
            self.clusterer.assign(item["samples"])
            return
        try:
            text = backend.transcribe(item["samples"]).strip()
        except Exception as exc:  # noqa: BLE001
            if self.stop_requested.is_set():
                return
            raise TranscriptionError(str(exc) or "Transcription failed") from exc
        if self.stop_requested.is_set() or not text:
            return
        self.known_ids.add(segment_id)
        cluster = self.clusterer.assign(item["samples"])
        self.on_segment({
            "id": segment_id,
            "source": item["source"],
            "audio_file": key,
            "start_ms": max(0, int(start)),
            "end_ms": max(int(start) + 1, int(end)),
            "text": text,
            "cluster": cluster,
        })
