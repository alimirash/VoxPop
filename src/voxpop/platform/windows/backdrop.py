"""Best-effort Windows 11 backdrop helpers (Mica/Acrylic + non-focusable overlay).

All calls are no-ops on other platforms so the same UI code runs in tests and
on Linux. Failures are swallowed: the layered QML glass still looks correct on
older Windows builds without DWM backdrop support.
"""
from __future__ import annotations

import ctypes
import logging
import sys

log = logging.getLogger("voxpop.windows")

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_MAINWINDOW = 2          # Mica
DWMSBT_TRANSIENTWINDOW = 3     # Acrylic
DWMWCP_ROUND = 2

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000


def apply_backdrop(window, dark: bool = False) -> bool:
    """Apply Windows 11 Acrylic (fallback Mica) backdrop to a Qt window."""
    if sys.platform != "win32":
        return False
    try:
        hwnd = int(window.winId())
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        dwm.DwmSetWindowAttribute.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint,
        ]
        dwm.DwmSetWindowAttribute.restype = ctypes.c_long
        dark_flag = ctypes.c_int(1 if dark else 0)
        dwm.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(dark_flag), ctypes.sizeof(dark_flag),
        )
        corner = ctypes.c_int(DWMWCP_ROUND)
        dwm.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(corner), ctypes.sizeof(corner),
        )
        # Acrylic (TransientWindow) on Windows 11 22H2+; Mica on older builds.
        for kind in (DWMSBT_TRANSIENTWINDOW, DWMSBT_MAINWINDOW):
            value = ctypes.c_int(kind)
            result = dwm.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), DWMWA_SYSTEMBACKDROP_TYPE,
                ctypes.byref(value), ctypes.sizeof(value),
            )
            if result == 0:
                return True
        return False
    except Exception:  # noqa: BLE001 - optional visual enhancement
        log.debug("could not apply the Windows backdrop", exc_info=True)
        return False


def make_non_focusable(window) -> bool:
    """Add WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT to an overlay."""
    if sys.platform != "win32":
        return False
    try:
        hwnd = int(window.winId())
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        style = user32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE)
        style |= WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT
        user32.SetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE, style)
        return True
    except Exception:  # noqa: BLE001
        log.debug("could not set overlay window styles", exc_info=True)
        return False
