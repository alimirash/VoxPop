# VoxPop

[![CI](https://github.com/alimirash/VoxPop/actions/workflows/ci.yml/badge.svg)](https://github.com/alimirash/VoxPop/actions/workflows/ci.yml)
[![CodeQL](https://github.com/alimirash/VoxPop/actions/workflows/codeql.yml/badge.svg)](https://github.com/alimirash/VoxPop/actions/workflows/codeql.yml)

Local-first voice dictation for Ubuntu GNOME (Wayland) and Windows 10/11.
Press `Ctrl+Q` anywhere, speak, and finish with `Ctrl+Q` again. TinyASR runs
locally on your machine; the default mode sends no audio or text to the network.
An optional OpenAI-compatible backend can be enabled with `VOXPOP_BACKEND=openai`.

- **Linux / GNOME Wayland:** live underlined preedit and committed words through
  a small IBus engine, with clipboard + `ydotool` paste fallback. The recording
  indicator is a non-focusable GNOME Shell capsule.
- **Windows:** global hotkey via `RegisterHotKey`, a non-focusable QML overlay
  with a Windows 11 Acrylic/Mica backdrop, and final text typed into the focused
  window with `SendInput` Unicode events (clipboard untouched).
- **Both:** QML settings window with macOS-like light/dark glass styling, a
  language manager for all 38 TinyASR packs (73 languages) with pinned-revision
  downloads and SHA-256 verification, and a local TinyASR backend by default.

## Download

Prebuilt artifacts are attached to the latest
[GitHub Release](https://github.com/alimirash/VoxPop/releases/latest).

| Platform | Download | Install |
| --- | --- | --- |
| Linux x86_64 (Ubuntu GNOME Wayland) | [`voxpop-linux-x86_64.tar.gz`](https://github.com/alimirash/VoxPop/releases/latest/download/voxpop-linux-x86_64.tar.gz) | Extract, then run `./voxpop/setup.sh` |
| Windows 10/11 x64 | [`VoxPop-Setup-x64.exe`](https://github.com/alimirash/VoxPop/releases/latest/download/VoxPop-Setup-x64.exe) | Run the per-user installer (no admin required) |

The Linux bundle contains the source, GNOME extension, IBus engine and a
prebuilt TinyASR bridge; `setup.sh` installs system packages with `sudo`,
deploys to `~/.local/share/voxpop`, and downloads any missing default model
packs from the pinned official TinyASR repository. The Windows installer
deploys to `%LOCALAPPDATA%\Programs\VoxPop`, includes the bridge and default
model packs, and creates Start Menu, optional desktop and optional login
autostart shortcuts.

Releases are built automatically by GitHub Actions on version tags (`v*`):
the tag must match `__version__` in `src/voxpop/__init__.py`, the full CI
suite (unit tests on Ubuntu and Windows, lint, CodeQL, both package builds)
must pass, then the Linux bundle, Windows installer and `SHA256SUMS.txt` are
published together. See [`CHANGELOG.md`](CHANGELOG.md) for release history.

### Upgrading from an older install

- **Old flat VoxPop layout (`~/.local/share/voxpop/app.py`):** the Linux
  installer now stops the legacy daemon, removes the old flat `.py` files and
  replaces the `~/.local/bin/voxpop` symlink with the new wrapper. Existing
  `~/.config/voxpop` settings are preserved.
- **Legacy VoiceType install:** config and models under `~/.config/voicetype`
  and `~/.local/share/voicetype` are migrated automatically on Linux.
- **Windows:** install the new `VoxPop-Setup-x64.exe` over the previous version
  (per-user install, no admin required); settings in `%APPDATA%\VoxPop` are
  kept.

## Install from source (Linux)

Requirements for the local backend:

- a built TinyASR source tree at `~/tinyasr` (`target/release/libtinyasr.a` and
  `include/tinyasr.h`, built with `cargo build --release --features c-api`)
- optional TinyASR model `.gz` files in `~/tinyasr/models`; missing default
  packs (`fa`, `en-es-it-pt`, `tr-az`, `silero_vad`) are downloaded and
  verified during install

```bash
./packaging/linux/install.sh              # add --no-autostart to skip login autostart
./packaging/linux/uninstall.sh [--purge]  # --purge also removes config + system uinput rules
```

Override locations with `TINYASR_SRC=/path/to/tinyasr` and/or
`TINYASR_MODELS_SRC=/path/to/models`.

To move everything (sources, bridge, extension, docs, models) to another
Ubuntu GNOME machine:

```bash
./packaging/linux/pack.sh                 # creates voxpop-bundle.tar.gz
# or: VOXPOP_BUNDLE_OUT=dist/voxpop-linux-x86_64.tar.gz ./packaging/linux/pack.sh
```

Then extract it there and run `./voxpop/setup.sh`. A Persian guide is in
[`docs/GUIDE.fa.md`](docs/GUIDE.fa.md).

The installer uses `sudo` for apt packages and one udev rule for the synthetic
paste fallback. It deploys the app to `~/.local/share/voxpop`, builds the
TinyASR C bridge, ensures the default models are installed, installs the
`voxpop` IBus engine, and installs the `VoxPop Overlay` GNOME Shell extension.

**First install / upgrade:** log out and back in once after installing. GNOME
Shell and IBus pick up the new extension metadata, IBus component, and
`/dev/uinput` permissions at login. After logging in, make sure **VoxPop
Overlay** is enabled in Extension Manager if it is not already.

```bash
gnome-extensions enable voxpop-position@local
```

## Install from source (Windows)

Prerequisites: Python 3.11+, Rust, Visual Studio Build Tools (MSVC), and the
TinyASR source tree built with `cargo build --release --features c-api`
(`target\release\tinyasr.lib`).

```powershell
py -m pip install "PySide6-Essentials==6.11.2" numpy sounddevice
$env:PYTHONPATH = "src"
pwsh packaging\windows\build-bridge.ps1 -TinyAsrSrc "$env:USERPROFILE\tinyasr"
py -m voxpop.cli settings
```

Build the installer yourself with PyInstaller and Inno Setup:

```powershell
py -m pip install pyinstaller
pyinstaller --noconfirm packaging\windows\voxpop.spec
$version = py -c "import sys; sys.path.insert(0, 'src'); import voxpop; print(voxpop.__version__)"
ISCC.exe "/DMyAppVersion=$version" packaging\windows\voxpop.iss
```

## Development

Requirements: Python 3.11+, `PySide6-Essentials`, `numpy` and `sounddevice`.
The test suite uses stdlib `unittest` and headless Qt, so no display,
microphone or TinyASR library is needed.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]" "PySide6-Essentials==6.11.2" numpy sounddevice
make test     # full unit test suite
make lint     # ruff, compileall, shell syntax + shellcheck
make check    # both
```

To regenerate the UI screenshots in `docs/screenshots/`, run
`make screenshots`. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for guidelines and
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the module layout. Security
issues should follow [`SECURITY.md`](SECURITY.md). VoxPop is released under the
[MIT License](LICENSE).

## Using it

1. Click into any text field (editor, browser, chat app, terminal with IBus
   support, etc.).
2. Press `Ctrl+Q`. A small non-focusable pill/capsule appears at the bottom
   center and starts listening.
3. Speak. On Linux with IBus, tentative words appear underlined (preedit) and
   finalized words are committed and never rewritten. On Windows, final text is
   typed with `SendInput` when you stop.
4. Press `Ctrl+Q` again to finish. Remaining words are committed/inserted, the
   previous Linux IBus engine is restored, and the overlay hides.

- **Language:** defaults to Persian (`fa`). Choose among 38 TinyASR language
  packs (73 languages, including English, Spanish, German, Turkish, Arabic,
  Chinese and more) in `voxpop settings` → **Language & Models**, or set
  `VOXPOP_LANGUAGE=en` in the env file. Missing packs are downloaded from the
  official `TelegramMessenger/TinyASR` repository at a pinned revision with
  SHA-256 verification. The language is read at the start of the next dictation
  session; TinyASR recognizes one language per session.
- **Linux apps without usable IBus support** (or if focus is lost mid-session):
  VoxPop keeps recording, then pastes the remaining final text on stop using
  the clipboard + `ydotool` path. The overlay shows “Paste on stop”.
- **Errors** are shown in the overlay for a few seconds. The last recording is
  kept at `~/.cache/voxpop/last.wav` (Linux) or
  `%LOCALAPPDATA%\VoxPop\cache\last.wav` (Windows).
- **Logs:** `~/.cache/voxpop/voxpop.log` and `~/.cache/voxpop/ime.log`
  (Linux); `%LOCALAPPDATA%\VoxPop\cache\voxpop.log` (Windows).
- **If dictation produces nothing:** make sure the microphone is not muted, and
  check the logs above. A muted microphone records pure digital silence, which
  TinyASR correctly transcribes as nothing.

## Screenshots and UI

The QML settings window and recording overlay use a macOS-like glass style in
light and dark themes. Every window is captured in both themes under
[`docs/screenshots/`](docs/screenshots/) and documented with the contrast audit
in [`docs/UI.md`](docs/UI.md).

| Settings (light) | Settings (dark) |
| --- | --- |
| ![Settings light](docs/screenshots/settings-general-light.png) | ![Settings dark](docs/screenshots/settings-general-dark.png) |
| ![Language manager light](docs/screenshots/settings-languages-light.png) | ![Language manager dark](docs/screenshots/settings-languages-dark.png) |

![Recording overlay](docs/screenshots/overlay-recording-light.png)

## Configuration

Open settings with `voxpop settings` (Linux), `VoxPop.exe settings` (Windows),
or launch “VoxPop” from the app grid / Start Menu. The QML settings window has
a macOS-like light/dark glass appearance and manages:

- **Dictation language** and installed TinyASR models.
- **Language packs** downloaded from the official TinyASR repository at a
  pinned revision with SHA-256 verification, with progress and remove.
- **Transcription API URL** for the optional cloud backend.
- **Global shortcut** (`Ctrl+Q` by default; GNOME keybinding on Linux,
  `RegisterHotKey` on Windows).

Other config lives in `~/.config/voxpop/config.json` (Linux) or
`%APPDATA%\VoxPop\config.json` (Windows). Optional environment settings live in
`~/.config/voxpop/env` or `%APPDATA%\VoxPop\env` (`KEY=value` lines, read on
every request/session; real environment variables also work). VoxPop never
prints this file and only changes its `VOXPOP_LANGUAGE` line when you save a
language.

| Key | Meaning |
| --- | --- |
| `VOXPOP_BACKEND` | `tinyasr` (default, local dictation) or `openai` (cloud/OpenAI-compatible paste-on-stop backend) |
| `VOXPOP_LANGUAGE` | Language for dictation (default `fa`; e.g. `en`); also edited in Settings |
| `VOXPOP_API_KEY` | Bearer token for the optional cloud backend |
| `VOXPOP_MODEL` | Cloud model (default `whisper-1`, or `openai/whisper-large-v3-turbo` for OpenRouter) |
| `VOXPOP_PASTE` | Linux fallback paste key sequence (default `shift+insert`; alternatives `ctrl+v`, `ctrl+shift+v`) |
| `VOXPOP_TINYASR_MODELS` | Override the local TinyASR models directory |

### Optional cloud backend

Any OpenAI-compatible endpoint (`POST multipart: file, model, response_format`)
works. Default URL is `http://localhost:9000/v1/audio/transcriptions`.

Set `VOXPOP_BACKEND=openai` in the env file to use it. **OpenRouter:** set the
settings URL to `https://openrouter.ai/api/v1/audio/transcriptions`
(JSON/base64 format is auto-detected), put `VOXPOP_API_KEY=sk-or-...` in the env
file, and leave `VOXPOP_MODEL` at `openai/whisper-large-v3-turbo`.

## How it works

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the module layout, data
flow, and platform adapter contracts.

| Piece | Linux | Windows |
| --- | --- | --- |
| Global shortcut | GNOME custom keybinding running `voxpop toggle` | `RegisterHotKey` on a daemon thread |
| Daemon control | Unix socket via `voxpop` CLI | Loopback TCP + token in `control.json` |
| Recording | `sounddevice`, 16 kHz mono | `sounddevice`, 16 kHz mono |
| Local transcription | Long-lived C bridge linked to `libtinyasr.a` | Same C bridge built with MSVC |
| Live typing | IBus engine (preedit + commit) | Final words only via `SendInput` Unicode |
| Recording indicator | GNOME Shell extension capsule | Non-focusable QML overlay with Acrylic/Mica |
| Fallback insertion | `wl-copy` + `ydotool` | `SendInput` (clipboard untouched) |
| Settings / overlay UI | QML (Qt Quick) glass windows | QML (Qt Quick) glass windows |

## Platform limitations

- **Linux — Ctrl+Q is “Quit” in many apps.** The GNOME custom shortcut
  overrides it system-wide while VoxPop is installed. Change it in
  `voxpop settings` (e.g. `Super+Space`) if that bothers you.
- **Linux — GNOME Shell extension needed for the indicator.** Without it the
  capsule is not drawn. After the first install, log out/in once and enable
  **VoxPop Overlay** if needed.
- **Linux — IBus required for live typing.** Native IBus-aware apps get live
  preedit/commit. Terminals and other apps that ignore IBus preedit fall back to
  paste-on-stop. Synthetic input needs `/dev/uinput` (installed via a udev
  `uaccess` rule and user-level `ydotoold` service).
- **Windows — final-word insertion only.** There is no IBus live preedit on
  Windows; the completed text is typed into the focused control on stop with
  `SendInput` Unicode events. The overlay never takes focus.
- **No cloud requests in TinyASR mode.** The API key in the env file is only
  read when `VOXPOP_BACKEND=openai`.
- **One language per session.** Set the language before starting dictation;
  models are loaded on demand on the first session and reused afterward.
