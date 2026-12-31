# VoxPop architecture

VoxPop is a local-first dictation app with one shared core and two platform
adapters. A long-lived daemon records the microphone, streams audio to the
TinyASR C bridge, and inserts text into the focused application. On Linux it
uses an IBus engine for live preedit/commit and a GNOME Shell capsule; on
Windows it registers a global hotkey, shows a non-focusable QML overlay, and
inserts final words with `SendInput`. A small stdlib CLI sends commands over a
local control channel.

## Package layout

```text
src/voxpop/
  __main__.py          python -m voxpop -> cli
  cli.py               voxpop toggle|settings|quit|start (stdlib only)
  daemon.py            Qt event loop + control server (Unix socket or loopback TCP)
  controller.py        session orchestration, threads, signals, fallback insertion
  core/                pure logic; no Qt/gi/sounddevice/subprocess/platform imports
    config.py          JSON config, XDG/AppData paths, env-file lookup, bridge path
    models.py          LANG_MODELS map, installed model files, language env
    session.py         Session dataclass + resolve_backend/resolve_language
    transcript.py      join_words + TranscriptState event machine
    packs.py           pinned TinyASR model catalog + SHA-256 verified downloads
  asr/
    tinyasr.py         TinyAsrBridge subprocess protocol + model_for_language
    cloud.py           optional OpenAI-compatible HTTP transcription client
  audio/
    recorder.py        16 kHz mono capture + float32 live tap (sounddevice)
  ui/
    qml/               QML settings window and overlay window
    qml_app.py         QQmlApplicationEngine wiring for settings + overlay
    backend.py         SettingsBackend / OverlayBackend Qt-facing API
    theme.py           explicit light/dark colour tokens + WCAG contrast audit
  platform/
    __init__.py        OS selection factory (overlay/inserter/ime/hotkey/IPC)
    base.py            Hotkey, TextInserter, Overlay, IPC protocols
    linux/
      ipc.py           Unix control socket path + stdlib client
      shortcut.py      GnomeHotkey (gsettings custom keybinding)
      ibus.py          ImeServer socket + engine switching helpers
      ime_engine.py    IBus engine process (preedit + commit)
      overlay.py       OverlayServer Unix socket (JSON lines)
      inserter.py      WaylandInserter (wl-copy + ydotool)
    windows/
      ipc.py           loopback TCP control server + token client
      shortcut.py      WinHotkey (RegisterHotKey + message-loop thread)
      inserter.py      WindowsInserter (SendInput Unicode, final words only)
      overlay.py       QtOverlay (non-focusable QML window)
      backdrop.py      Windows 11 Acrylic/Mica + WS_EX_NOACTIVATE helpers
native/
  tinyasr_bridge.c     portable stdin/stdout JSON bridge linked to TinyASR
  build-bridge.sh      Linux gcc build
extension/             GNOME Shell overlay extension (voxpop-position@local)
packaging/linux/       install.sh, uninstall.sh, pack.sh
packaging/windows/     build-bridge.ps1, voxpop.spec, runtime_qml.py, voxpop.iss, daemon_entry.py
.github/workflows/     ci.yml, codeql.yml, release.yml
tests/                 stdlib unittest suite (no pytest)
```

Dependency direction: `core/` imports only the standard library. `asr/`,
`audio/`, `ui/`, `platform/`, `controller.py`, and `daemon.py` may import
`core/`; `core/` never imports them. Platform code is reached through
`platform/__init__.py` and the small protocols in `platform/base.py`, so
`controller.py` contains no direct Linux- or Windows-only imports at module
load time.

## Data flow

