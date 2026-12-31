# Changelog

All notable changes to VoxPop are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- Settings window close, minimize, and maximize/restore controls now work, and
  the frameless window can be dragged by its title area.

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

[Unreleased]: https://github.com/alimirash/VoxPop/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/alimirash/VoxPop/releases/tag/v0.2.0
