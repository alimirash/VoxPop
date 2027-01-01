import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from voxpop.core import config
from voxpop.meeting import llm, model
from voxpop.meeting.store import SessionStore, StoreError, render_markdown
from voxpop.meeting.wav import WavWriter, recover_header


class MeetingModelTests(unittest.TestCase):
    def setUp(self):
        self.state = {"id": "m1", "title": "Meeting", "speakers": {}, "segments": [],
                      "stages": {}, "recording": {"active": False}, "revision": 0}
        self.a = model.ensure_speaker(self.state)
        self.b = model.ensure_speaker(self.state)

    def test_overlapping_speech_is_preserved_and_flagged(self):
        first = model.add_segment(self.state, "first", 1000, 4000, source="microphone",
                                  speaker_id=self.a["id"])
        second = model.add_segment(self.state, "second", 2000, 5000, source="system",
                                   speaker_id=self.b["id"])
        third = model.add_segment(self.state, "later", 6000, 8000, speaker_id=self.a["id"])
        self.assertTrue(first["overlap"])
        self.assertTrue(second["overlap"])
        self.assertFalse(third["overlap"])
        self.assertEqual([s["text"] for s in self.state["segments"]], ["first", "second", "later"])

    def test_rename_and_merge_update_all_views(self):
        model.add_segment(self.state, "one", 0, 1000, speaker_id=self.a["id"])
        model.add_segment(self.state, "two", 2000, 3000, speaker_id=self.b["id"])
        model.rename_speaker(self.state, self.a["id"], "Ana")
        model.merge_speakers(self.state, self.b["id"], self.a["id"])
        self.assertEqual({s["speaker_id"] for s in self.state["segments"]}, {self.a["id"]})
        self.assertIn("**Ana:** one", render_markdown(self.state))
        self.assertIn("**Ana:** two", render_markdown(self.state))
        self.assertEqual(model._speaker_map(self.state)[self.b["id"]], "Ana")
        # The historical identity remains, but there is only one visible speaker.
        self.assertEqual(len([s for s in self.state["speakers"].values() if not s["merged_into"]]), 1)

    def test_correction_never_changes_raw_or_manual_edits(self):
        segment = model.add_segment(self.state, "helo wrld", 0, 1000, speaker_id=self.a["id"])
        manual = model.add_segment(self.state, "my wording", 1000, 2000, speaker_id=self.a["id"])
        model.edit_segment(self.state, manual["id"], text="my own wording")
        proposal = model.propose_correction(self.state, {
            segment["id"]: "hello world", manual["id"]: "changed",
        })
        self.assertEqual([i["segment_id"] for i in proposal["items"]], [segment["id"]])
        applied = model.apply_proposal(self.state, proposal)
        self.assertEqual(applied, 1)
        self.assertEqual(segment["text"], "helo wrld")
        self.assertEqual(segment["working_text"], "hello world")
        self.assertEqual(manual["working_text"], "my own wording")

    def test_proposal_skips_segment_edited_while_model_runs(self):
        segment = model.add_segment(self.state, "helo", 0, 1000, speaker_id=self.a["id"])
        proposal = model.propose_correction(self.state, {segment["id"]: "hello"})
        model.edit_segment(self.state, segment["id"], text="a newer manual edit")
        self.assertEqual(model.apply_proposal(self.state, proposal), 0)
        self.assertEqual(segment["working_text"], "a newer manual edit")

    def test_status_prefers_transcription_while_pipeline_is_running(self):
        state = {
            "id": "m", "segments": [], "speakers": {}, "recording": {"active": False},
            "stages": {
                "transcription": {"state": "running"}, "diarization": {"state": "running"},
                "deduplication": {"state": "queued"}, "correction": {"state": "idle"},
            },
        }
        self.assertEqual(model.derive_status(state), "Transcribing")
        state["stages"]["transcription"]["state"] = "done"
        self.assertEqual(model.derive_status(state), "Speaker Detection")
        state["stages"]["diarization"]["state"] = "done"
        state["stages"]["deduplication"]["state"] = "done"
        state["stages"]["correction"] = {"state": "running"}
        self.assertEqual(model.derive_status(state), "LLM Correction")
        state["stages"]["correction"] = {"state": "awaiting"}
        self.assertEqual(model.derive_status(state), "Awaiting Approval")

    def test_merge_does_not_create_a_cycle(self):
        model.merge_speakers(self.state, self.b["id"], self.a["id"])
        model.merge_speakers(self.state, self.a["id"], self.b["id"])
        self.assertEqual(model.speaker_id_for(self.state, {"speaker_id": self.a["id"]}), self.a["id"])


class MeetingStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-meeting-")
        self.root = Path(self.tmp.name) / "Meetings"
        self.store = SessionStore(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_writes_manifest_frontmatter_and_raw_file(self):
        path, state = self.store.create("en", "tinyasr", [{"kind": "microphone", "label": "Mic"}])
        self.assertTrue((path / "Meeting-Raw.md").is_file())
        self.assertTrue((path / "Meeting.md").is_file())
        self.assertTrue((path / ".voxpop" / "state.json").is_file())
        raw = (path / "Meeting-Raw.md").read_text(encoding="utf-8")
        self.assertTrue(raw.startswith("---\n"))
        self.assertIn("language: \"en\"", raw)
        self.assertIn("audio_retained: true", raw)
        self.assertEqual(len(self.store.list_history()), 1)

    def test_recovery_and_save_are_atomic(self):
        path, state = self.store.create("fa", "tinyasr", [])
        self.store.save(path, state)
        self.assertEqual(self.store.load(path)["id"], state["id"])
        self.assertEqual(self.store.recoverable(), [path])
        self.assertEqual(list(path.rglob("*.tmp")), [])

    def test_delete_lists_then_removes_only_managed_files(self):
        path, state = self.store.create("en", "tinyasr", [])
        (path / "Audio").mkdir()
        (path / "Audio" / "01-microphone.wav").write_bytes(b"audio")
        state["audio_files"] = ["Audio/01-microphone.wav"]
        self.store.save(path, state)
        (path / "notes-by-user.txt").write_text("keep me", encoding="utf-8")
        preview = self.store.delete(path, state)
        self.assertIn("Meeting.md", preview)
        self.assertIn("Audio/01-microphone.wav", preview)
        self.assertTrue(path.exists())
        (path / "Audio.wav.tmp").write_bytes(b"partial")
        (path / "Meeting.md.tmp").write_text("partial", encoding="utf-8")
        preview = self.store.delete(path, state)
        self.assertIn("Audio.wav.tmp", preview)
        self.assertIn("Meeting.md.tmp", preview)
        self.store.delete(path, state, confirmed=True)
        self.assertTrue((path / "notes-by-user.txt").is_file())
        self.assertFalse((path / "Meeting.md").exists())
        self.assertFalse((path / "Audio.wav.tmp").exists())
        self.assertFalse((path / "Meeting.md.tmp").exists())

    def test_rename_is_collision_safe(self):
        path, state = self.store.create("en", "tinyasr", [])
        target = self.store.rename(path, state, "Weekly / planning")
        self.assertNotEqual(target, path)
        self.assertEqual(self.store.load(target)["title"], "Weekly / planning")
        other, other_state = self.store.create("en", "tinyasr", [])
        with self.assertRaises(StoreError):
            self.store.rename(other, other_state, "Weekly / planning")

    def test_invalid_session_is_reported(self):
        path, _ = self.store.create("en", "tinyasr", [])
        (path / ".voxpop" / "state.json").write_text("{", encoding="utf-8")
        with self.assertRaises(StoreError):
            self.store.load(path)


class WavWriterTests(unittest.TestCase):
    def test_short_frames_are_reassembled_and_header_recoverable(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-wav-") as tmp:
            path = Path(tmp) / "Audio" / "mic.wav"
            writer = WavWriter(path, channels=2, rate=48000)
            writer.write(b"\x01\x00\x02\x00")
            writer.write(b"\x03\x00")       # half a stereo frame
            writer.write(b"\x04\x00")       # completes it
            writer.close()
            self.assertEqual(recover_header(path, 2, 48000), 8)
            import wave
            with wave.open(str(path), "rb") as wav:
                self.assertEqual(wav.getnframes(), 2)
                self.assertEqual(wav.readframes(2), b"\x01\x00\x02\x00\x03\x00\x04\x00")

    def test_corrupt_length_is_repaired_from_file_size(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-wav-") as tmp:
            path = Path(tmp) / "mic.wav"
            writer = WavWriter(path, channels=1, rate=16000)
            writer.write(b"\x00\x00" * 100)
            writer.close()
            # Simulate a crash during header update.
            data = bytearray(path.read_bytes())
            data[4:8] = b"\x00\x00\x00\x00"
            data[40:44] = b"\x00\x00\x00\x00"
            path.write_bytes(data)
            self.assertEqual(recover_header(path, 1, 16000), 200)


class CorrectionHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length))
                cls.requests.append((self.path, body, self.headers.get("Authorization")))
                prompt = body["messages"][1]["content"]
                supplied = json.loads(prompt[prompt.index("{"):])
                ids = [item["id"] for item in supplied["segments"]]
                content = json.dumps({ids[0]: "Hello world", "invented": "bad"})
                raw = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_args):
                pass

        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_only_supplied_ids_are_accepted_and_manual_text_is_excluded(self):
        state = {"id": "m", "segments": [], "speakers": {}, "stages": {}, "revision": 0}
        first = model.add_segment(state, "helo wrld", 0, 1000)
        manual = model.add_segment(state, "mine", 1000, 2000)
        model.edit_segment(state, manual["id"], text="my text")
        settings = {"llm_url": self.url, "llm_model": "test-model",
                    "llm_prompt": "correct only", "llm_timeout": 5, "llm_connect_timeout": 2}
        proposal = llm.build_proposal(state, settings, api_key="secret")
        self.assertEqual(len(proposal["items"]), 1)
        self.assertEqual(proposal["items"][0]["segment_id"], first["id"])
        self.assertEqual(proposal["items"][0]["after"], "Hello world")
        path, body, auth = self.requests[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(auth, "Bearer secret")
        self.assertNotIn("my text", body["messages"][1]["content"])

    def test_bad_model_response_is_an_error_not_an_edit(self):
        with self.assertRaises(llm.CorrectionError):
            llm._parse_json_object("not json")


class MeetingConfigTests(unittest.TestCase):
    def test_meeting_settings_do_not_replace_dictation(self):
        with tempfile.TemporaryDirectory(prefix="voxpop-config-") as tmp:
            old = (config.CONFIG_DIR, config.CONFIG_FILE)
            try:
                config.CONFIG_DIR = Path(tmp)
                config.CONFIG_FILE = Path(tmp) / "config.json"
                config.save({"shortcut": "Alt+Q", "api_url": "http://dictation",
                             "meeting": {"retain_audio": False}})
                cfg = config.load()
                self.assertEqual(cfg["shortcut"], "Alt+Q")
                self.assertEqual(cfg["api_url"], "http://dictation")
                self.assertFalse(cfg["meeting"]["retain_audio"])
                self.assertEqual(cfg["meeting"]["max_duration_minutes"], 180)
            finally:
                config.CONFIG_DIR, config.CONFIG_FILE = old


if __name__ == "__main__":
    unittest.main()
