# VoxPop

[![CI](https://github.com/alimirash/VoxPop/actions/workflows/ci.yml/badge.svg)](https://github.com/alimirash/VoxPop/actions/workflows/ci.yml)
[![CodeQL](https://github.com/alimirash/VoxPop/actions/workflows/codeql.yml/badge.svg)](https://github.com/alimirash/VoxPop/actions/workflows/codeql.yml)
[![Latest release](https://img.shields.io/github/v/release/alimirash/VoxPop)](https://github.com/alimirash/VoxPop/releases/latest)

**Press a shortcut, speak, and watch your words land in the focused app.**

VoxPop is local-first voice dictation for **Ubuntu GNOME on Wayland** and
**Windows 10/11**. The default backend runs TinyASR entirely on your machine,
so dictated audio and text stay on the device. An optional OpenAI-compatible
cloud backend is available when you prefer a hosted model.

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Screenshots](#screenshots)
- [Installation](#installation)
- [Usage](#usage)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Documentation](#documentation)
- [License](#license)

## Features

- **Local by default.** TinyASR runs through a native C bridge on the same
  machine. Local dictation makes no cloud calls for audio or text; in local
  mode the only network access is downloading model packs when one is missing.
- **Live typing on Linux.** An IBus engine shows underlined preedit and commits
  finalized words as you speak. If live IBus typing is unavailable, VoxPop
  falls back to a clipboard + `ydotool` paste on stop.
- **Insert on stop on Windows.** A global `RegisterHotKey` shortcut starts and
  stops dictation; finalized text is typed into the focused control with
  `SendInput` Unicode events, without touching the clipboard.
- **73 languages, verified models.** The language manager covers all 38 TinyASR
  language packs plus Silero VAD. Downloads use a pinned TinyASR revision and
  are checked against pinned SHA-256 digests before installation.
- **One shortcut, clear status.** A GNOME Shell capsule on Linux and a
  non-focusable QML overlay on Windows show listening, processing, success and
  error states.
- **Accessible settings.** The QML settings window provides light/dark
  slate-and-mint themes with an audited WCAG AA contrast palette, shortcut and
  endpoint settings, and a language/model manager.

## Quick start

### Linux (Ubuntu GNOME Wayland, x86_64)

```bash
curl -LO https://github.com/alimirash/VoxPop/releases/latest/download/voxpop-linux-x86_64.tar.gz
tar xzf voxpop-linux-x86_64.tar.gz
cd voxpop
./setup.sh
```

`setup.sh` installs system packages with `sudo`, builds or installs the TinyASR
bridge, installs the `voxpop` IBus engine and the **VoxPop Overlay** GNOME Shell
extension, and downloads any missing default model packs. **Log out and back
in once** after installing, then press `Ctrl+Q` in any text field. If the
capsule is not shown after logging in, enable the extension:

```bash
gnome-extensions enable voxpop-position@local
```

### Windows (10/11, x64)

Download and run
[`VoxPop-Setup-x64.exe`](https://github.com/alimirash/VoxPop/releases/latest/download/VoxPop-Setup-x64.exe).
The installer is per-user and does not require administrator privileges. Launch
**VoxPop** from the Start Menu, then press `Ctrl+Q` in any text field.

## Screenshots

The settings window and overlay use VoxPop's slate-and-mint identity in light
and dark themes. The complete set, including error states, is in
[`docs/UI.md`](docs/UI.md) and [`docs/screenshots/`](docs/screenshots/).

| Settings — light | Settings — dark |
| --- | --- |
| ![Settings general, light theme](docs/screenshots/settings-general-light.png) | ![Settings general, dark theme](docs/screenshots/settings-general-dark.png) |
| ![Language and model manager, light theme](docs/screenshots/settings-languages-light.png) | ![Language and model manager, dark theme](docs/screenshots/settings-languages-dark.png) |

| Recording overlay (light) | Recording overlay (dark) |
| --- | --- |
| ![Recording overlay, light theme](docs/screenshots/overlay-recording-light.png) | ![Recording overlay, dark theme](docs/screenshots/overlay-recording-dark.png) |

## Installation

### Supported platforms

| Platform | Architecture | Notes |
| --- | --- | --- |
| Ubuntu GNOME on Wayland | x86_64 | GNOME Shell 46–51; the Linux installer uses `apt`, `sudo`, IBus, `wl-clipboard`, `ydotool`, and a udev rule for `/dev/uinput` |
| Windows 10/11 | x64 | Per-user Inno Setup installer; global shortcut, overlay, and Unicode insertion use Win32 APIs |

### Verify a release download

Release artifacts are published with a `SHA256SUMS.txt` file:

```bash
curl -LO https://github.com/alimirash/VoxPop/releases/latest/download/SHA256SUMS.txt
curl -LO https://github.com/alimirash/VoxPop/releases/latest/download/voxpop-linux-x86_64.tar.gz
sha256sum --ignore-missing -c SHA256SUMS.txt
```

On Windows, compare `Get-FileHash .\VoxPop-Setup-x64.exe -Algorithm SHA256`
with the matching line in `SHA256SUMS.txt`. Release binaries are not currently
code-signed.

### What the Linux bundle installs

The Linux bundle contains the source tree, GNOME Shell extension, IBus engine,
a prebuilt TinyASR bridge, and any model archives available at build time.
`setup.sh` runs `packaging/linux/install.sh`, which:

- installs the required apt packages (`python3-venv`, PySide6, `sounddevice`,
  IBus, `wl-clipboard`, `ydotool`, build tools, and graphics libraries);
- installs the app under `~/.local/share/voxpop` and the `voxpop` wrapper in
  `~/.local/bin`;
- installs the IBus component and GNOME Shell extension
  `voxpop-position@local`;
- adds a udev rule and user-level `voxpop-ydotoold.service` for the synthetic
  paste fallback;
- downloads missing default packs (`fa.tzf`, `en-es-it-pt.tzf`, `tr-az.tzf`,
  and `silero_vad.onnx`) from the pinned TinyASR revision, verifying SHA-256.

Pass `--no-autostart` to skip the login autostart entry:

```bash
./setup.sh --no-autostart
```

To uninstall, run the uninstaller from the extracted bundle or a source
checkout. It removes the app, models, cache, extension, IBus component, desktop
entries, shortcut, and services; `--purge` also deletes `~/.config/voxpop` and
the system uinput rule files:

```bash
./packaging/linux/uninstall.sh          # keep settings
./packaging/linux/uninstall.sh --purge  # also remove settings and system rules
```

### Build from source (Linux)

Requirements:

- Ubuntu GNOME on Wayland (x86_64) with `sudo` access for package and udev
  installation;
- Python 3.11+ and a C compiler (installed by the script);
- a TinyASR source checkout built with
  `cargo build --release --features c-api` at the revision pinned in
  [`.github/workflows/ci.yml`](.github/workflows/ci.yml) (`TINYASR_COMMIT`);
  the build must provide `target/release/libtinyasr.a` and `include/tinyasr.h`;
- optional model `.gz` archives in `~/tinyasr/models`.

```bash
./packaging/linux/install.sh
# or: TINYASR_SRC=/path/to/tinyasr ./packaging/linux/install.sh
```

The installer looks for TinyASR at `TINYASR_SRC` (default `~/tinyasr`) and
models at `TINYASR_MODELS_SRC` (default `$TINYASR_SRC/models`). Pass
`--no-autostart` to skip login autostart.

To create a portable bundle for another Ubuntu GNOME machine:

```bash
./packaging/linux/pack.sh
# creates ./voxpop-bundle.tar.gz
VOXPOP_BUNDLE_OUT=dist/voxpop-linux-x86_64.tar.gz ./packaging/linux/pack.sh
```

The destination machine can extract the archive and run `./voxpop/setup.sh`.
The prebuilt bridge depends on glibc; if the destination has an incompatible
libc, build TinyASR there and set `TINYASR_SRC` when running `install.sh`. A
Persian walkthrough is available in [`docs/GUIDE.fa.md`](docs/GUIDE.fa.md).

### Build from source (Windows)

Prerequisites: Python 3.11+, Rust, Visual Studio Build Tools with the MSVC x64
toolchain, and a TinyASR checkout built with
`cargo build --release --features c-api` (producing
`target\release\tinyasr.lib`).

```powershell
py -m pip install "PySide6-Essentials==6.11.2" numpy sounddevice
$env:PYTHONPATH = "src"
pwsh packaging\windows\build-bridge.ps1 -TinyAsrSrc "$env:USERPROFILE\tinyasr"
py -m voxpop.cli settings
```

After the settings window opens, download at least one language pack and the
VAD model under **Language & Models**. The default dictation language is
Persian (`fa`), which needs `fa.tzf` plus `silero_vad.onnx`.

To build the installer, install PyInstaller and run Inno Setup from a checkout
with the bridge at `native\tinyasr_bridge.exe`. The installer packages
`dist\models\*` when that directory exists; otherwise model packs can be
downloaded in Settings after installation.

```powershell
py -m pip install pyinstaller
pyinstaller --noconfirm packaging\windows\voxpop.spec
$version = py -c "import sys; sys.path.insert(0, 'src'); import voxpop; print(voxpop.__version__)"
ISCC.exe "/DMyAppVersion=$version" packaging\windows\voxpop.iss
```

### Upgrading from an older install

- **Old flat VoxPop layout (`~/.local/share/voxpop/app.py`):** the Linux
  installer stops the legacy daemon, removes the old flat `.py` files, and
  replaces the legacy `~/.local/bin/voxpop` symlink with the new wrapper.
  Existing `~/.config/voxpop` settings are preserved.
- **Legacy VoiceType install:** config and models under `~/.config/voicetype`
  and `~/.local/share/voicetype` are migrated automatically on Linux.
- **Windows:** install the new `VoxPop-Setup-x64.exe` over the previous version;
  settings in `%APPDATA%\VoxPop` are kept.
- **Version notes:** see [`CHANGELOG.md`](CHANGELOG.md) before upgrading.

## Usage

1. Click into any text field (editor, browser, chat app, terminal with IBus
   support, and so on).
2. Press `Ctrl+Q` (or your configured shortcut). The recording indicator
   appears and VoxPop starts listening.
3. Speak. On Linux with a working IBus engine, tentative words appear
   underlined and finalized words are committed as you go. On Windows, and on
   the cloud backend, finalized text is inserted when you stop.
4. Press the shortcut again to finish. VoxPop commits or inserts the remaining
   text, restores the previous Linux IBus engine, and hides the overlay.

The indicator shows listening, starting, transcribing, pasting, success, or
error states. On Linux without live IBus typing, it can show **Paste on stop**.

### Language and models

The default language is Persian (`fa`). Choose any installed language in
`voxpop settings` → **Language & Models**, or set `VOXPOP_LANGUAGE=en` in the
env file. Missing packs are downloaded from the official
`TelegramMessenger/TinyASR` repository at a pinned revision and verified with
SHA-256. TinyASR recognizes one language per session; a new language takes
effect on the next session.

Model packs and the Silero VAD model are stored in the models directory (see
[Configuration](#configuration)). Removing a language pack deletes only its
`.tzf` file; the VAD model is kept.

### Meeting Mode

Meeting Mode is a separate workflow from dictation. Open `voxpop meetings` (or
**Settings → Meetings → Open Meetings**), choose English or Persian, choose an
application/audio source, and start. It never enters text into another
application, and closing the meeting window does not stop a recording.
Dictation and meeting capture cannot run at the same time; processing files
does not block dictation.

On Linux, Meeting Mode uses PipeWire/PulseAudio monitor capture without muting
playback. Application entries are live playback streams, not windows; an
application must be playing audio to appear, and browser audio may include
more than one tab. On Windows, the microphone and all-system-audio loopback
are supported through `soundcard`; per-application process loopback is not
implemented in this release, so Meeting Mode offers all system audio as the
fallback. Protected/exclusive audio may be unavailable on either platform.

Each meeting is saved under the configured output folder:

```text
Meeting-2027-01-01-14-30/
  Audio/01-microphone.wav   original source capture (rotated when large)
  Audio/02-system.wav       original second source (kept by default)
  Audio.wav                 derived 48 kHz playback mix of all sources
  Meeting-Raw.md            immutable recognition text
  Meeting.md                editable and corrected transcript
  .voxpop/state.json        recovery and structured transcript state
  .voxpop/journal.jsonl     append-only lifecycle events
```

Each capture source is written directly to disk in bounded chunks and rotated
before it reaches the practical WAV size limit. After Stop, `Audio.wav` is
streamed from the source files with bounded memory, and the originals remain
the authoritative recordings. If retention is disabled, all audio is deleted
only after processing succeeds; if the derived mix cannot be built, source
recordings are kept rather than deleting the only copy of the meeting.

The LLM correction step uses its own API base URL, model, optional key and
prompt in Meetings → Settings. Automatic correction after transcription is
opt-in; manual **Correct transcript** is always available. It produces a
preview, and `Meeting.md` changes only when the correction is approved. Manual
edits and speaker assignments are never silently overwritten. A correction or
transcription failure leaves the session and audio available for retry in
History.

Capture writes incrementally, transcripts are checkpointed, and unfinished
sessions appear in History after a restart. Low disk space warns first; a
critically low disk triggers an emergency finalisation so files are not
corrupted. Recording stop is otherwise always explicit: silence, reaching the
warning duration, closing the selected application, or disconnect of one
source never stops it.

### Errors, recordings, and logs

Errors appear in the overlay for a few seconds. The last recording is kept at
`~/.cache/voxpop/last.wav` on Linux or
`%LOCALAPPDATA%\VoxPop\cache\last.wav` on Windows. Logs are written to
`~/.cache/voxpop/voxpop.log` and `~/.cache/voxpop/ime.log` on Linux, and
`%LOCALAPPDATA%\VoxPop\cache\voxpop.log` on Windows.

## Configuration

Open settings with `voxpop settings` on Linux, `VoxPop.exe settings` on
Windows, or the **VoxPop** launcher. The settings window manages the global
shortcut, the optional cloud transcription URL, dictation language, model
downloads, recording-overlay height, and the light/dark appearance.

### Files and paths

| Purpose | Linux | Windows |
| --- | --- | --- |
| Settings | `~/.config/voxpop/config.json` | `%APPDATA%\VoxPop\config.json` |
| Env file | `~/.config/voxpop/env` | `%APPDATA%\VoxPop\env` |
| Models | `~/.local/share/voxpop/models` after install; `<repo>/models` from source | `%LOCALAPPDATA%\Programs\VoxPop\models` after install; `<repo>\models` from source |
| Cache / logs | `~/.cache/voxpop/{voxpop.log,ime.log,last.wav}` | `%LOCALAPPDATA%\VoxPop\cache\{voxpop.log,last.wav}` |
| Local control | `$XDG_RUNTIME_DIR/voxpop.sock` (falls back to `/tmp`) | `%LOCALAPPDATA%\VoxPop\control.json` (loopback TCP with token) |

`config.json` keys (also editable in Settings):

| Key | Default | Meaning |
| --- | --- | --- |
| `shortcut` | `Ctrl+Q` | Global dictation shortcut (GNOME custom keybinding on Linux; `RegisterHotKey` on Windows) |
| `api_url` | `http://localhost:9000/v1/audio/transcriptions` | Transcription endpoint used only when the cloud backend is enabled |
| `theme` | `light` | Settings/overlay appearance: `light` or `dark` |
| `overlay_offset` | `0` | Extra pixels (0–240) to lift the recording overlay above its automatic position over the panel/dock; the Settings slider previews changes live and saves automatically |

### Custom logo

Drop an image named `logo.png` (or `logo.jpg`, `logo.jpeg`, `logo.webp`, or
`logo.svg`) into the VoxPop config directory to replace the built-in VoxPop
speech-bubble **V** mark in the Settings sidebar and About page:

- Linux: `~/.config/voxpop/logo.png`
- Windows: `%APPDATA%\VoxPop\logo.png`

The image is rendered with `PreserveAspectFit` inside the rounded brand badge.
If the custom image cannot be decoded, VoxPop falls back to the built-in
speech-bubble **V** asset (or the simple **V** tile if assets are unavailable).
Settings picks up the change immediately when a file is added or replaced.

### Environment variables

The env file uses simple `KEY=value` lines. Process environment variables take
precedence over values in the env file. **Only the four keys marked "env file
or process env" are read from the env file**; the remaining keys are read from
the process environment before the daemon starts.

Use [`.env.example`](.env.example) as a template for `~/.config/voxpop/env`
or `%APPDATA%\VoxPop\env`, and keep the file owner-only on Linux:

```bash
mkdir -p ~/.config/voxpop
install -m 600 .env.example ~/.config/voxpop/env
```

| Variable | Read from | Default | Purpose |
| --- | --- | --- | --- |
| `VOXPOP_BACKEND` | env file or process env | `tinyasr` | `tinyasr` for local dictation, or `openai` for an OpenAI-compatible cloud endpoint (aliases `cloud`, `whisper`, `api` are accepted) |
| `VOXPOP_LANGUAGE` | env file or process env | `fa` for TinyASR; unset for cloud | Dictation language code; one language per TinyASR session; sent to the cloud backend only when set |
| `VOXPOP_API_KEY` | env file or process env | unset | Bearer token for the optional cloud backend; read only in cloud mode |
| `VOXPOP_MODEL` | env file or process env | `whisper-1`; OpenRouter defaults to `openai/whisper-large-v3-turbo` | Model name sent to the cloud endpoint |
| `VOXPOP_PASTE` | process env only | `shift+insert` | Linux fallback paste key sequence; supported keys are `ctrl`, `shift`, `alt`, `insert`, and `v` |
| `VOXPOP_TINYASR_MODELS` | process env only | install models directory | Override the local TinyASR models directory |
| `VOXPOP_APP_DIR` | process env only | repository/install root | Override the app root used to locate `native/` and `models/` |
| `VOXPOP_BRIDGE` | process env only | `<app dir>/native/tinyasr_bridge[.exe]` | Explicit TinyASR bridge executable path |
| `VOXPOP_BIN` | process env only | `~/.local/bin/voxpop` | Launcher path written into the GNOME custom keybinding |
| `VOXPOP_RUNTIME_DIR` | process env only | `%LOCALAPPDATA%\VoxPop` | Windows: directory for `control.json` (also used by tests) |

Process-environment-only values such as `VOXPOP_PASTE` and `VOXPOP_TINYASR_MODELS` are not
read from the env file. For a running installed daemon, quit it, export the
variable in the environment that launches the daemon, and start it again.

### Optional cloud backend

Any endpoint that accepts OpenAI-compatible audio transcription requests works.
VoxPop sends multipart form data (`file`, `model`, `response_format`, plus
`language` when set) by default. When the configured URL contains `openrouter.ai`, it automatically
uses OpenRouter's JSON/base64 `input_audio` format and the default model
`openai/whisper-large-v3-turbo`.

1. In Settings → **General**, set the endpoint URL.
2. Put the backend and credentials in the env file, for example:

```bash
# ~/.config/voxpop/env
VOXPOP_BACKEND=openai
VOXPOP_API_KEY=sk-or-...
VOXPOP_MODEL=openai/whisper-large-v3-turbo
```

Omit `VOXPOP_API_KEY` for a local or no-auth endpoint. For a generic
OpenAI-compatible server, set `VOXPOP_MODEL` to the server's model name
(default `whisper-1`). Env-file lines do not support inline comments; keep
comments on their own lines. The cloud backend inserts finalized text on stop
(paste-on-stop) and does not provide Linux live preedit. Cloud requests send
audio to the configured endpoint; do not dictate secrets to endpoints you do
not trust. Local TinyASR mode never calls this endpoint or reads
`VOXPOP_API_KEY`.

### Command-line interface

On Linux, `voxpop` is installed in `~/.local/bin`; on Windows, the frozen app
accepts the same commands as `VoxPop.exe <command>` (or
`py -m voxpop.cli <command>` from a source checkout with `PYTHONPATH=src`).

| Command | Behavior |
| --- | --- |
| `voxpop` or `voxpop toggle` | Start or finish dictation |
| `voxpop settings` | Open the settings window, starting the daemon if needed |
| `voxpop meetings` | Open the separate Meeting Mode window |
| `voxpop start` | Start the daemon if it is not already running |
| `voxpop quit` | Ask the running daemon to quit |
| `voxpop ping` | Send a health check to the daemon (starts it if absent) |

Commands are delivered over a local Unix socket on Linux or a token-authenticated
loopback TCP socket on Windows. The CLI itself is stdlib-only and starts the
daemon detached when no instance is running.

## Architecture

VoxPop has one shared Python core and thin platform adapters. A long-lived
daemon owns the Qt event loop, records 16 kHz mono audio, and talks to a native
TinyASR bridge. The bridge returns finalized and tentative words; the controller
assembles the transcript and chooses live IBus typing (Linux) or insertion on
stop (Windows and cloud).

```mermaid
flowchart LR
    accTitle: VoxPop dictation data flow
    accDescr: A shortcut sends a command to the daemon, which records audio and routes it to local TinyASR or the optional cloud endpoint before inserting text into the focused app.

    shortcut([⌨️ Global shortcut]) --> cli[⚙️ voxpop CLI]
    cli -->|Unix socket / loopback TCP| daemon[🖥️ Daemon and controller]
    daemon --> recorder[🎙️ Recorder]
    recorder --> backend{⚙️ VOXPOP_BACKEND}
    backend -->|tinyasr| bridge[🧠 TinyASR C bridge]
    backend -->|openai| cloud[☁️ Cloud transcription API]
    bridge --> transcript[📝 Transcript state]
    transcript --> insert[📋 IBus / clipboard / SendInput]
    cloud --> insert
    daemon -.-> overlay[🪟 GNOME capsule / QML overlay]
```

| Piece | Linux | Windows |
| --- | --- | --- |
| Global shortcut | GNOME custom keybinding running `voxpop toggle` | `RegisterHotKey` on a daemon thread |
| Daemon control | Unix socket via `voxpop` CLI | Loopback TCP + token in `control.json` |
| Recording | `sounddevice`, 16 kHz mono | `sounddevice`, 16 kHz mono |
| Local transcription | Long-lived C bridge linked to `libtinyasr.a` | Same C bridge built with MSVC |
| Live typing | IBus engine (preedit + commit) | Final words via `SendInput` Unicode |
| Recording indicator | GNOME Shell extension capsule | Non-focusable QML overlay |
| Fallback insertion | `wl-copy` + `ydotool` | `SendInput` (clipboard untouched) |
| Settings / overlay UI | QML (Qt Quick) themed windows | QML (Qt Quick) themed windows |

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the package layout,
protocols, state machine, threading rules, and platform adapter contracts.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No speech output | Make sure the microphone is not muted (`wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 0` on Linux), check the logs, and confirm a language pack and `silero_vad.onnx` are installed |
| Overlay capsule never appears (Linux) | Run `gnome-extensions enable voxpop-position@local`, then log out/in; extension code and CSS load at login. Confirm GNOME Shell 46–51 is in use |
| Live typing does not work (Linux) | Check that IBus is running and the `voxpop` engine is listed with `ibus list-engine`; apps without usable IBus fall back to paste on stop |
| Paste fallback fails (Linux) | Check `systemctl --user status voxpop-ydotoold`, `/dev/uinput` access, and that `wl-clipboard` and `ydotool` are installed |
| Shortcut conflicts with an app | Change the shortcut in Settings (for example `Super+Space`); `Ctrl+Q` is “Quit” in many Linux apps. On Windows, a conflicting registration is logged |
| Model download fails or is rejected | Check network access to `huggingface.co`; a SHA-256 mismatch aborts installation. Retry from **Language & Models** |
| No text inserted on Windows | Confirm the target app is not blocking synthetic input, try a normal non-elevated window, and check `%LOCALAPPDATA%\VoxPop\cache\voxpop.log` |
| “No speech detected” | The recording lasted at least 0.4 s but produced no text, usually because the microphone was muted or captured only silence; speak after the listening state appears. Recordings shorter than 0.4 s end silently |

Logs and recordings are in the locations listed under [Files and
paths](#files-and-paths). Remove API keys and personal dictated text before
sharing logs in an issue.

## Development

Requirements: Python 3.11+, `PySide6-Essentials`, `numpy`, and `sounddevice`.
The test suite uses stdlib `unittest` and headless Qt, so it needs no display,
microphone, or TinyASR library.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]" "PySide6-Essentials==6.11.2" numpy sounddevice
make test     # full unit test suite
make lint     # ruff, compileall, shell syntax + shellcheck
make check    # both
```

To regenerate the UI screenshots, run `make screenshots`. See
[`CONTRIBUTING.md`](CONTRIBUTING.md) for development setup, conventions,
branching, commits, and review expectations. Security issues should follow
[`SECURITY.md`](SECURITY.md); community expectations are in
[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — packages, data flow, bridge
  protocol, state machine, threading, runtime paths, and release pipeline.
- [`docs/UI.md`](docs/UI.md) — screenshots, VoxPop visual identity, contrast
  audit, and the language/model manager.
- [`docs/GUIDE.fa.md`](docs/GUIDE.fa.md) — Persian user guide.
- [`CHANGELOG.md`](CHANGELOG.md) — release history (Keep a Changelog format).
- [`CONTRIBUTING.md`](CONTRIBUTING.md), [`SECURITY.md`](SECURITY.md), and
  [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) — contribution, security, and
  community policies.

## License

VoxPop is released under the [MIT License](LICENSE).
