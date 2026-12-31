#!/usr/bin/env python3
"""Render the QML settings and overlay windows in both themes.

Usage (headless):
    QT_QPA_PLATFORM=offscreen QSG_RHI_BACKEND=software \
    PYTHONPATH=src python tools/capture_screenshots.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QEventLoop, QPointF, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402

from voxpop.core import config, models  # noqa: E402
from voxpop.ui import backend as be, qml_app  # noqa: E402


class FakeHotkey:
    def validate(self, shortcut):
        pass

    def apply(self, shortcut):
        pass

    def remove(self):
        pass


def pump(ms: int = 120) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def backdrop(width: int, height: int, dark: bool) -> QImage:
    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    gradient = QLinearGradient(QPointF(0, 0), QPointF(width, height))
    if dark:
        gradient.setColorAt(0.0, QColor("#1B2233"))
        gradient.setColorAt(0.5, QColor("#141827"))
        gradient.setColorAt(1.0, QColor("#0B0D14"))
    else:
        gradient.setColorAt(0.0, QColor("#F3E4D2"))
        gradient.setColorAt(0.5, QColor("#E7EEF8"))
        gradient.setColorAt(1.0, QColor("#D6E2F3"))
    painter.fillRect(0, 0, width, height, gradient)
    painter.end()
    return image


def save_shot(window, path: Path, dark: bool) -> None:
    shot = QQuickWindow.grabWindow(window)
    if shot.isNull():
        raise RuntimeError(f"could not grab {path.name}")
    canvas = backdrop(shot.width(), shot.height(), dark)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    painter.drawImage(0, 0, shot)
    painter.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not canvas.save(str(path)):
        raise RuntimeError(f"could not save {path}")


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    assert app is not None
    out_dir = ROOT / "docs" / "screenshots"
    with tempfile.TemporaryDirectory(prefix="voxpop-shots-") as tmp:
        root = Path(tmp)
        config.CONFIG_DIR = root / "cfg"
        config.CONFIG_FILE = config.CONFIG_DIR / "config.json"
        config.ENV_FILE = config.CONFIG_DIR / "env"
        models.MODELS_DIR = root / "models"
        models.MODELS_DIR.mkdir()
        models.ENV_FILE = config.ENV_FILE
        for name in ("fa.tzf", "en-es-it-pt.tzf", "tr-az.tzf"):
            (models.MODELS_DIR / name).write_bytes(b"model")
        (models.MODELS_DIR / "silero_vad.onnx").write_bytes(b"vad")

        backend = be.SettingsBackend(hotkey=FakeHotkey())
        engine, window = qml_app.create_settings_engine(backend)
        window.show()
        pump(300)

        overlay_backend = be.OverlayBackend(dark=False)
        overlay_engine, overlay_window = qml_app.create_overlay_engine(overlay_backend)
        overlay_backend.setLanguageLabel("English")
        overlay_window.show()
        pump(150)

        for dark, mode in ((False, "light"), (True, "dark")):
            backend.setDark(dark)
            overlay_backend.setDark(dark)
            pump(120)

            for page in ("general", "languages", "about"):
                window.setProperty("page", page)
                pump(160)
                save_shot(window, out_dir / f"settings-{page}-{mode}.png", dark)
                print("saved", f"settings-{page}-{mode}.png")

            overlay_backend.setState("recording", "")
            overlay_backend.setLevel(0.72)
            pump(160)
            save_shot(overlay_window, out_dir / f"overlay-recording-{mode}.png", dark)
            print("saved", f"overlay-recording-{mode}.png")

            overlay_backend.setState("error", "Microphone unavailable")
            pump(120)
            save_shot(overlay_window, out_dir / f"overlay-error-{mode}.png", dark)
            print("saved", f"overlay-error-{mode}.png")

        window.close()
        overlay_window.close()
        engine.deleteLater()
        overlay_engine.deleteLater()
        pump(80)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
