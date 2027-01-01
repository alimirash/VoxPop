import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QMouseEvent, QWindow
from PySide6.QtQuick import QQuickItem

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

    @staticmethod
    def _walk(item: QQuickItem):
        yield item
        for child in item.childItems():
            yield from QmlUiTests._walk(child)

    def _find_item(self, window, object_name):
        for item in self._walk(window.contentItem()):
            if item.objectName() == object_name:
                return item
        return None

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

    def test_overlay_offset_slider_updates_config(self):
        window = self._load_settings()
        window.show()
        self.app.processEvents()
        self.assertEqual(self.backend.overlayOffset, 0)
        self.backend.setOverlayOffset(64)
        self.app.processEvents()
        self.assertEqual(self.backend.overlayOffset, 64)
        self.assertEqual(config.load()["overlay_offset"], 64)
        self.backend.setOverlayOffset(999)
        self.assertEqual(self.backend.overlayOffset, 240)
        slider = self._find_item(window, "overlayOffsetSlider")
        value_label = self._find_item(window, "overlayOffsetValue")
        self.assertIsNotNone(slider)
        self.assertIsNotNone(value_label)
        self.assertEqual(value_label.property("text"), "+240 px")
        self.backend.setOverlayOffset(0)
        self.app.processEvents()
        self.assertEqual(config.load()["overlay_offset"], 0)
        self.assertEqual(value_label.property("text"), "Auto")

    def test_overlay_offset_slider_can_be_dragged(self):
        window = self._load_settings()
        window.resize(1020, 700)
        window.show()
        self.app.processEvents()
        slider = self._find_item(window, "overlayOffsetSlider")
        self.assertIsNotNone(slider)
        self.assertGreater(slider.height(), 0)
        start = slider.mapToScene(QPointF(6, slider.height() / 2))
        end = slider.mapToScene(QPointF(slider.width() * 0.5, slider.height() / 2))
        for event_type, pos, buttons, button in (
            (QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton),
            (QEvent.MouseMove, end, Qt.LeftButton, Qt.NoButton),
            (QEvent.MouseButtonRelease, end, Qt.NoButton, Qt.LeftButton),
        ):
            event = QMouseEvent(
                event_type, pos, window.mapToGlobal(pos.toPoint()),
                button, buttons, Qt.NoModifier,
            )
            QGuiApplication.sendEvent(window, event)
            self.app.processEvents()
        self.assertGreater(self.backend.overlayOffset, 0)
        self.assertEqual(config.load()["overlay_offset"], self.backend.overlayOffset)
        self.assertGreater(slider.property("value"), 0)

    def test_overlay_offset_slider_moves_overlay_live_during_drag(self):
        class FakeOverlay:
            def __init__(self):
                self.offsets = []

            def set_offset(self, offset):
                self.offsets.append(offset)

        fake = FakeOverlay()
        self.backend = be.SettingsBackend(hotkey=self.hotkey, overlay=fake)
        window = self._load_settings()
        window.resize(1020, 700)
        window.show()
        self.app.processEvents()
        slider = self._find_item(window, "overlayOffsetSlider")
        self.assertIsNotNone(slider)
        start = slider.mapToScene(QPointF(6, slider.height() / 2))
        press = QMouseEvent(
            QEvent.MouseButtonPress, start, window.mapToGlobal(start.toPoint()),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
        )
        QGuiApplication.sendEvent(window, press)
        self.app.processEvents()
        seen_while_dragging = []
        for fraction in (0.25, 0.5, 0.75):
            pos = slider.mapToScene(
                QPointF(slider.width() * fraction, slider.height() / 2))
            move = QMouseEvent(
                QEvent.MouseMove, pos, window.mapToGlobal(pos.toPoint()),
                Qt.NoButton, Qt.LeftButton, Qt.NoModifier,
            )
            QGuiApplication.sendEvent(window, move)
            self.app.processEvents()
            seen_while_dragging.append(self.backend.overlayOffset)
            self.assertEqual(fake.offsets[-1], self.backend.overlayOffset)
        self.assertEqual(len(set(seen_while_dragging)), 3)
        release = QMouseEvent(
            QEvent.MouseButtonRelease, pos, window.mapToGlobal(pos.toPoint()),
            Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
        )
        QGuiApplication.sendEvent(window, release)
        self.app.processEvents()
        self.assertEqual(fake.offsets[-1], self.backend.overlayOffset)
        self.assertEqual(config.load()["overlay_offset"], self.backend.overlayOffset)

    def test_default_logo_and_custom_logo_override(self):
        window = self._load_settings()
        window.show()
        self.app.processEvents()
        self.assertEqual(self.backend.logoUrl, "")
        brand = self._find_item(window, "brandLogoImage")
        self.assertIsNotNone(brand)
        default_source = brand.property("source").toString()
        self.assertIn("assets/voxpop-icon.svg", default_source)
        self.assertTrue(brand.isVisible())

        config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        logo = config.CONFIG_DIR / "logo.png"
        image = QImage(16, 16, QImage.Format_RGB32)
        image.fill(QColor("#08715D"))
        self.assertTrue(image.save(str(logo)))
        self.backend.refresh()
        self.app.processEvents()
        self.assertIn("logo.png", self.backend.logoUrl)
        self.assertEqual(brand.property("source").toString(), self.backend.logoUrl)
        self.assertTrue(brand.isVisible())

        logo.unlink()
        self.backend.refresh()
        self.app.processEvents()
        self.assertEqual(self.backend.logoUrl, "")
        self.assertEqual(brand.property("source").toString(), default_source)
        self.assertTrue(brand.isVisible())

    def test_no_hover_tooltip_popups_in_settings(self):
        source = (QML_DIR / "Settings.qml").read_text(encoding="utf-8")
        self.assertNotIn("ToolTip", source)
        # Hover-only helpers that existed solely to trigger tooltips are gone.
        for removed in ("packFileHover", "shortcutHover", "urlHover",
                        "versionHover", "selectedBadgeHover"):
            self.assertNotIn(removed, source)

    def test_settings_window_close_minimize_and_maximize(self):
        window = self._load_settings()
        window.show()
        self.app.processEvents()
        self.assertTrue(window.isVisible())
        flags = window.flags()
        # Native OS decorations: no frameless hint, with the standard title-bar
        # controls available on Linux and Windows.
        self.assertFalse(bool(flags & Qt.WindowType.FramelessWindowHint))
        self.assertTrue(bool(flags & Qt.WindowType.WindowTitleHint))
        self.assertTrue(bool(flags & Qt.WindowType.WindowSystemMenuHint))
        self.assertTrue(bool(flags & Qt.WindowType.WindowMinimizeButtonHint))
        self.assertTrue(bool(flags & Qt.WindowType.WindowMaximizeButtonHint))
        self.assertTrue(bool(flags & Qt.WindowType.WindowCloseButtonHint))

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

    def test_settings_responsive_layout_and_native_window(self):
        window = self._load_settings()
        self.assertLessEqual(window.minimumWidth(), 700)
        self.assertLessEqual(window.minimumHeight(), 550)
        window.show()
        self.app.processEvents()
        sidebar = self._find_item(window, "sidebar")
        self.assertIsNotNone(sidebar)

        window.resize(1020, 700)
        self.app.processEvents()
        wide_sidebar = sidebar.width()
        self.assertGreater(wide_sidebar, 150)

        window.resize(800, 600)
        self.app.processEvents()
        self.assertLess(self._find_item(window, "sidebar").width(), wide_sidebar)

        for width, height in ((1020, 700), (900, 620), (800, 600), (700, 550), (640, 480)):
            window.resize(width, height)
            self.app.processEvents()
            for page in ("general", "languages", "about"):
                window.setProperty("page", page)
                self.app.processEvents()
                scroll = self._find_item(window, page + "Page")
                self.assertIsNotNone(scroll, page)
                self.assertTrue(scroll.isVisible(), page)
                # Content never forces horizontal scrolling.
                self.assertLessEqual(
                    scroll.property("contentWidth"),
                    scroll.property("availableWidth") + 0.5,
                    (width, height, page),
                )

    def test_long_dynamic_strings_stay_inside_cards_and_window(self):
        window = self._load_settings()
        long_language = "A Very Long Language Name With Multiple Words And Extra Qualifiers 日本語テスト"
        long_file = "a-very-long-model-filename-with-many-segments-and-a-very-long-suffix-for-overflow.tzf"
        long_url = ("https://a-very-long-subdomain.example.test/api/v1/organizations/"
                    "very-long-org/transcriptions/streaming?with=query&and=more")
        long_status = ("Downloading " + long_file + " — "
                       "this is a deliberately very long status message that should wrap "
                       "onto multiple lines without overflowing the window or hiding actions.")
        languages = [dict(item) for item in self.backend._languages]
        languages[0]["name"] = long_language
        self.backend._languages = languages
        pack_list = [dict(item) for item in self.backend._packs]
        pack_list[0]["label"] = long_language + " pack"
        pack_list[0]["file"] = long_file
        pack_list[0]["installed"] = False
        pack_list[0]["downloading"] = False
        self.backend._packs = pack_list
        self.backend._api_url = long_url
        self.backend._status = long_status
        self.backend._status_kind = "error"
        self.backend.changed.emit()
        self.backend.statusChanged.emit()

        window.resize(700, 550)
        window.setProperty("page", "languages")
        window.show()
        self.app.processEvents()

        cards = []
        buttons = []
        for item in self._walk(window.contentItem()):
            if item.objectName() == "packCard" and item.isVisible():
                cards.append(item)
            if item.objectName() == "packActionButton" and item.isVisible():
                buttons.append(item)
        self.assertGreaterEqual(len(cards), 1)
        self.assertGreaterEqual(len(buttons), 1)
        # Cards grow to fit wrapped labels/filenames, and action buttons stay inside.
        self.assertGreater(cards[0].height(), 80)
        for button in buttons[:5]:
            card = button.parentItem()
            while card is not None and card.objectName() != "packCard":
                card = card.parentItem()
            self.assertIsNotNone(card)
            pos = button.mapToItem(card, 0, 0)
            self.assertGreaterEqual(pos.x(), -0.5)
            self.assertGreaterEqual(pos.y(), -0.5)
            self.assertLessEqual(pos.x() + button.width(), card.width() + 0.5)
            self.assertLessEqual(pos.y() + button.height(), card.height() + 0.5)

        status_bar = self._find_item(window, "statusBar")
        self.assertIsNotNone(status_bar)
        self.assertTrue(status_bar.isVisible())
        self.assertGreater(status_bar.height(), 40)

        window.setProperty("page", "general")
        self.app.processEvents()
        general = self._find_item(window, "generalPage")
        self.assertLessEqual(general.property("contentWidth"), general.property("availableWidth") + 0.5)
        window.setProperty("page", "about")
        self.app.processEvents()
        about = self._find_item(window, "aboutPage")
        self.assertLessEqual(about.property("contentWidth"), about.property("availableWidth") + 0.5)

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
        # Settings uses the OS window frame, not custom traffic lights or drag areas.
        self.assertNotIn("Qt.FramelessWindowHint", settings)
        self.assertIn("Qt.WindowMinimizeButtonHint", settings)
        self.assertIn("Qt.WindowMaximizeButtonHint", settings)
        self.assertIn("Qt.WindowCloseButtonHint", settings)
        self.assertNotIn("startSystemMove", settings)
        self.assertNotIn("trafficClose", settings)
        self.assertNotIn("toggleMaximizeWindow", settings)
        self.assertIn("Accessible.name", settings)
        self.assertIn("focusPolicy: Qt.StrongFocus", settings)
        for name in ("Settings.qml", "GlassButton.qml", "GlassTextField.qml"):
            text = (QML_DIR / name).read_text(encoding="utf-8")
            self.assertIn("Accessible.", text, name)
        overlay = (QML_DIR / "Overlay.qml").read_text(encoding="utf-8")
        self.assertIn("Qt.FramelessWindowHint", overlay)
        self.assertIn("Qt.WindowDoesNotAcceptFocus", overlay)
        self.assertIn("Qt.WindowTransparentForInput", overlay)


if __name__ == "__main__":
    unittest.main()
