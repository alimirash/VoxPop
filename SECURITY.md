# Security Policy

## Supported versions

Security fixes are applied to the latest released version on `main`.

## Reporting a vulnerability

Please **do not** open a public issue for security problems. Use GitHub's
private vulnerability reporting on this repository
([Security → Report a vulnerability](https://github.com/alimirash/VoxPop/security/advisories/new))
or contact the maintainer through GitHub. Include:

- affected version and platform;
- a description of the issue and its impact;
- reproduction steps or a proof of concept;
- any suggested fix.

You can expect an initial acknowledgement within a few days. Please allow time
for a fix and release before public disclosure.

## Scope and security model

- **Local backend (default):** TinyASR runs locally. No audio or text is sent
  over the network, except model-pack downloads from the pinned
  `TelegramMessenger/TinyASR` Hugging Face repository, which are verified
  against pinned SHA-256 digests before installation.
- **Cloud backend:** enabled only with `VOXPOP_BACKEND=openai`. Audio is sent
  to the API URL configured in Settings using the bearer token in
  `~/.config/voxpop/env` (or `%APPDATA%\VoxPop\env`). The env file is written
  with owner-only permissions on Linux (`0600`) and is never logged or shown
  in the UI.
- **Local IPC:** Linux uses Unix sockets in `$XDG_RUNTIME_DIR`; Windows uses a
  loopback TCP socket on `127.0.0.1` with a random token stored in
  `%LOCALAPPDATA%\VoxPop\control.json`.
- **Install scripts:** `packaging/linux/install.sh` uses `sudo` for apt
  packages and udev rules; review the script before running it.

## Secrets

Never commit API keys, tokens or personal audio/text. `.env` and local model
files are ignored by git. If you believe a secret was exposed, revoke it
immediately and report the exposure.
