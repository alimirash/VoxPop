import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QWindow

from voxpop.core import config, models, packs
from voxpop.ui import backend as be, qml_app

QML_DIR = Path(__file__).resolve().parents[1] / "src" / "voxpop" / "ui" / "qml"


class FakeHotkey:
    def __init__(self):
        self.validated = []
        self.applied = []
        self.removed = 0

    def validate(self, shortcut):
        if "+" not in shortcut:
            raise ValueError("Shortcut needs a modifier")
        self.validated.append(shortcut)

    def apply(self, shortcut):
        self.applied.append(shortcut)

    def remove(self):
        self.removed += 1


class QmlUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-qml-")
        root = Path(self.tmp.name)
        self._old = (config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE,
                     models.MODELS_DIR, models.ENV_FILE)
        config.CONFIG_DIR = root / "cfg"
        config.CONFIG_FILE = config.CONFIG_DIR / "config.json"
        config.ENV_FILE = config.CONFIG_DIR / "env"
        models.MODELS_DIR = root / "models"
        models.MODELS_DIR.mkdir()
        models.ENV_FILE = config.ENV_FILE
        for name in ("fa.tzf", "en-es-it-pt.tzf", "tr-az.tzf"):
            (models.MODELS_DIR / name).write_bytes(b"model")
        (models.MODELS_DIR / "silero_vad.onnx").write_bytes(b"vad")
        self.hotkey = FakeHotkey()
        self.backend = be.SettingsBackend(hotkey=self.hotkey)
        self.engine = None
        self.window = None
        self.overlay_engine = None
        self.overlay_window = None

    def tearDown(self):
        for window in (self.window, self.overlay_window):
            if window is not None:
                window.close()
        for engine in (self.engine, self.overlay_engine):
            if engine is not None:
                engine.deleteLater()
        self.app.processEvents()
        (config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE,
         models.MODELS_DIR, models.ENV_FILE) = self._old
        self.tmp.cleanup()

    def _load_settings(self):
        self.engine, self.window = qml_app.create_settings_engine(self.backend)
        return self.window

    def _load_overlay(self, dark=False):
        self.overlay_backend = be.OverlayBackend(dark=dark)
        self.overlay_engine, self.overlay_window = qml_app.create_overlay_engine(self.overlay_backend)
        return self.overlay_backend, self.overlay_window

    # --- settings window -------------------------------------------------
    def test_settings_window_loads_and_switches_theme(self):
        window = self._load_settings()
        self.assertEqual(window.title(), "VoxPop Settings")
        self.assertEqual(self.backend.theme["name"], "light")
        self.assertTrue(self.backend.setLanguage("en"))
        self.assertTrue(self.backend.saveSettings("https://example.test/v1", "Ctrl+Shift+Space"))
        self.assertEqual(self.hotkey.applied, ["Ctrl+Shift+Space"])
        self.assertEqual(config.load()["shortcut"], "Ctrl+Shift+Space")
        self.backend.setDark(True)
        self.app.processEvents()
        self.assertEqual(self.backend.theme["name"], "dark")
        self.assertEqual(config.load()["theme"], "dark")
        self.assertEqual(window.property("t")["name"], "dark")

    def test_settings_window_close_minimize_and_maximize(self):
        window = self._load_settings()
        window.show()
        self.app.processEvents()
        self.assertTrue(window.isVisible())
        flags = window.flags()
        self.assertTrue(flags & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(flags & Qt.WindowType.WindowMinimizeButtonHint)
        self.assertTrue(flags & Qt.WindowType.WindowMaximizeButtonHint)
        self.assertTrue(flags & Qt.WindowType.WindowCloseButtonHint)

        self.backend.minimizeWindow()
        self.app.processEvents()
        self.assertEqual(window.visibility(), QWindow.Visibility.Minimized)

        window.showNormal()
        self.app.processEvents()
        self.backend.toggleMaximizeWindow()
        self.app.processEvents()
        self.assertEqual(window.visibility(), QWindow.Visibility.Maximized)
        self.backend.toggleMaximizeWindow()
        self.app.processEvents()
        self.assertEqual(window.visibility(), QWindow.Visibility.Windowed)

        self.backend.closeWindow()
        self.app.processEvents()
        self.assertFalse(window.isVisible())

    def test_settings_rejects_bad_url_and_bad_shortcut(self):
        self._load_settings()
        self.assertFalse(self.backend.saveSettings("ftp://nope", "Ctrl+Q"))
        self.assertEqual(self.backend.statusKind, "error")
        self.assertFalse(self.backend.saveSettings("https://ok.test/v1", "Q"))
        self.assertEqual(self.backend.statusKind, "error")
        self.assertEqual(self.hotkey.applied, [])

    def test_language_chips_and_removal_fallback(self):
        self._load_settings()
        codes = [item["code"] for item in self.backend.languages]
        self.assertEqual(codes[:3], ["fa", "en", "tr"])
        self.assertTrue(self.backend.setLanguage("en"))
        self.assertEqual(models.get_language(), "en")
        self.assertTrue(self.backend.setLanguage("tr"))
        self.assertEqual(models.get_language(), "tr")
        self.assertTrue(self.backend.removePack("tr-az.tzf.gz"))
        self.assertEqual(models.get_language(), "fa")
        self.assertFalse(self.backend.removePack(packs.VAD_PACK.name))
        self.assertTrue((models.MODELS_DIR / "silero_vad.onnx").exists())
        self.assertFalse(self.backend.setLanguage("fr"))

    def test_pack_download_runs_worker_and_updates_progress(self):
        self._load_settings()
        models.MODELS_DIR.joinpath("fa.tzf").unlink()
        self.backend.refresh()
        self.assertFalse(packs.is_installed("fa.tzf.gz", models.MODELS_DIR))

        def fake_download(name, models_dir=None, progress=None, cancel=None):
            progress(40, 100)
            time.sleep(0.05)
            target = Path(models_dir) / "fa.tzf"
            target.write_bytes(b"downloaded")
            progress(100, 100)
            return target

        with mock.patch.object(packs, "download_pack", side_effect=fake_download):
            self.assertTrue(self.backend.downloadPack("fa.tzf.gz"))
            deadline = time.time() + 5
            while time.time() < deadline and "Installed" not in self.backend.status:
                self.app.processEvents()
                time.sleep(0.01)
        self.assertIn("Installed fa.tzf", self.backend.status)
        self.assertEqual(self.backend.statusKind, "success")
        self.assertTrue(packs.is_installed("fa.tzf.gz", models.MODELS_DIR))
        fa = next(p for p in self.backend.packs if p["name"] == "fa.tzf.gz")
        self.assertTrue(fa["installed"])
        self.assertFalse(fa["downloading"])

    # --- overlay window --------------------------------------------------
    def test_overlay_window_loads_and_updates_state(self):
        overlay, window = self._load_overlay(dark=False)
        self.assertEqual(window.title(), "VoxPop Overlay")
        overlay.setState("recording", "")
        overlay.setLevel(0.72)
        overlay.setLanguageLabel("English")
        self.app.processEvents()
        self.assertEqual(window.property("state"), "recording")
        self.assertAlmostEqual(window.property("level"), 0.72, places=3)
        self.assertEqual(window.property("detail"), "English · TinyASR on this device")
        overlay.setDark(True)
        self.app.processEvents()
        self.assertEqual(window.property("t")["name"], "dark")
        overlay.setState("error", "Microphone unavailable")
        self.app.processEvents()
        self.assertEqual(window.property("state"), "error")
        self.assertEqual(window.property("headline"), "Something went wrong")

    def test_qml_uses_only_theme_tokens_for_colours(self):
        for name in ("Settings.qml", "Overlay.qml", "GlassButton.qml", "GlassCard.qml", "GlassTextField.qml"):
            text = (QML_DIR / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"#[0-9A-Fa-f]{6}", name)
            self.assertNotIn("Qt.rgba", text, name)
        settings = (QML_DIR / "Settings.qml").read_text(encoding="utf-8")
        self.assertIn("Qt.FramelessWindowHint", settings)
        self.assertIn("appBackend.toggleMaximizeWindow()", settings)
        overlay = (QML_DIR / "Overlay.qml").read_text(encoding="utf-8")
        self.assertIn("Qt.WindowDoesNotAcceptFocus", overlay)
        self.assertIn("Qt.WindowTransparentForInput", overlay)


if __name__ == "__main__":
    unittest.main()
