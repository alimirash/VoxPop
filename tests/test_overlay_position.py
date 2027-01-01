import os
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

from voxpop.core import config

ROOT = Path(__file__).resolve().parents[1]


class OverlayOffsetConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-offset-")
        root = Path(self.tmp.name)
        self._old = (config.CONFIG_DIR, config.CONFIG_FILE)
        config.CONFIG_DIR = root / "cfg"
        config.CONFIG_FILE = config.CONFIG_DIR / "config.json"

    def tearDown(self):
        config.CONFIG_DIR, config.CONFIG_FILE = self._old
        self.tmp.cleanup()

    def test_default_and_clamping(self):
        self.assertEqual(config.DEFAULTS["overlay_offset"], 0)
        self.assertEqual(config.overlay_offset(), 0)
        self.assertEqual(config.clamp_overlay_offset(-10), 0)
        self.assertEqual(config.clamp_overlay_offset(1000), 240)
        self.assertEqual(config.clamp_overlay_offset("bad"), 0)
        self.assertEqual(config.clamp_overlay_offset("48"), 48)

    def test_custom_logo_path_prefers_png_and_ignores_missing(self):
        self.assertIsNone(config.logo_path())
        config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        jpg = config.CONFIG_DIR / "logo.jpg"
        jpg.write_bytes(b"jpg")
        self.assertEqual(config.logo_path(), jpg)
        png = config.CONFIG_DIR / "logo.png"
        png.write_bytes(b"png")
        self.assertEqual(config.logo_path(), png)
        svg = config.CONFIG_DIR / "logo.svg"
        svg.write_bytes(b"svg")
        self.assertEqual(config.logo_path(), png)
        png.unlink()
        jpg.unlink()
        self.assertEqual(config.logo_path(), svg)

    def test_roundtrip_and_invalid_saved_value(self):
        cfg = config.load()
        cfg["overlay_offset"] = 96
        config.save(cfg)
        self.assertEqual(config.load()["overlay_offset"], 96)
        self.assertEqual(config.overlay_offset(), 96)
        config.save({"shortcut": "Super+Space", "overlay_offset": 30})
        loaded = config.load()
        self.assertEqual(loaded["overlay_offset"], 30)
        self.assertEqual(loaded["shortcut"], "Super+Space")
        config.CONFIG_FILE.write_text('{"overlay_offset": 9000}', encoding="utf-8")
        self.assertEqual(config.overlay_offset(), 240)


@unittest.skipUnless(shutil.which("node"), "Node.js not installed")
class GnomePlacementMathTests(unittest.TestCase):
    def test_placement_module(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "placement_test.mjs")],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("placement tests passed", proc.stdout)


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "Unix-domain sockets are not available")
class OverlayLiveOffsetTests(unittest.TestCase):
    def test_overlay_server_broadcasts_live_offset_to_connected_extension(self):
        import json
        from voxpop.platform.linux.overlay import OverlayServer

        with tempfile.TemporaryDirectory(prefix="voxpop-overlay-") as td:
            server = OverlayServer(os.path.join(td, "overlay.sock"))
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.start()
            try:
                client.settimeout(2.0)
                client.connect(server.path)
                # Wait for the server's accept loop to register the client.
                for _ in range(50):
                    with server._lock:
                        if server._clients:
                            break
                    import time
                    time.sleep(0.02)
                server.set_offset(96)
                line = client.makefile("r", encoding="utf-8").readline()
                self.assertEqual(json.loads(line), {"type": "offset", "offset": 96})
                server.set_offset(999)
                line = client.makefile("r", encoding="utf-8").readline()
                self.assertEqual(json.loads(line), {"type": "offset", "offset": 240})
            finally:
                client.close()
                server.stop()


class GnomeExtensionWiringTests(unittest.TestCase):
    def test_extension_uses_work_area_dock_struts_and_config_offset(self):
        source = (ROOT / "extension" / "extension.js").read_text(encoding="utf-8")
        self.assertIn("from './placement.js'", source)
        self.assertIn("getWorkAreaForMonitor", source)
        self.assertIn("dashToDockStruts", source)
        self.assertIn("workareas-changed", source)
        self.assertIn("extension-state-changed", source)
        self.assertIn("overlay_offset", source)
        self.assertIn("_resolveMonitorIndex", source)
        self.assertIn("offsetFromMessage", source)
        self.assertIn("case 'offset'", source)
        self.assertIn("this._offset", source)
        controller = (ROOT / "src" / "voxpop" / "controller.py").read_text(encoding="utf-8")
        self.assertIn("open_settings(self.overlay)", controller)
        # The old code positioned from the raw primary-monitor rectangle.
        self.assertNotIn(
            "monitor.y + monitor.height - this._box.height - BOTTOM_GAP", source
        )
        self.assertNotIn("Main.layoutManager.primaryMonitor;\n        if (!monitor)", source)


if __name__ == "__main__":
    unittest.main()
