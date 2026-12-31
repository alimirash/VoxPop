# PyInstaller spec for the Windows build. Run from the repository root:
#   pyinstaller --noconfirm packaging/windows/voxpop.spec
from pathlib import Path

import PySide6
from PyInstaller.utils.hooks import collect_data_files

# SPECPATH is the directory containing this spec (packaging/windows).
_spec_dir = Path(SPECPATH).resolve()  # noqa: F821 - provided by PyInstaller
if _spec_dir.suffix == ".spec":
    _spec_dir = _spec_dir.parent
ROOT = _spec_dir.parents[1]
QML_SRC = ROOT / "src" / "voxpop" / "ui" / "qml"
ASSETS_SRC = ROOT / "src" / "voxpop" / "ui" / "assets"
PYSIDE_QML = Path(PySide6.__file__).resolve().parent / "Qt" / "qml"

datas = [
    (str(QML_SRC), "voxpop/ui/qml"),
    (str(ASSETS_SRC), "voxpop/ui/assets"),
]
datas += collect_data_files("sounddevice")
if PYSIDE_QML.is_dir():
    # Qt Quick Controls/Layouts/Window QML modules are loaded at runtime.
    datas.append((str(PYSIDE_QML), "PySide6/Qt/qml"))

a = Analysis(
    [str(ROOT / "packaging" / "windows" / "daemon_entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "voxpop.platform.windows.shortcut",
        "voxpop.platform.windows.inserter",
        "voxpop.platform.windows.overlay",
        "voxpop.platform.windows.ipc",
        "voxpop.platform.windows.backdrop",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickControls2",
        "PySide6.QtNetwork",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(ROOT / "packaging" / "windows" / "runtime_qml.py")],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VoxPop",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    icon=str(ROOT / "packaging" / "windows" / "voxpop.ico"),
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="VoxPop",
)
