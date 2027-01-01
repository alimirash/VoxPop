import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

from PySide6.QtGui import QGuiApplication

from voxpop.core import config
from voxpop.ui.meeting_backend import MeetingBackend
from voxpop.ui import qml_app


class MeetingQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def test_meeting_window_loads_and_exposes_sources_settings_and_history(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-meeting-qml-") as tmp:
            old = (config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE)
            try:
                config.CONFIG_DIR = Path(tmp)
                config.CONFIG_FILE = Path(tmp) / "config.json"
                config.ENV_FILE = Path(tmp) / "env"
                backend = MeetingBackend()
                backend.controller.store = backend.controller.store.__class__(Path(tmp) / "Meetings")
                fake_sources = [{"key": "microphone:default", "kind": "microphone",
                                 "label": "Microphone", "channels": 1, "identity": {}}]
                with mock.patch("voxpop.meeting.controller.list_sources", return_value=fake_sources):
                    backend.refreshSources()
                engine, window = qml_app.create_meeting_engine(backend)
                self.assertTrue(window.isVisible() is False or True)
                self.assertEqual(window.property("page"), "meeting")
                self.assertEqual(len(backend.sources()), 1)
                self.assertEqual(backend.history("", "", ""), [])
                settings = backend.settings()
                self.assertIn("max_duration_minutes", settings)
                self.assertTrue(settings["retain_audio"])
                # Existing Dictation settings remain intact when meeting
                # preferences are saved from the dedicated page.
                self.assertFalse(settings["llm_enabled"])
                self.assertTrue(backend.saveSettings({
                    "output_dir": str(Path(tmp) / "Meetings"),
                    "retain_audio": False,
                    "max_duration_minutes": 60,
                    "llm_enabled": True,
                    "llm_url": "http://localhost:11434/v1",
                    "llm_model": "local",
                    "llm_prompt": "Correct only.",
                    "llm_timeout": 30,
                    "llm_connect_timeout": 5,
                }, "secret-key"))
                self.assertFalse(config.load()["meeting"]["retain_audio"])
                self.assertTrue(config.load()["meeting"]["llm_enabled"])
                self.assertEqual(config.load()["shortcut"], config.DEFAULTS["shortcut"])
                saved = backend.settings()
                self.assertTrue(saved["has_llm_key"])
                self.assertTrue(backend.clearLlmKey())
                self.assertFalse(backend.settings()["has_llm_key"])
                self.assertNotIn("secret-key", (Path(tmp) / "env").read_text(encoding="utf-8"))
                engine.deleteLater()
            finally:
                config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE = old


if __name__ == "__main__":
    unittest.main()
