"""Qt-facing backend for the QML settings and overlay windows.

QML never reads files or the network directly. This object exposes plain
properties and slots, runs model-pack downloads on a worker thread, and keeps
all API-key handling out of the UI (the env file is never displayed).
"""
from __future__ import annotations

import threading

from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    QThread,
    Signal,
    Slot,
)

from .. import __version__ as APP_VERSION
from .. import platform as plat
from ..core import config, models, packs
from . import theme


def _default_hotkey():
    return plat.create_hotkey()


class _DownloadWorker(QThread):
    progressed = Signal(str, int, int)
    succeeded = Signal(str)
    failed = Signal(str, str)

    def __init__(self, name: str, models_dir: str):
        super().__init__()
        self.name = name
        self.models_dir = models_dir
        self.cancel_event = threading.Event()

    def run(self) -> None:  # noqa: D401 - QThread entry point
        try:
            packs.download_pack(
                self.name,
                models_dir=self.models_dir,
                progress=lambda got, total: self.progressed.emit(self.name, got, total),
                cancel=self.cancel_event,
            )
        except packs.DownloadCancelled:
            self.failed.emit(self.name, "cancelled")
        except Exception as exc:  # noqa: BLE001 - shown in the UI
            self.failed.emit(self.name, str(exc))
        else:
            self.succeeded.emit(self.name)

    def cancel(self) -> None:
        self.cancel_event.set()


