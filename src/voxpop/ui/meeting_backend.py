"""Qt-facing Meeting Mode API.  QML only sees plain data and explicit actions."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ..core import config
from ..meeting import model
from ..meeting.controller import MeetingController
from ..meeting.store import SessionStore, StoreError
from . import theme


class MeetingBackend(QObject):
    changed = Signal()
    historyChanged = Signal()
    sourcesChanged = Signal()
    message = Signal(str)

    def __init__(self, controller: MeetingController | None = None, parent=None):
        super().__init__(parent)
        self.controller = controller or MeetingController(parent=self)
        self.controller.changed.connect(self.changed)
        self.controller.message.connect(self.message)
        self._sources: list[dict] = []
        self.refreshSources()

    @Slot(result="QVariantMap")
    def themeTokens(self) -> dict:
        return theme.DARK if config.load().get("theme") == "dark" else theme.LIGHT

    # --- setup -------------------------------------------------------------
    @Slot()
    def refreshSources(self) -> None:
        every = self.controller.sources()
        # The microphone is always included automatically alongside the chosen
        # meeting source.  It is offered explicitly only when there is no
        # application or system-audio option at all.
        meeting_audio = [s for s in every if s.get("kind") != "microphone"]
        self._sources = meeting_audio or [s for s in every if s.get("kind") == "microphone"]
        self.sourcesChanged.emit()

    @Slot(result="QVariantList")
    def sources(self) -> list[dict]:
        return list(self._sources)

    @Slot(str, int, result=bool)
    def startMeeting(self, language: str, source_index: int) -> bool:
        if source_index < 0 or source_index >= len(self._sources):
            self.message.emit("Choose an application or audio source before starting.")
            return False
        return self.controller.start(language, self._sources[source_index])

    @Slot()
    def stopMeeting(self) -> None:
        self.controller.stop()

    @Slot(result="QVariantMap")
    def current(self) -> dict:
        return self.controller.current() or {}

    # --- transcript operations --------------------------------------------
    @Slot(str, str, int, result=bool)
    def editSegment(self, segment_id: str, text: str, revision: int) -> bool:
        return self.controller.edit_segment(segment_id, text, revision)

    @Slot(str, str, result=bool)
    def renameSpeaker(self, speaker_id: str, name: str) -> bool:
        return self.controller.rename_speaker(speaker_id, name)

    @Slot(str, str, int, result=bool)
    def reassignSegment(self, segment_id: str, speaker_id: str, revision: int) -> bool:
        return self.controller.reassign_segment(segment_id, speaker_id, revision)

    @Slot(str, str, str, int, result=bool)
    def updateSegment(self, segment_id: str, text: str, speaker_id: str, revision: int) -> bool:
        return self.controller.update_segment(segment_id, text, speaker_id, revision)

    @Slot(result=int)
    def elapsedMs(self) -> int:
        return self.controller.elapsed_ms()

    @Slot(str, str, result=bool)
    def mergeSpeakers(self, source_id: str, target_id: str) -> bool:
        return self.controller.merge_speakers(source_id, target_id)

    @Slot(result=bool)
    def requestCorrection(self) -> bool:
        return self.controller.request_correction()

    @Slot("QVariantList", result=bool)
    def approveCorrection(self, selected_ids) -> bool:
        ids = [str(x) for x in selected_ids] if selected_ids else None
        return self.controller.approve_correction(ids)

    @Slot(result=bool)
    def rejectCorrection(self) -> bool:
        return self.controller.reject_correction()

    @Slot(result=bool)
    def retryProcessing(self) -> bool:
        return self.controller.retry_processing()

    # --- history -----------------------------------------------------------
    @Slot(str, str, str, result="QVariantList")
    def history(self, query: str, status: str, language: str) -> list[dict]:
        rows = []
        for path, state in self.controller.store.list_history(query, status, language):
            rows.append({
                "path": str(path),
                "id": state.get("id", ""),
                "title": state.get("title", "Meeting"),
                "status": model.derive_status(state),
                "date": str(state.get("created_at", ""))[:16].replace("T", " "),
                "duration": model.format_timestamp(state.get("duration_ms", 0)),
                "language": state.get("language", ""),
                "segments": sum(1 for item in state.get("segments", []) if not item.get("hidden")),
                "attention": state.get("attention", ""),
            })
        return rows

    @Slot(str, result=bool)
    def openSession(self, path: str) -> bool:
        if self.controller.recording or self.controller.busy_processing:
            self.message.emit("Let the current meeting finish processing before opening another.")
            return False
        if not self.controller.open_session(path):
            return False
        self.historyChanged.emit()
        return True

    @Slot()
    def newMeeting(self) -> None:
        if self.controller.recording or self.controller.busy_processing:
            self.message.emit("Finish or stop the current meeting first.")
            return
        self.controller.leave_session()
        self.refreshSources()

    @Slot(str, str, result=bool)
    def renameSession(self, path: str, title: str) -> bool:
        if self.controller.recording or self.controller.busy_processing:
            self.message.emit("Stop recording and let processing finish before renaming.")
            return False
        store = self.controller.store
        try:
            state = store.load(path)
            target = store.rename(path, state, title)
        except (StoreError, OSError) as exc:
            self.message.emit(str(exc))
            return False
        if self.controller.path and Path(path).resolve() == self.controller.path.resolve():
            self.controller.path = target
            self.controller.state = state
        self.historyChanged.emit()
        self.changed.emit()
        return True

    @Slot(str, result="QVariantMap")
    def deletionInfo(self, path: str) -> dict:
        try:
            state = self.controller.store.load(path)
            base = Path(path).resolve()
            files = [p.relative_to(base).as_posix() for p in self.controller.store.managed_files(path, state)]
            return {"ok": True, "title": state.get("title", "Meeting"), "files": files}
        except (StoreError, OSError) as exc:
            return {"ok": False, "error": str(exc), "files": []}

    @Slot(str, result=bool)
    def deleteSession(self, path: str) -> bool:
        if self.controller.recording:
            self.message.emit("Stop recording before deleting a meeting.")
            return False
        if self.controller.path and Path(path).resolve() == self.controller.path.resolve():
            if self.controller.busy_processing:
                self.message.emit("Let processing finish before deleting this meeting.")
                return False
            self.controller.leave_session()
        try:
            state = self.controller.store.load(path)
            self.controller.store.delete(path, state, confirmed=True)
        except (StoreError, OSError) as exc:
            self.message.emit(str(exc))
            return False
        self.historyChanged.emit()
        self.changed.emit()
        return True

    @Slot(str)
    def reveal(self, path: str) -> None:
        folder = Path(path)
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # --- configuration -----------------------------------------------------
    @Slot(result="QVariantMap")
    def settings(self) -> dict:
        cfg = config.meeting()
        return {
            "output_dir": cfg.get("output_dir", ""),
            "retain_audio": bool(cfg.get("retain_audio", True)),
            "max_duration_minutes": int(cfg.get("max_duration_minutes", 180)),
            "llm_enabled": bool(cfg.get("llm_enabled", False)),
            "llm_url": cfg.get("llm_url", ""),
            "llm_model": cfg.get("llm_model", ""),
            "llm_prompt": cfg.get("llm_prompt", ""),
            "llm_timeout": int(cfg.get("llm_timeout", 120)),
            "llm_connect_timeout": int(cfg.get("llm_connect_timeout", 10)),
            "has_llm_key": bool(config.env_value(config.MEETING_LLM_KEY_ENV)),
        }

    @Slot("QVariantMap", str, result=bool)
    def saveSettings(self, values, api_key: str) -> bool:
        try:
            output = str(values.get("output_dir", "")).strip()
            if not output:
                raise ValueError("Choose an output folder for meetings.")
            folder = Path(output).expanduser()
            folder.mkdir(parents=True, exist_ok=True)
            if not folder.is_dir():
                raise ValueError("The meeting output path is not a folder.")
            minutes = int(values.get("max_duration_minutes", 180))
            if minutes < 1 or minutes > 1440:
                raise ValueError("Maximum duration must be between 1 and 1440 minutes.")
            url = str(values.get("llm_url", "")).strip()
            if url and not url.startswith(("http://", "https://")):
                raise ValueError("The LLM URL must start with http:// or https://.")
            timeout = int(values.get("llm_timeout", 120))
            connect = int(values.get("llm_connect_timeout", 10))
            if timeout < 5 or connect < 1:
                raise ValueError("LLM timeouts are too short.")
            update = {
                "output_dir": str(folder),
                "retain_audio": bool(values.get("retain_audio", True)),
                "max_duration_minutes": minutes,
                "llm_enabled": bool(values.get("llm_enabled", False)),
                "llm_url": url,
                "llm_model": str(values.get("llm_model", "")).strip(),
                "llm_prompt": str(values.get("llm_prompt", "")).strip(),
                "llm_timeout": timeout,
                "llm_connect_timeout": connect,
            }
            config.set_meeting(update)
            if (api_key or "").strip():
                config.set_env_value(config.MEETING_LLM_KEY_ENV, api_key.strip())
            # Apply the new root immediately for future meetings.
            self.controller.store = SessionStore(folder)
        except (OSError, ValueError) as exc:
            self.message.emit(str(exc))
            return False
        self.changed.emit()
        return True

    @Slot(result=bool)
    def clearLlmKey(self) -> bool:
        try:
            config.set_env_value(config.MEETING_LLM_KEY_ENV, "")
        except OSError as exc:
            self.message.emit(str(exc))
            return False
        self.changed.emit()
        return True
