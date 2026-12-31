"""Small platform contracts implemented by each OS adapter.

Core/session logic depends on these protocols, never on Linux- or Windows-only
modules directly. Implementations are structural (no inheritance required).
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Hotkey(Protocol):
    """Global shortcut integration."""

    def validate(self, shortcut: str) -> None: ...

    def apply(self, shortcut: str) -> None: ...

    def remove(self) -> None: ...


@runtime_checkable
class TextInserter(Protocol):
    """Fallback insertion: save clipboard, paste text, restore clipboard."""

    def snapshot(self) -> Any: ...

    def set_clipboard(self, text: str) -> None: ...

    def paste(self) -> None: ...

    def restore(self, previous: Any) -> None: ...


@runtime_checkable
class Overlay(Protocol):
    """Recording status overlay transport."""

    def show(self, state: str = "recording", message: str = "") -> None: ...

    def set_state(self, state: str, message: str = "") -> None: ...

    def set_level(self, level: float) -> None: ...

    def set_offset(self, offset: int) -> None: ...

    def error(self, message: str) -> None: ...

    def hide(self) -> None: ...


@runtime_checkable
class IPC(Protocol):
    """Background Unix-socket/named-pipe server with a simple lifecycle."""

    def start(self) -> None: ...

    def stop(self) -> None: ...
