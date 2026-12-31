"""Pure session state and backend/language selection helpers."""
from __future__ import annotations

import queue
import threading
from dataclasses import dataclass, field

from .transcript import TranscriptState

MIN_SECONDS = 0.4
FOCUS_GRACE_MS = 350


def resolve_backend(raw: str | None) -> str:
    value = (raw or "tinyasr").strip().lower()
    return "openai" if value in ("openai", "cloud", "whisper", "api") else "tinyasr"


def resolve_language(raw: str | None) -> str:
    value = (raw or "fa").strip().lower()
    return value.split("-")[0].strip() or "fa"


@dataclass
class Session:
    id: int
    backend: str
    audio_queue: queue.Queue | None = None
    ready: threading.Event = field(default_factory=threading.Event)
    cancel: threading.Event = field(default_factory=threading.Event)
    pump_thread: threading.Thread | None = None
    transcript: TranscriptState = field(default_factory=TranscriptState)
    prev_engine: str | None = None
    live_mode: bool = False
    focus_lost: bool = False
    finish_applied: bool = False
    final_committed: bool = False
    committed_prefix: str = ""
    final_text: str = ""
    duration: float = 0.0
    stop_requested: bool = False
    pending_commit: str = ""
    focus_token: int = 0

    def remaining_text(self) -> str:
        """Text not already committed live through IBus, ready for paste fallback."""
        text = self.final_text or self.transcript.text
        if self.live_mode and self.committed_prefix and text.startswith(self.committed_prefix):
            delta = text[len(self.committed_prefix):]
            if delta.startswith(" "):
                delta = delta[1:]
            return delta
        return text.strip()
