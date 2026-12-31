import unittest

from PySide6.QtWidgets import QApplication

from voxpop.controller import Controller
from voxpop.core.session import Session


class FakeIme:
    def __init__(self, focused=False):
        self.focused = focused
        self.updates = []

    def is_focused(self):
        return self.focused

    def send_update(self, commit="", preedit="", wait_ack=False, timeout=1.0):
        self.updates.append((commit, preedit))
        return True


class FakeOverlay:
    def __init__(self):
        self.states = []

    def set_state(self, state, message=""):
        self.states.append((state, message))


class ControllerFocusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def _controller(self, focused=False):
        c = Controller.__new__(Controller)
        c.state = "recording"
        c.ime = FakeIme(focused)
        c.overlay = FakeOverlay()
        sess = Session(1, "tinyasr")
        sess.live_mode = True
        sess.prev_engine = "xkb:us::eng"
        c.sess = sess
        return c, sess

    def test_transient_focus_loss_keeps_live_typing(self):
        c, sess = self._controller(focused=False)
        c._on_focus(False)
        self.assertFalse(sess.focus_lost)
        c.ime.focused = True
        c._on_focus(True)
        self.assertFalse(sess.focus_lost)

    def test_commit_during_focus_blip_flushes_on_focus_in(self):
        c, sess = self._controller(focused=False)
        c._on_focus(False)
        c._on_events([{"type": "commit", "words": ["Hello"]},
                      {"type": "partial", "open": ["world"], "tail": []}])
        self.assertEqual(c.ime.updates, [])
        c.ime.focused = True
        c._on_focus(True)
        self.assertEqual(c.ime.updates, [("Hello", " world")])
        self.assertEqual(sess.committed_prefix, "Hello")


if __name__ == "__main__":
    unittest.main()
