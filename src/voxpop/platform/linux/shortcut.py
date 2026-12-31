"""GNOME custom-keybinding setup for the VoxPop global shortcut."""
from __future__ import annotations

import ast
import shlex
import subprocess
import sys

from ...core import config

SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
LIST_KEY = "custom-keybindings"
BIND_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxpop/"

_MODS = {
    "ctrl": "<Control>",
    "control": "<Control>",
    "alt": "<Alt>",
    "shift": "<Shift>",
    "super": "<Super>",
    "meta": "<Super>",
    "win": "<Super>",
}
_KEYS = {
    "space": "space",
    "enter": "Return",
    "return": "Return",
    "esc": "Escape",
    "escape": "Escape",
    "tab": "Tab",
    "insert": "Insert",
}


def to_gnome_accel(shortcut: str) -> str:
    """'Ctrl+Shift+Space' -> '<Control><Shift>space'."""
    parts = [p.strip() for p in shortcut.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty shortcut")
    *mods, key = parts
    out = ""
    for m in mods:
        if m.lower() not in _MODS:
            raise ValueError(f"Unknown modifier: {m}")
        out += _MODS[m.lower()]
    if not mods:
        raise ValueError("Shortcut needs a modifier (e.g. Ctrl+Q)")
    if len(key) == 1:
        key = key.lower()
    else:
        key = _KEYS.get(
            key.lower(),
            key.upper() if key[0] in "fF" and key[1:].isdigit() else key,
        )
    return out + key


def _gs(*args: str) -> str:
    r = subprocess.run(
        ["gsettings", *args], check=True, capture_output=True, text=True, timeout=5
    )
    return r.stdout.strip()


def _bindings() -> list:
    raw = _gs("get", SCHEMA, LIST_KEY)
    if raw.startswith("@as"):
        raw = raw[3:].strip()
    return list(ast.literal_eval(raw))


class GnomeHotkey:
    """GNOME settings-daemon custom keybinding implementing platform.base.Hotkey."""

    def validate(self, shortcut: str) -> None:
        to_gnome_accel(shortcut)

    def apply(self, shortcut: str) -> None:
        accel = to_gnome_accel(shortcut)
        paths = _bindings()
        if BIND_PATH not in paths:
            _gs("set", SCHEMA, LIST_KEY, str(paths + [BIND_PATH]))
        sub = f"{SCHEMA}.custom-keybinding:{BIND_PATH}"
        _gs("set", sub, "name", "VoxPop")
        command = f"{shlex.quote(str(config.launcher_path()))} toggle"
        _gs("set", sub, "command", command)
        _gs("set", sub, "binding", accel)

    def remove(self) -> None:
        paths = [p for p in _bindings() if p != BIND_PATH]
        _gs("set", SCHEMA, LIST_KEY, str(paths) if paths else "@as []")
        sub = f"{SCHEMA}.custom-keybinding:{BIND_PATH}"
        for key in ("name", "command", "binding"):
            _gs("reset", sub, key)


def apply_shortcut(shortcut: str) -> None:
    GnomeHotkey().apply(shortcut)


def remove_shortcut() -> None:
    GnomeHotkey().remove()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args[0] if args else ""
    if cmd == "--apply-shortcut":
        if not config.CONFIG_FILE.exists():
            config.save(config.DEFAULTS)
        apply_shortcut(config.load()["shortcut"])
        return 0
    if cmd == "--remove-shortcut":
        remove_shortcut()
        return 0
    print("usage: python -m voxpop.platform.linux.shortcut --apply-shortcut | --remove-shortcut")
    return 2


if __name__ == "__main__":
    sys.exit(main())
