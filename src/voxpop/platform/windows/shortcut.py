"""Windows global shortcut via RegisterHotKey (no extra runtime dependency).

The key is registered on a small background thread with its own message loop.
A callback is invoked on that thread; the controller passes a Qt signal emitter
so the actual dictation toggle runs on the Qt main thread.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading

log = logging.getLogger("voxpop.hotkey")

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_APP = 0x8000
_HOTKEY_ID = 0x5658  # "VX"
_STOP_MESSAGE = WM_APP + 1

_MODIFIERS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "super": MOD_WIN,
    "meta": MOD_WIN,
    "windows": MOD_WIN,
}

_NAMED_KEYS = {
    "space": 0x20,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "ins": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "minus": 0xBD,
    "plus": 0xBB,
    "comma": 0xBC,
    "period": 0xBE,
    "slash": 0xBF,
    "backtick": 0xC0,
    "semicolon": 0xBA,
    "quote": 0xDE,
    "bracketleft": 0xDB,
    "bracketright": 0xDD,
    "backslash": 0xDC,
}


def parse_shortcut(shortcut: str) -> tuple[int, int]:
    """Parse 'Ctrl+Shift+Space' into (modifier mask, virtual-key code)."""
    parts = [p.strip() for p in (shortcut or "").split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty shortcut")
    mods = 0
    key = ""
    for part in parts:
        low = part.lower()
        if low in _MODIFIERS:
            mods |= _MODIFIERS[low]
        elif key:
            raise ValueError(f"Shortcut has more than one key: {shortcut}")
        else:
            key = part
    if not mods:
        raise ValueError("Shortcut needs a modifier (e.g. Ctrl+Q)")
    if not key:
        raise ValueError("Shortcut needs a key (e.g. Ctrl+Q)")
    low = key.lower()
    if low in _NAMED_KEYS:
        vk = _NAMED_KEYS[low]
    elif len(key) == 1 and key.isalpha():
        vk = ord(key.upper())
    elif len(key) == 1 and key.isdigit():
        vk = ord(key)
    elif low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 24:
        vk = 0x70 + int(low[1:]) - 1
    else:
        raise ValueError(f"Unknown key: {key}")
    return mods, vk


_active: "_HotkeyManager | None" = None
_default_callback = None


def set_default_callback(callback) -> None:
    """Remember the daemon callback so later Settings saves keep toggling."""
    global _default_callback
    _default_callback = callback


class _HotkeyManager:
    """Owns the RegisterHotKey message-loop thread."""

    def __init__(self, shortcut: str, callback=None):
        self._callback = callback
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self._shortcut = shortcut
        self._start(shortcut)

    def _start(self, shortcut: str) -> None:
        mods, vk = parse_shortcut(shortcut)
        self._ready.clear()
        self._error = None
        self._thread = threading.Thread(
            target=self._run,
            args=(mods, vk),
            daemon=True,
            name="voxpop-hotkey",
        )
        self._thread.start()
        self._ready.wait(2.0)
        if self._error is not None:
            raise self._error
        if not self._ready.is_set():
            raise RuntimeError("Global shortcut registration timed out")

    def _run(self, mods: int, vk: int) -> None:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [
            wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT,
        ]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
        ]
        user32.GetMessageW.restype = ctypes.c_int
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD
        kernel32.PostThreadMessageW.argtypes = [
            wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        ]
        kernel32.PostThreadMessageW.restype = wintypes.BOOL

        self._thread_id = int(kernel32.GetCurrentThreadId())
        if not user32.RegisterHotKey(None, _HOTKEY_ID, mods | MOD_NOREPEAT, vk):
            err = ctypes.get_last_error()
            self._error = OSError(err, "RegisterHotKey failed; the shortcut may be in use")
            self._ready.set()
            return
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while True:
                got = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if got <= 0:
                    break
                if msg.message == WM_HOTKEY and msg.wParam == _HOTKEY_ID:
                    cb = self._callback
                    if cb is not None:
                        try:
                            cb()
                        except Exception:  # noqa: BLE001 - never kill the hotkey thread
                            log.exception("global shortcut callback failed")
                elif msg.message == _STOP_MESSAGE:
                    break
        finally:
            user32.UnregisterHotKey(None, _HOTKEY_ID)
            self._thread_id = 0

    def update(self, shortcut: str, callback=None) -> None:
        with self._lock:
            if callback is not None:
                self._callback = callback
            parse_shortcut(shortcut)
            self.stop()
            self._start(shortcut)

    def stop(self) -> None:
        with self._lock:
            thread = self._thread
            tid = self._thread_id
            self._thread = None
        if thread is None:
            return
        if tid:
            try:
                from ctypes import wintypes

                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.PostThreadMessageW.argtypes = [
                    wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                ]
                kernel32.PostThreadMessageW.restype = wintypes.BOOL
                kernel32.PostThreadMessageW(tid, _STOP_MESSAGE, 0, 0)
            except Exception:  # noqa: BLE001
                log.exception("could not signal the hotkey thread")
        thread.join(timeout=2.0)


class WinHotkey:
    """Windows RegisterHotKey implementation of platform.base.Hotkey."""

    def __init__(self, callback=None):
        self._callback = callback

    def validate(self, shortcut: str) -> None:
        parse_shortcut(shortcut)

    def apply(self, shortcut: str) -> None:
        global _active
        parse_shortcut(shortcut)
        if sys.platform != "win32":
            raise RuntimeError("Global shortcuts are only available on Windows")
        callback = self._callback if self._callback is not None else _default_callback
        if _active is not None:
            _active.update(shortcut, callback)
        else:
            _active = _HotkeyManager(shortcut, callback)

    def remove(self) -> None:
        global _active
        manager, _active = _active, None
        if manager is not None:
            manager.stop()


def reset_for_tests() -> None:
    """Drop any active registration (used by unit tests on non-Windows hosts)."""
    global _active, _default_callback
    manager, _active = _active, None
    _default_callback = None
    if manager is not None:
        manager.stop()
