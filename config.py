"""Config (API URL + shortcut) and GNOME custom-keybinding setup."""
import ast
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "voxpop"
CONFIG_FILE = CONFIG_DIR / "config.json"
DEFAULTS = {
    "api_url": "http://localhost:9000/v1/audio/transcriptions",
    "shortcut": "Ctrl+Q",
}
CTL = Path(__file__).resolve().parent / "ctl.py"

SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
LIST_KEY = "custom-keybindings"
BIND_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxpop/"

_MODS = {"ctrl": "<Control>", "control": "<Control>", "alt": "<Alt>",
         "shift": "<Shift>", "super": "<Super>", "meta": "<Super>", "win": "<Super>"}
_KEYS = {"space": "space", "enter": "Return", "return": "Return", "esc": "Escape",
         "escape": "Escape", "tab": "Tab", "insert": "Insert"}


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text()))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps({k: cfg[k] for k in DEFAULTS}, indent=2) + "\n")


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
        key = _KEYS.get(key.lower(), key.upper() if key[0] in "fF" and key[1:].isdigit() else key)
    return out + key


def _gs(*args: str) -> str:
    r = subprocess.run(["gsettings", *args], check=True, capture_output=True, text=True, timeout=5)
    return r.stdout.strip()


def _bindings() -> list:
    raw = _gs("get", SCHEMA, LIST_KEY)
    if raw.startswith("@as"):
        raw = raw[3:].strip()
    return list(ast.literal_eval(raw))


def apply_shortcut(shortcut: str) -> None:
    accel = to_gnome_accel(shortcut)
    paths = _bindings()
    if BIND_PATH not in paths:
        _gs("set", SCHEMA, LIST_KEY, str(paths + [BIND_PATH]))
    sub = f"{SCHEMA}.custom-keybinding:{BIND_PATH}"
    _gs("set", sub, "name", "VoxPop")
    _gs("set", sub, "command", f"{shlex.quote(str(CTL))} toggle")
    _gs("set", sub, "binding", accel)


def remove_shortcut() -> None:
    paths = [p for p in _bindings() if p != BIND_PATH]
    _gs("set", SCHEMA, LIST_KEY, str(paths) if paths else "@as []")
    sub = f"{SCHEMA}.custom-keybinding:{BIND_PATH}"
    for k in ("name", "command", "binding"):
        _gs("reset", sub, k)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "--apply-shortcut":
        if not CONFIG_FILE.exists():
            save(DEFAULTS)
        apply_shortcut(load()["shortcut"])
    elif cmd == "--remove-shortcut":
        remove_shortcut()
    else:
        print("usage: config.py --apply-shortcut | --remove-shortcut")
