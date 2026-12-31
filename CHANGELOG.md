# Changelog

All notable changes to VoxPop are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-31

### Added

- Local-first TinyASR backend with a long-lived native C bridge, plus an
  optional OpenAI-compatible cloud backend (`VOXPOP_BACKEND=openai`).
- Linux live typing through an IBus engine (preedit + committed text),
  clipboard/`ydotool` paste fallback, and a non-focusable GNOME Shell capsule.
- Windows support: `RegisterHotKey`, token-authenticated loopback IPC,
  `SendInput` Unicode insertion, non-focusable QML overlay with an
  Acrylic/Mica backdrop, PyInstaller bundle and per-user Inno Setup installer.
- QML settings window and overlay with audited light/dark glass themes.
- Language manager covering all 38 TinyASR packs (73 languages) and the
  Silero VAD model, downloaded from a pinned revision with SHA-256
  verification.
- Linux portable bundle builder (`packaging/linux/pack.sh`) and installer.
- GitHub Actions CI, CodeQL analysis, Dependabot updates, and tag-triggered
  release publishing for both platforms with checksums.

### Changed

- Project renamed from VoiceType to VoxPop with existing config and models
  migrated on install.
- Configuration is split into `src/voxpop` packages with an OS-agnostic core
  and platform adapter contracts.

[Unreleased]: https://github.com/alimirash/VoxPop/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/alimirash/VoxPop/releases/tag/v0.2.0
