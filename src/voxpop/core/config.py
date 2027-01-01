"""Core configuration: JSON settings, XDG/AppData paths and env-file lookup.

This module has no OS-specific imports (no Qt, gi, subprocess or platform code).
"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path


def _default_app_dir() -> Path:
    override = os.environ.get("VOXPOP_APP_DIR")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        # PyInstaller bundle: models/ and native/ live next to the executable.
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def _default_config_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"
        return Path(base) / "VoxPop"
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "voxpop"


def _default_cache_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(base) / "VoxPop" / "cache"
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "voxpop"


APP_DIR = _default_app_dir()
CONFIG_DIR = _default_config_dir()
CONFIG_FILE = CONFIG_DIR / "config.json"
ENV_FILE = CONFIG_DIR / "env"
CACHE = _default_cache_dir()
_BRIDGE_NAME = "tinyasr_bridge.exe" if os.name == "nt" else "tinyasr_bridge"
BRIDGE = Path(os.environ.get("VOXPOP_BRIDGE") or APP_DIR / "native" / _BRIDGE_NAME)

MEETING_LLM_PROMPT = (
    "Correct speech recognition errors, spelling, grammar, punctuation and writing issues "
    "in the supplied transcript segments. Do not summarize, paraphrase, reorder, merge, "
    "split, remove or add information. Preserve the meaning of what each participant said. "
    "Return only a JSON object mapping each supplied segment id to its corrected text. "
    "Never change ids, speakers or timestamps; those fields are not yours to edit."
)

DEFAULTS = {
    "api_url": "http://localhost:9000/v1/audio/transcriptions",
    "shortcut": "Ctrl+Q",
    "theme": "light",
    "overlay_offset": 0,
    "meeting": {
        "output_dir": str(Path.home() / "VoxPop" / "Meetings"),
        "retain_audio": True,
        "max_duration_minutes": 180,
        "llm_enabled": False,
        "llm_url": "http://localhost:11434/v1",
        "llm_model": "qwen2.5:7b",
        "llm_prompt": MEETING_LLM_PROMPT,
        "llm_timeout": 120,
        "llm_connect_timeout": 10,
    },
}
MEETING_LLM_KEY_ENV = "VOXPOP_MEETING_LLM_API_KEY"
OVERLAY_OFFSET_MIN = 0
OVERLAY_OFFSET_MAX = 240
LOGO_NAMES = ("logo.png", "logo.svg", "logo.jpg", "logo.jpeg", "logo.webp")


def logo_path() -> Path | None:
    """Return the user's custom VoxPop logo if one exists in the config dir."""
    for name in LOGO_NAMES:
        candidate = CONFIG_DIR / name
        if candidate.is_file():
            return candidate
    return None


def clamp_overlay_offset(value) -> int:
    """Return a bounded integer extra lift (px) for the recording overlay."""
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return OVERLAY_OFFSET_MIN
    return max(OVERLAY_OFFSET_MIN, min(OVERLAY_OFFSET_MAX, number))


def overlay_offset(cfg: dict | None = None) -> int:
    if cfg is None:
        cfg = load()
    return clamp_overlay_offset(cfg.get("overlay_offset", DEFAULTS["overlay_offset"]))


def _merge(defaults: dict, loaded: dict) -> dict:
    """Merge persisted settings without discarding newer nested defaults."""
    out = copy.deepcopy(defaults)
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load() -> dict:
    loaded = {}
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            loaded = raw
    except (OSError, ValueError):
        pass
    return _merge(DEFAULTS, loaded)


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    merged = _merge(DEFAULTS, cfg)
    CONFIG_FILE.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def meeting() -> dict:
    return load()["meeting"]


def set_meeting(values: dict) -> dict:
    cfg = load()
    cfg["meeting"] = _merge(cfg["meeting"], values)
    save(cfg)
    return cfg["meeting"]


def set_env_value(name: str, value: str, path: str | os.PathLike | None = None) -> None:
    """Set one key in the restricted env file, preserving unrelated comments/keys."""
    env_path = Path(path) if path is not None else ENV_FILE
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    target = None
    for index, line in enumerate(lines):
        key, sep, _ = line.partition("=")
        if sep and key.strip() == name:
            target = index
            break
    clean = (value or "").replace("\n", "").replace("\r", "").strip()
    if clean:
        newline = f"{name}={clean}"
        if target is None:
            lines.append(newline)
        else:
            lines[target] = newline
    elif target is not None:
        lines.pop(target)
    temp = env_path.with_suffix(".tmp")
    temp.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    try:
        os.chmod(temp, 0o600)
    except OSError:
        pass
    os.replace(temp, env_path)


def env_value(name: str, default: str = "", path: str | os.PathLike | None = None) -> str:
    """Return an environment variable, falling back to the KEY=VALUE env file."""
    value = os.environ.get(name)
    if value:
        return value
    env_path = Path(path) if path is not None else ENV_FILE
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key, sep, raw = line.partition("=")
            if sep and key.strip() == name and raw.strip():
                return raw.strip().strip("\"'")
    except OSError:
        pass
    return default


def launcher_path() -> Path:
    """Path of the installed `voxpop` command used by desktop integrations."""
    return Path(os.environ.get("VOXPOP_BIN") or Path.home() / ".local" / "bin" / "voxpop")
