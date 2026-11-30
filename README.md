# VoxPop

Minimal voice typing for Ubuntu GNOME on Wayland. Press a shortcut, speak, press it again, and the text is typed into whatever field you were using. Works with any OpenAI-compatible Whisper endpoint or OpenRouter. Python + PySide6, no GPU needed.

## Install

```bash
./install.sh        # --no-autostart to skip login autostart
./uninstall.sh      # --purge also removes config and system rules
```

Then **log out and back in once** (needed for `/dev/uinput` access and the position extension). If the extension isn't active, enable **VoxPop Position** in Extension Manager.

## Use

`Ctrl+Q` starts recording, `Ctrl+Q` again transcribes and pastes. `Esc` cancels. On an error, click the pill or press the shortcut to retry. The last recording is kept at `~/.cache/voxpop/last.wav`.

## Configure

Run `voxpop settings`. Two settings only: **API URL** (default `http://localhost:9000/v1/audio/transcriptions`) and **shortcut** (default `Ctrl+Q`).

For OpenRouter, use `https://openrouter.ai/api/v1/audio/transcriptions` (detected automatically). Optional extras go in `~/.config/voxpop/env`:

```
VOXPOP_API_KEY=sk-or-xxxxxxxx
VOXPOP_MODEL=openai/whisper-large-v3-turbo
VOXPOP_LANGUAGE=en
```

Hosted endpoints receive your recordings, so don't dictate secrets.

## How it works

A GNOME custom keybinding runs `voxpop toggle`, which signals the background daemon. Audio is recorded with `sounddevice`, sent to the API, then copied with `wl-copy` and pasted with `ydotool` (Shift+Insert). The previous clipboard is restored. A small GNOME Shell extension places the pill at the bottom center.

## Limitations

- `Ctrl+Q` is "Quit" in many apps and the shortcut overrides it system-wide; change it in settings.
- Without the extension, GNOME centers the pill (Wayland apps can't position themselves).
- Image or file clipboard contents can't be restored after a paste.
- Apps that block synthetic input won't receive the text.
- Behavior depending on GNOME/Mutter (focus, paste, placement) should be verified on your setup.

Troubleshooting: log at `~/.cache/voxpop/voxpop.log`; paste issues, check `systemctl --user status voxpop-ydotoold`.
