"""Meeting lifecycle controller, independent of the dictation controller."""
from __future__ import annotations

import copy
import logging
import shutil
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from ..core import config
from ..core.session import resolve_backend
from . import dedup, llm, mix, model
from .capture import AudioCapture, list_sources
from .notifier import notify
from .pipeline import MeetingTranscriber
from .store import SessionStore, StoreError
from .wav import repair_file

log = logging.getLogger("voxpop.meeting")

_LANGUAGE_NAMES = {"en": "English", "fa": "Persian"}
_ACTIVE_LOCK = threading.Lock()
_ACTIVE_ID: str | None = None

WARN_DISK_BYTES = 1024 ** 3
CRITICAL_DISK_BYTES = 192 * 1024 ** 2


def meeting_recording_active() -> bool:
    """Used by dictation to avoid opening a competing microphone stream."""
    with _ACTIVE_LOCK:
        return _ACTIVE_ID is not None


def _set_active(session_id: str | None) -> None:
    global _ACTIVE_ID
    with _ACTIVE_LOCK:
        _ACTIVE_ID = session_id


class MeetingController(QObject):
    changed = Signal()
    elapsed = Signal(int)
    captureEvent = Signal(str, object)
    captureStopped = Signal(object)
    transcriberSegment = Signal(str, object)
    transcriberError = Signal(str, str)
    transcriberDone = Signal(str)
    correctionDone = Signal(str, object)
    correctionError = Signal(str, str)
    dedupDone = Signal(str, object)
    mixDone = Signal(str, bool)
    message = Signal(str)

    def __init__(self, store: SessionStore | None = None, parent=None):
        super().__init__(parent)
        root = config.meeting().get("output_dir") or config.DEFAULTS["meeting"]["output_dir"]
        self.store = store or SessionStore(root)
        self.path: Path | None = None
        self.state: dict | None = None
        self.capture: AudioCapture | None = None
        self.transcriber: MeetingTranscriber | None = None
        self._stopping = False
        self._disk_warned = False
        self._duration_warned = False
        self._last_autosave = 0.0
        self._last_disk_check = 0.0
        self._max_duration_ms = 0
        self._correction_running = False
        self._mix_running = False
        self._mix_session: str | None = None
        self._segment_render_pending = False
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(2000)
        self._render_timer.timeout.connect(self._flush_segment_render)
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)
        self.captureEvent.connect(self._on_capture_event)
        self.captureStopped.connect(self._on_capture_stopped)
        self.transcriberSegment.connect(self._on_segment)
        self.transcriberError.connect(self._on_transcription_error)
        self.transcriberDone.connect(self._on_transcription_done)
        self.correctionDone.connect(self._on_correction_done)
        self.correctionError.connect(self._on_correction_error)
        self.dedupDone.connect(self._on_dedup_done)
        self.mixDone.connect(self._on_mix_done)

    # --- read-only view ----------------------------------------------------
    @property
    def recording(self) -> bool:
        return bool(self.path and self.state and self.state.get("recording", {}).get("active"))

    @property
    def busy_processing(self) -> bool:
        return bool(self._mix_running or (self.state and any(
            s.get("state") in ("queued", "running") for s in self.state.get("stages", {}).values()
        )))

    @staticmethod
    def sources() -> list[dict]:
        return list_sources()

    def elapsed_ms(self) -> int:
        if self.recording and self.capture is not None:
            return self.capture.elapsed_ms()
        return int((self.state or {}).get("duration_ms", 0))

    def current(self) -> dict | None:
        """A JSON-safe snapshot for QML; never exposes internal objects."""
        state = self.state
        if state is None:
            return None
        names = model._speaker_map(state)
        segments = []
        for segment in state.get("segments", []):
            if segment.get("hidden"):
                continue
            segments.append({
                "id": segment["id"],
                "start": model.format_timestamp(segment["start_ms"]),
                "start_ms": segment["start_ms"],
                "end_ms": segment["end_ms"],
                "speaker_id": model.speaker_id_for(state, segment) or "",
                "speaker": names.get(model.speaker_id_for(state, segment) or "", "Speaker"),
                "text": segment.get("working_text", segment.get("text", "")),
                "origin": segment.get("origin", "asr"),
                "revision": segment.get("revision", 1),
                "overlap": bool(segment.get("overlap")),
                "source": segment.get("source", ""),
            })
        speakers = [
            {"id": sid, "name": item.get("name", sid)}
            for sid, item in state.get("speakers", {}).items() if not item.get("merged_into")
        ]
        return {
            "id": state.get("id", ""),
            "title": state.get("title", "Meeting"),
            "path": str(self.path) if self.path else "",
            "status": model.derive_status(state),
            "language": state.get("language", ""),
            "language_name": _LANGUAGE_NAMES.get(state.get("language", ""), state.get("language", "")),
            "backend": state.get("backend", "tinyasr"),
            "recording": self.recording,
            "stopping": self._stopping,
            "duration_ms": (self.capture.elapsed_ms() if self.recording and self.capture
                            else state.get("duration_ms", 0)),
            "segments": segments,
            "speakers": speakers,
            "proposal": state.get("proposal") if (state.get("proposal") or {}).get("status") == "pending" else None,
            "stages": copy.deepcopy(state.get("stages", {})),
            "attention": state.get("attention", ""),
            "retain_audio": bool(state.get("retain_audio", True)),
        }

    def _journal(self, event: str, **fields) -> None:
        if self.path is None:
            return
        try:
            self.store.journal(self.path, event, **fields)
        except OSError as exc:
            log.warning("could not append meeting journal: %s", exc)

    # --- capture lifetime --------------------------------------------------
    def start(self, language: str, source: dict | None) -> bool:
        if self.recording or self._stopping:
            self.message.emit("A meeting is already recording.")
            return False
        if self.busy_processing or self._correction_running or self.transcriber is not None:
            self.message.emit("Finish processing the previous meeting before starting another.")
            return False
        if not source or source.get("kind") not in ("microphone", "system", "application"):
            self.message.emit("Choose an audio source before starting.")
            return False
        if language not in _LANGUAGE_NAMES:
            self.message.emit("Choose English or Persian before starting.")
            return False
        if meeting_recording_active():
            self.message.emit("Another meeting is already recording.")
            return False
        available = list_sources()
        selected = next((item for item in available if item.get("key") == source.get("key")), None)
        if selected is None:
            self.message.emit("That audio source is no longer available. Choose another source.")
            return False
        capture_sources = []
        if selected.get("kind") != "microphone":
            microphone = next((item for item in available if item.get("kind") == "microphone"), None)
            if microphone is not None:
                capture_sources.append(microphone)
        capture_sources.append(selected)
        settings = config.meeting()
        backend = resolve_backend(config.env_value("VOXPOP_BACKEND", "tinyasr"))
        try:
            path, state = self.store.create(
                language, backend, [self._public_source(item) for item in capture_sources],
                retain_audio=bool(settings.get("retain_audio", True)),
            )
        except Exception as exc:  # noqa: BLE001
            log.exception("meeting session could not be created")
            self.message.emit(f"Could not create the meeting folder: {exc}")
            return False
        self.path, self.state = path, state
        self._stopping = False
        self._mix_running = False
        self._mix_session = None
        self._disk_warned = False
        self._duration_warned = False
        self._last_autosave = time.monotonic()
        self._last_disk_check = 0.0
        self._segment_render_pending = False
        self._render_timer.stop()
        try:
            self._max_duration_ms = int(settings.get("max_duration_minutes", 180) or 180) * 60_000
        except (TypeError, ValueError):
            self._max_duration_ms = 180 * 60_000
        self.capture = AudioCapture(path, on_event=lambda ev, data: self.captureEvent.emit(ev, data))
        try:
            self.capture.start(capture_sources)
        except Exception as exc:  # noqa: BLE001
            log.exception("meeting capture failed to start")
            model.mark_recording(state, False, 0)
            state["attention"] = str(exc) or "Audio capture could not start."
            model.set_stage(state, "transcription", "failed", state["attention"])
            model.set_stage(state, "diarization", "failed", state["attention"])
            model.set_stage(state, "deduplication", "done")
            model.set_stage(state, "correction", "idle")
            self._save(render=True)
            self.message.emit(state["attention"])
            self.capture = None
            return False
        try:
            _set_active(state["id"])
            self._start_transcriber(state)
        except Exception as exc:  # noqa: BLE001 - never leave capture orphaned
            log.exception("meeting transcription could not start")
            try:
                self.capture.stop()
            except Exception:  # noqa: BLE001
                log.exception("stopping capture after start failure failed")
            self.capture = None
            _set_active(None)
            if self.transcriber is not None:
                self.transcriber = None
            model.mark_recording(state, False, 0)
            state["attention"] = str(exc) or "Transcription could not start."
            model.set_stage(state, "transcription", "failed", state["attention"])
            model.set_stage(state, "diarization", "failed", state["attention"])
            model.set_stage(state, "deduplication", "done")
            model.set_stage(state, "correction", "idle")
            self._save(render=True)
            self.message.emit(state["attention"])
            return False
        self._timer.start()
        self.changed.emit()
        return True

    def _public_source(self, source: dict) -> dict:
        public = copy.deepcopy(source)
        public.pop("backend", None)  # internal transport detail is not metadata
        return public

    def _start_transcriber(self, state: dict) -> None:
        backend = state.get("backend", "tinyasr")
        sources = list(state.get("audio_sources", []))
        known = {s["id"] for s in state.get("segments", [])}
        cloud_url = config.load().get("api_url") if backend != "tinyasr" else None
        session_id = state["id"]
        self.transcriber = MeetingTranscriber(
            self.path, state["language"], backend, sources, known,
            lambda item: self.transcriberSegment.emit(session_id, item),
            lambda text: self.transcriberError.emit(session_id, text),
            cloud_url=cloud_url,
            on_done=lambda: self.transcriberDone.emit(session_id),
        )
        model.set_stage(state, "transcription", "running")
        model.set_stage(state, "diarization", "running")
        model.set_stage(state, "deduplication", "queued")
        model.set_stage(state, "correction", "idle")
        state["proposal"] = None
        state["attention"] = ""
        self.transcriber.start()

    def stop(self) -> None:
        if not self.recording or self.capture is None or self._stopping:
            return
        self._stopping = True
        self.changed.emit()
        capture = self.capture

        def worker():
            duration = capture.elapsed_ms()
            try:
                capture.stop()
            except Exception:  # noqa: BLE001
                log.exception("could not stop meeting capture cleanly")
            self.captureStopped.emit(duration)

        threading.Thread(target=worker, daemon=True, name="meeting-stop-capture").start()

    def _on_capture_stopped(self, duration: object) -> None:
        state = self.state
        if state is None:
            return
        self._stopping = False
        self._timer.stop()
        model.mark_recording(state, False, int(duration or 0))
        _set_active(None)
        self.capture = None
        # A rotation notification may still be queued behind this stop signal.
        # Pick up every finalised WAV before telling the worker to drain.
        if self.path is not None:
            for file in sorted((self.path / "Audio").glob("*.wav")):
                # A disk-full write may have skipped the final header patch;
                # repair sizes before the derived mix or a reader opens the file.
                repair_file(file)
                relative = file.relative_to(self.path).as_posix()
                known = next((item for item in state.get("audio_sources", [])
                              if item.get("path") == relative), None)
                start_ms = int(known.get("start_ms", 0)) if known else self._infer_start_ms(state, relative)
                self._register_audio(
                    state, relative, start_ms,
                    known.get("source", self._source_kind(relative)) if known else self._source_kind(relative),
                    add_to_transcriber=True,
                )
        self._save()
        self._journal("recording_stopped", duration_ms=state.get("duration_ms", 0))
        self._start_mix()
        transcriber = self.transcriber
        if transcriber is not None:
            transcriber.request_finish()
        else:
            self._finish_transcription()
        self.changed.emit()

    def _start_mix(self) -> None:
        """Build the derived Audio.wav mix in the background, bounded in RAM."""
        if self.state is None or self.path is None:
            return
        if self._mix_running:
            return
        has_audio = bool(self.state.get("audio_sources")) or any(
            (self.path / "Audio").glob("*.wav")
        )
        if not has_audio:
            return
        snapshot = copy.deepcopy(self.state)
        session_id = snapshot["id"]
        base = self.path
        self._mix_running = True
        self._mix_session = session_id

        def worker():
            try:
                target = mix.build_mix(base, snapshot)
                ok = target is not None and target.is_file()
            except Exception as exc:  # noqa: BLE001 - derived mix is best effort
                log.warning("meeting mix failed: %s", exc)
                ok = False
            self.mixDone.emit(session_id, ok)

        threading.Thread(target=worker, daemon=True, name="meeting-mix").start()

    def _on_mix_done(self, session_id: str, ok: object) -> None:
        if self._mix_session == session_id:
            self._mix_running = False
            self._mix_session = None
        if self.state is None or self.state.get("id") != session_id:
            return
        self._journal("mix_created" if ok else "mix_failed")
        if not ok:
            self.message.emit("Audio.wav could not be created; source recordings are still available separately.")
        self._prune_audio_if_disabled()
        self.changed.emit()

    @staticmethod
    def _source_kind(relative: str) -> str:
        name = Path(relative).name.lower()
        for kind in ("microphone", "application", "system"):
            if kind in name:
                return kind
        return "source"

    @staticmethod
    def _audio_base(relative: str) -> str:
        name = Path(relative).stem
        parts = name.rsplit("-", 1)
        if len(parts) == 2 and parts[1].isdigit() and len(parts[1]) == 3:
            return parts[0]
        return name

    def _infer_start_ms(self, state: dict, relative: str, base_path: Path | None = None) -> int:
        """Best-effort start time for a rotated file whose event was missed."""
        base = self._audio_base(relative)
        best = 0
        root = base_path if base_path is not None else self.path
        for item in state.get("audio_sources", []):
            other = item.get("path", "")
            if other == relative or self._audio_base(other) != base:
                continue
            start = int(item.get("start_ms", 0))
            path = root / other if root is not None else None
            duration = 0
            if path is not None and path.is_file():
                try:
                    import wave
                    with wave.open(str(path), "rb") as wav:
                        rate = wav.getframerate()
                        if rate > 0:
                            duration = int(wav.getnframes() * 1000 / rate)
                except (OSError, EOFError, ValueError):
                    duration = 0
            best = max(best, start + duration)
        return best

    def _register_audio(self, state: dict, relative: str, start_ms: int, source: str,
                        *, add_to_transcriber: bool = False,
                        update_metadata: bool = False) -> bool:
        """Register a WAV exactly once in both the manifest and durable list."""
        added = False
        sources = state.setdefault("audio_sources", [])
        existing = next((item for item in sources if item.get("path") == relative), None)
        if existing is None:
            item = {"path": relative, "start_ms": int(start_ms), "source": source}
            sources.append(item)
            added = True
            if add_to_transcriber and self.transcriber is not None:
                self.transcriber.add_source(item)
        elif update_metadata:
            existing["start_ms"] = int(start_ms)
            existing["source"] = source
        files = state.setdefault("audio_files", [])
        if relative not in files:
            files.append(relative)
        return added

    # --- capture and recognition events -----------------------------------
    def _on_capture_event(self, event: str, data: object) -> None:
        state = self.state
        if state is None or not isinstance(data, dict):
            return
        if event == "audio_file":
            relative = data.get("path")
            if not relative:
                return
            self._register_audio(
                state, relative, int(data.get("start_ms", 0)), data.get("source", "source"),
                add_to_transcriber=True, update_metadata=True,
            )
            self._save()
        elif event == "disk_full":
            state["attention"] = "Disk space is full. The recording was finalised and stopped; free space before retrying."
            self._save(render=True)
            self.changed.emit()
            notify("VoxPop meeting", state["attention"])
            self.stop()
        elif event == "source_lost":
            label = data.get("source") or "An audio source"
            message = str(data.get("message") or "The audio source disconnected.")
            state.setdefault("capture", {}).setdefault("gaps", []).append({
                "at_ms": self.capture.elapsed_ms() if self.capture else state.get("duration_ms", 0),
                "source": label,
                "message": message,
            })
            state["attention"] = (
                "An audio source disconnected. Recording continues; other sources are still saved. "
                "Stop and start another meeting to choose all system audio if the application is unavailable."
            ) if any(s.get("kind") == "application" for s in state.get("capture", {}).get("sources", [])) else (
                "An audio source disconnected. Recording continues; other sources are still being saved."
            )
            self._save()
            self.changed.emit()
            notify("VoxPop meeting", state["attention"])

    def _on_segment(self, session_id: str, item: object) -> None:
        if self.state is None or self.state.get("id") != session_id or not isinstance(item, dict):
            return
        if any(s["id"] == item["id"] for s in self.state.get("segments", [])):
            return
        cluster = item.get("cluster")
        clusters = self.state.setdefault("diarization", {}).setdefault("clusters", {})
        key = str(cluster) if cluster is not None else "unclustered"
        if key not in clusters:
            speaker = model.ensure_speaker(self.state)
            clusters[key] = speaker["id"]
        speaker_id = clusters[key]
        try:
            model.add_segment(
                self.state, item.get("text", ""), item.get("start_ms", 0), item.get("end_ms", 0),
                source=item.get("source", "microphone"), speaker_id=speaker_id,
                segment_id=item.get("id"), audio_file=item.get("audio_file", ""),
            )
        except ValueError:
            return
        # State is checkpointed now; Markdown is coalesced so a fast speaker
        # does not cause two fsync-heavy renders per utterance.
        self._save()
        self._segment_render_pending = True
        self._render_timer.start()
        self.changed.emit()

    def _flush_segment_render(self) -> None:
        if not self._segment_render_pending or self.state is None or self.path is None:
            return
        self._segment_render_pending = False
        try:
            self.store.render(self.path, self.state, raw=True, working=True)
        except OSError as exc:
            log.error("meeting transcript render failed: %s", exc)
            self.message.emit("The transcript is saved but its Markdown view could not be updated.")

    def _on_transcription_error(self, session_id: str, text: str) -> None:
        if self.state is None or self.state.get("id") != session_id:
            return
        # A recognition failure is not a recording failure.  Keep audio and the
        # existing transcript so a later retry can reuse both.
        self._render_timer.stop()
        self._segment_render_pending = False
        model.set_stage(self.state, "transcription", "failed", text)
        model.set_stage(self.state, "diarization", "failed", text)
        model.set_stage(self.state, "deduplication", "done")
        if not self._correction_running:
            model.set_stage(self.state, "correction", "idle")
        if self.state.get("recording", {}).get("active"):
            self.state["attention"] = (
                f"Live transcription stopped: {text}. Audio recording continues; "
                "you can retry after stopping."
            )
        else:
            self.state["attention"] = "Transcription could not finish. Audio and the existing transcript are safe; retry when ready."
        self._save(render=True)
        self.changed.emit()
        notify("VoxPop meeting", self.state["attention"])

    def _on_transcription_done(self, session_id: str) -> None:
        if self.state is None or self.state.get("id") != session_id:
            return
        self.transcriber = None
        if not self.state.get("recording", {}).get("active"):
            self._finish_transcription()

    def _finish_transcription(self) -> None:
        if self.state is None:
            return
        self._render_timer.stop()
        self._segment_render_pending = False
        failed = self.state.get("stages", {}).get("transcription", {}).get("state") == "failed"
        if self.state.get("segments") and not failed:
            model.set_stage(self.state, "transcription", "done")
            model.set_stage(self.state, "diarization", "done")
        elif not self.state.get("segments") and not failed:
            model.set_stage(self.state, "transcription", "failed", "No speech was detected")
            model.set_stage(self.state, "diarization", "done")
        _set_active(None)
        if self.state.get("segments") and not failed:
            model.set_stage(self.state, "deduplication", "running")
            self._save(render=True)
            self._start_dedup()
        else:
            if not self._correction_running:
                model.set_stage(self.state, "correction", "idle")
            model.set_stage(self.state, "deduplication", "done")
            self._save(render=True)
            self.changed.emit()
            self._prune_audio_if_disabled()

    def _start_dedup(self) -> None:
        if self.state is None or self.path is None:
            return
        session_id = self.state["id"]
        snapshot = copy.deepcopy(self.state)
        base = self.path

        def worker():
            try:
                found = dedup.find_echo_segment_ids(snapshot, base)
            except Exception as exc:  # noqa: BLE001 - cleanup is best effort
                log.info("meeting duplicate analysis skipped: %s", exc)
                found = set()
            self.dedupDone.emit(session_id, found)

        threading.Thread(target=worker, daemon=True, name="meeting-dedup").start()

    def _on_dedup_done(self, session_id: str, found: object) -> None:
        if self.state is None or self.state.get("id") != session_id:
            return
        ids = set(found) if isinstance(found, (set, list, tuple)) else set()
        if ids:
            for segment in self.state.get("segments", []):
                if (segment.get("id") in ids and segment.get("source") == "microphone"
                        and segment.get("origin") == "asr"):
                    segment["hidden"] = True
                    segment["duplicate_of"] = "system/application audio"
            model._mark_overlaps(self.state)
        model.set_stage(self.state, "deduplication", "done")
        config_now = config.meeting()
        auto = bool(config_now.get("llm_enabled", False))
        if auto:
            self._save(render=True)
            self.changed.emit()
            self._start_correction(automatic=True)
            return
        model.set_stage(self.state, "correction", "done")
        self._save(render=True)
        self.changed.emit()
        completed = model.derive_status(self.state) == "Completed"
        if completed:
            self._prune_audio_if_disabled()
            notify("VoxPop meeting", "The meeting transcript is ready.")

    def retry_processing(self, path: str | None = None) -> bool:
        """Retry recognition from retained audio without touching live capture."""
        if self.recording or self._stopping:
            self.message.emit("Stop recording before retrying processing.")
            return False
        if self._correction_running or self.busy_processing:
            self.message.emit("Wait for the current processing step to finish before retrying.")
            return False
        if path is not None:
            try:
                state = self.store.load(path)
            except StoreError as exc:
                self.message.emit(str(exc))
                return False
            self.path, self.state = Path(path), state
        if self.state is None or self.path is None or self.transcriber is not None:
            return False
        if self.state.get("stages", {}).get("transcription", {}).get("state") == "done":
            self.message.emit("Transcription is already complete; retry correction instead.")
            return False
        if not any((self.path / s["path"]).is_file() for s in self.state.get("audio_sources", [])):
            self.message.emit("No saved audio is available for retry.")
            return False
        self._start_transcriber(self.state)
        if not (self.path / "Audio.wav").is_file():
            self._start_mix()
        self._save()
        self.changed.emit()
        return True

    # --- editing and correction -------------------------------------------
    def _mutate(self, fn) -> bool:
        if self.state is None or self.path is None:
            return False
        try:
            fn(self.state)
        except (KeyError, ValueError) as exc:
            self.message.emit(str(exc))
            return False
        self._save(render=True)
        self.changed.emit()
        return True

    def edit_segment(self, segment_id: str, text: str, revision: int) -> bool:
        return self._mutate(lambda s: model.edit_segment(
            s, segment_id, text=text, expected_revision=int(revision)))

    def rename_speaker(self, speaker_id: str, name: str) -> bool:
        return self._mutate(lambda s: model.rename_speaker(s, speaker_id, name))

    def reassign_segment(self, segment_id: str, speaker_id: str, revision: int) -> bool:
        return self._mutate(lambda s: model.edit_segment(
            s, segment_id, speaker_id=speaker_id, expected_revision=int(revision)))

    def update_segment(self, segment_id: str, text: str, speaker_id: str, revision: int) -> bool:
        """Apply a text and speaker change atomically against one revision."""
        def change(state):
            segment = next((s for s in state.get("segments", []) if s["id"] == segment_id), None)
            if segment is None:
                raise KeyError("segment not found")
            model.edit_segment(
                state, segment_id, text=text,
                speaker_id=speaker_id if speaker_id else None,
                expected_revision=int(revision),
            )
        return self._mutate(change)

    def merge_speakers(self, source_id: str, target_id: str) -> bool:
        return self._mutate(lambda s: model.merge_speakers(s, source_id, target_id))

    def request_correction(self) -> bool:
        if self.state is None:
            return False
        if self.recording or self._stopping or self.busy_processing or self._correction_running:
            self.message.emit("Wait for recording and processing to finish before correcting.")
            return False
        if not self.state.get("segments"):
            self.message.emit("There is no transcript to correct.")
            return False
        return self._start_correction(automatic=False)

    def _start_correction(self, automatic: bool) -> bool:
        if self._correction_running or self.state is None:
            return False
        settings = config.meeting()
        # Starting a new correction supersedes any stale unapproved preview.
        self.state["proposal"] = None
        snapshot = copy.deepcopy(self.state)
        session_id = snapshot["id"]
        self._correction_running = True
        model.set_stage(self.state, "correction", "running")
        self._save()
        self.changed.emit()

        def worker():
            try:
                proposal = llm.build_proposal(
                    snapshot, settings, config.env_value(config.MEETING_LLM_KEY_ENV),
                )
                self.correctionDone.emit(session_id, proposal)
            except Exception as exc:  # noqa: BLE001
                log.info("meeting correction failed: %s", exc)
                self.correctionError.emit(session_id, str(exc) or "LLM correction failed")

        threading.Thread(target=worker, daemon=True, name="meeting-correction").start()
        return True

    def _on_correction_done(self, session_id: str, proposal: object) -> None:
        self._correction_running = False
        if self.state is None or self.state.get("id") != session_id or not isinstance(proposal, dict):
            return
        completed_now = False
        if proposal.get("items"):
            self.state["proposal"] = proposal
            model.set_stage(self.state, "correction", "awaiting")
            self._journal("correction_proposed", count=len(proposal["items"]))
        else:
            self.state["proposal"] = None
            model.set_stage(self.state, "correction", "done")
            completed_now = model.derive_status(self.state) == "Completed"
        self._save(render=True)
        self.changed.emit()
        if completed_now:
            self._prune_audio_if_disabled()
            notify("VoxPop meeting", "The meeting transcript is ready.")

    def _on_correction_error(self, session_id: str, text: str) -> None:
        self._correction_running = False
        if self.state is None or self.state.get("id") != session_id:
            return
        model.set_stage(self.state, "correction", "failed", text)
        self.state["attention"] = "Correction could not run. The transcript and audio are safe; you can retry."
        self._save(render=True)
        self.changed.emit()
        notify("VoxPop meeting", self.state["attention"])

    def approve_correction(self, selected_ids: list[str] | None = None) -> bool:
        if self.state is None or not self.state.get("proposal"):
            return False

        def apply(state):
            proposal = state.get("proposal")
            if not proposal or proposal.get("status") != "pending":
                raise ValueError("There is no correction awaiting approval")
            chosen = set(selected_ids) if selected_ids is not None else None
            applied = model.apply_proposal(state, proposal, chosen)
            proposal["status"] = "approved" if applied else "rejected"
            model.set_stage(state, "correction", "done")
            state["proposal"] = None

        if not self._mutate(apply):
            return False
        # _mutate renders the working file only after approval.
        completed = bool(self.state and model.derive_status(self.state) == "Completed")
        if completed:
            self._prune_audio_if_disabled()
            notify("VoxPop meeting", "The meeting transcript is ready.")
        return True

    def reject_correction(self) -> bool:
        if self.state is None or not self.state.get("proposal"):
            return True

        def reject(state):
            state["proposal"]["status"] = "rejected"
            state["proposal"] = None
            model.set_stage(state, "correction", "done")

        changed = self._mutate(reject)
        if changed:
            completed = bool(self.state and model.derive_status(self.state) == "Completed")
            self._prune_audio_if_disabled()
            if completed:
                notify("VoxPop meeting", "The meeting transcript is ready.")
        return changed

    def _prune_audio_if_disabled(self) -> None:
        """Delete managed audio only after successful completion and when off."""
        if (self.state is None or self.path is None or self.recording
                or self.state.get("retain_audio", True)
                or self._mix_running
                or model.derive_status(self.state) != "Completed"):
            return
        if self.state.get("audio_files") and not (self.path / "Audio.wav").is_file():
            # The derived playback mix failed.  Keep the original stems rather
            # than deleting the only copy of the meeting audio.
            message = "Audio.wav could not be created; source recordings were kept so the audio is not lost."
            if self.state.get("attention") != message:
                self.state["attention"] = message
                self._save(render=True)
                self.changed.emit()
                notify("VoxPop meeting", message)
            return
        base = self.path.resolve()
        remaining = []
        removed = []
        stored = [Path(rel).as_posix() for rel in self.state.get("audio_files", [])]
        self.state["audio_files"] = stored
        candidates = stored + ["Audio.wav"]
        for relative in dict.fromkeys(candidates):
            candidate = (self.path / relative).resolve()
            try:
                candidate.relative_to(base)
            except ValueError:
                continue
            try:
                candidate.unlink()
                removed.append(relative)
            except FileNotFoundError:
                if relative != "Audio.wav":
                    removed.append(relative)
            except OSError:
                remaining.append(relative)
        current = self.state.get("audio_files", [])
        self.state["audio_files"] = [p for p in current if p in remaining]
        newly_pruned = bool(removed) and not self.state.get("audio_pruned")
        if removed:
            self.state["audio_pruned"] = True
            self._save()
            if not remaining and not self.state.get("audio_files"):
                try:
                    (self.path / "Audio").rmdir()
                except OSError:
                    pass
        if newly_pruned:
            self._journal("audio_pruned", count=len(removed))

    # --- persistence and timers -------------------------------------------
    def _save(self, render: bool = False) -> None:
        if self.state is None or self.path is None:
            return
        try:
            self.store.save(self.path, self.state)
            if render:
                self.store.render(self.path, self.state, raw=True, working=True)
            self._last_autosave = time.monotonic()
        except OSError as exc:
            log.error("meeting autosave failed: %s", exc)
            self.message.emit("Autosave failed. The meeting is still running; free disk space now.")

    def _tick(self) -> None:
        if self.state is None:
            self._timer.stop()
            return
        if self.recording and self.capture is not None:
            duration = self.capture.elapsed_ms()
            self.elapsed.emit(duration)
            self.state["duration_ms"] = duration
            now = time.monotonic()
            if now - self._last_autosave >= 5.0:
                self._save()
            if now - self._last_disk_check >= 10.0:
                self._last_disk_check = now
                self._check_disk()
            limit = self._max_duration_ms
            if limit > 0 and duration >= limit and not self._duration_warned:
                self._duration_warned = True
                self.state["attention"] = "This meeting is longer than the configured duration. Recording continues until you stop it."
                self.changed.emit()
                notify("VoxPop meeting", self.state["attention"])

    def _check_disk(self) -> None:
        if self.path is None or self.state is None:
            return
        try:
            free = shutil.disk_usage(self.path).free
        except OSError:
            return
        if free <= CRITICAL_DISK_BYTES:
            self.state["attention"] = "Disk space is critically low. The recording was finalised safely and stopped."
            self.stop()
            notify("VoxPop meeting", self.state["attention"])
            self.changed.emit()
        elif free <= WARN_DISK_BYTES and not self._disk_warned:
            self._disk_warned = True
            self.state["attention"] = "Disk space is low. Audio continues, but finish this meeting soon or free space."
            notify("VoxPop meeting", self.state["attention"])
            self.changed.emit()

    def shutdown(self) -> None:
        """Finalize live capture on normal daemon exit; never delete a session."""
        if self.recording and self.capture is not None:
            try:
                duration = self.capture.elapsed_ms()
                self.capture.stop()
                if self.state is not None:
                    model.mark_recording(self.state, False, duration)
                    self.state["attention"] = "VoxPop closed while recording. Audio and the existing transcript were preserved; retry processing if needed."
                    self._save(render=True)
            finally:
                _set_active(None)
        self._timer.stop()
        self._render_timer.stop()
        self._segment_render_pending = False
        if self.transcriber is not None:
            self.transcriber.request_stop()

    def leave_session(self) -> None:
        """Detach the UI from an idle session without deleting it."""
        if self.recording or self._stopping:
            return
        if self.transcriber is not None:
            self.transcriber.request_stop()
            self.transcriber = None
        self.path = None
        self.state = None
        self._timer.stop()
        self._render_timer.stop()
        self._segment_render_pending = False
        self.changed.emit()

    def open_session(self, path: str) -> bool:
        if self.recording or self.busy_processing or self._stopping:
            self.message.emit("Stop recording and let processing finish before opening another meeting.")
            return False
        try:
            state = self.store.load(path)
        except StoreError as exc:
            self.message.emit(str(exc))
            return False
        self.path, self.state = Path(path), state
        if (state.get("retain_audio", True) and not state.get("audio_pruned")
                and state.get("audio_files") and not (self.path / "Audio.wav").is_file()):
            self._start_mix()
        self.changed.emit()
        return True

    def recover(self) -> list[dict]:
        """Repair audio and mark interrupted work; never restart capture."""
        found = []
        for path in self.store.recoverable():
            try:
                state = self.store.load(path)
            except StoreError:
                continue
            was_recording = bool(state.get("recording", {}).get("active"))
            had_mix_tmp = (path / "Audio.wav.tmp").exists()
            try:
                (path / "Audio.wav.tmp").unlink()
            except OSError:
                pass
            audio_dir = path / "Audio"
            if audio_dir.is_dir():
                sources = state.setdefault("audio_sources", [])
                files = state.setdefault("audio_files", [])
                longest = int(state.get("duration_ms", 0))
                for file in sorted(audio_dir.glob("*.wav")):
                    data_bytes = repair_file(file)
                    relative = file.relative_to(path).as_posix()
                    if relative not in files:
                        files.append(relative)
                    existing = next((item for item in sources if item.get("path") == relative), None)
                    if existing is None:
                        existing = {
                            "path": relative,
                            "start_ms": self._infer_start_ms(state, relative, base_path=path),
                            "source": self._source_kind(relative),
                        }
                        sources.append(existing)
                    try:
                        with file.open("rb") as handle:
                            header = handle.read(44)
                        channels = int.from_bytes(header[22:24], "little") if len(header) >= 44 else 1
                        rate = int.from_bytes(header[24:28], "little") if len(header) >= 44 else 48000
                        channels = max(1, channels)
                        if rate > 0:
                            end_ms = int(existing.get("start_ms", 0)) + int(
                                data_bytes / (channels * 2) * 1000 / rate
                            )
                            longest = max(longest, end_ms)
                    except OSError:
                        pass
                if longest > int(state.get("duration_ms", 0)):
                    state["duration_ms"] = longest
                    recording = state.setdefault("recording", {})
                    if not recording.get("active"):
                        recording["duration_ms"] = longest
            if was_recording:
                state.setdefault("recording", {})["active"] = False
                state["attention"] = (
                    "VoxPop stopped unexpectedly. Audio and transcript were preserved; "
                    "verify the audio source before processing again."
                )
                state.setdefault("capture", {}).setdefault("gaps", []).append({
                    "at_ms": state.get("duration_ms", 0), "source": "recovery",
                    "message": "Recording was interrupted",
                })
            stages = state.setdefault("stages", {})
            transcription_state = stages.get("transcription", {}).get("state")
            if transcription_state in ("queued", "running"):
                model.set_stage(state, "transcription", "failed", "Interrupted by application exit")
                model.set_stage(state, "diarization", "failed", "Interrupted by application exit")
                model.set_stage(state, "deduplication", "done")
                if stages.get("correction", {}).get("state") not in ("failed", "awaiting"):
                    model.set_stage(state, "correction", "idle")
            else:
                if stages.get("diarization", {}).get("state") in ("queued", "running"):
                    model.set_stage(
                        state, "diarization",
                        "done" if transcription_state == "done" else "failed",
                        "Interrupted by application exit",
                    )
                if stages.get("deduplication", {}).get("state") in ("queued", "running"):
                    if transcription_state == "done":
                        model.set_stage(state, "deduplication", "done")
                    else:
                        model.set_stage(state, "deduplication", "failed", "Interrupted by application exit")
            if stages.get("correction", {}).get("state") in ("queued", "running"):
                model.set_stage(state, "correction", "failed", "Interrupted by application exit")
            if not state.get("attention") and any(
                stage.get("state") == "failed" for stage in stages.values()
            ):
                state["attention"] = "Processing was interrupted when VoxPop closed. Audio is preserved; retry when ready."
            elif (not state.get("attention") and had_mix_tmp
                  and not (path / "Audio.wav").is_file()
                  and state.get("retain_audio", True)):
                state["attention"] = "Audio.wav was interrupted; open the meeting to rebuild it from the source recordings."
            try:
                self.store.save(path, state)
                self.store.render(path, state)
            except OSError:
                continue
            found.append({"path": str(path), "title": state.get("title", "Meeting")})
        return found
