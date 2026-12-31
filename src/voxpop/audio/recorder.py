"""Microphone capture: 16 kHz mono int16 -> WAV bytes, with a live float32 tap."""
from __future__ import annotations

import io
import logging
import wave

import numpy as np

RATE = 16000
log = logging.getLogger("voxpop.recorder")


class Recorder:
    def __init__(self, on_chunk=None):
        self.stream = None
        self.chunks = []
        self.level = 0.0
        self.on_chunk = on_chunk

    def start(self) -> None:
        import sounddevice as sd  # lazy so the UI can start without a mic stack

        self.chunks, self.level = [], 0.0
        self.stream = sd.InputStream(
            samplerate=RATE,
            channels=1,
            dtype="int16",
            blocksize=800,
            callback=self._on_audio,
        )
        self.stream.start()

    def _on_audio(self, indata, frames, time_info, status) -> None:
        chunk = indata.copy()
        self.chunks.append(chunk)
        # 16 kHz mono float32 in [-1, 1] for TinyASR streaming.
        mono = chunk[:, 0].astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(mono ** 2)))
        self.level = min(1.0, (rms * 9.0) ** 0.75)
        cb = self.on_chunk
        if cb is not None:
            try:
                cb(mono)
            except Exception:  # noqa: BLE001
                log.exception("recorder chunk callback failed")

    def stop(self):
        """Returns (wav_bytes, duration_seconds)."""
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        self.level = 0.0
        data = np.concatenate(self.chunks) if self.chunks else np.zeros((0, 1), dtype="int16")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(data.tobytes())
        return buf.getvalue(), len(data) / RATE
