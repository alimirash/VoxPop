"""Text insertion on GNOME Wayland: wl-copy (clipboard + primary) then a
synthetic Shift+Insert through ydotool (uinput). Setting BOTH selections means
Shift+Insert pastes the same text in GTK/Qt apps, browsers, VS Code and terminals."""
import os
import subprocess
from subprocess import DEVNULL

PASTE = os.environ.get("VOXPOP_PASTE", "shift+insert").lower()
KEYCODES = {"ctrl": 29, "shift": 42, "alt": 56, "insert": 110, "v": 47}


def _paste_get(primary: bool):
    cmd = ["wl-paste", "--no-newline", "-t", "text"] + (["--primary"] if primary else [])
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=1)
        return r.stdout.decode("utf-8") if r.returncode == 0 and r.stdout else None
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError):
        return None


def _copy(text: str, primary: bool) -> None:
    cmd = ["wl-copy"] + (["--primary"] if primary else []) + ["--", text]
    r = subprocess.run(cmd, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL, timeout=3)
    if r.returncode != 0:
        raise RuntimeError("wl-copy failed")


def snapshot():
    """Previous clipboard/primary text (None if empty or non-text)."""
    return (_paste_get(False), _paste_get(True))


def set_clipboard(text: str) -> None:
    _copy(text, False)
    _copy(text, True)


def paste() -> None:
    keys = [KEYCODES[k] for k in PASTE.split("+")]
    seq = [f"{k}:1" for k in keys] + [f"{k}:0" for k in reversed(keys)]
    env = dict(os.environ)
    env.setdefault("YDOTOOL_SOCKET", os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), ".ydotool_socket"))
    r = subprocess.run(["ydotool", "key", *seq], env=env, stdout=DEVNULL, stderr=DEVNULL, timeout=3)
    if r.returncode != 0:
        raise RuntimeError("ydotool failed")


def restore(prev) -> None:
    for text, primary in ((prev[0], False), (prev[1], True)):
        if text is not None:
            _copy(text, primary)


class WaylandInserter:
    """Wayland clipboard + ydotool implementation of platform.base.TextInserter."""

    def snapshot(self):
        return snapshot()

    def set_clipboard(self, text: str) -> None:
        set_clipboard(text)

    def paste(self) -> None:
        paste()

    def restore(self, previous) -> None:
        restore(previous)
