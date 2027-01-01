import os
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

from PySide6.QtGui import QGuiApplication

from voxpop.core import config
from voxpop.meeting import controller as meeting_controller
from voxpop.meeting import llm, mix, model
from voxpop.meeting.controller import (
    CRITICAL_DISK_BYTES, WARN_DISK_BYTES, MeetingController, meeting_recording_active,
)
from voxpop.meeting.store import SessionStore
from voxpop.meeting.wav import WavWriter
from voxpop.ui.meeting_backend import MeetingBackend


def write_pcm(path: Path, seconds: float, amplitude: float = 0.1, rate: int = 48000,
              channels: int = 1, freq: float = 220.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = int(seconds * rate)
    t = np.arange(count, dtype=np.float64) / rate
    mono = (np.sin(2 * np.pi * freq * t) * amplitude * 32767).astype("<i2")
    if channels > 1:
        mono = np.repeat(mono[:, None], channels, axis=1).reshape(-1)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(mono.tobytes())


class FakeCapture:
    instances: list["FakeCapture"] = []

    def __init__(self, session_path, on_event=None):
        self.session_path = Path(session_path)
        self.on_event = on_event
        self.sources = []
        self.stop_calls = 0
        self.duration_ms = 0
        self.started = False
        self.raise_on_start: Exception | None = None
        FakeCapture.instances.append(self)

    def start(self, sources):
        if self.raise_on_start is not None:
            raise self.raise_on_start
        self.started = True
        self.sources = list(sources)
        for index, source in enumerate(sources):
            kind = source.get("kind", "source")
            relative = f"Audio/{index + 1:02d}-{kind}.wav"
            write_pcm(self.session_path / relative, 0.15)
            self.on_event("audio_file", {
                "path": relative, "start_ms": 0, "source": kind,
            })

    def elapsed_ms(self):
        return int(self.duration_ms)

    def stop(self):
        self.stop_calls += 1
        return 0

    def emit(self, event, data):
        self.on_event(event, data)


class FakeTranscriber:
    instances: list["FakeTranscriber"] = []

    def __init__(self, session_path, language, backend, sources, known_ids,
                 on_segment, on_error, cloud_url=None, cloud_model=None, on_done=None):
        self.session_path = session_path
        self.language = language
        self.backend = backend
        self.sources = list(sources)
        self.known_ids = set(known_ids)
        self.on_segment = on_segment
        self.on_error = on_error
        self.on_done = on_done
        self.started = False
        self.finish_requested = False
        self.stop_requested = False
        self.added = []
        FakeTranscriber.instances.append(self)

    def start(self):
        self.started = True

    def add_source(self, item):
        self.added.append(item)
        self.sources.append(item)

    def request_finish(self):
        self.finish_requested = True

    def request_stop(self):
        self.stop_requested = True

    def segment(self, **item):
        self.on_segment(item)

    def fail(self, message):
        self.on_error(message)

    def done(self):
        if self.on_done is not None:
            self.on_done()


class MeetingControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.sources = [
            {"key": "microphone:default", "kind": "microphone", "label": "Microphone",
             "backend": "fake", "channels": 1, "identity": {}},
            {"key": "system:default", "kind": "system", "label": "All system audio",
             "backend": "fake", "channels": 1, "identity": {}},
        ]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-meeting-controller-")
        root = Path(self.tmp.name)
        self.old_config = (config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE)
        config.CONFIG_DIR = root / "cfg"
        config.CONFIG_FILE = config.CONFIG_DIR / "config.json"
        config.ENV_FILE = config.CONFIG_FILE.parent / "env"
        config.set_meeting({"retain_audio": True, "llm_enabled": False,
                            "max_duration_minutes": 180})
        FakeCapture.instances = []
        FakeTranscriber.instances = []
        self.patches = [
            mock.patch.object(meeting_controller, "AudioCapture", FakeCapture),
            mock.patch.object(meeting_controller, "MeetingTranscriber", FakeTranscriber),
            mock.patch.object(meeting_controller, "list_sources", return_value=self.sources),
            mock.patch.object(meeting_controller, "notify"),
        ]
        for patch in self.patches:
            patch.start()
        self.notify = meeting_controller.notify
        self.store = SessionStore(root / "Meetings")
        self.controller = MeetingController(store=self.store)
        self.root = root

    def tearDown(self):
        self.controller._timer.stop()
        self.controller._render_timer.stop()
        self.controller.shutdown()
        for patch in reversed(self.patches):
            patch.stop()
        self.app.processEvents()
        (config.CONFIG_DIR, config.CONFIG_FILE, config.ENV_FILE) = self.old_config
        self.tmp.cleanup()

    def wait(self, predicate, timeout=4.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.01)
        self.app.processEvents()
        return bool(predicate())

    def start_system(self):
        self.assertTrue(self.controller.start("en", self.sources[1]))
        self.assertEqual([s["kind"] for s in FakeCapture.instances[-1].sources],
                         ["microphone", "system"])
        self.assertTrue(meeting_recording_active())
        return FakeCapture.instances[-1], FakeTranscriber.instances[-1]

    def stop_and_finish(self, capture, transcriber, emit_done=True):
        self.controller.stop()
        self.assertTrue(self.wait(lambda: not self.controller.recording and not self.controller._stopping))
        self.assertEqual(capture.stop_calls, 1)
        self.assertTrue(transcriber.finish_requested)
        if emit_done:
            transcriber.done()
        self.assertTrue(self.wait(lambda: not self.controller._mix_running))
        self.assertTrue(self.wait(lambda: not self.controller.busy_processing))

    def test_start_stop_builds_mix_and_completes_without_llm(self):
        capture, transcriber = self.start_system()
        self.assertTrue(self.controller.recording)
        self.assertEqual(len(self.controller.state["audio_sources"]), 2)
        transcriber.segment(id="seg_one", source="microphone",
                            audio_file="Audio/01-microphone.wav", start_ms=0, end_ms=400,
                            text="hello world", cluster=0)
        self.assertEqual(len(self.controller.current()["segments"]), 1)
        self.assertTrue(self.controller.current()["segments"][0]["speaker"])
        self.assertTrue(self.controller.busy_processing)
        self.stop_and_finish(capture, transcriber)
        self.assertTrue(self.wait(lambda: model.derive_status(self.controller.state) == "Completed"))
        state = self.controller.state
        self.assertEqual(state["stages"]["transcription"]["state"], "done")
        self.assertEqual(state["stages"]["deduplication"]["state"], "done")
        self.assertEqual(state["stages"]["correction"]["state"], "done")
        self.assertFalse(meeting_recording_active())
        # LLM correction is opt-in; completion never marks the meeting failed.
        self.assertTrue((self.controller.path / "Audio.wav").is_file())
        self.assertTrue((self.controller.path / "Meeting-Raw.md").is_file())
        self.assertIn("hello world", (self.controller.path / "Meeting.md").read_text(encoding="utf-8"))
        # Original stems remain when retention is enabled.
        self.assertTrue((self.controller.path / "Audio" / "01-microphone.wav").is_file())
        messages = [call.args[1] for call in self.notify.call_args_list]
        self.assertIn("The meeting transcript is ready.", messages)

    def test_failure_preserves_audio_and_retry_completes_and_prunes(self):
        config.set_meeting({"retain_audio": False})
        capture, transcriber = self.start_system()
        transcriber.fail("model unavailable")
        self.assertEqual(self.controller.state["stages"]["transcription"]["state"], "failed")
        self.assertIn("Live transcription stopped", self.controller.state["attention"])
        self.assertTrue(self.controller.recording)
        # The failed worker finishing must not confuse the capture lifecycle.
        self.stop_and_finish(capture, transcriber)
        self.assertEqual(model.derive_status(self.controller.state), "Failed")
        self.assertTrue((self.controller.path / "Audio" / "01-microphone.wav").is_file())
        self.assertTrue((self.controller.path / "Audio.wav").is_file())
        # Retry from retained audio with a fresh worker.
        previous = len(FakeTranscriber.instances)
        self.assertTrue(self.controller.retry_processing())
        retry = FakeTranscriber.instances[-1]
        self.assertEqual(len(FakeTranscriber.instances), previous + 1)
        self.assertEqual(self.controller.state["stages"]["transcription"]["state"], "running")
        # Guard against concurrent retries/start while processing.
        self.assertFalse(self.controller.retry_processing())
        self.assertFalse(self.controller.start("en", self.sources[1]))
        retry.segment(id="seg_retry", source="microphone",
                      audio_file="Audio/01-microphone.wav", start_ms=0, end_ms=400,
                      text="retried speech", cluster=0)
        retry.done()
        self.assertTrue(self.wait(lambda: model.derive_status(self.controller.state) == "Completed"))
        self.assertTrue(self.wait(lambda: not self.controller.busy_processing))
        # Retention disabled: audio is deleted only after successful completion.
        self.assertFalse((self.controller.path / "Audio" / "01-microphone.wav").exists())
        self.assertFalse((self.controller.path / "Audio.wav").exists())
        self.assertTrue(self.controller.state.get("audio_pruned"))
        self.assertEqual(self.controller.state["audio_files"], [])
        self.assertTrue((self.controller.path / "Meeting-Raw.md").is_file())

    def test_capture_start_failure_is_not_left_busy(self):
        with mock.patch.object(FakeCapture, "start", side_effect=RuntimeError("no device")):
            self.assertFalse(self.controller.start("en", self.sources[1]))
        self.assertFalse(self.controller.recording)
        self.assertFalse(self.controller.busy_processing)
        self.assertEqual(self.controller.state["stages"]["transcription"]["state"], "failed")
        self.assertEqual(self.controller.state["stages"]["diarization"]["state"], "failed")
        self.assertEqual(self.controller.state["stages"]["deduplication"]["state"], "done")
        self.assertFalse(meeting_recording_active())

    def test_source_loss_continues_and_duration_warns_without_stopping(self):
        config.set_meeting({"max_duration_minutes": 1})
        capture, transcriber = self.start_system()
        capture.emit("source_lost", {"source": "system:default", "message": "disconnected"})
        self.assertTrue(self.controller.recording)
        self.assertEqual(len(self.controller.state["capture"]["gaps"]), 1)
        self.assertIn("disconnected", self.controller.state["attention"])
        capture.duration_ms = 61_000
        with mock.patch.object(meeting_controller.shutil, "disk_usage",
                               return_value=mock.Mock(free=10 ** 12)):
            self.controller._tick()
        self.assertTrue(self.controller.recording)
        self.assertIn("longer than the configured duration", self.controller.state["attention"])
        self.stop_and_finish(capture, transcriber)
        self.assertEqual(capture.stop_calls, 1)

    def test_disk_warning_and_critical_check_and_event(self):
        capture, transcriber = self.start_system()
        with mock.patch.object(meeting_controller.shutil, "disk_usage",
                               return_value=mock.Mock(free=WARN_DISK_BYTES - 1)):
            self.controller._last_disk_check = 0
            self.controller._tick()
        self.assertTrue(self.controller.recording)
        self.assertIn("Disk space is low", self.controller.state["attention"])
        with mock.patch.object(meeting_controller.shutil, "disk_usage",
                               return_value=mock.Mock(free=CRITICAL_DISK_BYTES - 1)):
            self.controller._last_disk_check = 0
            self.controller._tick()
        self.assertTrue(self.wait(lambda: capture.stop_calls == 1))
        self.assertTrue(self.wait(lambda: not self.controller.recording and not self.controller._stopping))
        if self.controller.transcriber is not None:
            self.controller.transcriber.done()
        self.assertTrue(self.wait(lambda: not self.controller._mix_running))
        # A disk-full capture event also finalizes rather than corrupting state.
        controller2 = MeetingController(store=self.store)
        self.controller = controller2
        capture2, _ = self.start_system()
        capture2.emit("disk_full", {"source": "microphone:default", "message": "No space left"})
        self.assertTrue(self.wait(lambda: capture2.stop_calls == 1))
        self.assertTrue(self.wait(lambda: not self.controller.recording and not self.controller._stopping))
        if self.controller.transcriber is not None:
            self.controller.transcriber.done()
        self.assertTrue(self.wait(lambda: not self.controller._mix_running))

    def test_audio_file_event_is_registered_once_and_metadata_updated(self):
        capture, transcriber = self.start_system()
        relative = "Audio/01-microphone-002.wav"
        write_pcm(self.controller.path / relative, 0.1)
        capture.emit("audio_file", {"path": relative, "start_ms": 4000, "source": "microphone"})
        capture.emit("audio_file", {"path": relative, "start_ms": 4000, "source": "microphone"})
        state = self.controller.state
        found = [item for item in state["audio_sources"] if item["path"] == relative]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["start_ms"], 4000)
        self.assertEqual(state["audio_files"].count(relative), 1)
        self.assertEqual(sum(1 for item in transcriber.sources if item["path"] == relative), 1)
        self.stop_and_finish(capture, transcriber)

    def test_recovery_repairs_headers_stages_and_duration(self):
        path, state = self.store.create("en", "tinyasr", [{"kind": "microphone", "label": "Mic"}])
        state["stages"]["transcription"]["state"] = "running"
        state["stages"]["diarization"]["state"] = "running"
        state["stages"]["deduplication"]["state"] = "queued"
        (path / "Audio").mkdir()
        first = path / "Audio" / "01-microphone.wav"
        writer = WavWriter(first, channels=1, rate=48000)
        writer.write(b"\x00\x00" * 4800)  # 0.1 s
        writer.close()
        # Simulate a crashed header left with zero sizes.
        data = bytearray(first.read_bytes())
        data[4:8] = b"\x00\x00\x00\x00"
        data[40:44] = b"\x00\x00\x00\x00"
        first.write_bytes(data)
        second = path / "Audio" / "01-microphone-002.wav"
        writer2 = WavWriter(second, channels=1, rate=48000)
        writer2.write(b"\x00\x00" * 9600)  # 0.2 s
        writer2.close()
        (path / "Audio.wav.tmp").write_bytes(b"partial")
        self.store.save(path, state)
        found = self.controller.recover()
        self.assertEqual(len(found), 1)
        recovered = self.store.load(path)
        self.assertFalse(recovered["recording"]["active"])
        self.assertEqual(recovered["stages"]["transcription"]["state"], "failed")
        self.assertEqual(recovered["stages"]["diarization"]["state"], "failed")
        self.assertEqual(recovered["stages"]["deduplication"]["state"], "done")
        self.assertEqual(recovered["stages"]["correction"]["state"], "idle")
        self.assertIn("VoxPop stopped unexpectedly", recovered["attention"])
        self.assertFalse((path / "Audio.wav.tmp").exists())
        self.assertEqual(len(recovered["audio_sources"]), 2)
        self.assertIn("Audio/01-microphone-002.wav", recovered["audio_files"])
        self.assertGreaterEqual(recovered["duration_ms"], 300)
        with wave.open(str(first), "rb") as wav:
            self.assertEqual(wav.getnframes(), 4800)
            self.assertEqual(wav.readframes(4800), b"\x00\x00" * 4800)
        self.assertEqual(self.store.recoverable(), [])

    def test_correction_approval_skips_later_manual_edits(self):
        path, state = self.store.create("en", "tinyasr", [{"kind": "microphone", "label": "Mic"}])
        model.mark_recording(state, False, 1000)
        for name in ("transcription", "diarization", "deduplication", "correction"):
            model.set_stage(state, name, "done")
        speaker = model.ensure_speaker(state)
        first = model.add_segment(state, "helo wrld", 0, 1000, speaker_id=speaker["id"])
        second = model.add_segment(state, "secnd line", 1200, 2000, speaker_id=speaker["id"])
        self.store.save(path, state)
        self.store.render(path, state)
        self.assertTrue(self.controller.open_session(str(path)))
        proposal = {
            "id": "cor_1", "created_at": model.utc_now(), "status": "pending",
            "items": [
                {"segment_id": first["id"], "before": "helo wrld", "after": "hello world",
                 "revision": first["revision"]},
                {"segment_id": second["id"], "before": "secnd line", "after": "second line",
                 "revision": second["revision"]},
            ],
        }
        with mock.patch.object(meeting_controller.llm, "build_proposal", return_value=proposal):
            self.assertTrue(self.controller.request_correction())
            self.assertTrue(self.wait(
                lambda: self.controller.state["stages"]["correction"]["state"] == "awaiting"))
        # A manual edit while waiting invalidates only that proposed item.
        self.assertTrue(self.controller.edit_segment(first["id"], "my manual wording", first["revision"]))
        self.assertTrue(self.controller.approve_correction())
        current = {item["id"]: item for item in self.controller.state["segments"]}
        self.assertEqual(current[first["id"]]["working_text"], "my manual wording")
        self.assertEqual(current[first["id"]]["text"], "helo wrld")
        self.assertEqual(current[second["id"]]["working_text"], "second line")
        self.assertEqual(current[second["id"]]["text"], "secnd line")
        raw_text = (path / "Meeting-Raw.md").read_text(encoding="utf-8")
        working_text = (path / "Meeting.md").read_text(encoding="utf-8")
        self.assertIn("helo wrld", raw_text)
        self.assertIn("secnd line", raw_text)
        self.assertNotIn("second line", raw_text)
        self.assertIn("my manual wording", working_text)
        self.assertIn("second line", working_text)
        self.assertEqual(model.derive_status(self.controller.state), "Completed")
        # Atomic update rejects stale revisions and changes text+speaker once.
        self.assertFalse(self.controller.update_segment(
            first["id"], "stale", speaker["id"], first["revision"]))
        new_speaker = model.ensure_speaker(self.controller.state)
        rev = current[first["id"]]["revision"]
        self.assertTrue(self.controller.update_segment(
            first["id"], "atomic text", new_speaker["id"], rev))
        updated = next(item for item in self.controller.state["segments"] if item["id"] == first["id"])
        self.assertEqual(updated["working_text"], "atomic text")
        self.assertEqual(updated["speaker_id"], new_speaker["id"])
        self.assertEqual(updated["revision"], rev + 1)

    def test_correction_failure_is_retryable_and_audio_kept_until_success(self):
        config.set_meeting({"retain_audio": False})
        path, state = self.store.create("en", "tinyasr", [{"kind": "microphone", "label": "Mic"}],
                                        retain_audio=False)
        model.mark_recording(state, False, 1000)
        for name in ("transcription", "diarization", "deduplication"):
            model.set_stage(state, name, "done")
        model.set_stage(state, "correction", "done")
        (path / "Audio").mkdir()
        write_pcm(path / "Audio" / "01-microphone.wav", 0.1)
        state["audio_files"] = ["Audio/01-microphone.wav"]
        state["audio_sources"] = [{"path": "Audio/01-microphone.wav", "start_ms": 0,
                                   "source": "microphone"}]
        model.add_segment(state, "helo", 0, 500)
        write_pcm(path / "Audio.wav", 0.1)
        self.store.save(path, state)
        self.assertTrue(self.controller.open_session(str(path)))
        with mock.patch.object(meeting_controller.llm, "build_proposal",
                               side_effect=llm.CorrectionError("unreachable")):
            self.assertTrue(self.controller.request_correction())
            self.assertTrue(self.wait(
                lambda: self.controller.state["stages"]["correction"]["state"] == "failed"))
        self.assertEqual(model.derive_status(self.controller.state), "Failed")
        self.assertIn("Correction could not run", self.controller.state["attention"])
        self.assertTrue((path / "Audio" / "01-microphone.wav").is_file())
        with mock.patch.object(meeting_controller.llm, "build_proposal",
                               return_value=model.propose_correction(self.controller.state, {})):
            self.assertTrue(self.controller.request_correction())
            self.assertTrue(self.wait(
                lambda: self.controller.state["stages"]["correction"]["state"] == "done"))
        self.assertEqual(model.derive_status(self.controller.state), "Completed")
        self.assertFalse((path / "Audio" / "01-microphone.wav").exists())

    def test_mix_failure_keeps_source_audio_even_when_retention_is_disabled(self):
        config.set_meeting({"retain_audio": False})
        with mock.patch.object(meeting_controller.mix, "build_mix", return_value=None):
            capture, transcriber = self.start_system()
            transcriber.segment(id="seg_mix_fail", source="microphone",
                                audio_file="Audio/01-microphone.wav", start_ms=0, end_ms=400,
                                text="hello", cluster=0)
            self.stop_and_finish(capture, transcriber)
            self.assertTrue(self.wait(lambda: model.derive_status(self.controller.state) == "Completed"))
        self.assertFalse((self.controller.path / "Audio.wav").exists())
        self.assertTrue((self.controller.path / "Audio" / "01-microphone.wav").is_file())
        self.assertFalse(self.controller.state.get("audio_pruned"))
        self.assertIn("source recordings were kept", self.controller.state["attention"])

    def test_open_session_rebuilds_missing_mix_after_interrupted_mix_tmp(self):
        path, state = self.store.create("en", "tinyasr", [{"kind": "microphone", "label": "Mic"}])
        model.mark_recording(state, False, 1000)
        for name in ("transcription", "diarization", "deduplication", "correction"):
            model.set_stage(state, name, "done")
        (path / "Audio").mkdir()
        write_pcm(path / "Audio" / "01-microphone.wav", 0.2)
        state["audio_files"] = ["Audio/01-microphone.wav"]
        state["audio_sources"] = [{"path": "Audio/01-microphone.wav", "start_ms": 0,
                                   "source": "microphone"}]
        model.add_segment(state, "hello", 0, 400)
        (path / "Audio.wav.tmp").write_bytes(b"interrupted")
        self.store.save(path, state)
        self.assertIn(path, self.store.recoverable())
        recovered = self.controller.recover()
        self.assertEqual([item["path"] for item in recovered], [str(path)])
        self.assertFalse((path / "Audio.wav.tmp").exists())
        state = self.store.load(path)
        self.assertIn("Audio.wav was interrupted", state["attention"])
        self.assertTrue(self.controller.open_session(str(path)))
        self.assertTrue(self.wait(lambda: not self.controller._mix_running))
        self.assertTrue((path / "Audio.wav").is_file())
        self.assertEqual(model.derive_status(self.controller.state), "Completed")

    def test_automatic_llm_correction_is_opt_in_and_waits_for_approval(self):
        config.set_meeting({"retain_audio": False, "llm_enabled": True})
        with mock.patch.object(
            meeting_controller.llm, "build_proposal",
            side_effect=lambda snapshot, *_args: model.propose_correction(
                snapshot, {"seg_auto": "hello world"}),
        ):
            capture, transcriber = self.start_system()
            transcriber.segment(id="seg_auto", source="microphone",
                                audio_file="Audio/01-microphone.wav", start_ms=0, end_ms=400,
                                text="helo wrld", cluster=0)
            self.stop_and_finish(capture, transcriber)
            self.assertTrue(self.wait(
                lambda: self.controller.state["stages"]["correction"]["state"] == "awaiting"))
            self.assertFalse(self.controller.busy_processing)
            self.assertTrue((self.controller.path / "Audio" / "01-microphone.wav").is_file())
            self.assertTrue((self.controller.path / "Audio.wav").is_file())
            self.assertTrue(self.controller.approve_correction())
        self.assertTrue(self.wait(lambda: model.derive_status(self.controller.state) == "Completed"))
        self.assertTrue(self.wait(lambda: not (self.controller.path / "Audio.wav").exists()))
        self.assertFalse((self.controller.path / "Audio" / "01-microphone.wav").exists())
        updated = self.controller.state["segments"][0]
        self.assertEqual(updated["text"], "helo wrld")
        self.assertEqual(updated["working_text"], "hello world")
        self.assertTrue(self.controller.state.get("audio_pruned"))

    def test_backend_blocks_rename_while_processing_and_counts_visible_segments(self):
        backend = MeetingBackend(controller=self.controller)
        path, state = self.store.create("en", "tinyasr", [{"kind": "microphone", "label": "Mic"}])
        model.mark_recording(state, False, 1000)
        for name in ("transcription", "diarization", "deduplication", "correction"):
            model.set_stage(state, name, "done")
        model.add_segment(state, "visible", 0, 500)
        hidden = model.add_segment(state, "echo", 600, 1000)
        hidden["hidden"] = True
        self.store.save(path, state)
        self.assertTrue(backend.openSession(str(path)))
        rows = backend.history("", "", "")
        self.assertEqual(rows[0]["segments"], 1)
        # Simulate an active processing stage; renaming and opening must block.
        self.controller.state["stages"]["correction"]["state"] = "running"
        self.assertFalse(backend.renameSession(str(path), "New name"))
        self.assertFalse(backend.openSession(str(path)))
        self.controller.state["stages"]["correction"]["state"] = "done"
        self.assertTrue(backend.renameSession(str(path), "New name"))
        self.assertNotEqual(Path(self.controller.path).name, Path(path).name)
        self.assertIn("llm_enabled", backend.settings())
        backend.deleteLater()


