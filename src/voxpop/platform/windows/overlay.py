"""Non-focusable Qt Quick overlay for Windows.

The QML window uses Qt.Tool | Qt.FramelessWindowHint |
Qt.WindowDoesNotAcceptFocus | Qt.WindowStaysOnTopHint |
Qt.WindowTransparentForInput, and the Windows adapter additionally marks the
native window WS_EX_NOACTIVATE / WS_EX_TRANSPARENT.
"""
from __future__ import annotations

import logging
import sys

from ...core import config, models

log = logging.getLogger("voxpop.overlay")


class QtOverlay:
    """Windows implementation of platform.base.Overlay using Overlay.qml."""

    def __init__(self, dark: bool | None = None):
        self._dark = dark
        self._backend = None
        self._engine = None
        self._window = None
        self._offset = None

    def _ensure(self) -> None:
        if self._window is not None:
            return
        from ...ui import qml_app
        from ...ui.backend import OverlayBackend

        if self._dark is None:
            self._dark = config.load().get("theme") == "dark"
        self._backend = OverlayBackend(dark=self._dark)
        self._engine, self._window = qml_app.create_overlay_engine(self._backend)
        if sys.platform == "win32":
            from .backdrop import make_non_focusable

            make_non_focusable(self._window)

    def _position(self) -> None:
        window = self._window
        if window is None:
            return
        try:
            from PySide6.QtGui import QCursor, QGuiApplication

            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            if screen is None:
                return
            area = screen.availableGeometry()
            offset = (config.overlay_offset() if self._offset is None
                      else config.clamp_overlay_offset(self._offset))
            x = area.x() + max(0, (area.width() - window.width()) // 2)
            y = area.y() + max(0, area.height() - window.height() - 72 - offset)
            window.setPosition(x, y)
        except Exception:  # noqa: BLE001
            log.debug("could not position the overlay", exc_info=True)

    def _sync_theme_and_language(self) -> None:
        if self._backend is None:
            return
        dark = config.load().get("theme") == "dark"
        self._dark = dark
        self._backend.setDark(dark)
        code = models.get_language()
        self._backend.setLanguageLabel(models.NAMES.get(code, code))

    def show(self, state: str = "recording", message: str = "") -> None:
        self._ensure()
        self._offset = None
        self._sync_theme_and_language()
        self._backend.setState(state, message)
        self._position()
        self._window.show()
        self._window.raise_()

    def set_state(self, state: str, message: str = "") -> None:
        self._ensure()
        self._backend.setState(state, message)
        if state != "idle":
            self._position()
            self._window.show()
            self._window.raise_()

    def set_level(self, level: float) -> None:
        if self._backend is not None:
            self._backend.setLevel(level)

    def set_offset(self, offset: int) -> None:
        self._offset = config.clamp_overlay_offset(offset)
        if self._window is not None:
            self._position()

    def error(self, message: str) -> None:
        self._ensure()
        self._sync_theme_and_language()
        self._backend.setState("error", message)
        self._position()
        self._window.show()
        self._window.raise_()

    def hide(self) -> None:
        if self._window is not None:
            self._window.hide()

    def stop(self) -> None:
        if self._window is not None:
            self._window.close()
            self._window = None
        if self._engine is not None:
            self._engine.deleteLater()
            self._engine = None
        self._backend = None