class SettingsBackend(QObject):
    """State and actions behind Settings.qml."""

    changed = Signal()
    themeChanged = Signal()
    statusChanged = Signal()
    overlayOffsetChanged = Signal()
    logoChanged = Signal()

    def __init__(self, hotkey=None, parent=None, overlay=None):
        super().__init__(parent)
        self._hotkey = hotkey
        self._overlay = overlay
        self._workers: dict[str, _DownloadWorker] = {}
        self._progress: dict[str, tuple[int, int]] = {}
        cfg = config.load()
        self._dark = cfg.get("theme") == "dark"
        self._theme = theme.theme_for(self._dark)
        self._api_url = str(cfg.get("api_url", config.DEFAULTS["api_url"]))
        self._shortcut = str(cfg.get("shortcut", config.DEFAULTS["shortcut"]))
        self._overlay_offset = config.clamp_overlay_offset(
            cfg.get("overlay_offset", config.DEFAULTS["overlay_offset"]))
        self._status = ""
        self._status_kind = "info"
        self._packs: list[dict] = []
        self._vad: dict = {}
        self._languages: list[dict] = []
        self._selected = models.get_language()
        self._window = None
        self._logo_url = ""
        self._logo_watcher = QFileSystemWatcher(self)
        self._logo_watcher.directoryChanged.connect(self._on_logo_dir_changed)
        self._sync_logo()
        self._watch_logo_dir()
        self._refresh_state()

    # --- helpers ---------------------------------------------------------
    def attach_window(self, window) -> None:
        self._window = window

    def _watch_logo_dir(self) -> None:
        directory = config.CONFIG_DIR
        if directory.is_dir():
            path = str(directory)
            if path not in self._logo_watcher.directories():
                self._logo_watcher.addPath(path)

    def _sync_logo(self) -> None:
        path = config.logo_path()
        url = ""
        if path is not None:
            try:
                stamp = path.stat().st_mtime_ns
            except OSError:
                stamp = 0
            url = f"{path.as_uri()}?v={stamp}"
        if url != self._logo_url:
            self._logo_url = url
            self.logoChanged.emit()

    def _on_logo_dir_changed(self, _path: str) -> None:
        # The watcher can drop a directory that was replaced; re-arm it.
        self._watch_logo_dir()
        self._sync_logo()

    def _hotkey_impl(self):
        if self._hotkey is None:
            self._hotkey = _default_hotkey()
        return self._hotkey

    def _notify_overlay_offset(self, offset: int) -> None:
        if self._overlay is None or not hasattr(self._overlay, "set_offset"):
            return
        try:
            self._overlay.set_offset(offset)
        except Exception:  # noqa: BLE001 - preview must never block saving settings
            pass

    def _set_status(self, text: str, kind: str = "info") -> None:
        self._status = text
        self._status_kind = kind
        self.statusChanged.emit()

    def _refresh_state(self) -> None:
        self._selected = models.get_language()
        installed = models.installed()
        codes = [code for langs in installed.values() for code in langs]
        # Prefer Persian, English, Turkish and Azerbaijani first, then endonyms.
        preferred = {"fa": 0, "en": 1, "tr": 2, "az": 3}
        codes.sort(key=lambda c: (preferred.get(c, 4), models.NAMES.get(c, c)))
        self._languages = [
            {
                "code": code,
                "name": models.NAMES.get(code, code),
                "selected": code == self._selected,
                "pack": models.LANG_MODELS.get(code, ""),
            }
            for code in codes
        ]
        self._packs = [self._pack_payload(p) for p in packs.PACKS]
        self._vad = self._pack_payload(packs.VAD_PACK)
        self.changed.emit()

    def _pack_payload(self, pack: packs.Pack) -> dict:
        got, total = self._progress.get(pack.name, (0, 0))
        downloading = pack.name in self._progress
        percent = int(round(100 * got / total)) if downloading and total else (100 if downloading else 0)
        return {
            "name": pack.name,
            "file": pack.file,
            "label": " · ".join(models.NAMES.get(code, code) for code in pack.languages),
            "codes": list(pack.languages),
            "sizeLabel": f"{pack.size / 1_048_576:.1f} MB",
            "installed": packs.is_installed(pack.name, models.MODELS_DIR),
            "downloading": downloading,
            "progress": percent,
            "selected": self._selected in pack.languages,
            "sha256": pack.sha256,
        }

    # --- properties ------------------------------------------------------
    @Property(bool, notify=themeChanged)
    def dark(self) -> bool:
        return self._dark

    @Property("QVariantMap", notify=themeChanged)
    def theme(self) -> dict:
        return self._theme

    @Property("QVariantList", notify=changed)
    def languages(self) -> list[dict]:
        return self._languages

    @Property("QVariantList", notify=changed)
    def packs(self) -> list[dict]:
        return self._packs

    @Property("QVariantMap", notify=changed)
    def vad(self) -> dict:
        return self._vad

    @Property(str, notify=changed)
    def selectedLanguage(self) -> str:
        return self._selected

    @Property(str, notify=changed)
    def selectedLanguageName(self) -> str:
        return models.NAMES.get(self._selected, self._selected)

    @Property(bool, notify=changed)
    def selectedInstalled(self) -> bool:
        return any(item["code"] == self._selected for item in self._languages)

    @Property(int, notify=changed)
    def installedIndex(self) -> int:
        for index, item in enumerate(self._languages):
            if item["code"] == self._selected:
                return index
        return -1

    @Property(str, notify=changed)
    def apiUrl(self) -> str:
        return self._api_url

    @Property(str, notify=changed)
    def shortcut(self) -> str:
        return self._shortcut

    @Property(int, notify=overlayOffsetChanged)
    def overlayOffset(self) -> int:
        return self._overlay_offset

    @Property(str, notify=logoChanged)
    def logoUrl(self) -> str:
        return self._logo_url

    @Property(str, notify=statusChanged)
    def status(self) -> str:
        return self._status

    @Property(str, notify=statusChanged)
    def statusKind(self) -> str:
        return self._status_kind

    @Property(str, constant=True)
    def revision(self) -> str:
        return packs.PINNED_REVISION

    @Property(str, constant=True)
    def revisionShort(self) -> str:
        return packs.PINNED_REVISION[:12]

    @Property(str, constant=True)
    def appVersion(self) -> str:
        return APP_VERSION

    @Property(str, constant=True)
    def modelsDir(self) -> str:
        return str(models.MODELS_DIR)

    # --- slots -----------------------------------------------------------
    @Slot(bool)
    def setDark(self, dark: bool) -> None:
        dark = bool(dark)
        if dark == self._dark:
            return
        self._dark = dark
        self._theme = theme.theme_for(dark)
        cfg = config.load()
        cfg["theme"] = "dark" if dark else "light"
        try:
            config.save(cfg)
        except OSError as exc:
            self._set_status(f"Could not save appearance: {exc}", "error")
        self.themeChanged.emit()

    @Slot()
    def refresh(self) -> None:
        cfg = config.load()
        self._api_url = str(cfg.get("api_url", config.DEFAULTS["api_url"]))
        self._shortcut = str(cfg.get("shortcut", config.DEFAULTS["shortcut"]))
        offset = config.clamp_overlay_offset(
            cfg.get("overlay_offset", config.DEFAULTS["overlay_offset"]))
        if offset != self._overlay_offset:
            self._overlay_offset = offset
            self.overlayOffsetChanged.emit()
        self._notify_overlay_offset(offset)
        self._watch_logo_dir()
        self._sync_logo()
        self._refresh_state()

    @Slot(int)
    def setOverlayOffset(self, offset: int) -> None:
        offset = config.clamp_overlay_offset(offset)
        if offset == self._overlay_offset:
            return
        cfg = config.load()
        cfg["overlay_offset"] = offset
        try:
            config.save(cfg)
        except OSError as exc:
            self._set_status(f"Could not save overlay position: {exc}", "error")
            return
        self._overlay_offset = offset
        self.overlayOffsetChanged.emit()
        self._notify_overlay_offset(offset)
        self._set_status(
            "Overlay position updated live and saved.",
            "success",
        )

    @Slot(str, str, result=bool)
    def saveSettings(self, api_url: str, shortcut: str) -> bool:
        url = (api_url or "").strip()
        key = (shortcut or "").strip()
        if not url.startswith(("http://", "https://")):
            self._set_status("The transcription URL must start with http:// or https://.", "error")
            return False
        if not key:
            self._set_status("Enter a global shortcut, for example Ctrl+Q.", "error")
            return False
        try:
            hotkey = self._hotkey_impl()
            hotkey.validate(key)
            old_shortcut = str(config.load().get("shortcut", config.DEFAULTS["shortcut"]))
            hotkey.apply(key)
            try:
                cfg = config.load()
                cfg.update({"api_url": url, "shortcut": key})
                config.save(cfg)
            except Exception:
                try:
                    hotkey.apply(old_shortcut)
                except Exception:  # noqa: BLE001 - keep the original error
                    pass
                raise
        except Exception as exc:  # noqa: BLE001 - gsettings/Qt errors vary
            self._set_status(f"Could not save settings: {exc}", "error")
            return False
        self._api_url, self._shortcut = url, key
        self._set_status("Settings saved. The shortcut is active now.", "success")
        self.changed.emit()
        return True

    @Slot(str, result=bool)
    def setLanguage(self, code: str) -> bool:
        code = (code or "").strip().lower()
        pack = packs.pack_for_language(code)
        if pack is None:
            self._set_status("That language is not supported by TinyASR.", "error")
            return False
        if not packs.is_installed(pack.name, models.MODELS_DIR):
            self._set_status(
                f"{models.NAMES.get(code, code)} needs the {pack.file} model. Download it first.",
                "error",
            )
            return False
        try:
            models.set_language(code)
        except (OSError, ValueError) as exc:
            self._set_status(f"Could not save the language: {exc}", "error")
            return False
        self._refresh_state()
        self._set_status(
            f"Dictation language set to {models.NAMES.get(code, code)}. "
            "It applies to the next session.",
            "success",
        )
        return True

    @Slot(str, result=bool)
    def downloadPack(self, name: str) -> bool:
        pack = packs.ALL_PACKS.get(name)
        if pack is None:
            self._set_status("Unknown model pack.", "error")
            return False
        if name in self._workers:
            return False
        worker = _DownloadWorker(name, str(models.MODELS_DIR))
        self._workers[name] = worker
        self._progress[name] = (0, pack.size)
        worker.progressed.connect(self._on_download_progress)
        worker.succeeded.connect(self._on_download_succeeded)
        worker.failed.connect(self._on_download_failed)
        worker.finished.connect(worker.deleteLater)
        self._refresh_state()
        self._set_status(f"Downloading {pack.file}…", "info")
        worker.start()
        return True

    @Slot(str)
    def cancelDownload(self, name: str) -> None:
        worker = self._workers.get(name)
        if worker is not None:
            worker.cancel()
            self._set_status("Cancelling download…", "info")

    @Slot(str, result=bool)
    def removePack(self, name: str) -> bool:
        pack = packs.ALL_PACKS.get(name)
        if pack is None or pack.kind != "language":
            return False
        if name in self._workers:
            self._set_status("Cancel the download before removing this pack.", "error")
            return False
        current = models.get_language()
        removed = packs.remove_pack(name, models.MODELS_DIR)
        if not removed:
            self._set_status(f"{pack.file} is not installed.", "error")
            return False
        # If the selected language lost its model, fall back to another installed one.
        if current in pack.languages:
            installed = models.installed()
            available = [code for langs in installed.values() for code in langs]
            if available:
                fallback = "fa" if "fa" in available else available[0]
                try:
                    models.set_language(fallback)
                except (OSError, ValueError):
                    pass
                self._set_status(
                    f"Removed {pack.file}. Language switched to {models.NAMES.get(fallback, fallback)}.",
                    "success",
                )
            else:
                self._set_status(
                    f"Removed {pack.file}. Download a language pack to dictate again.",
                    "info",
                )
        else:
            self._set_status(f"Removed {pack.file}.", "success")
        self._refresh_state()
        return True

    # --- worker callbacks (queued onto the GUI thread) -------------------
    def _on_download_progress(self, name: str, got: int, total: int) -> None:
        self._progress[name] = (got, total)
        # Only rebuild the small payload lists; no filesystem scan needed here.
        for index, payload in enumerate(self._packs):
            if payload["name"] == name:
                self._packs[index] = self._pack_payload(packs.PACKS_BY_NAME[name])
                break
        else:
            if name == packs.VAD_PACK.name:
                self._vad = self._pack_payload(packs.VAD_PACK)
        self.changed.emit()

    def _on_download_succeeded(self, name: str) -> None:
        self._workers.pop(name, None)
        self._progress.pop(name, None)
        self._refresh_state()
        pack = packs.ALL_PACKS[name]
        self._set_status(f"Installed {pack.file}. It is ready for the next session.", "success")

    def _on_download_failed(self, name: str, message: str) -> None:
        self._workers.pop(name, None)
        self._progress.pop(name, None)
        self._refresh_state()
        pack = packs.ALL_PACKS[name]
        if message == "cancelled":
            self._set_status(f"Cancelled {pack.file}.", "info")
        else:
            self._set_status(f"Download failed: {message}", "error")

    @Slot()
    def openMeetings(self) -> None:
        from .qml_app import open_meetings

        try:
            open_meetings()
        except Exception as exc:  # noqa: BLE001 - keep dictation settings usable
            self._set_status(f"Could not open Meetings: {exc}", "error")

    @Slot()
    def closeWindow(self) -> None:
        if self._window is not None:
            self._window.close()

    @Slot()
    def minimizeWindow(self) -> None:
        if self._window is not None:
            self._window.showMinimized()

    @Slot()
    def toggleMaximizeWindow(self) -> None:
        if self._window is None:
            return
        from PySide6.QtGui import QWindow

        if self._window.visibility() == QWindow.Visibility.Maximized:
            self._window.showNormal()
        else:
            self._window.showMaximized()


