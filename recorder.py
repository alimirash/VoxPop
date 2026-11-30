"""Microphone capture: 16 kHz mono int16 -> WAV bytes."""
import io
import wave

import numpy as np

RATE = 16000


class Recorder:
    def __init__(self):
        self.stream = None
        self.chunks = []
        self.level = 0.0

    def start(self) -> None:
        import sounddevice as sd  # imported lazily so the UI can still start without a mic stack
        self.chunks, self.level = [], 0.0
        self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                                     blocksize=800, callback=self._on_audio)
        self.stream.start()

    def _on_audio(self, indata, frames, time_info, status) -> None:
        self.chunks.append(indata.copy())
        rms = float(np.sqrt(np.mean((indata.astype(np.float32) / 32768.0) ** 2)))
        self.level = min(1.0, (rms * 9.0) ** 0.75)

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
