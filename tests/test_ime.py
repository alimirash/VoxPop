import json
import os
import socket
import tempfile
import threading
import time
import unittest

from voxpop.platform.linux.ibus import ImeServer

try:
    from voxpop.platform.linux.ime_engine import apply_update
    HAS_GI = True
except Exception:  # gi/PyGObject is Linux-only
    apply_update = None
    HAS_GI = False

HAS_UNIX_SOCKETS = hasattr(socket, "AF_UNIX")


class FakeApplier:
    def __init__(self):
        self.ops = []
        self.preedit = ""

    def hide_preedit(self):
        self.ops.append(("hide",))
        self.preedit = ""

    def commit_text(self, text):
        self.ops.append(("commit", text))

    def show_preedit(self, text):
        self.ops.append(("preedit", text))
        self.preedit = text


@unittest.skipUnless(HAS_GI, "gi/IBus bindings are not installed")
class ApplyUpdateTests(unittest.TestCase):
    def test_commit_and_new_preedit_order(self):
        a = FakeApplier()
        apply_update(a, {"commit": "Hello", "preedit": " world"})
        self.assertEqual(a.ops, [("hide",), ("commit", "Hello"), ("preedit", " world")])
        self.assertEqual(a.preedit, " world")

    def test_preedit_replace_only(self):
        a = FakeApplier()
        apply_update(a, {"commit": "", "preedit": "Hel"})
        apply_update(a, {"commit": "", "preedit": "Hello"})
        self.assertEqual(a.ops, [("preedit", "Hel"), ("preedit", "Hello")])

    def test_commit_clears_preedit(self):
        a = FakeApplier()
        apply_update(a, {"commit": "Done.", "preedit": ""})
        self.assertEqual(a.ops, [("hide",), ("commit", "Done.")])
        self.assertEqual(a.preedit, "")

    def test_empty_update_hides(self):
        a = FakeApplier()
        apply_update(a, {"commit": "", "preedit": ""})
        self.assertEqual(a.ops, [("hide",)])


@unittest.skipUnless(HAS_UNIX_SOCKETS and os.name != "nt", "Unix-domain sockets required")
class ImeServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vt-")
        self.path = os.path.join(self.tmp.name, "ime.sock")
        self.server = ImeServer(self.path)
        self.server.start()

    def tearDown(self):
        self.server.stop()
        self.tmp.cleanup()

    def _connect_client(self):
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.connect(self.path)
        return c

    def _send_line(self, c, obj):
        c.sendall((json.dumps(obj) + "\n").encode())

    def test_focus_and_update_ack(self):
        c = self._connect_client()
        got = []

        def client():
            f = c.makefile("rb")
            self._send_line(c, {"type": "hello", "pid": 1})
            self._send_line(c, {"type": "focus_in"})
            line = f.readline()
            msg = json.loads(line)
            got.append(msg)
            self._send_line(c, {"type": "ack", "seq": msg["seq"]})

        t = threading.Thread(target=client, daemon=True)
        t.start()
        self.assertTrue(self.server.wait_focused(2.0))
        ok = self.server.send_update("Hello", " world", wait_ack=True, timeout=2.0)
        self.assertTrue(ok)
        t.join(timeout=2.0)
        self.assertEqual(got[0]["type"], "update")
        self.assertEqual(got[0]["commit"], "Hello")
        self.assertEqual(got[0]["preedit"], " world")
        c.close()

    def test_disconnected_send_fails(self):
        self.assertFalse(self.server.send_update("x", ""))
        c = self._connect_client()
        time.sleep(0.05)
        c.close()
        time.sleep(0.1)
        self.assertFalse(self.server.is_connected())

    def test_reset_keeps_focus(self):
        focus = []
        self.server.stop()
        self.server = ImeServer(self.path, on_focus=focus.append)
        self.server.start()
        c = self._connect_client()
        try:
            self._send_line(c, {"type": "hello", "pid": 1})
            self._send_line(c, {"type": "focus_in"})
            self.assertTrue(self.server.wait_focused(2.0))
            self._send_line(c, {"type": "reset"})
            time.sleep(0.15)
            self.assertTrue(self.server.is_focused())
            self.assertEqual(focus, [True])
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
