import math
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

from voxpop.meeting.diarization import SpeakerClusterer, speaker_feature
from voxpop.meeting.pipeline import ASR_RATE, MeetingTranscriber, _FileReader


def write_audio(path: Path, chunks: list[tuple[float, float]], rate: int = 48000) -> None:
    """Write alternating (seconds, amplitude) PCM16 chunks."""
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    for seconds, amplitude in chunks:
        count = int(seconds * rate)
        t = np.arange(count, dtype=np.float64) / rate
        samples = (np.sin(2 * math.pi * 220 * t) * amplitude * 32767).astype("<i2")
        parts.append(samples.tobytes())
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(b"".join(parts))


class SegmenterTests(unittest.TestCase):
    def test_reads_only_new_audio_and_finds_bounded_utterances(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-pipeline-") as tmp:
            path = Path(tmp) / "mic.wav"
            write_audio(path, [(0.5, 0.1), (1.0, 0.0), (0.4, 0.1), (1.0, 0.0)])
            reader = _FileReader(path, "microphone", 1000)
            found = []
            for _ in range(50):
                found.extend(reader.read_available(finishing=True))
                if len(found) >= 2:
                    break
            self.assertEqual(len(found), 2)
            first, second = found
            self.assertEqual(first[0], 1000)
            # The second starts after the first utterance and a silent gap, never
            # at the start of the newly appended chunk by arrival time.
            self.assertGreater(second[0], first[0] + 700)
            self.assertLess(first[2].size, ASR_RATE * 31)
            self.assertEqual(first[2].dtype, np.float32)
            # A second pass must not re-read completed audio.
            self.assertEqual(reader.read_available(finishing=True), [])


    def test_finishing_backlog_reads_past_leading_silence(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-pipeline-") as tmp:
            root = Path(tmp)
            write_audio(root / "Audio" / "01.wav", [(2.5, 0.0), (0.4, 0.1), (1.0, 0.0)])

            class FakeBackend:
                def __init__(self, _language):
                    pass

                def open(self):
                    return None

                def transcribe(self, samples):
                    return "backlog speech"

                def close(self):
                    return None

            items = []
            errors = []
            worker = MeetingTranscriber(
                root, "en", "tinyasr",
                [{"path": "Audio/01.wav", "start_ms": 0, "source": "microphone"}],
                set(), items.append, errors.append,
            )
            with mock.patch("voxpop.meeting.pipeline.LocalBackend", FakeBackend):
                worker.request_finish()
                worker.start()
                self.assertTrue(worker.done.wait(5))
            self.assertEqual(errors, [])
            self.assertEqual([item["text"] for item in items], ["backlog speech"])
            self.assertGreaterEqual(items[0]["start_ms"], 2100)
            self.assertGreater(items[0]["end_ms"], items[0]["start_ms"])

    def test_forced_split_has_no_overlapping_preroll(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-pipeline-") as tmp:
            path = Path(tmp) / "long.wav"
            write_audio(path, [(31.0, 0.1)])
            reader = _FileReader(path, "system", 0)
            found = []
            for _ in range(100):
                found.extend(reader.read_available(True))
            self.assertGreaterEqual(len(found), 2)
            self.assertEqual(found[0][0], 0)
            self.assertLessEqual(abs(found[1][0] - found[0][1]), 20)
            for start, end, samples in found:
                self.assertGreater(end, start)
                self.assertLessEqual(samples.size, ASR_RATE * 30)

    def test_integer_decimation_averages_groups_without_losing_tail(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-pipeline-") as tmp:
            path = Path(tmp) / "tone.wav"
            rate = 48000
            count = rate  # exactly 1 second
            t = np.arange(count, dtype=np.float64) / rate
            samples = (np.sin(2 * math.pi * 220 * t) * 0.1 * 32767).astype("<i2")
            with wave.open(str(path), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(rate)
                out.writeframes(samples.tobytes())
            reader = _FileReader(path, "microphone", 0)
            for _ in range(3):
                reader.read_available(True)
            self.assertEqual(reader.samples_seen, 48000)
            # Mono frame count from resampling is exactly 16000, not 15999/16001.
            self.assertEqual(reader._raw_pending.size, 0)
            self.assertTrue(reader.finished)

    def test_long_speech_without_pause_is_split_to_bound_memory(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-pipeline-") as tmp:
            path = Path(tmp) / "long.wav"
            write_audio(path, [(31.0, 0.1)])
            reader = _FileReader(path, "system", 0)
            found = []
            for _ in range(100):
                found.extend(reader.read_available(finishing=True))
            self.assertGreaterEqual(len(found), 2)
            for start, end, samples in found:
                self.assertLessEqual(samples.size, ASR_RATE * 30)


class TranscriberTests(unittest.TestCase):
    def test_worker_emits_stable_segments_and_does_not_repeat_known_audio(self):
        class FakeBackend:
            def __init__(self, _language):
                self.calls = 0
                self.closed = False

            def open(self):
                return None

            def transcribe(self, _samples):
                self.calls += 1
                return "hello there"

            def close(self):
                self.closed = True

        with tempfile.TemporaryDirectory(prefix="voxpop-worker-") as tmp:
            root = Path(tmp)
            write_audio(root / "Audio" / "01-microphone.wav", [(0.4, 0.1), (1.0, 0.0)])
            items = []
            errors = []
            worker = MeetingTranscriber(
                root, "en", "tinyasr",
                [{"path": "Audio/01-microphone.wav", "start_ms": 200, "source": "microphone"}],
                set(), items.append, errors.append,
            )
            with mock.patch("voxpop.meeting.pipeline.LocalBackend", FakeBackend):
                worker.request_finish()
                worker.start()
                self.assertTrue(worker.done.wait(5))
            self.assertEqual(errors, [])
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["text"], "hello there")
            self.assertGreaterEqual(items[0]["start_ms"], 200)
            self.assertLess(items[0]["start_ms"], 800)
            self.assertIn("cluster", items[0])
            # A retry with the emitted id known must not duplicate the segment.
            again = MeetingTranscriber(
                root, "en", "tinyasr",
                [{"path": "Audio/01-microphone.wav", "start_ms": 200, "source": "microphone"}],
                {items[0]["id"]}, items.append, errors.append,
            )
            with mock.patch("voxpop.meeting.pipeline.LocalBackend", FakeBackend):
                again.request_finish()
                again.start()
                self.assertTrue(again.done.wait(5))
            self.assertEqual(len(items), 1)

    def test_backend_failure_preserves_audio_and_reports_stage_error(self):
        class BrokenBackend:
            def __init__(self, _language):
                pass

            def open(self):
                raise RuntimeError("model unavailable")

            def close(self):
                pass

        with tempfile.TemporaryDirectory(prefix="voxpop-worker-") as tmp:
            root = Path(tmp)
            write_audio(root / "Audio" / "01.wav", [(0.3, 0.1)])
            errors = []
            worker = MeetingTranscriber(
                root, "en", "tinyasr", [], set(), lambda _item: None, errors.append,
            )
            with mock.patch("voxpop.meeting.pipeline.LocalBackend", BrokenBackend):
                worker.request_finish()
                worker.start()
                self.assertTrue(worker.done.wait(5))
            self.assertTrue(worker.failed.is_set())
            self.assertTrue(errors)
            self.assertTrue((root / "Audio" / "01.wav").is_file())


class DiarizationTests(unittest.TestCase):
    def test_features_are_bounded_and_clustering_does_not_grow_without_limit(self):
        rng = np.random.default_rng(1)
        samples = (rng.standard_normal(ASR_RATE * 5) * 0.1).astype(np.float32)
        feature = speaker_feature(samples)
        self.assertIsNotNone(feature)
        self.assertEqual(feature.dtype, np.float32)
        clusterer = SpeakerClusterer()
        for _ in range(40):
            clusterer.assign(samples[:ASR_RATE * 3])
        self.assertLessEqual(len(clusterer.centroids), 16)

    def test_silence_does_not_create_a_speaker(self):
        clusterer = SpeakerClusterer()
        self.assertIsNone(clusterer.assign(np.zeros(ASR_RATE, dtype=np.float32)))
        self.assertEqual(clusterer.centroids, [])


if __name__ == "__main__":
    unittest.main()