1. **Command**
   - Linux: the GNOME shortcut or desktop entry runs `voxpop toggle`; `cli.py`
     writes one line to `$XDG_RUNTIME_DIR/voxpop.sock`, spawning the daemon if
     absent.
   - Windows: `WinHotkey` receives `WM_HOTKEY` on a message-loop thread and
     emits a Qt signal into `Controller.toggle()` on the main thread. The
     frozen `VoxPop.exe` doubles as the CLI (`VoxPop.exe <command>`); both it
     and the source CLI talk to the daemon over a token-authenticated loopback
     TCP socket whose port/token live in
     `%LOCALAPPDATA%\VoxPop\control.json`.
2. **Daemon** — `daemon.py` owns `QApplication` and a `Controller`. On Linux the
   control server is a `QLocalServer`; on Windows it is a `QTcpServer` bound to
   `127.0.0.1` with an ephemeral port. Commands run on the Qt main thread.
3. **Recording** — `Controller.start()` creates a `Session` and starts
   `Recorder`. PortAudio callbacks append int16 chunks and forward float32 mono
   chunks to a queue; a pump thread feeds `TinyAsrBridge.push_audio`.
4. **TinyASR setup** — a worker thread resolves the language, checks the model
   and VAD files, attaches the IBus engine on Linux (skipped on Windows),
   preloads the bridge (`PRELOAD asr vad`) and starts the session (`START
   lang`). Results return to the main thread through Qt signals.
5. **Live typing (Linux)** — bridge stdout lines become `events`/`finish_events`
   Qt signals. `TranscriptState.apply()` computes a finalized delta and
   tentative preedit; the controller sends them to the IBus engine over
   `$XDG_RUNTIME_DIR/voxpop-ime.sock`. Focus loss has a 350 ms grace period;
   commits during a blip are buffered and flushed on focus-in.
6. **Insertion on stop**
   - Linux: remaining text not committed live is pasted by `WaylandInserter`
     (clipboard snapshot, `wl-copy`, `ydotool`, restore). The previous IBus
     engine is always restored.
   - Windows: the session never enters live mode, so `WindowsInserter` types
     the finalized text once via `SendInput` Unicode key events. It does not
     touch the clipboard and never inserts tentative words.
7. **Overlay**
   - Linux: `OverlayServer` broadcasts JSON lines on
     `$XDG_RUNTIME_DIR/voxpop-overlay.sock`; the GNOME Shell extension draws
     the non-reactive capsule.
   - Windows: `QtOverlay` drives `Overlay.qml` (a `Qt.Tool` window with
     `WindowDoesNotAcceptFocus | WindowTransparentForInput`, additionally
     `WS_EX_NOACTIVATE | WS_EX_TRANSPARENT`). The settings window applies the
     Windows 11 Acrylic/Mica backdrop with `DwmSetWindowAttribute`.
8. **Cloud fallback** — only when `VOXPOP_BACKEND=openai`; `asr/cloud.py`
   sends the WAV to the configured URL. TinyASR mode never calls it and never
   reads `VOXPOP_API_KEY`.

## Settings and model manager

`Settings.qml` binds to `SettingsBackend`; `Overlay.qml` binds to
`OverlayBackend`. Both engines call `backend.setParent(engine)` before
`setContextProperty` so Python ownership survives. Colours come only from the
explicit token tables in `ui/theme.py`; `tests/test_theme.py` enforces WCAG AA
for every foreground/background pair in both themes.

`core/packs.py` pins the official `TelegramMessenger/TinyASR` revision and the
SHA-256/size of all 38 language packs plus `silero_vad.onnx.gz`. Downloads run
on a `QThread`, report byte progress, support cancellation, verify the digest
before decompressing, and install atomically. Removal deletes only the `.tzf`.

## Session state machine

`idle -> preparing -> recording -> finishing -> processing -> pasting -> success -> idle`.
Errors move to `error` (auto-hide) and a toggle restarts. `finishing`,
`processing`, `pasting`, and `success` ignore repeated toggles. Already
committed IBus text is never rewritten.

## Threading rules

- Qt objects and controller state changes stay on the main thread; worker
  threads only emit signals (`ev_setup`, `ev_events`, `ev_transcribe_*`,
  `ev_paste_done`, `ev_hotkey`, ...).
