"""PyInstaller runtime hook: point Qt's QML engine at the bundled Qt Quick modules."""
import os
import sys

_base = getattr(sys, "_MEIPASS", "")
_qml = os.path.join(_base, "PySide6", "Qt", "qml")
if os.path.isdir(_qml):
    os.environ.setdefault("QML_IMPORT_PATH", _qml)
    os.environ.setdefault("QML2_IMPORT_PATH", _qml)
