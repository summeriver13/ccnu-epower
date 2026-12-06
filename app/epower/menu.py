"""Right-click menu for the taskbar band."""

from __future__ import annotations

import threading
from typing import Callable, Optional, Sequence

from .popup import MenuWindow, Row

ACTION_REFRESH = 1
ACTION_OPEN = 2
ACTION_QUIT = 3
ACTION_PAY = 4


class BandMenu:
    """Show the band menu and keep it above the taskbar while it is open."""

    def __init__(self, on_command: Callable[[int], None]) -> None:
        self._on_command = on_command
        self.open = threading.Event()
        self._window = MenuWindow()

    @staticmethod
    def rows(status: str) -> Sequence[Row]:
        """Return the rows in display order."""
        return (
            (status, 0, True),
            (None, 0, False),
            ("立即刷新", ACTION_REFRESH, False),
            ("去充值", ACTION_PAY, False),
            ("打开报告", ACTION_OPEN, False),
            ("退出", ACTION_QUIT, False),
        )

    def show(self, owner: Optional[int], status: str, dark: bool = True) -> None:
        """Open the menu, or stay quiet when the window is not ready."""
        if self.open.is_set():
            self.close()
            return
        if self._window.show(owner, list(self.rows(status)), dark, self._choose):
            self.open.set()

    def poll(self) -> None:
        """Close the menu when it vanished, on Escape, or on an outside click."""
        if (
            not self._window.visible()
            or not self._window.rows
            or self._window.close_if_escape()
            or self._window.close_if_pressed_outside()
        ):
            self.open.clear()

    def raise_up(self) -> None:
        """Lift the open menu above the taskbar."""
        self._window.raise_up()

    def close(self) -> None:
        """Hide the menu and clear the busy flag."""
        self._window.hide()
        self.open.clear()

    def _choose(self, command: int) -> None:
        self.open.clear()
        if command:
            self._on_command(command)
