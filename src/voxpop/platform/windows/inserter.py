"""Windows text insertion with SendInput Unicode events (final words only).

TinyASR live typing (IBus preedit) is Linux/GNOME-specific. On Windows the
controller runs in paste-on-stop mode: only finalized text is inserted once,
character by character, as Unicode keyboard input. The clipboard is untouched.
"""
from __future__ import annotations

import ctypes
import sys
import time

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1


def text_code_units(text: str) -> list[int]:
    """UTF-16 code units for `text` (surrogate pairs are sent as two units)."""
    raw = text.encode("utf-16-le")
    return [raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), 2)]


def _send_chunk(chunk: list[int]) -> None:
    from ctypes import wintypes

    ulong_ptr = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ulong_ptr),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ulong_ptr),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    events = []
    for unit in chunk:
        events.append(INPUT(type=INPUT_KEYBOARD,
                            ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0)))
        events.append(INPUT(type=INPUT_KEYBOARD,
                            ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)))
    array = (INPUT * len(events))(*events)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    sent = user32.SendInput(len(events), array, ctypes.sizeof(INPUT))
    if sent != len(events):
        raise OSError(ctypes.get_last_error(), "SendInput failed")


def send_unicode_text(text: str, chunk_size: int = 128) -> None:
    """Type `text` into the focused control via SendInput Unicode events."""
    if sys.platform != "win32":
        raise RuntimeError("SendInput is only available on Windows")
    units = text_code_units(text)
    if not units:
        return
    for start in range(0, len(units), chunk_size):
        _send_chunk(units[start:start + chunk_size])
        if start + chunk_size < len(units):
            time.sleep(0.005)


class WindowsInserter:
    """Windows implementation of platform.base.TextInserter.

    `snapshot`/`restore` are no-ops because the clipboard is never modified.
    """

    def __init__(self, sender=None):
        self._sender = sender or send_unicode_text
        self._pending = ""

    def snapshot(self):
        return None

    def set_clipboard(self, text: str) -> None:
        self._pending = text or ""

    def paste(self) -> None:
        text = self._pending
        self._pending = ""
        if text:
            self._sender(text)

    def restore(self, previous) -> None:
        return None
