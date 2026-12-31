import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

from PySide6.QtWidgets import QApplication

from voxpop import cli
from voxpop import platform as plat
from voxpop.controller import Controller
from voxpop.core import config, models
from voxpop.platform.linux.inserter import WaylandInserter
from voxpop.platform.linux.overlay import OverlayServer
from voxpop.platform.linux.shortcut import GnomeHotkey
from voxpop.platform.windows import ipc as win_ipc
from voxpop.platform.windows.inserter import WindowsInserter, text_code_units
from voxpop.platform.windows.overlay import QtOverlay
from voxpop.platform.windows.shortcut import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    parse_shortcut,
)


class ShortcutTests(unittest.TestCase):
    def test_parse_common_shortcuts(self):
        self.assertEqual(parse_shortcut("Ctrl+Shift+Space"),
                         (MOD_CONTROL | MOD_SHIFT, 0x20))
        self.assertEqual(parse_shortcut("Alt+F4"), (MOD_ALT, 0x73))
        self.assertEqual(parse_shortcut("Ctrl+q"), (MOD_CONTROL, ord("Q")))
        self.assertEqual(parse_shortcut("Ctrl+1"), (MOD_CONTROL, ord("1")))

    def test_parse_rejects_invalid_shortcuts(self):
        for value in ("", "Q", "Ctrl+", "Ctrl+Shift", "Ctrl+A+B", "Ctrl+Nope"):
            with self.assertRaises(ValueError, msg=value):
                parse_shortcut(value)


class InserterTests(unittest.TestCase):
    def test_text_code_units_utf16(self):
        self.assertEqual(text_code_units("Hi"), [0x48, 0x69])
        self.assertEqual(text_code_units("فا"), [0x0641, 0x0627])
        self.assertEqual(text_code_units("\U0001F600"), [0xD83D, 0xDE00])

    def test_inserter_sends_final_text_once_without_clipboard(self):
        sent = []
        inserter = WindowsInserter(sender=sent.append)
        self.assertIsNone(inserter.snapshot())
        inserter.set_clipboard("سلام world")
        self.assertEqual(sent, [])
        inserter.paste()
        inserter.paste()
        self.assertEqual(sent, ["سلام world"])
        self.assertIsNone(inserter.restore(None))


class PlatformFactoryTests(unittest.TestCase):
    @unittest.skipIf(plat.is_windows(), "Linux adapter contract")
    def test_linux_factory_selects_linux_adapters(self):
        self.assertIsInstance(plat.create_overlay(), OverlayServer)
        self.assertIsInstance(plat.create_inserter(), WaylandInserter)
        self.assertIsInstance(plat.create_hotkey(), GnomeHotkey)
        self.assertIsNotNone(plat.create_ime())
        self.assertTrue(hasattr(plat.control_ipc(), "control_socket_path"))

    @unittest.skipUnless(plat.is_windows(), "Windows adapter contract")
    def test_windows_factory_selects_windows_adapters(self):
        from voxpop.platform.windows.inserter import WindowsInserter
        from voxpop.platform.windows.overlay import QtOverlay
        from voxpop.platform.windows.shortcut import WinHotkey

        self.assertIsInstance(plat.create_overlay(), QtOverlay)
        self.assertIsInstance(plat.create_inserter(), WindowsInserter)
        self.assertIsInstance(plat.create_hotkey(), WinHotkey)
        self.assertIsNone(plat.create_ime())
        self.assertTrue(hasattr(plat.control_ipc(), "control_file"))


class WindowsIpcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-winipc-")
        self._old = os.environ.get("VOXPOP_RUNTIME_DIR")
        os.environ["VOXPOP_RUNTIME_DIR"] = self.tmp.name

    def tearDown(self):
        if self._old is None:
            os.environ.pop("VOXPOP_RUNTIME_DIR", None)
        else:
            os.environ["VOXPOP_RUNTIME_DIR"] = self._old
        self.tmp.cleanup()

    def test_control_file_roundtrip_and_dispatch(self):
        received = []
        handle = win_ipc.create_server(received.append)
        try:
            self.assertTrue(win_ipc.control_file().exists())
            info = win_ipc.read_control()
            self.assertIsNotNone(info)
            self.assertGreater(info[0], 0)
            self.assertTrue(win_ipc.send_command("toggle"))
            deadline = time.time() + 2.0
            while time.time() < deadline and not received:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertEqual(received, ["toggle"])
        finally:
            handle.stop()
        self.assertFalse(win_ipc.control_file().exists())
        self.assertFalse(win_ipc.send_command("toggle"))

    def test_wrong_token_is_ignored(self):
        received = []
        handle = win_ipc.create_server(received.append)
        try:
            port, _token = win_ipc.read_control()
            with socket.create_connection(("127.0.0.1", port), timeout=1.0) as sock:
                sock.sendall(b"wrong-token toggle\n")
            deadline = time.time() + 0.3
            while time.time() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertEqual(received, [])
            self.assertTrue(win_ipc.send_command("ping"))
            deadline = time.time() + 2.0
            while time.time() < deadline and not received:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertEqual(received, ["ping"])
        finally:
            handle.stop()