- Audio callbacks must not block: they only enqueue.
- `TinyAsrBridge` owns its reader/stderr threads and a write lock.
- Linux overlay/IME servers and the Windows hotkey message loop run their own
  daemon threads; the Windows control server lives on the Qt main thread.

## Runtime paths

`config.APP_DIR` is the repository/install root (three parents above
`src/voxpop/core/config.py`, overridable with `VOXPOP_APP_DIR`; in a frozen
PyInstaller build it is the directory containing the executable). From it:
`native/tinyasr_bridge[.exe]`, `models/`.

| | Linux | Windows |
| --- | --- | --- |
| Config / env | `~/.config/voxpop/{config.json,env}` | `%APPDATA%\VoxPop\{config.json,env}` |
| Cache / log | `~/.cache/voxpop/{voxpop.log,ime.log,last.wav}` | `%LOCALAPPDATA%\VoxPop\cache\{voxpop.log,last.wav}` |
| Control | `$XDG_RUNTIME_DIR/voxpop.sock` | `%LOCALAPPDATA%\VoxPop\control.json` (loopback TCP) |
| Overlay | `$XDG_RUNTIME_DIR/voxpop-overlay.sock` | in-process QML window |
| IME | `$XDG_RUNTIME_DIR/voxpop-ime.sock` | none (final-word SendInput) |

## Packaging and release

- `packaging/linux/pack.sh` builds `voxpop-bundle.tar.gz` (or
  `VOXPOP_BUNDLE_OUT`) with source, extension, docs, prebuilt bridge and
  optional local model archives. `install.sh` downloads any missing default
  packs through `core.packs` with pinned SHA-256 verification.
- `packaging/windows/build-bridge.ps1` builds `tinyasr_bridge.exe` with MSVC
  against `tinyasr.lib`; `voxpop.spec` builds the `VoxPop` PyInstaller bundle
  (daemon + CLI dispatcher + QML data); `voxpop.iss` builds the per-user Inno
  Setup installer.
- `.github/workflows/ci.yml` runs on pushes to `main`, pull requests and
  `workflow_call`: unit tests on Ubuntu and Windows (Python 3.11/3.12), lint
  and shell checks, dependency review on PRs, and Linux/Windows package builds
  from a pinned TinyASR commit. The Linux build verifies the bundle contents
  (no internal plans) and smoke-tests the bridge.
- `.github/workflows/release.yml` runs on `v*` tags, validates the tag against
  `voxpop.__version__`, calls `ci.yml`, and publishes both artifacts plus
  `SHA256SUMS.txt` to the GitHub Release.
- `.github/workflows/codeql.yml` runs CodeQL analysis for Python on pushes,
  pull requests and a weekly schedule.
- `pack.sh` defensively removes `docs/superpowers` so internal planning notes
  never enter a published bundle.

## Adding a platform

1. Create `platform/<name>/` and implement the four protocols from
   `platform/base.py`: `Hotkey` (`validate/apply/remove`), `TextInserter`
   (`snapshot/set_clipboard/paste/restore`), `Overlay`
   (`show/set_state/set_level/error/hide`), and `IPC` (`start/stop`).
2. Add a stdlib-compatible control client/server (Unix socket on Linux, local
   token-authenticated TCP on Windows).
3. Wire the adapters into `platform/__init__.py`; keep `core/` OS-free and
   `controller.py` free of top-level platform imports.
4. Add packaging under `packaging/<name>/` and wire it into the release
   workflow.

## Tests

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m unittest discover -s tests -v
```

The suite uses stdlib `unittest` and fakes/offscreen Qt, so it runs without a
display, microphone, or TinyASR library. It covers transcript assembly, model
packs, config/language handling, theme contrast, QML loading and state
bindings, Linux socket servers, and the Windows shortcut parser, SendInput
encoding, loopback IPC server and QML overlay lifecycle.
