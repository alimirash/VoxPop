"""Bounded-memory derived mix for meeting playback.

The original source stems remain the authoritative recordings.  ``Audio.wav``
is a convenience playback file built after capture stops by streaming aligned
chunks from the stems into one stereo 48 kHz PCM WAV; peak memory is one small
chunk per source, not the meeting length.
"""
from __future__ import annotations

import logging
import math
import os
import shutil
import wave
from pathlib import Path

import numpy as np

MIX_RATE = 48000
CHUNK_FRAMES = 16384

log = logging.getLogger("voxpop.meeting.mix")


def _source_info(path: Path, start_ms: int) -> dict | None:
    try:
        with wave.open(str(path), "rb") as wav:
            channels = wav.getnchannels()
            width = wav.getsampwidth()
            rate = wav.getframerate()
            frames = wav.getnframes()
    except (OSError, wave.Error, EOFError):
        return None
    if width != 2 or channels < 1 or rate < 1 or frames <= 0:
        return None
    return {
        "path": path,
        "channels": channels,
        "rate": rate,
        "frames": frames,
        "start_ms": max(0, int(start_ms)),
    }


def _decode_pcm(raw: bytes, channels: int) -> np.ndarray:
    usable = len(raw) - len(raw) % (channels * 2)
    if usable <= 0:
        return np.zeros((0, 2), dtype=np.float32)
    pcm = np.frombuffer(raw[:usable], dtype="<i2").astype(np.float32) / 32768.0
    pcm = pcm.reshape(-1, channels)
    if channels == 1:
        return np.repeat(pcm, 2, axis=1)
    if channels == 2:
        return pcm
    return pcm[:, :2]


def _read_window(wav: wave.Wave_read, channels: int, rate: int,
                 start_frame: float, count: int) -> np.ndarray:
    """Return ``count`` stereo float frames from an open source WAV."""
    out = np.zeros((count, 2), dtype=np.float32)
    total = wav.getnframes()
    first = max(0, int(math.floor(start_frame)))
    if first >= total:
        return out
    if rate == MIX_RATE and start_frame == first:
        # Normal capture rate: direct 1:1 read avoids interpolation entirely.
        available = min(count, total - first)
        wav.setpos(first)
        pcm = _decode_pcm(wav.readframes(available), channels)
        if pcm.shape[0]:
            out[:pcm.shape[0]] = pcm
        return out
    ratio = rate / MIX_RATE
    last = min(total, int(math.ceil(start_frame + count * ratio)) + 2)
    if last <= first:
        return out
    wav.setpos(first)
    pcm = _decode_pcm(wav.readframes(last - first), channels)
    if not pcm.shape[0]:
        return out
    positions = np.arange(count, dtype=np.float64) * ratio + (start_frame - first)
    indices = np.arange(pcm.shape[0], dtype=np.float64)
    for channel in range(2):
        out[:, channel] = np.interp(positions, indices, pcm[:, channel]).astype(np.float32)
    return out


def build_mix(session_path: str | os.PathLike, state: dict) -> Path | None:
    """Create ``Audio.wav`` atomically from the session stems, best effort."""
    base = Path(session_path)
    sources = []
    seen: set[str] = set()
    for item in state.get("audio_sources", []):
        relative = item.get("path", "")
        if not relative or relative in seen:
            continue
        seen.add(relative)
        info = _source_info(base / relative, item.get("start_ms", 0))
        if info is not None:
            sources.append(info)
    audio_dir = base / "Audio"
    if audio_dir.is_dir():
        for file in sorted(audio_dir.glob("*.wav")):
            relative = file.relative_to(base).as_posix()
            if relative in seen:
                continue
            seen.add(relative)
            info = _source_info(file, 0)
            if info is not None:
                sources.append(info)
    if not sources:
        return None
    target = base / "Audio.wav"
    temp = base / "Audio.wav.tmp"
    try:
        temp.unlink()
    except FileNotFoundError:
        pass
    if len(sources) == 1 and sources[0]["rate"] == MIX_RATE and sources[0]["start_ms"] == 0:
        # A single source IS the mix; a hard link avoids rewriting large files.
        try:
            os.link(sources[0]["path"], temp)
            os.replace(temp, target)
            return target
        except OSError:
            try:
                temp.unlink()
            except OSError:
                pass
            try:
                shutil.copyfile(sources[0]["path"], temp)
                os.replace(temp, target)
                return target
            except OSError as exc:
                log.warning("could not create meeting mix: %s", exc)
                try:
                    temp.unlink()
                except OSError:
                    pass
                return None
    end_frames = 0
    for info in sources:
        offset = int(round(info["start_ms"] * MIX_RATE / 1000))
        length = int(round(info["frames"] * MIX_RATE / info["rate"]))
        end_frames = max(end_frames, offset + length)
    if end_frames <= 0:
        return None
    handles: list[wave.Wave_read] = []
    try:
        for info in sources:
            handles.append(wave.open(str(info["path"]), "rb"))
        with wave.open(str(temp), "wb") as output:
            output.setnchannels(2)
            output.setsampwidth(2)
            output.setframerate(MIX_RATE)
            for start in range(0, end_frames, CHUNK_FRAMES):
                count = min(CHUNK_FRAMES, end_frames - start)
                mix = np.zeros((count, 2), dtype=np.float32)
                for info, wav in zip(sources, handles):
                    offset = int(round(info["start_ms"] * MIX_RATE / 1000))
                    source_end = offset + int(round(info["frames"] * MIX_RATE / info["rate"]))
                    overlap_start = max(start, offset)
                    overlap_end = min(start + count, source_end)
                    if overlap_end <= overlap_start:
                        continue
                    local_start = overlap_start - start
                    local_end = overlap_end - start
                    source_start = (overlap_start - offset) * info["rate"] / MIX_RATE
                    mix[local_start:local_end] += _read_window(
                        wav, info["channels"], info["rate"],
                        source_start, local_end - local_start,
                    )
                pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype("<i2")
                output.writeframes(pcm.tobytes())
        os.replace(temp, target)
        return target
    except (OSError, wave.Error) as exc:
        log.warning("could not create meeting mix: %s", exc)
        try:
            temp.unlink()
        except OSError:
            pass
        return None
    finally:
        for handle in handles:
            try:
                handle.close()
            except OSError:
                pass
