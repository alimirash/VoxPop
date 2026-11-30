# VoxPop

Tiny voice-typing pill for Ubuntu GNOME (Wayland). `Ctrl+Q` → speak → `Ctrl+Q` → text appears in whatever field was focused.

## Install / uninstall
```bash
./install.sh              # add --no-autostart to skip login autostart
./uninstall.sh [--purge]  # --purge also removes config + system uinput rules
```
Uses `sudo` for apt packages and one udev rule. If the paste step does nothing right after installing, log out/in once.

## Transcription backend
Any OpenAI-compatible endpoint (`POST multipart: file, model, response_format`).
Default `http://localhost:9000/v1/audio/transcriptions`. Edit the URL or shortcut with `voxpop settings` (or launch "VoxPop" from the app grid). Config lives in `~/.config/voxpop/config.json` (two keys only).

Optional settings go in `~/.config/voxpop/env` (one `KEY=value` per line, read on every request, no restart needed; real environment variables also work):
`VOXPOP_API_KEY` (Bearer token), `VOXPOP_MODEL` (default `whisper-1`; some servers need e.g. `Systran/faster-whisper-small`), `VOXPOP_LANGUAGE` (e.g. `fa`, `en`), `VOXPOP_PASTE` (default `shift+insert`; alternatives `ctrl+v`, `ctrl+shift+v`).

**OpenRouter:** set the URL to `https://openrouter.ai/api/v1/audio/transcriptions` (JSON/base64 format is auto-detected), put `VOXPOP_API_KEY=sk-or-...` in the env file; model defaults to `openai/whisper-large-v3-turbo`.

Quick local server example (CPU, no CUDA): `pip install faster-whisper-server` or a whisper.cpp server exposing `/v1/audio/transcriptions` on port 9000.

## How it works
| Piece | Mechanism |
|---|---|
| Global shortcut | GNOME custom keybinding (set via `gsettings` by the installer) running `voxpop toggle`, a stdlib client that talks to the daemon over a unix socket. No X11 key grabbing. |
| Recording | `sounddevice` (PortAudio → PipeWire/Pulse), 16 kHz mono WAV |
| Transcription | stdlib `urllib` multipart POST |
| Insertion | `wl-copy` sets clipboard **and** primary selection, window hides (GNOME returns focus), `ydotool` sends Shift+Insert, previous clipboard is restored |
| Failure | Error pill with **Retry** (click or shortcut); last recording kept at `~/.cache/voxpop/last.wav`; Esc dismisses |

Shift+Insert is used instead of Ctrl+V because it pastes in terminals as well (GNOME Terminal ignores Ctrl+V), and both selections hold the same text.

## Wayland / GNOME limitations
- **Ctrl+Q is "Quit" in many apps.** A GNOME custom shortcut overrides it system-wide. Pick e.g. `Super+Space`-style alternatives in `voxpop settings` if that bothers you.
- **Pill position/always-on-top:** Wayland clients cannot position themselves. The bundled `VoxPop Position` GNOME Shell extension moves the pill to bottom-center and keeps it above other windows. After the first install, log out/in and enable it in Extension Manager if the installer couldn't. Without the extension GNOME centers the pill.
- **Focus:** the pill takes focus (needed for Esc and for clipboard access on Mutter). Pasting happens after it hides and GNOME restores the previous window; this takes ~0.2 s.
- **Synthetic input needs `/dev/uinput`.** The installer grants it to the logged-in user through a udev `uaccess` rule plus a user-level `ydotoold` service. `wtype` is not used because Mutter lacks the virtual-keyboard protocol.
- **Non-text clipboard contents** (images, files) can't be restored after a dictation.
- Password dialogs or apps that block synthetic input won't receive the paste.
- Logs: `~/.cache/voxpop/voxpop.log`.
