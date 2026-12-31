"""Load and keep alive the QML settings and overlay windows."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QWindow
from PySide6.QtQml import QQmlApplicationEngine

from .. import platform as plat
from .backend import OverlayBackend, SettingsBackend

QML_DIR = Path(__file__).resolve().parent / "qml"

_settings_engine: QQmlApplicationEngine | None = None
_settings_backend: SettingsBackend | None = None
_overlay_engine: QQmlApplicationEngine | None = None
_overlay_backend: OverlayBackend | None = None


def create_settings_engine(backend: SettingsBackend) -> tuple[QQmlApplicationEngine, object]:
    """Create a fresh engine/window pair (used by tests and previews)."""
    engine = QQmlApplicationEngine()
    backend.setParent(engine)
    engine.rootContext().setContextProperty("appBackend", backend)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Settings.qml")))
    roots = engine.rootObjects()
    if not roots:
        raise RuntimeError("Settings.qml failed to load; see the QML errors above")
    window = roots[0]
    backend.attach_window(window)
    if plat.is_windows():
        from ..platform.windows.backdrop import apply_backdrop

        # Windows 11 Acrylic (Mica fallback) and rounded window corners.
        apply_backdrop(window, dark=bool(backend.dark))
        backend.themeChanged.connect(
            lambda: apply_backdrop(window, dark=bool(backend.dark)))
    return engine, window


def create_overlay_engine(backend: OverlayBackend) -> tuple[QQmlApplicationEngine, object]:
    """Create a fresh overlay engine/window pair (used by tests and previews)."""
    engine = QQmlApplicationEngine()
    backend.setParent(engine)
    engine.rootContext().setContextProperty("overlayState", backend)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Overlay.qml")))
    roots = engine.rootObjects()
    if not roots:
        raise RuntimeError("Overlay.qml failed to load; see the QML errors above")
    window = roots[0]
    backend.attach_window(window)
    return engine, window


def open_settings(overlay=None) -> object:
    """Show the settings window, creating the engine on first use."""
    global _settings_engine, _settings_backend
    if _settings_engine is None:
        _settings_backend = SettingsBackend(overlay=overlay)
        _settings_engine, _ = create_settings_engine(_settings_backend)
    window = _settings_engine.rootObjects()[0]
    if window.visibility() == QWindow.Visibility.Minimized:
        window.showNormal()
    else:
        window.show()
    window.raise_()
    window.requestActivate()
    return window


def open_overlay() -> object:
    """Show the overlay window (Windows adapter; also useful for previews)."""
    global _overlay_engine, _overlay_backend
    if _overlay_engine is None:
        _overlay_backend = OverlayBackend()
        _overlay_engine, _ = create_overlay_engine(_overlay_backend)
    window = _overlay_engine.rootObjects()[0]
    window.show()
    return window


def overlay_backend() -> OverlayBackend | None:
    return _overlay_backend


def settings_backend() -> SettingsBackend | None:
    return _settings_backend
