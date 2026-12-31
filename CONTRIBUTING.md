# Contributing to VoxPop

Thanks for taking the time to improve VoxPop. Issues and pull requests are
welcome.

## Development setup

VoxPop requires Python 3.11+ and uses stdlib `unittest` (no pytest).

```bash
git clone https://github.com/alimirash/VoxPop.git
cd VoxPop
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]" "PySide6-Essentials==6.11.2" numpy sounddevice
```

For UI tests on headless Linux, set:

```bash
export QT_QPA_PLATFORM=offscreen
export QSG_RHI_BACKEND=software
export PYTHONPATH=src
```

The TinyASR C library is only needed for real dictation and the Linux/Windows
package builds, not for the unit test suite:

```bash
cargo build --release --features c-api   # in a checkout of dkaraush/tinyasr
```

The pinned TinyASR commit used by CI and releases is defined in
`.github/workflows/ci.yml` (`TINYASR_COMMIT`).

## Checks

Run these before opening a pull request:

```bash
make test     # unittest suite
make lint     # ruff, compileall, bash -n, shellcheck (if installed)
make check    # test + lint
```

Or directly:

```bash
PYTHONPATH=src QT_QPA_PLATFORM=offscreen QSG_RHI_BACKEND=software \
  python -m unittest discover -s tests -v
ruff check .
python -m compileall -q src tests tools
bash -n native/build-bridge.sh packaging/linux/*.sh
```

CI runs the unit tests on Ubuntu and Windows with Python 3.11 and 3.12, plus
linting, dependency review on pull requests, CodeQL analysis, and both package
builds.

## Project layout

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Keep these invariants:

- `src/voxpop/core/` stays free of Qt, `gi`, `sounddevice`, subprocess and
  platform imports.
- Platform-specific code lives under `src/voxpop/platform/<os>/` and is
  selected only through `platform/__init__.py`.
- UI colours come from `src/voxpop/ui/theme.py`; every used pair must pass the
  WCAG AA contrast test.
- QML files never read files or the network directly; they bind to
  `SettingsBackend` / `OverlayBackend`.
- Never log, print or commit the env file or API keys.

## Commits and pull requests

- Use focused commits with clear messages (for example
  `fix(linux): remove legacy symlink before installing wrapper`).
- Keep pull requests small and describe what changed and how it was tested.
- Add or update tests for behaviour changes and bug fixes.
- Update `README.md` / `CHANGELOG.md` for user-visible changes.
- Confirm the PR template checklist.

## Reporting bugs and security issues

- Bugs: use the GitHub issue templates and include OS, desktop session, logs
  from `~/.cache/voxpop/voxpop.log` (or `%LOCALAPPDATA%\VoxPop\cache\voxpop.log`)
  and reproduction steps. Remove API keys and personal text from logs before
  posting.
- Security vulnerabilities: do **not** open a public issue. Follow
  [`SECURITY.md`](SECURITY.md).

## Releasing

Maintainers release by bumping `__version__` in `src/voxpop/__init__.py`
(the single source of truth), updating `CHANGELOG.md`, committing to `main`,
and pushing a matching tag:

```bash
git tag v0.2.0
git push origin main v0.2.0
```

The release workflow validates that the tag matches the package version, runs
the full CI suite, builds the Linux bundle and Windows installer, writes
`SHA256SUMS.txt`, and publishes the GitHub Release.