class OverlayBackend(QObject):
    """State behind Overlay.qml (used by the Windows overlay and previews)."""

    changed = Signal()
    themeChanged = Signal()

    def __init__(self, parent=None, dark: bool | None = None):
        super().__init__(parent)
        if dark is None:
            dark = config.load().get("theme") == "dark"
        self._dark = bool(dark)
        self._theme = theme.theme_for(self._dark)
        self._state = "idle"
        self._message = ""
        self._level = 0.0
        self._language_label = models.NAMES.get(models.get_language(), models.get_language())
        self._window = None

    def attach_window(self, window) -> None:
        self._window = window

    @Property(bool, notify=themeChanged)
    def dark(self) -> bool:
        return self._dark

    @Property("QVariantMap", notify=themeChanged)
    def theme(self) -> dict:
        return self._theme

    @Property(str, notify=changed)
    def state(self) -> str:
        return self._state

    @Property(str, notify=changed)
    def message(self) -> str:
        return self._message

    @Property(float, notify=changed)
    def level(self) -> float:
        return self._level

    @Property(str, notify=changed)
    def languageLabel(self) -> str:
        return self._language_label

    @Slot(bool)
    def setDark(self, dark: bool) -> None:
        dark = bool(dark)
        if dark != self._dark:
            self._dark = dark
            self._theme = theme.theme_for(dark)
            self.themeChanged.emit()

    @Slot(str, str)
    def setState(self, state: str, message: str = "") -> None:
        self._state = state or "idle"
        self._message = message or ""
        if self._state == "idle":
            self._level = 0.0
        self.changed.emit()

    @Slot(float)
    def setLevel(self, level: float) -> None:
        value = max(0.0, min(1.0, float(level)))
        if abs(value - self._level) > 1e-4:
            self._level = value
            self.changed.emit()

    @Slot(str)
    def setLanguageLabel(self, label: str) -> None:
        if label and label != self._language_label:
            self._language_label = label
            self.changed.emit()

    @Slot()
    def showWindow(self) -> None:
        if self._window is not None:
            self._window.show()

    @Slot()
    def hideWindow(self) -> None:
        if self._window is not None:
            self._window.hide()
