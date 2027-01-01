import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from voxpop.meeting.dedup import _acoustic_echo, find_echo_segment_ids


def write_wav(path: Path, samples: np.ndarray, rate: int = 48000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(pcm.tobytes())


class DuplicateDetectionTests(unittest.TestCase):
    def test_matching_waveforms_with_small_delay_are_echoes(self):
        rng = np.random.default_rng(5)
        system = (rng.standard_normal(16000) * 0.1).astype(np.float32)
        delay = 320  # 40 ms at 8 kHz
        mic = np.concatenate((np.zeros(delay, dtype=np.float32), system[:system.size - delay] * 0.35))
        self.assertTrue(_acoustic_echo(mic, system))

    def test_local_speech_mixed_with_echo_is_preserved(self):
        rng = np.random.default_rng(5)
        system = (rng.standard_normal(16000) * 0.1).astype(np.float32)
        local = (rng.standard_normal(16000) * 0.14).astype(np.float32)
        mic = system * 0.35 + local
        self.assertFalse(_acoustic_echo(mic, system))

    def test_text_alone_never_marks_an_independent_utterance(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-dedup-") as tmp:
            root = Path(tmp)
            rng = np.random.default_rng(9)
            write_wav(root / "Audio" / "01-microphone.wav", rng.standard_normal(48000) * 0.1)
            write_wav(root / "Audio" / "02-system.wav", rng.standard_normal(48000) * 0.1)
            state = {
                "audio_sources": [
                    {"path": "Audio/01-microphone.wav", "start_ms": 0},
                    {"path": "Audio/02-system.wav", "start_ms": 0},
                ],
                "segments": [
                    {"id": "mic", "source": "microphone", "audio_file": "Audio/01-microphone.wav",
                     "start_ms": 100, "end_ms": 900, "text": "yes exactly"},
                    {"id": "remote", "source": "system", "audio_file": "Audio/02-system.wav",
                     "start_ms": 100, "end_ms": 900, "text": "yes exactly"},
                ],
            }
            self.assertEqual(find_echo_segment_ids(state, root), set())

    def test_echo_mark_only_hides_working_copy_not_raw(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-dedup-") as tmp:
            root = Path(tmp)
            rng = np.random.default_rng(2)
            strokes = rng.standard_normal(40000) * 0.1
            system = np.zeros(48000, dtype=np.float32)
            system[4000:4000 + 40000] = strokes
            mic = np.zeros(48000, dtype=np.float32)
            mic[4800:4800 + 40000] = strokes * 0.4
            write_wav(root / "Audio" / "01-microphone.wav", mic)
            write_wav(root / "Audio" / "02-system.wav", system)
            state = {
                "audio_sources": [
                    {"path": "Audio/01-microphone.wav", "start_ms": 0},
                    {"path": "Audio/02-system.wav", "start_ms": 0},
                ],
                "segments": [
                    {"id": "mic", "source": "microphone", "audio_file": "Audio/01-microphone.wav",
                     "start_ms": 80, "end_ms": 880, "text": "this is a test"},
                    {"id": "remote", "source": "system", "audio_file": "Audio/02-system.wav",
                     "start_ms": 80, "end_ms": 880, "text": "this is a test"},
                ],
            }
            self.assertEqual(find_echo_segment_ids(state, root), {"mic"})


if __name__ == "__main__":
    unittest.main()
