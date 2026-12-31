# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.2.x (current release line) | Yes |
| Older than 0.2 | No |

Security fixes are applied to the latest released version and `main`.

## Reporting a vulnerability

**Do not open a public issue for security problems.** Use GitHub's private
vulnerability reporting for this repository:
[Security → Report a vulnerability](https://github.com/alimirash/VoxPop/security/advisories/new).

If you cannot use GitHub's private reporting, contact the maintainer
[@alimirash](https://github.com/alimirash) directly through GitHub and ask for
a private channel before sending sensitive details.

Please include:

- affected version and platform (Linux desktop/session or Windows version);
- the component or feature involved (TinyASR backend, cloud backend, model
  download, installer, local IPC, overlay, and so on);
- a description of the issue and its impact;
- reproduction steps or a minimal proof of concept;
- any suggested fix or mitigation.

## Disclosure process

Reports are handled on a best-effort basis by the maintainer. The maintainer
will acknowledge receipt as soon as practical, investigate and confirm the
issue, and work on a fix and release. No bug bounty or fixed response SLA is
promised. Please allow reasonable time for a fix and release before public
disclosure; coordinated disclosure and credit can be arranged when requested.

## Scope and security model

- **Local backend (default):** TinyASR runs locally through a native C bridge.
  Local dictation sends no audio or text to the network. The only network
  activity is downloading missing model packs from the pinned
  `TelegramMessenger/TinyASR` Hugging Face repository, verified against pinned
  SHA-256 digests before installation.
- **Cloud backend:** enabled only when the backend is set to `openai` (or an
  accepted alias such as `cloud`, `whisper`, or `api`) in the env file or
  process environment. Audio is sent to the API URL configured in Settings,
  with the bearer token from `VOXPOP_API_KEY` when that value is set. Local
  TinyASR mode does not call this endpoint or read the API key.
- **Credentials and env file:** the env file lives at
  `~/.config/voxpop/env` (Linux) or `%APPDATA%\VoxPop\env` (Windows). VoxPop
  never logs or displays this file, and sets it to owner-only permissions
  (`0600`) when it updates the language on Linux. If you create or edit the
  file yourself, keep it owner-only (`chmod 600`). Never commit it; `.env` is
  ignored by git.
- **Local IPC:** Linux uses a per-user Unix socket in `$XDG_RUNTIME_DIR`
  (falling back to `/tmp`) and sets `0600` permissions where supported.
  Windows uses a loopback TCP socket on `127.0.0.1` with a random token stored
  in `%LOCALAPPDATA%\VoxPop\control.json`; the token is compared in constant
  time and commands without the token are ignored.
- **Linux installer:** `packaging/linux/install.sh` uses `sudo` for apt
  packages, a udev rule, and `modprobe uinput`; review the script before
  running it. Installation creates a per-user `ydotoold` service and uses
  clipboard + synthetic input for the paste fallback.
- **Windows installer:** the Inno Setup installer is per-user and requires no
  administrator privileges.
- **Release artifacts:** releases include `SHA256SUMS.txt`. Verify checksums
  before running a downloaded artifact (see the README). Windows and Linux
  binaries are not currently code-signed.

## Out of scope

Please report vulnerabilities in upstream projects (for example TinyASR,
PySide6/Qt, IBus, GNOME Shell, Hugging Face, or third-party transcription
services) to their respective maintainers. Issues in VoxPop's integration with
those components are in scope.

## Secrets

Never commit API keys, tokens, personal audio, or personal dictated text. If you
believe a secret was exposed, revoke it immediately and report the exposure.
