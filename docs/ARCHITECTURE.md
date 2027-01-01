# VoxPop architecture

VoxPop is a local-first dictation app with one shared Python core and thin
platform adapters. A long-lived daemon records the microphone, streams audio to
the TinyASR C bridge, and inserts text into the focused application. On Linux
it uses an IBus engine for live preedit/commit and a GNOME Shell capsule; on
Windows it registers a global hotkey, shows a non-focusable QML overlay, and
inserts final words with `SendInput`. A small stdlib CLI sends commands over a
local control channel.

## Architecture overview

```mermaid
flowchart LR
    accTitle: VoxPop architecture overview
    accDescr: A shortcut command reaches the daemon over a local control channel, recorded audio goes to local TinyASR or the optional cloud endpoint, and finalized text is inserted through IBus or the platform fallback.

    shortcut([⌨️ Global shortcut]) --> cli[⚙️ voxpop CLI]
    cli -->|local socket / loopback TCP| daemon[🖥️ Daemon and controller]
    daemon --> recorder[🎙️ Recorder 16 kHz mono]
    recorder --> backend{⚙️ Backend}
    backend -->|tinyasr| bridge[🧠 TinyASR C bridge]
    backend -->|openai| cloud[☁️ Cloud transcription API]
    bridge --> transcript[📝 Transcript state]
    transcript --> insert[📋 IBus / clipboard / SendInput]
    cloud --> insert
    daemon -.-> overlay[🪟 GNOME capsule / QML overlay]
```

## Package layout

```text
src/voxpop/
  __init__.py          package version (single source of truth)
  __main__.py          python -m voxpop -> cli
  cli.py               voxpop toggle|settings|quit|start|ping (stdlib only)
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
docs/                  architecture, UI notes, Persian guide, screenshots
tools/                 capture_screenshots.py
.github/workflows/     ci.yml, codeql.yml, dependency-review.yml, release.yml
tests/                 stdlib unittest suite (no pytest)
```

Dependency direction: `core/` contains pure logic with no Qt, `gi`,
`sounddevice`, subprocess, or platform imports; it uses the standard library
and the package version from `voxpop.__init__`. `asr/`, `audio/`, `ui/`,
`platform/`, `controller.py`, and `daemon.py` may import `core/`; `core/` never
imports them. Platform code is reached through `platform/__init__.py` and the
small protocols in `platform/base.py`, so `controller.py` contains no direct
Linux- or Windows-only imports at module load time.

## Data flow

1. **Command**
   - Linux: the GNOME shortcut or desktop entry runs `voxpop toggle`; `cli.py`
     writes one line to `$XDG_RUNTIME_DIR/voxpop.sock` and spawns the daemon
     detached if no instance is running.
   - Windows: `WinHotkey` receives `WM_HOTKEY` on a message-loop thread and
     emits a Qt signal into `Controller.toggle()` on the main thread. The
     frozen `VoxPop.exe` doubles as the CLI (`VoxPop.exe <command>`); both it
     and the source CLI talk to the daemon over a token-authenticated loopback
     TCP socket whose port and token live in
     `%LOCALAPPDATA%\VoxPop\control.json`.
2. **Daemon** — `daemon.py` owns `QApplication` and a `Controller`. On Linux the
   control server is a `QLocalServer`; on Windows it is a `QTcpServer` bound to
   `127.0.0.1` with an ephemeral port. Commands run on the Qt main thread.
3. **Recording** — `Controller.start()` creates a `Session` and starts
   `Recorder`. PortAudio callbacks append int16 chunks for the WAV save and
   forward float32 mono chunks to a queue; a pump thread feeds
   `TinyAsrBridge.push_audio`.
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
     (snapshot text clipboard/primary, `wl-copy`, `ydotool`, restore). The
     previous IBus engine is always restored.
   - Windows: the session never enters live mode, so `WindowsInserter` types
     the finalized text once via `SendInput` Unicode key events. It does not
     touch the clipboard and never inserts tentative words.
   - Cloud: when the cloud backend is active, the recorded WAV is transcribed
     by `asr/cloud.py` and the returned text is inserted on stop using the
     platform fallback inserter.
7. **Overlay**
   - Linux: `OverlayServer` broadcasts JSON lines on
     `$XDG_RUNTIME_DIR/voxpop-overlay.sock`; the GNOME Shell extension draws
     the non-reactive capsule.
   - Windows: `QtOverlay` drives `Overlay.qml` (a `Qt.Tool` window with
     `WindowDoesNotAcceptFocus | WindowTransparentForInput`, additionally
     `WS_EX_NOACTIVATE | WS_EX_TRANSPARENT`). The settings window applies the
     best-effort Windows 11 Acrylic/Mica backdrop with `DwmSetWindowAttribute`.
