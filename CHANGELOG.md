# Changelog

All notable changes to VoxPop are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2027-01-01

### Added

- End-to-end Meeting Mode with its own language/source setup, live transcript
  and speaker labels, durable autosave, crash recovery, history search,
  rename, reveal, safe delete, editing/retry actions and desktop completion
  notifications.
- Disk-streamed microphone and system/application audio capture on Linux
  (PulseAudio/PipeWire) and microphone plus all-system-audio loopback on
  Windows, including rotated WAV files, header repair, disk-space warnings and
  source-disconnect notices that never stop recording.
- Immutable `Meeting-Raw.md`, editable `Meeting.md` with YAML frontmatter,
  bounded-memory derived `Audio.wav` mixing, lightweight local speaker
  clustering and conservative acoustic echo deduplication.
- Independent Meeting settings and optional local LLM correction with a
  preview/approval flow; automatic correction is opt-in and API keys are kept
  in the environment file.
- Automated tests covering meeting state/store, capture/controller lifecycle,
  pipeline, deduplication, mixer and QML backend behavior.

### Changed

- Dictation is blocked only while a meeting microphone is actively capturing;
  meeting processing and editing do not block dictation.
- Audio retention deletes recordings only after successful processing and mix
  creation; source stems are preserved if the derived mix fails.

### Fixed

- Stored meeting-relative paths are normalized to forward slashes so Windows
  and Linux handle history, deletion previews and recovery consistently.
- Recovery repairs interrupted WAV headers, removes stale mix temporary files
  and rebuilds missing playback mixes when a retained session is opened.

## [0.3.0] - 2027-01-01

### Added

- Slate-and-mint visual identity across Settings, the recording overlay and the
  GNOME Shell extension, with accessible light and dark palettes.
- Built-in speech-bubble VoxPop logo in SVG and PNG formats, platform icon
  packaging, and live refresh when a custom logo is added or replaced.
- Live recording-overlay position control with immediate updates on Linux and
  Windows, plus responsive Settings layouts for smaller windows.

### Changed

- Replaced the translucent glass treatment with flat rounded surfaces and a
  compact dark recording capsule; removed gradients, glows and decorative
  shadows.
- Settings now uses native window decoration and adapts its sidebar and card
  rows to the available window width.

### Fixed

- Settings window close, minimize, and maximize/restore controls now work, and
  the frameless window can be dragged by its title area.
- The GNOME overlay now respects panel/dock work areas and updates its offset
  in place while Settings is open.
- The Unix-domain-socket overlay test is skipped on platforms without
  `AF_UNIX`, keeping the CI suite green on Windows.

## [0.2.0] - 2026-12-31

### Added

- Local-first TinyASR backend with a long-lived native C bridge, plus an
  optional OpenAI-compatible cloud backend (`VOXPOP_BACKEND=openai`).
- Linux live typing through an IBus engine (preedit + committed text),
  clipboard/`ydotool` paste fallback, and a non-focusable GNOME Shell capsule.
- Windows 10/11 support: `RegisterHotKey`, token-authenticated loopback IPC,
  `SendInput` Unicode insertion, a non-focusable QML overlay, a Windows 11
  Acrylic/Mica backdrop for the settings window, a PyInstaller bundle and a
  per-user Inno Setup installer.
- QML settings window and overlay with audited light/dark glass themes.
- Language manager covering all 38 TinyASR packs (73 languages) and the
  Silero VAD model, downloaded from a pinned revision with SHA-256
  verification.
- Linux portable bundle builder (`packaging/linux/pack.sh`) and installer with
  migration for legacy flat VoxPop and VoiceType installations.
- GitHub Actions CI, dependency review on pull requests, CodeQL analysis,
  Dependabot updates, and tag-triggered release publishing for both platforms
  with checksums.

### Changed

- Project renamed from VoiceType to VoxPop with existing config and models
  migrated on install.
- Configuration is split into `src/voxpop` packages with an OS-agnostic core
  and platform adapter contracts.
- Version is now defined only in `src/voxpop/__init__.py`; packaging, the UI,
  the IBus component and the Inno Setup installer derive from it.

### Fixed

- Saving settings from a partial configuration no longer fails when optional
  keys are absent.
- Upgrading from the old flat VoxPop layout now stops the legacy daemon,
  removes old files, and replaces the legacy symlink cleanly.
- TinyASR model path handling is portable across Linux and Windows; the
  Windows bridge links `synchronization.lib` for the Rust static library.
- The env file is set to owner-only permissions (`0600`) when VoxPop updates
  it on Linux.

[Unreleased]: https://github.com/alimirash/VoxPop/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/alimirash/VoxPop/releases/tag/v0.4.0
[0.3.0]: https://github.com/alimirash/VoxPop/releases/tag/v0.3.0
[0.2.0]: https://github.com/alimirash/VoxPop/releases/tag/v0.2.0
