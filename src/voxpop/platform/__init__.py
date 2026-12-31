"""Platform selection: the only place that decides Linux vs Windows adapters."""
from __future__ import annotations

import sys


def is_windows() -> bool:
    return sys.platform == "win32"


def control_ipc():
    """Return the stdlib-compatible control-socket module for this OS."""
    if is_windows():
        from .windows import ipc
    else:
        from .linux import ipc
    return ipc


def create_overlay():
    """Return the Overlay implementation for this OS."""
    if is_windows():
        from .windows.overlay import QtOverlay

        return QtOverlay()
    from .linux.overlay import OverlayServer

    return OverlayServer()


def create_inserter():
    """Return the TextInserter implementation for this OS."""
    if is_windows():
        from .windows.inserter import WindowsInserter

        return WindowsInserter()
    from .linux.inserter import WaylandInserter

    return WaylandInserter()


def create_ime(on_focus=None):
    """Return the Linux IBus server, or None where live IBus typing is absent."""
    if is_windows():
        return None
    from .linux.ibus import ImeServer

    return ImeServer(on_focus=on_focus)


def create_hotkey():
    """Return the Hotkey implementation for this OS."""
    if is_windows():
        from .windows.shortcut import WinHotkey

        return WinHotkey()
    from .linux.shortcut import GnomeHotkey

    return GnomeHotkey()
