"""Incremental PCM WAV files that can be repaired after a crash.

Ordinary ``wave`` writers only publish a correct header on close.  A meeting
recording must remain readable if the process dies, so headers are patched
periodically and the data bytes are appended directly.  Files rotate before
the RIFF 2 GiB practical limit, keeping crash exposure and memory use bounded.
"""
from __future__ import annotations

import os
import struct
import time
from pathlib import Path

MAX_DATA_BYTES = 1024 * 1024 * 1024


def _header(channels: int, rate: int, data_bytes: int) -> bytes:
    size = min(data_bytes, 0xFFFFFFFF - 36)
    block = max(1, channels) * 2
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", size + 36, b"WAVE", b"fmt ", 16, 1, max(1, channels),
        rate, rate * block, block, 16, b"data", size,
    )


def recover_header(path: str | os.PathLike, channels: int, rate: int) -> int:
    """Patch the RIFF/data sizes from the actual file length. Returns bytes."""
    file = Path(path)
    if not file.is_file():
        return 0
    length = file.stat().st_size
    data = max(0, length - 44)
    with file.open("r+b") as handle:
        handle.seek(0)
        handle.write(_header(channels, rate, data))
        handle.flush()
    return data


def repair_file(path: str | os.PathLike) -> int:
    """Read format from a possibly stale header and repair its sizes."""
    file = Path(path)
    if not file.is_file():
        return 0
    try:
        with file.open("rb") as handle:
            header = handle.read(44)
    except OSError:
        return 0
    if len(header) < 44 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
        return 0
    channels = struct.unpack_from("<H", header, 22)[0]
    rate = struct.unpack_from("<I", header, 24)[0]
    if channels < 1 or rate < 1:
        return 0
    try:
        return recover_header(file, channels, rate)
    except OSError:
        return 0


class WavWriter:
    """Single-writer, append-only 16-bit PCM WAV with bounded memory."""

    def __init__(self, path: str | os.PathLike, channels: int, rate: int = 48000,
                 on_rotate=None):
        self.base = Path(path)
        self.channels = max(1, int(channels))
        self.rate = int(rate)
        self.on_rotate = on_rotate
        self.index = 1
        self.path = self._numbered(self.index)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("wb")
        self._handle.write(_header(self.channels, self.rate, 0))
        self._data = 0
        self._pending = b""
        self._last_patch = time.monotonic()

    def _numbered(self, index: int) -> Path:
        if index == 1:
            return self.base
        return self.base.with_name(f"{self.base.stem}-{index:03d}{self.base.suffix}")

    @property
    def bytes_written(self) -> int:
        return self._data

    def write(self, data: bytes) -> None:
        if not data:
            return
        block = self.channels * 2
        # A device can return a short frame.  Retain it until the next packet
        # rather than shifting channels in the file.
        data = self._pending + data
        remainder = len(data) % block
        self._pending = data[-remainder:] if remainder else b""
        data = data[:-remainder] if remainder else data
        if not data:
            return
        if self._data and self._data + len(data) > MAX_DATA_BYTES:
            self._rotate()
        self._handle.write(data)
        self._data += len(data)
        now = time.monotonic()
        if now - self._last_patch >= 2.0:
            self._patch()
            self._last_patch = now

    def _patch(self) -> None:
        position = self._handle.tell()
        self._handle.seek(0)
        self._handle.write(_header(self.channels, self.rate, self._data))
        self._handle.seek(position)
        self._handle.flush()

    def _rotate(self) -> None:
        self._patch()
        self._handle.close()
        self.index += 1
        self.path = self._numbered(self.index)
        self._handle = self.path.open("wb")
        self._data = 0
        self._handle.write(_header(self.channels, self.rate, 0))
        if self.on_rotate is not None:
            self.on_rotate(self.path)

    def close(self) -> None:
        if self._handle.closed:
            return
        try:
            self._patch()
        finally:
            self._handle.close()
