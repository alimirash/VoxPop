import json
import os
import socket
import tempfile
import time
import unittest

from voxpop.platform.linux.overlay import OverlayServer


@unittest.skipUnless(hasattr(socket, "AF_UNIX") and os.name != "nt", "Unix-domain sockets required")
class OverlayServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vt-overlay-")
        self.path = os.path.join(self.tmp.name, "overlay.sock")
        self.server = OverlayServer(self.path)
        self.server.start()

    def tearDown(self):
        self.server.stop()
        self.tmp.cleanup()

    def _client(self):
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.settimeout(2.0)
        c.connect(self.path)
        return c

    def test_broadcast_show_level_state_hide(self):
        c = self._client()
        time.sleep(0.05)
        self.server.show("recording")
        self.server.set_level(0.4)
        self.server.set_state("processing")
        self.server.hide()
        f = c.makefile("rb")
        msgs = [json.loads(f.readline()) for _ in range(4)]
        self.assertEqual(msgs[0], {"type": "show", "state": "recording", "message": ""})
        self.assertEqual(msgs[1], {"type": "level", "level": 0.4})
        self.assertEqual(msgs[2], {"type": "state", "state": "processing", "message": ""})
        self.assertEqual(msgs[3], {"type": "hide"})
        c.close()

    def test_no_clients_does_not_fail(self):
        self.assertFalse(self.server.send({"type": "hide"}))
        self.server.show()
        self.server.error("boom")
        self.server.set_level(2)
        c = self._client()
        time.sleep(0.05)
        self.assertTrue(self.server.send({"type": "hide"}))
        f = c.makefile("rb")
        self.assertEqual(json.loads(f.readline()), {"type": "hide"})
        c.close()

    def test_level_clamped(self):
        c = self._client()
        time.sleep(0.05)
        self.server.set_level(5.0)
        self.server.set_level(-1.0)
        f = c.makefile("rb")
        self.assertEqual(json.loads(f.readline())["level"], 1.0)
        self.assertEqual(json.loads(f.readline())["level"], 0.0)
        c.close()

    def test_dead_client_removed(self):
        c = self._client()
        time.sleep(0.05)
        self.server.set_level(0.2)
        c.recv(4096)
        c.close()
        time.sleep(0.8)  # client watcher polls with a 0.5 s timeout
        self.assertFalse(self.server.send({"type": "hide"}))


if __name__ == "__main__":
    unittest.main()