class CliTests(unittest.TestCase):
    def test_frozen_daemon_command_reuses_executable(self):
        fake_exe = r"C:\Users\me\AppData\Local\Programs\VoxPop\VoxPop.exe"
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", fake_exe):
            command, env = cli._daemon_command("settings")
        self.assertEqual(command, [fake_exe, "--cmd", "settings"])
        self.assertIsInstance(env, dict)


class ControllerWindowsModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-ctl-")
        root = Path(self.tmp.name)
        self._old_cache = config.CACHE
        config.CACHE = root / "cache"
        self.overlay = mock.Mock()
        self.sent = []
        self.inserter = WindowsInserter(sender=self.sent.append)
        self._patches = [
            mock.patch.object(plat, "create_overlay", return_value=self.overlay),
            mock.patch.object(plat, "create_ime", return_value=None),
            mock.patch.object(plat, "create_inserter", return_value=self.inserter),
        ]
        for patch in self._patches:
            patch.start()
        self.ctl = Controller()
        self.ctl.state = "idle"

    def tearDown(self):
        self.ctl.shutdown()
        self.app.processEvents()
        for patch in self._patches:
            patch.stop()
        config.CACHE = self._old_cache
        self.tmp.cleanup()

    def test_controller_has_no_ime_and_uses_sendinput_inserter(self):
        self.assertIsNone(self.ctl.ime)
        self.assertIs(self.ctl.inserter, self.inserter)
        self.assertIs(self.ctl.overlay, self.overlay)

    def test_paste_path_types_final_text_without_clipboard(self):
        self.ctl._start_paste("سلام world")
        deadline = time.time() + 3.0
        while time.time() < deadline and self.ctl.state != "success":
            self.app.processEvents()
            time.sleep(0.01)
        self.assertEqual(self.sent, ["سلام world"])
        self.assertEqual(self.ctl.state, "success")
        self.assertIsNone(self.inserter.snapshot())


class QtOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-overlay-")
        root = Path(self.tmp.name)
        self._old = (config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE,
                     models.MODELS_DIR, models.ENV_FILE)
        config.CONFIG_DIR = root / "cfg"
        config.CONFIG_FILE = config.CONFIG_DIR / "config.json"
        config.ENV_FILE = config.CONFIG_DIR / "env"
        models.MODELS_DIR = root / "models"
        models.MODELS_DIR.mkdir()
        models.ENV_FILE = config.ENV_FILE

    def tearDown(self):
        (config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE,
         models.MODELS_DIR, models.ENV_FILE) = self._old
        self.tmp.cleanup()

    def test_overlay_position_respects_available_geometry_and_user_offset(self):
        from PySide6.QtGui import QGuiApplication

        overlay = QtOverlay(dark=False)
        try:
            overlay.show("recording")
            self.app.processEvents()
            window = overlay._window
            self.assertIsNotNone(window)
            self.assertTrue(window.isVisible())
            screen = QGuiApplication.screenAt(
                __import__("PySide6.QtGui", fromlist=["QCursor"]).QCursor.pos()
            ) or QGuiApplication.primaryScreen()
            area = screen.availableGeometry()
            base_y = area.y() + max(0, area.height() - window.height() - 72)
            self.assertEqual(window.y(), base_y)

            cfg = config.load()
            cfg["overlay_offset"] = 80
            config.save(cfg)
            overlay.set_state("processing")
            self.app.processEvents()
            self.assertEqual(window.y(), max(area.y(), base_y - 80))
        finally:
            overlay.stop()
            self.app.processEvents()

    def test_overlay_moves_live_when_offset_changes_without_new_state(self):
        overlay = QtOverlay(dark=False)
        try:
            overlay.show("recording")
            self.app.processEvents()
            window = overlay._window
            self.assertIsNotNone(window)
            from PySide6.QtGui import QCursor, QGuiApplication

            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            area = screen.availableGeometry()
            base_y = area.y() + max(0, area.height() - window.height() - 72)
            self.assertEqual(window.y(), base_y)
            overlay.set_offset(80)
            self.app.processEvents()
            self.assertEqual(window.y(), max(area.y(), base_y - 80))
            overlay.set_offset(0)
            self.app.processEvents()
            self.assertEqual(window.y(), base_y)
        finally:
            overlay.stop()
            self.app.processEvents()

    def test_overlay_lifecycle_and_states(self):
        overlay = QtOverlay(dark=False)
        try:
            overlay.show("recording")
            self.app.processEvents()
            self.assertIsNotNone(overlay._window)
            self.assertEqual(overlay._window.property("state"), "recording")
            overlay.set_level(0.5)
            overlay.set_state("processing")
            self.app.processEvents()
            self.assertEqual(overlay._window.property("state"), "processing")
            self.assertAlmostEqual(overlay._backend.level, 0.5, places=3)
            overlay.error("Microphone unavailable")
            self.app.processEvents()
            self.assertEqual(overlay._window.property("state"), "error")
            overlay.hide()
            self.app.processEvents()
            self.assertFalse(overlay._window.isVisible())
        finally:
            overlay.stop()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
