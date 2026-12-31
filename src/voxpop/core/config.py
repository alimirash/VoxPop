"""Core configuration: JSON settings, XDG/AppData paths and env-file lookup.

This module has no OS-specific imports (no Qt, gi, subprocess or platform code).
"""
from __future__ import annotations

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

DEFAULTS = {
    "api_url": "http://localhost:9000/v1/audio/transcriptions",
    "shortcut": "Ctrl+Q",
    "theme": "light",
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps({k: cfg.get(k, DEFAULTS[k]) for k in DEFAULTS}, indent=2) + "\n",
        encoding="utf-8",
    )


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
