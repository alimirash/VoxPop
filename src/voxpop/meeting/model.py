"""Pure Meeting Mode data model.

The JSON-serialisable session state is the source of truth.  Markdown files are
rendered from it.  Keeping this module free of Qt, audio and network imports
lets recovery and transcript edits run without loading capture dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

STATUSES = (
    "Recording",
    "Transcribing",
    "Speaker Detection",
    "LLM Correction",
    "Awaiting Approval",
    "Completed",
    "Failed",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def format_timestamp(ms: int) -> str:
    seconds = max(0, int(ms)) // 1000
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"


def _speaker_map(session: dict) -> dict[str, str]:
    speakers = session.get("speakers", {})
    out = {}
    for sid, item in speakers.items():
        current = sid
        seen = set()
        while current in speakers and speakers[current].get("merged_into") and current not in seen:
            seen.add(current)
            current = speakers[current]["merged_into"]
        out[sid] = speakers.get(current, {}).get("name", item.get("name", sid))
    return out


def speaker_id_for(session: dict, segment: dict) -> str | None:
    sid = segment.get("speaker_id")
    speakers = session.get("speakers", {})
    seen = set()
    while sid in speakers and speakers[sid].get("merged_into") and sid not in seen:
        seen.add(sid)
        sid = speakers[sid]["merged_into"]
    return sid


def ensure_speaker(session: dict, name: str | None = None) -> dict:
    """Return a new stable speaker record.

    Speaker identifiers are local to this session.  They are never matched to
    speakers in another recording.
    """
    sid = new_id("spk")
    existing = len(session.setdefault("speakers", {}))
    session["speakers"][sid] = {
        "id": sid,
        "name": (name or f"Speaker {existing + 1}").strip() or f"Speaker {existing + 1}",
        "created_at": utc_now(),
        "merged_into": None,
    }
    return session["speakers"][sid]


def add_segment(session: dict, text: str, start_ms: int, end_ms: int,
                source: str = "microphone", speaker_id: str | None = None,
                segment_id: str | None = None, audio_file: str = "") -> dict:
    """Insert one recognised segment without replacing overlapping segments."""
    clean = " ".join((text or "").split())
    if not clean:
        raise ValueError("a transcript segment needs text")
    if segment_id and any(s.get("id") == segment_id for s in session.get("segments", [])):
        raise ValueError("duplicate transcript segment")
    if end_ms < start_ms:
        end_ms = start_ms
    segment = {
        "id": segment_id or new_id("seg"),
        "source": source,
        "audio_file": audio_file,
        "start_ms": max(0, int(start_ms)),
        "end_ms": max(0, int(end_ms)),
        "speaker_id": speaker_id,
        "text": clean,
        "working_text": clean,
        "origin": "asr",
        "revision": 1,
        "overlap": False,
        "hidden": False,
    }
    session.setdefault("segments", []).append(segment)
    session["segments"].sort(key=lambda s: (s["start_ms"], s["end_ms"], s["id"]))
    _mark_overlaps(session)
    session["revision"] = session.get("revision", 0) + 1
    return segment


def _mark_overlaps(session: dict) -> None:
    """Flag overlapping time ranges, including overlaps across capture sources."""
    segments = sorted(
        (s for s in session.get("segments", []) if not s.get("hidden")),
        key=lambda s: (s["start_ms"], s["end_ms"]),
    )
    for segment in segments:
        segment["overlap"] = False
    active: list[dict] = []
    for segment in segments:
        active = [other for other in active if other["end_ms"] > segment["start_ms"]]
        if active:
            segment["overlap"] = True
            for other in active:
                other["overlap"] = True
        if segment["end_ms"] > segment["start_ms"]:
            active.append(segment)


def edit_segment(session: dict, segment_id: str, text: str | None = None,
                 speaker_id: str | None = None, expected_revision: int | None = None) -> dict:
    """Apply an explicit user edit, optionally guarding against a stale edit."""
    segment = next((s for s in session.get("segments", []) if s["id"] == segment_id), None)
    if segment is None:
        raise KeyError("segment not found")
    if expected_revision is not None and segment.get("revision") != expected_revision:
        raise ValueError("the segment changed since it was loaded")
    changed = False
    text_changed = False
    if text is not None:
        clean = " ".join(text.split())
        if not clean:
            raise ValueError("transcript text cannot be empty")
        if clean != segment.get("working_text"):
            segment["working_text"] = clean
            changed = True
            text_changed = True
    if speaker_id is not None:
        if speaker_id not in session.get("speakers", {}):
            raise ValueError("speaker not found")
        if speaker_id != segment.get("speaker_id"):
            segment["speaker_id"] = speaker_id
            changed = True
    if changed:
        # Reassigning a speaker must not exclude the segment from optional text
        # correction; only a human-entered wording is protected from the LLM.
        if text_changed:
            segment["origin"] = "user"
        segment["revision"] = segment.get("revision", 1) + 1
        session["revision"] = session.get("revision", 0) + 1
    return segment


def rename_speaker(session: dict, speaker_id: str, name: str) -> None:
    speaker = session.get("speakers", {}).get(speaker_id)
    if speaker is None:
        raise ValueError("speaker not found")
    clean = " ".join((name or "").split())
    if not clean:
        raise ValueError("speaker name cannot be empty")
    speaker["name"] = clean


def merge_speakers(session: dict, source_id: str, target_id: str) -> None:
    """Merge identities without deleting their historical records."""
    speakers = session.get("speakers", {})
    if source_id == target_id or source_id not in speakers or target_id not in speakers:
        raise ValueError("choose two different speakers")
    # Never create a merge cycle: resolve the target to its current root first.
    target_root = speaker_id_for(session, {"speaker_id": target_id})
    if speaker_id_for(session, {"speaker_id": source_id}) == target_root:
        return
    speakers[source_id]["merged_into"] = target_root
    for segment in session.get("segments", []):
        if speaker_id_for(session, segment) == target_root:
            segment["speaker_id"] = target_root
    session["revision"] = session.get("revision", 0) + 1


def propose_correction(session: dict, changes: dict[str, str]) -> dict:
    """Create an unapproved proposal, one text entry per unchanged segment."""
    segments = {s["id"]: s for s in session.get("segments", [])}
    items = []
    for sid, text in changes.items():
        segment = segments.get(sid)
        if segment is None:
            continue
        if segment.get("origin") == "user" or segment.get("hidden"):
            continue
        clean = " ".join((text or "").split())
        if clean and clean != segment.get("working_text"):
            items.append({
                "segment_id": sid,
                "before": segment["working_text"],
                "after": clean,
                "revision": segment["revision"],
            })
    return {
        "id": new_id("cor"),
        "created_at": utc_now(),
        "status": "pending",
        "items": items,
    }


def apply_proposal(session: dict, proposal: dict, selected: set[str] | None = None) -> int:
    """Apply approved items, skipping anything edited while approval was pending."""
    applied = 0
    segments = {s["id"]: s for s in session.get("segments", [])}
    for item in proposal.get("items", []):
        sid = item["segment_id"]
        if selected is not None and sid not in selected:
            continue
        segment = segments.get(sid)
        if segment is None or segment.get("origin") == "user":
            continue
        if segment.get("revision") != item.get("revision"):
            continue
        if segment.get("working_text") != item.get("before"):
            continue
        segment["working_text"] = item["after"]
        segment["origin"] = "llm"
        segment["revision"] = segment.get("revision", 1) + 1
        applied += 1
    if applied:
        session["revision"] = session.get("revision", 0) + 1
    proposal["status"] = "approved" if applied else "rejected"
    return applied


def set_stage(session: dict, name: str, state: str, error: str = "") -> None:
    stage = session.setdefault("stages", {}).setdefault(name, {})
    stage["state"] = state
    stage["error"] = error


def derive_status(session: dict) -> str:
    """Project independent stage states onto the user-facing workflow status."""
    if session.get("recording", {}).get("active"):
        return "Recording"
    stages = session.get("stages", {})
    failed = [s for s in stages.values() if s.get("state") == "failed"]
    if stages.get("correction", {}).get("state") == "awaiting":
        return "Awaiting Approval"
    if any(s.get("state") in ("queued", "running") for s in stages.values()):
        if stages.get("transcription", {}).get("state") in ("queued", "running"):
            return "Transcribing"
        if stages.get("diarization", {}).get("state") in ("queued", "running"):
            return "Speaker Detection"
        if stages.get("correction", {}).get("state") in ("queued", "running"):
            return "LLM Correction"
        return "Transcribing"
    if failed:
        return "Failed"
    if stages.get("transcription", {}).get("state") == "done":
        return "Completed"
    return session.get("status", "Recording")


def mark_recording(session: dict, active: bool, duration_ms: int | None = None) -> None:
    recording = session.setdefault("recording", {})
    recording["active"] = active
    if active:
        recording["started_at"] = recording.get("started_at") or utc_now()
    elif duration_ms is not None:
        recording["duration_ms"] = max(0, int(duration_ms))
    if duration_ms is not None:
        session["duration_ms"] = max(0, int(duration_ms))
    session["status"] = derive_status(session)


@dataclass
class SessionRecord:
    """Small in-memory handle used by history and UI code."""
    path: str
    state: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return str(self.state.get("id", ""))

    @property
    def title(self) -> str:
        return str(self.state.get("title", "Meeting"))