8. **Cloud fallback** — only when the backend resolves to cloud (`openai`, or
   aliases `cloud`, `whisper`, `api`); `asr/cloud.py` sends the WAV to the
   configured URL. TinyASR mode never calls it and never reads
   `VOXPOP_API_KEY`. A URL containing `openrouter.ai` uses a JSON/base64
   `input_audio` request; other endpoints receive multipart form data.

### Bridge protocol

`native/tinyasr_bridge.c` reads one tab-separated command per line from stdin
and writes one JSON object per line to stdout. Python talks to it through
`asr/tinyasr.py`.

| Command | Arguments | Output |
| --- | --- | --- |
| `PRELOAD` | `<asr_path>\t<vad_path>` (`vad_path` may be `-` or omitted) | `{"type":"ready",...}` or `{"type":"error","message":...}` |
| `START` | `<language>` | No success line; an error line on failure |
| `AUDIO` | `<base64 float32 little-endian mono PCM>` | `{"type":"events","events":[...]}` when there are events |
| `FINISH` | none | Optional `{"type":"finish_events",...}` followed by `{"type":"done"}` |
| `PING` | none | `{"type":"pong"}` |
| `QUIT` | none | Process exits |

Errors use `{"type":"error","message":"..."}`. The bridge links the TinyASR C
API (`libtinyasr.a` on Linux, `tinyasr.lib` on Windows) and keeps the loaded
models and session in process memory.

## Meeting Mode architecture

Meeting Mode is a separate package (`src/voxpop/meeting/`), controller and QML
window. It does not use the dictation `Session`, `TranscriptState`, IBus or
text inserter. Only a process-wide capture flag prevents dictation from
starting while a meeting microphone is live.

```text
Platform capture worker ──> incremental 48 kHz PCM WAV + manifest
                                      │
                 bounded utterance reader (tails files)
                                      │
          TinyASR/cloud lane + local speaker clustering
                                      │
                    structured state (JSON) + journal
                       │                         │
             Meeting-Raw.md          editable Meeting.md
                                               │
                            independent LLM proposal (never auto-applied)
```

- `meeting/capture.py` chooses Pulse/PipeWire command capture on Linux and
  microphone/system loopback (`sounddevice`/`soundcard`) elsewhere. Spooling
  to disk happens in the capture worker, not the UI thread. Per-application
  Windows loopback is not claimed by this adapter and falls back explicitly to
  system audio.
- `meeting/wav.py` writes WAV headers periodically and rotates before large
  file limits. `meeting/store.py` uses atomic state replacement, a journal,
  and deterministic Markdown rendering. State is authoritative. Recovery
  repairs WAV headers and removes interrupted mix temporary files.
- `meeting/mix.py` builds the derived `Audio.wav` after Stop by streaming
  aligned source chunks with bounded memory; a single 48 kHz source is linked
  or copied rather than recomputed. Source stems stay authoritative and are
  only pruned once processing is complete and retention is disabled.
- `meeting/pipeline.py` reads only newly appended complete frames, segments at
  energy boundaries, caps an utterance at 30 seconds, transcribes sequentially
  and discards audio buffers after the segment. A slow recognizer makes the
  disk-backed lag grow rather than accumulating unbounded RAM or dropping
  frames. Stable segment ids make retries idempotent.
- Speaker clustering is local to a session. It uses short spectral features
  and bounded centroids; it does not enrol or recognise people across
  meetings. Overlapping segments remain separate and are flagged.
- Correction (`meeting/llm.py`) returns text keyed by segment id. Automatic
  correction is disabled by default; manual correction is always available.
  Revision checks protect concurrent manual edits; a proposal cannot change raw
  text, speakers, times or order, and no file is changed until approval.
- Each stage has its own state and error. A failed recognizer or LLM never
  closes capture or deletes audio. Recovery marks interrupted recording
  inactive and leaves the source and transcript available for inspection.
  Dictation is only blocked while a meeting microphone is actively capturing;
  transcript processing and editing do not block it.

## Settings and model manager

`Settings.qml` binds to `SettingsBackend`; `Overlay.qml` binds to
`OverlayBackend`. Both engines call `backend.setParent(engine)` before
`setContextProperty` so Python ownership survives. Colours come only from the
explicit token tables in `ui/theme.py`; `tests/test_theme.py` enforces WCAG AA
for every foreground/background pair in both themes. The settings UI also
toggles appearance, validates and applies the shortcut/endpoint, and updates
`config.json` and the language env line.

