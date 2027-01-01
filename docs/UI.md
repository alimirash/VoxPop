# VoxPop UI

The settings window and recording overlay are QML (Qt Quick) windows rendered by
`PySide6-Essentials`. The settings window uses the native operating-system
window frame and title-bar controls (move, resize, minimize, maximize/restore
and close) on Linux and Windows, and its layout adapts to small windows: the
sidebar switches to an icon rail below 840 px and card action rows stack below
760 px, with vertical scrolling on every page. The overlay stays intentionally
frameless and non-focusable. It is positioned on the focused monitor using that
monitor's work area, so it sits above the GNOME top panel and dock (including
auto-hide dash-to-dock reserved space) rather than underneath them. A
**Recording overlay position** slider in Settings → General adds up to 240 px
of extra lift (`overlay_offset` in `config.json`). Each drag update is sent to
the live overlay immediately (GNOME extension via its Unix socket, Windows QML
overlay directly) and saved automatically, so a visible capsule moves in real
time instead of waiting for the next dictation session. The Windows QML overlay
uses the active screen's available geometry and the same setting.

Both windows use a flat, minimal slate-and-mint identity: rounded surfaces,
1 px quiet borders, no gradients or glow effects, and a dark slate recording
capsule that stays legible over any app. The dark theme uses `#171923`
background, `#222633` surfaces, `#292F3D` elevated surfaces, `#343B4A`
borders, `#29C9A5` accent, `#F4F6F8` primary text and `#9298A8` secondary
text; the light theme mirrors those roles with accessible equivalents. On
Windows 11 the **settings window** can additionally request rounded window
corners and the system backdrop (`DWMWA_SYSTEMBACKDROP_TYPE` Mica/Acrylic).
Every text and background colour comes from the explicit `LIGHT`/`DARK` token
tables in `src/voxpop/ui/theme.py`; QML files do not hard-code colours.
Interactive controls are Qt Quick Controls (`Button`, `TextField`) with
keyboard focus rings and accessible names/roles. The settings window has no
hover tooltip popups; long dynamic values wrap or elide in place instead, with
their full text exposed through accessible names/descriptions.

The About page is a high-level product overview: a brand hero with version
badge, a two-column list of highlights, and a short open-source note. It does
not expose internal file paths or checksums. The built-in VoxPop mark is a
clean speech-bubble **V** in the app palette, supplied as SVG and raster icon
assets under `src/voxpop/ui/assets/`. A custom logo placed at
`~/.config/voxpop/logo.png` (or `.jpg`, `.jpeg`, `.webp`, `.svg`) replaces that
mark in the sidebar brand badge and About hero; if the custom image cannot be
decoded, the built-in mark remains available and the **V** fallback is used.

## Meetings window

**Settings → Meetings** opens a separate Meetings window with Meeting, History
and Settings pages. The initial Meeting page shows only the meeting language,
the current audio-source list and Start. Source selection resets for every
meeting. The recording view keeps status, elapsed time, the live transcript and
Stop; it does not show timestamps or audio-processing details. Speaker labels,
segment edits, reassignment and duplicate-speaker merging are available
without leaving the transcript.

Completion and failures appear in History, including interrupted sessions.
Deletion first shows the managed files that will be removed; unrelated files
are left in place. The meeting settings page owns the output folder, audio
retention, warning duration, and independent local-LLM endpoint/model/key/
prompt/timeouts. Automatic LLM correction is an opt-in checkbox; without it,
transcripts finish as Completed and correction can be requested manually.
Saved-key status is shown without displaying the key, and clearing the key
does not discard other unsaved settings fields. Dictation settings remain in
the existing pages and are not overwritten. The Meetings window follows the
same theme tokens as the settings window.

## Screenshots

Both windows are shown in both themes. Screenshots are generated headlessly by
`tools/capture_screenshots.py` (offscreen Qt Quick, software renderer) and
composited on a neutral desktop-style backdrop.

### Settings — light

| General | Language & Models | About |
| --- | --- | --- |
| ![General light](screenshots/settings-general-light.png) | ![Language & Models light](screenshots/settings-languages-light.png) | ![About light](screenshots/settings-about-light.png) |

### Settings — dark

| General | Language & Models | About |
| --- | --- | --- |
| ![General dark](screenshots/settings-general-dark.png) | ![Language & Models dark](screenshots/settings-languages-dark.png) | ![About dark](screenshots/settings-about-dark.png) |

### Recording overlay

| State | Light | Dark |
| --- | --- | --- |
| Recording | ![Recording light](screenshots/overlay-recording-light.png) | ![Recording dark](screenshots/overlay-recording-dark.png) |
| Error | ![Error light](screenshots/overlay-error-light.png) | ![Error dark](screenshots/overlay-error-dark.png) |

Regenerate them with:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
QT_QPA_PLATFORM=offscreen QSG_RHI_BACKEND=software \
python tools/capture_screenshots.py
```

## Contrast audit

`theme.contrast_report(theme)` computes WCAG 2.1 contrast ratios for every
foreground/background pair used by the two windows. Translucent layers are
flattened over the layer actually behind them (`window -> panel -> card ->
badge`, or `overlay background` for the capsule) before measuring, so the
reported ratio matches what the eye sees. `tests/test_theme.py` enforces AA
(>= 4.5:1) for every pair in both themes.

| Theme | Pairs checked | Lowest ratio | Pair |
| --- | --- | --- | --- |
| Light | 35 | 4.63:1 | success status on soft panel |
| Dark | 35 | 5.01:1 | muted text on card |

All pairs pass AA in both themes. Run the report yourself:

```bash
PYTHONPATH=src python -c "from voxpop.ui import theme; \
  [print(t['name'], min(r['ratio'] for r in theme.contrast_report(t))) \
   for t in (theme.LIGHT, theme.DARK)]"
```

## Language & model manager

`SettingsBackend` exposes the installed languages, all 38 TinyASR language
packs and the Silero VAD pack. Packs are fetched from
`TelegramMessenger/TinyASR` at the pinned revision recorded in
`src/voxpop/core/packs.py`, verified against the pinned SHA-256 of the
compressed archive, decompressed and atomically renamed into the models
directory. The QML layer only sees plain properties and slots; downloads run on
a `QThread` and report byte progress, cancellation and failures back to the
status strip. Removing a pack deletes only its `.tzf`; the VAD model is kept.
