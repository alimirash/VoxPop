"""Conservative, acoustic duplicate detection between capture sources.

Playback from system/application audio can leak into the microphone.  Text
alone is not enough: two people can legitimately say the same words at the
same time.  A microphone segment is marked duplicate only when its wording is
contained in the system segment *and* the actual waveforms match closely after
a small latency search.  Local speech mixed over the leak leaves a large
residual, so it is retained.  Nothing is deleted; the raw transcript and both
source recordings remain intact.
"""
from __future__ import annotations

import re
import wave
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

ANALYSIS_RATE = 12000
MAX_ANALYSIS_SECONDS = 2.0
MAX_LAG_SECONDS = 0.25
CORRELATION_THRESHOLD = 0.72
RESIDUAL_THRESHOLD = 0.40
TEXT_THRESHOLD = 0.82


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", (text or "").casefold(), flags=re.UNICODE)


def _same_wording(mic: str, other: str) -> bool:
    left, right = _words(mic), _words(other)
    if not left or not right:
        return False
    if len(left) > len(right):
        return False
    counts: dict[str, int] = {}
    for token in right:
        counts[token] = counts.get(token, 0) + 1
    for token in left:
        if counts.get(token, 0) <= 0:
            return False
        counts[token] -= 1
    if len(left) == len(right):
        return SequenceMatcher(None, left, right).ratio() >= TEXT_THRESHOLD
    return len(left) >= max(2, int(len(right) * 0.6))


def _read_window(path: Path, start_ms: int, end_ms: int) -> np.ndarray | None:
    try:
        with wave.open(str(path), "rb") as wav:
            rate = wav.getframerate()
            channels = wav.getnchannels()
            width = wav.getsampwidth()
            if width not in (2, 3) or channels < 1 or rate < 1:
                return None
            frames = min(int((end_ms - start_ms) * rate / 1000),
                         int(MAX_ANALYSIS_SECONDS * rate))
            if frames <= 80:
                return None
            wav.setpos(max(0, int(start_ms * rate / 1000)))
            raw = wav.readframes(frames)
    except (OSError, wave.Error, EOFError):
        return None
    if not raw:
        return None
    if width == 2:
        data = np.frombuffer(raw[: len(raw) - len(raw) % 2], dtype="<i2").astype(np.float32) / 32768.0
    else:
        raw = raw[: len(raw) - len(raw) % 3]
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        value = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        value[value >= 0x800000] -= 0x1000000
        data = value.astype(np.float32) / 8388608.0
    data = data.reshape(-1, channels).mean(axis=1)
    if rate != ANALYSIS_RATE:
        if rate % ANALYSIS_RATE == 0:
            # 48 kHz capture decimates exactly by 4 to 12 kHz.  Using the same
            # linear-phase boxcar and decimation phase for both recordings
            # preserves sample alignment while bounding the analysis buffer.
            factor = rate // ANALYSIS_RATE
            if factor > 1:
                data = np.convolve(data, np.ones(factor, dtype=np.float32) / factor, mode="same")
            data = np.ascontiguousarray(data[::factor])
        else:
            # Band-limited resampling for uncommon or mismatched rates.
            count = max(1, int(round(data.size * ANALYSIS_RATE / rate)))
            spectrum = np.fft.rfft(data)
            band = min(spectrum.size, count // 2 + 1)
            data = np.fft.irfft(spectrum[:band], n=count).astype(np.float32) * (count / data.size)
    return data


def _acoustic_echo(mic: np.ndarray, other: np.ndarray) -> bool:
    mic = np.asarray(mic, dtype=np.float32)
    other = np.asarray(other, dtype=np.float32)
    count = min(mic.size, other.size)
    if count < 400:
        return False
    mic, other = mic[:count], other[:count]
    mic = mic - float(np.mean(mic))
    other = other - float(np.mean(other))
    mic_norm = float(np.sqrt(np.dot(mic, mic)))
    other_norm = float(np.sqrt(np.dot(other, other)))
    if mic_norm < 1e-5 or other_norm < 1e-5:
        return False
    # Zero-padded FFT cross-correlation avoids allocating O(n*lag) arrays.
    size = 1
    while size < count * 2:
        size *= 2
    cross = np.fft.irfft(np.fft.rfft(mic, size) * np.conj(np.fft.rfft(other, size)), size)
    max_lag = min(int(MAX_LAG_SECONDS * ANALYSIS_RATE), count // 3)
    lags = np.concatenate((np.arange(0, max_lag + 1), np.arange(-max_lag, 0)))
    values = np.concatenate((cross[:max_lag + 1], cross[-max_lag:]))
    if values.size == 0:
        return False
    index = int(np.argmax(values))
    lag = int(lags[index])
    correlation = float(values[index]) / (mic_norm * other_norm)
    if correlation < CORRELATION_THRESHOLD:
        return False
    # Compare local speech against a scaled playback reference at that lag.
    if lag >= 0:
        m, s = mic[lag:], other[:count - lag]
    else:
        m, s = mic[:count + lag], other[-lag:]
    denominator = float(np.dot(s, s))
    if denominator < 1e-8:
        return False
    scale = float(np.dot(m, s)) / denominator
    if scale <= 0:
        return False
    residual = m - scale * s
    residual_ratio = float(np.sqrt(np.dot(residual, residual)) / max(1e-8, np.sqrt(np.dot(m, m))))
    return residual_ratio <= RESIDUAL_THRESHOLD


def find_echo_segment_ids(session: dict, session_path: str | Path) -> set[str]:
    """Return microphone segment ids that are acoustically contained echoes."""
    base = Path(session_path)
    starts = {
        item.get("path"): int(item.get("start_ms", 0))
        for item in session.get("audio_sources", [])
    }
    segments = [s for s in session.get("segments", []) if not s.get("hidden")]
    microphones = [s for s in segments if s.get("source") == "microphone" and s.get("audio_file")]
    others = [s for s in segments if s.get("source") != "microphone" and s.get("audio_file")]
    duplicates: set[str] = set()
    for mic in microphones:
        candidates = [
            other for other in others
            if other["start_ms"] < mic["end_ms"] and mic["start_ms"] < other["end_ms"]
            and _same_wording(mic.get("text", ""), other.get("text", ""))
        ]
        if not candidates:
            continue
        mic_start = mic["start_ms"] - starts.get(mic["audio_file"], 0)
        mic_audio = _read_window(base / mic["audio_file"], mic_start, mic_start + (mic["end_ms"] - mic["start_ms"]))
        if mic_audio is None:
            continue
        for other in candidates:
            other_start = other["start_ms"] - starts.get(other["audio_file"], 0)
            other_audio = _read_window(base / other["audio_file"], other_start,
                                       other_start + (other["end_ms"] - other["start_ms"]))
            if other_audio is not None and _acoustic_echo(mic_audio, other_audio):
                duplicates.add(mic["id"])
                break
    return duplicates
