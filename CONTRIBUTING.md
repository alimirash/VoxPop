# Contributing to VoxPop

Thanks for taking the time to improve VoxPop. Bug reports, feature proposals,
documentation fixes, and pull requests are welcome.

By participating, you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
For security issues, do not open a public issue; follow
[SECURITY.md](SECURITY.md).

## Ways to contribute

- Report a reproducible bug using the [issue templates](.github/ISSUE_TEMPLATE/).
- Propose or discuss a feature before implementing a large change.
- Improve documentation, examples, or translations.
- Submit a focused pull request with tests and a clear description.
- Test pre-release builds on Linux or Windows and report platform-specific
  results.

For substantial changes, open an issue first so the approach can be agreed on
before you invest time in implementation.

## Development setup

VoxPop requires Python 3.11+ and uses the standard-library `unittest` runner
(no pytest). The unit tests use headless Qt and need no display, microphone,
or TinyASR library.

### Linux

```bash
git clone https://github.com/alimirash/VoxPop.git
cd VoxPop
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]" "PySide6-Essentials==6.11.2" numpy sounddevice
```

Headless Qt tests need these variables (the `Makefile` sets them for you):

```bash
export QT_QPA_PLATFORM=offscreen
export QSG_RHI_BACKEND=software
export PYTHONPATH=src
```

On minimal Ubuntu runners, Qt also needs
`libegl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libgl1`.

### Windows

Use PowerShell:

```powershell
git clone https://github.com/alimirash/VoxPop.git
cd VoxPop
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -e ".[dev]" "PySide6-Essentials==6.11.2" numpy sounddevice
$env:PYTHONPATH = "src"
$env:QT_QPA_PLATFORM = "offscreen"
$env:QSG_RHI_BACKEND = "software"
```

### TinyASR for real dictation and packaging

The TinyASR C library is not needed for unit tests, but real dictation and the
Linux/Windows package builds need a TinyASR checkout built with `cargo`:

```bash
cd /path/to/tinyasr
cargo build --release --features c-api
```

The repository pins the TinyASR commit used by CI and releases in
[`.github/workflows/ci.yml`](.github/workflows/ci.yml) (`TINYASR_COMMIT`). The
Linux build script is `native/build-bridge.sh`; Windows uses
`packaging/windows/build-bridge.ps1`.

## Checks

Run these before opening a pull request on Linux:

```bash
make test     # full unittest suite, headless Qt
make lint     # ruff, compileall, bash -n, shellcheck if installed
make check    # both
```

Equivalent direct commands:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src QT_QPA_PLATFORM=offscreen QSG_RHI_BACKEND=software \
  python -m unittest discover -s tests -v
