import unittest

import numpy as np

from voxpop.audio.recorder import Recorder


class RecorderTapTests(unittest.TestCase):
    def test_on_audio_forwards_float_mono_and_keeps_chunks(self):
        got = []
        rec = Recorder(on_chunk=got.append)
        chunk = (np.array([[16384], [-16384], [0], [8192]], dtype=np.int16))
        rec._on_audio(chunk, 4, None, None)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].dtype, np.float32)
        self.assertEqual(got[0].shape, (4,))
        self.assertAlmostEqual(float(got[0][0]), 0.5, places=6)
        self.assertAlmostEqual(float(got[0][1]), -0.5, places=6)
        self.assertEqual(len(rec.chunks), 1)
        self.assertGreater(rec.level, 0.0)

    def test_callback_exception_does_not_break_capture(self):
        def boom(_chunk):
            raise RuntimeError("bad callback")
        rec = Recorder(on_chunk=boom)
        with self.assertLogs("voxpop.recorder", level="ERROR"):
            rec._on_audio(np.ones((2, 1), dtype=np.int16), 2, None, None)
        self.assertEqual(len(rec.chunks), 1)


if __name__ == "__main__":
    unittest.main()
