"""Crash-safe file persistence for Meeting Mode.

Audio is finalised by the capture layer; this module owns the small JSON state,
append-only event journal, managed-file manifest and Markdown views.  Writes
are atomic so a crash can leave at most a temporary file, never a truncated
canonical state document.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from . import model

STATE_DIR = ".voxpop"
STATE_FILE = "state.json"
JOURNAL_FILE = "journal.jsonl"
RAW_NAME = "Meeting-Raw.md"
WORKING_NAME = "Meeting.md"


class StoreError(Exception):
    pass


def _atomic_write(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        with temp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(data)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                # Some virtual filesystems do not support fsync.  Atomic replace
                # is still useful there, and losing power is outside that
                # filesystem's durability contract anyway.
                pass
        os.replace(temp, path)
    except OSError:
        try:
            temp.unlink()
        except OSError:
            pass
        raise


def _json(state: dict) -> str:
    return json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _yaml_scalar(value) -> str:
    text = str(value)
    # JSON strings are valid YAML double-quoted scalars.
    return json.dumps(text, ensure_ascii=False)


def _frontmatter(session: dict) -> str:
    speakers = [s for s in session.get("speakers", {}).values() if not s.get("merged_into")]
    rows = [
        ("title", _yaml_scalar(session.get("title", "Meeting"))),
        ("session_id", _yaml_scalar(session.get("id", ""))),
        ("date", _yaml_scalar(session.get("created_at", ""))),
        ("duration_seconds", int(session.get("duration_ms", 0)) // 1000),
        ("language", _yaml_scalar(session.get("language", "en"))),
        ("transcription", _yaml_scalar(session.get("backend", "tinyasr"))),
        ("sources", json.dumps(_source_labels(session), ensure_ascii=False)),
        ("speaker_count", len(speakers)),
        ("status", _yaml_scalar(model.derive_status(session))),
        ("audio_retained", "true" if session.get("retain_audio", True) else "false"),
    ]
    return "---\n" + "\n".join(f"{key}: {value}" for key, value in rows) + "\n---\n\n"


def _source_labels(session: dict) -> list[str]:
    return [s.get("label") or s.get("kind", "audio") for s in session.get("capture", {}).get("sources", [])]


def render_markdown(session: dict, raw: bool = False) -> str:
    names = model._speaker_map(session)
    out = [_frontmatter(session), f"# {session.get('title', 'Meeting')}\n\n"]
    # Raw is an archival view: it includes recognised overlaps and conservative
    # duplicate marks.  Only the working transcript merges obvious echoes.
    segments = [s for s in session.get("segments", []) if raw or not s.get("hidden")]
    for segment in sorted(segments, key=lambda s: (s["start_ms"], s["end_ms"], s["id"])):
        speaker = names.get(model.speaker_id_for(session, segment) or "", "Speaker")
        text = segment.get("text", "") if raw else segment.get("working_text", segment.get("text", ""))
        overlap = " _(overlapping speech)_" if segment.get("overlap") and not raw else ""
        out.append(
            f"[{model.format_timestamp(segment['start_ms'])}] **{speaker}:** {text}{overlap}\n\n"
        )
        out.append(f"<!-- voxpop-segment {segment['id']} -->\n\n")
    if len(out) == 2:
        out.append("_No speech has been transcribed yet._\n")
    return "".join(out)


class SessionStore:
    def __init__(self, root: str | os.PathLike):
        self.root = Path(root).expanduser()

    # --- session discovery -------------------------------------------------
    def session_dirs(self) -> list[Path]:
        try:
            children = list(self.root.iterdir())
        except OSError:
            return []
        found = []
        for path in children:
            try:
                if (path / STATE_DIR / STATE_FILE).is_file():
                    found.append((path, path.stat().st_mtime))
            except OSError:
                continue
        return [path for path, _ in sorted(found, key=lambda item: item[1], reverse=True)]

    def load(self, path: str | os.PathLike) -> dict:
        file = Path(path) / STATE_DIR / STATE_FILE
        try:
            state = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise StoreError(f"Could not read session: {exc}") from exc
        if not isinstance(state, dict) or not state.get("id"):
            raise StoreError("The session state file is invalid")
        return state

    def save(self, path: str | os.PathLike, state: dict) -> None:
        _atomic_write(Path(path) / STATE_DIR / STATE_FILE, _json(state))

    def journal(self, path: str | os.PathLike, event: str, **fields) -> None:
        entry = {"at": model.utc_now(), "event": event, **fields}
        file = Path(path) / STATE_DIR / JOURNAL_FILE
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            handle.flush()

    def render(self, path: str | os.PathLike, session: dict, *, raw: bool = True,
               working: bool = True) -> None:
        base = Path(path)
        if raw:
            _atomic_write(base / RAW_NAME, render_markdown(session, raw=True))
        if working:
            _atomic_write(base / WORKING_NAME, render_markdown(session, raw=False))

    # --- lifecycle ---------------------------------------------------------
    def create(self, language: str, backend: str, sources: list[dict],
               retain_audio: bool = True) -> tuple[Path, dict]:
        now = datetime.now().astimezone()
        prefix = f"Meeting-{now:%Y-%m-%d-%H-%M}"
        self.root.mkdir(parents=True, exist_ok=True)
        for suffix in range(1, 1000):
            name = prefix if suffix == 1 else f"{prefix}-{suffix}"
            path = self.root / name
            try:
                path.mkdir()
                break
            except FileExistsError:
                continue
        else:
            raise StoreError("Could not create a unique meeting folder")
        state = {
            "version": 1,
            "id": model.new_id("meeting"),
            "title": "Meeting",
            "created_at": now.astimezone().isoformat(timespec="seconds"),
            "duration_ms": 0,
            "language": language,
            "backend": backend,
            "status": "Recording",
            "revision": 0,
            "retain_audio": bool(retain_audio),
            "capture": {
                "sources": sources,
                "gaps": [],
                "generations": 0,
            },
            "recording": {"active": True, "started_at": model.utc_now()},
            "stages": {
                "transcription": {"state": "queued", "error": ""},
                "diarization": {"state": "queued", "error": ""},
                "deduplication": {"state": "queued", "error": ""},
                "correction": {"state": "idle", "error": ""},
            },
            "speakers": {},
            "segments": [],
            "audio_sources": [],
            "audio_files": [],
            "proposal": None,
        }
        try:
            (path / STATE_DIR).mkdir()
            self.save(path, state)
            self.render(path, state)
            self.journal(path, "created", language=language, backend=backend)
        except Exception:
            # Do not leave an orphan meeting folder if initial writes fail.
            shutil.rmtree(path, ignore_errors=True)
            raise
        return path, state

    def rename(self, path: str | os.PathLike, state: dict, title: str) -> Path:
        clean = " ".join((title or "").split())
        if not clean:
            raise StoreError("A meeting name cannot be empty")
        base = Path(path)
        state["title"] = clean[:200]
        safe = "".join(c if c.isalnum() or c in "-_ " else "-" for c in clean)[:80].strip(" -_")
        target = base.with_name(safe or base.name)
        if target != base:
            if target.exists():
                raise StoreError("A meeting with that name already exists")
            base.rename(target)
        self.save(target, state)
        self.render(target, state)
        return target

    def managed_files(self, path: str | os.PathLike, state: dict) -> list[Path]:
        base = Path(path)
        relative = [
            RAW_NAME, WORKING_NAME, "Audio.wav",
            f"{RAW_NAME}.tmp", f"{WORKING_NAME}.tmp", "Audio.wav.tmp",
            f"{STATE_DIR}/{STATE_FILE}", f"{STATE_DIR}/{STATE_FILE}.tmp",
            f"{STATE_DIR}/{JOURNAL_FILE}",
        ]
        relative.extend(state.get("audio_files", []))
        result = []
        for rel in relative:
            candidate = (base / rel).resolve()
            try:
                candidate.relative_to(base.resolve())
            except ValueError:
                continue
            if candidate.is_file():
                result.append(candidate)
        return result

    def delete(self, path: str | os.PathLike, state: dict, *, confirmed: bool = False) -> list[str]:
        """Delete only manifested files; leave unrelated files in place."""
        base = Path(path)
        resolved_base = base.resolve()
        files = self.managed_files(base, state)
        names = [p.relative_to(resolved_base).as_posix() for p in files]
        if not confirmed:
            return names
        for file in files:
            try:
                file.unlink()
            except FileNotFoundError:
                pass
        # Clean empty managed directories, never a directory containing user data.
        for directory in (base / "Audio", base / STATE_DIR, base):
            try:
                directory.rmdir()
            except OSError:
                pass
        return names

    def list_history(self, query: str = "", status: str = "", language: str = "") -> list[tuple[Path, dict]]:
        needle = (query or "").strip().lower()
        result = []
        for path in self.session_dirs():
            try:
                state = self.load(path)
            except StoreError:
                continue
            status_now = model.derive_status(state)
            if status and status.lower() != status_now.lower():
                continue
            if language and language != state.get("language"):
                continue
            if needle:
                haystack = " ".join([
                    state.get("title", ""),
                    " ".join(s.get("text", "") + " " + s.get("working_text", "") for s in state.get("segments", [])),
                    " ".join(_source_labels(state)),
                ]).lower()
                if needle not in haystack:
                    continue
            result.append((path, state))
        return result

    def recoverable(self) -> list[Path]:
        """Folders left while recording or mid-stage; never silently restarted."""
        result = []
        for path in self.session_dirs():
            try:
                state = self.load(path)
            except StoreError:
                continue
            interrupted = state.get("recording", {}).get("active") or any(
                stage.get("state") in ("queued", "running")
                for stage in state.get("stages", {}).values()
            )
            if not interrupted:
                # A crash while assembling the derived playback mix leaves a
                # temporary file behind; surface it so recovery cleans it up.
                interrupted = (path / "Audio.wav.tmp").exists()
            if interrupted:
                result.append(path)
        return result