ruff check .
python -m compileall -q src tests tools
bash -n native/build-bridge.sh packaging/linux/*.sh
```

On Windows with an activated venv and the variables above:

```powershell
python -m compileall -q src tests tools
python -m unittest discover -s tests -v
```

CI runs the unit tests on Ubuntu and Windows with Python 3.11 and 3.12, lint
and shell checks, Linux and Windows package builds, dependency review on pull
requests, and CodeQL analysis. Make sure the checks relevant to your change
pass.

## Project layout and conventions

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for modules, data flow,
protocols, and runtime paths. Keep these invariants when changing code:

- `src/voxpop/core/` stays free of Qt, `gi`, `sounddevice`, subprocess and
  platform-specific imports.
- Platform-specific code lives under `src/voxpop/platform/<os>/` and is
  selected through `platform/__init__.py` and the protocols in
  `platform/base.py`.
- UI colours come from `src/voxpop/ui/theme.py`; every used foreground and
  background pair must pass the WCAG AA contrast test in `tests/test_theme.py`.
- QML files do not read files or the network directly; they bind to
  `SettingsBackend` and `OverlayBackend`.
- Never log, print, or commit the env file, API keys, or personal dictated
  text. Keep the env file owner-only on Linux (`chmod 600`).
- Keep the version in `src/voxpop/__init__.py` as the single source of truth;
  the release workflow checks that the tag matches it.
- Do not commit generated model files, bridge binaries, `dist/`, or internal
  planning notes.

## Branching strategy

- `main` is the stable branch; releases are tagged from it.
- Create a short-lived topic branch from `main`, for example `feat/language-search`,
  `fix/linux-paste-fallback`, or `docs/configuration-reference`.
- Rebase or merge `main` into your branch when it moves; resolve conflicts
  locally and re-run the checks.
- Keep one logical change per branch and pull request where practical.
- Maintainers may squash-merge pull requests to keep `main` history readable.

## Commit messages

Use Conventional Commits-style prefixes with an optional scope, then an
imperative summary:

```text
feat(linux): add paste fallback timeout setting
fix(windows): link synchronization.lib for Rust static library
docs: clarify env-file and process-environment variables
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `ci`, `chore`.
Explain the reason for the change in the body when it is not obvious, and
reference issues or pull requests where relevant. Keep subjects concise and
avoid mixing unrelated changes in one commit.

## Pull request workflow

1. Fork the repository (or create a branch if you have write access), create a
   topic branch from `main`, and make your change.
2. Add or update tests for behaviour changes and bug fixes. Update
   [`CHANGELOG.md`](CHANGELOG.md) for user-visible changes.
3. Run the checks above and note the operating systems and platforms you
   tested. Windows and Linux behaviour differs; state clearly what was not
   verified.
4. Push your branch and open a pull request against `main`. Fill in the pull
   request template, including a short summary, linked issues, testing steps,
   and screenshots for UI changes.
5. Watch CI. Fix failures or flaky tests before requesting review; do not
   disable or bypass checks silently.
6. Respond to review comments and push follow-up commits. Keep the discussion
   focused on the code and user impact.
7. A maintainer merges the pull request after checks pass and review is
   complete.

Do not include secrets, API keys, personal audio, personal dictated text, or
private logs in commits, issues, screenshots, or pull request descriptions.
Use the bug report template's log guidance and redact sensitive content.

## Code review

Reviews focus on correctness, user-visible behaviour on both platforms,
security and privacy, test coverage, documentation accuracy, and consistency
with the project layout. Reviewers may ask for a smaller change or additional
platform testing. Authors should address comments or explain why a suggestion
does not apply. See [`SECURITY.md`](SECURITY.md) for the private reporting path
for vulnerabilities.

## Reporting issues and security problems

- **Bugs:** use the bug report template and include the VoxPop version, OS and
  desktop/session, installation method, backend, reproduction steps, and
  relevant logs. Remove secrets and personal text before posting.
- **Features:** use the feature request template and describe the problem and
  proposed behavior.
- **Security:** follow [`SECURITY.md`](SECURITY.md); do not open a public issue.

## Releasing

Maintainers release from `main`:

1. Update `__version__` in `src/voxpop/__init__.py` (the single source of
   truth), update [`CHANGELOG.md`](CHANGELOG.md), and commit the release prep.
2. Create and push a matching tag:

   ```bash
   git tag -a v0.2.0 -m "VoxPop 0.2.0"
   git push origin main v0.2.0
   ```

3. The release workflow validates that the tag matches the package version,
   runs the reusable CI workflow (tests on Ubuntu and Windows, lint, Linux and
   Windows package builds), generates `SHA256SUMS.txt`, and publishes the
   Linux bundle and Windows installer to the GitHub Release.
4. After the workflow finishes, review the release assets and checksums and
   replace any auto-generated release body with structured release notes.

### Release-note format

Use this structure for GitHub Releases and keep it consistent with
`CHANGELOG.md`:

```markdown
## VoxPop X.Y.Z

One or two sentences describing the main user-visible change.

### New features
### Improvements
### Bug fixes
### Security
### Breaking changes and upgrade notes
### Dependencies and maintenance

---
**Assets**
- `voxpop-linux-x86_64.tar.gz`
- `VoxPop-Setup-x64.exe`
- `SHA256SUMS.txt`
```

Only include sections that have content, describe actual changes, and call out
any platform-specific verification gaps. Do not claim features or testing that
were not part of the release. Include migration steps when a release changes
configuration, defaults, or packaging.