`core/packs.py` pins the official `TelegramMessenger/TinyASR` revision and the
SHA-256/size of all 38 language packs plus `silero_vad.onnx.gz`. Downloads run
on a `QThread`, report byte progress, support cancellation, verify the digest
before decompressing, and install atomically. Removal deletes only the `.tzf`;
the VAD model is kept.

## Session state machine

```text
TinyASR: idle -> preparing -> recording -> finishing -> pasting -> success -> idle
Cloud:   idle -> preparing -> recording -> processing -> pasting -> success -> idle
Errors:  any active state -> error -> idle (auto-hide)
```

`finishing`, `processing`, `pasting`, and `success` ignore repeated toggles.
The overlay receives `recording`, `processing`, `pasting` (Windows), `success`,
or `error` updates independently of the controller state names. Already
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
| Models | install: `~/.local/share/voxpop/models`; source: `<repo>/models` | install: `%LOCALAPPDATA%\Programs\VoxPop\models`; source: `<repo>\models` |

`VOXPOP_TINYASR_MODELS` overrides the models directory and `VOXPOP_BRIDGE`
overrides the bridge path (both from the process environment). The env file is
read only for `VOXPOP_BACKEND`, `VOXPOP_LANGUAGE`, `VOXPOP_API_KEY`, and
`VOXPOP_MODEL`; process environment variables take precedence. See the README
for the complete variable reference.

## Packaging and release

- `packaging/linux/pack.sh` builds `voxpop-bundle.tar.gz` (or
  `VOXPOP_BUNDLE_OUT`) with source, extension, docs, prebuilt bridge and
  optional local model archives. It excludes caches and internal planning
  documents. `install.sh` downloads any missing default packs through
  `core.packs` with pinned SHA-256 verification.
- `packaging/windows/build-bridge.ps1` builds `tinyasr_bridge.exe` with MSVC
  against `tinyasr.lib` and the Windows system libraries; `voxpop.spec` builds
  the `VoxPop` PyInstaller bundle (daemon + CLI dispatcher + QML data);
  `voxpop.iss` builds the per-user Inno Setup installer.
- `.github/workflows/ci.yml` runs on pushes to `main`, pull requests,
  `workflow_dispatch`, and `workflow_call`: unit tests on Ubuntu and Windows
  (Python 3.11/3.12), lint and shell checks, and Linux/Windows package builds
  from a pinned TinyASR commit. The Linux build verifies the bundle contents
  (no internal planning documents) and smoke-tests the bridge.
- `.github/workflows/dependency-review.yml` runs dependency review on pull
  requests.
- `.github/workflows/codeql.yml` runs CodeQL analysis for Python on pushes,
  pull requests, and a weekly schedule.
- `.github/workflows/release.yml` runs on `v*` tags, validates the tag against
  `voxpop.__version__`, calls `ci.yml`, and publishes both artifacts plus
  `SHA256SUMS.txt` to the GitHub Release.

## Adding a platform

1. Create `platform/<name>/` and implement the protocols from
   `platform/base.py` that the platform needs: `Hotkey`
   (`validate/apply/remove`), `TextInserter`
   (`snapshot/set_clipboard/paste/restore`), `Overlay`
   (`show/set_state/set_level/error/hide`), and `IPC` (`start/stop`).
2. Add a stdlib-compatible control client/server (Unix socket on Linux, local
   token-authenticated TCP on Windows) and expose the module selected by
   `platform.control_ipc()`.
3. Wire the overlay, inserter, hotkey, optional IME, and control module into
   `platform/__init__.py`; keep `core/` OS-free and `controller.py` free of
   top-level platform imports.
4. Add packaging under `packaging/<name>/` and wire it into the CI and release
   workflows.

## Tests

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
QT_QPA_PLATFORM=offscreen QSG_RHI_BACKEND=software \
python -m unittest discover -s tests -v
```

The suite uses stdlib `unittest` and fakes/offscreen Qt, so it runs without a
display, microphone, or TinyASR library. It covers transcript assembly, model
packs, config/language handling, theme contrast, QML loading and state
bindings, Linux socket servers, and the Windows shortcut parser, SendInput
encoding, loopback IPC server and QML overlay lifecycle. Tests skip Unix-socket
and `gi`/IBus cases when those dependencies are unavailable on the current
platform.
