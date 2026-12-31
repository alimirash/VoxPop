# VoxPop UI

The settings window and recording overlay are QML (Qt Quick) windows rendered by
`PySide6-Essentials`. They use a simulated glass style: a rounded translucent
shell, layered ambient colour glows, a 1px light top edge and a soft drop
shadow. On Windows 11 the **settings window** can additionally request the
system backdrop (`DWMWA_SYSTEMBACKDROP_TYPE` Mica/Acrylic) behind the same
translucent layers; the recording overlay remains a non-focusable layered QML
window. Every text and background colour comes from the explicit `LIGHT`/`DARK`
token tables in `src/voxpop/ui/theme.py`; QML files do not hard-code colours.

## Screenshots

Both windows are shown in both themes. Screenshots are generated headlessly by
`tools/capture_screenshots.py` (offscreen Qt Quick, software renderer) and
composited on a neutral desktop-style backdrop so the translucent glass and
shadow are visible.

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
| Light | 35 | 4.59:1 | success status on soft panel |
| Dark | 35 | 4.93:1 | overlay accent badge text |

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