class MixTests(unittest.TestCase):
    def test_mix_aligns_sources_and_has_expected_duration(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-mix-") as tmp:
            base = Path(tmp)
            mic = base / "Audio" / "01-microphone.wav"
            system = base / "Audio" / "02-system.wav"
            write_pcm(mic, 1.0, amplitude=0.2)
            write_pcm(system, 1.0, amplitude=0.3)
            state = {"audio_sources": [
                {"path": "Audio/01-microphone.wav", "start_ms": 0},
                {"path": "Audio/02-system.wav", "start_ms": 500},
            ]}
            target = mix.build_mix(base, state)
            self.assertEqual(target, base / "Audio.wav")
            self.assertFalse((base / "Audio.wav.tmp").exists())
            with wave.open(str(target), "rb") as out:
                self.assertEqual((out.getnchannels(), out.getsampwidth(), out.getframerate()),
                                 (2, 2, 48000))
                self.assertEqual(out.getnframes(), 72000)
                out.setpos(12000)  # 250 ms: microphone only
                first = np.frombuffer(out.readframes(1200), dtype="<i2").reshape(-1, 2)
                out.setpos(60000)  # 1250 ms: system audio only
                last = np.frombuffer(out.readframes(1200), dtype="<i2").reshape(-1, 2)
            first_peak = int(np.max(np.abs(first)))
            last_peak = int(np.max(np.abs(last)))
            self.assertGreater(first_peak, 3000)
            self.assertGreater(last_peak, 5000)
            # The microphone track is silent after 1 s, so the tail is only system.
            self.assertLess(abs(last_peak / 32767 - 0.3), 0.05)

    def test_single_source_mix_is_readable(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-mix-one-") as tmp:
            base = Path(tmp)
            source = base / "Audio" / "01-microphone.wav"
            write_pcm(source, 0.25, amplitude=0.1)
            target = mix.build_mix(base, {
                "audio_sources": [{"path": "Audio/01-microphone.wav", "start_ms": 0}],
            })
            self.assertEqual(target, base / "Audio.wav")
            with wave.open(str(target), "rb") as out:
                self.assertEqual(out.getnframes(), 12000)


if __name__ == "__main__":
    unittest.main()
