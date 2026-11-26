"""Windows taskbar band that shows the dorm electricity balance."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional, Sequence

from .errors import CCNUEWError, ConfigError
from .menu import ACTION_OPEN, ACTION_PAY, ACTION_QUIT, ACTION_REFRESH, BandMenu
from .widget import (
    alert_cleared,
    alert_due,
    balance_value,
    band_color,
    band_text,
    band_text_variants,
    breath_enabled,
    fullscreen_active,
    next_refresh_minutes,
)

WIN = sys.platform == "win32"
ALIGN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
ALIGN_VALUE = "TaskbarAl"
ALIGNMENTS = {"left": 0, "center": 1}
LIGHT_TASKBAR = (243, 243, 243)
DARK_TASKBAR = (32, 32, 32)
RESTART_DELAY_SECONDS = 3.0
RECOVER_DELAY_SECONDS = 1.0
KEEP_ON_TOP_SECONDS = 1.0
BREATH_STEP_SECONDS = 0.25
MENU_POLL_SECONDS = 0.05
KEEP_ON_TOP_TICKS = int(KEEP_ON_TOP_SECONDS / BREATH_STEP_SECONDS)


def taskbar_is_light() -> bool:
    """Return True when the taskbar uses the light theme."""
    if not WIN:
        return False
    import winreg

    path = r"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return bool(winreg.QueryValueEx(key, "SystemUsesLightTheme")[0])
    except OSError:
        return False


class TaskbarApp:
    """Owns the band window, the cached report, and the refresh thread."""

    def __init__(self) -> None:
        from .band import Band

        self.light = taskbar_is_light()
        self.background = LIGHT_TASKBAR if self.light else DARK_TASKBAR
        self.report: Optional[dict[str, Any]] = None
        self.message = ""
        self.quit_requested = False
        self.alerted = False
        self.breathing = breath_enabled()
        self.fullscreen = False
        self.menu = BandMenu(self._on_command)
        self.band = Band(
            band_text(None),
            band_color(None, self.background, 0.0, self.light, self.breathing),
            self.background,
            on_right_click=self.show_menu,
        )
        self._stop = threading.Event()

    def run(self) -> int:
        if not self.band.create():
            return 1
        for target in (self._loop, self._tick):
            threading.Thread(target=target, daemon=True).start()
        self.band.run()
        self._stop.set()
        return 0 if self.quit_requested else 1

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.refresh()
            self._stop.wait(next_refresh_minutes(self.report) * 60)

    def _tick(self) -> None:
        tick = 0
        while not self._stop.is_set():
            self._step(tick)
            tick += 1
            self._stop.wait(
                MENU_POLL_SECONDS if self.menu.open.is_set() else BREATH_STEP_SECONDS
            )

    def _step(self, tick: int) -> None:
        """Breathe once, and keep the band and any open menu above the taskbar.

        Nothing measures or moves the band while the menu is open: the menu
        pixels read as taskbar icons, and a fresh placement buries the menu.
        """
        from . import win32

        if self.menu.open.is_set():
            self.menu.poll()
            self.menu.raise_up()
            return
        self._track_fullscreen(win32)
        if self.fullscreen:
            return
        self.band.repaint(self._color())
        if tick % KEEP_ON_TOP_TICKS:
            return
        self._fit()
        if not win32.is_above(self.band.hwnd, self.band.shell):
            self.band.keep_on_top()

    def refresh(self) -> None:
        """Fetch a new report and repaint the band."""
        from .cli import collect_once

        try:
            report = collect_once()
        except (CCNUEWError, ConfigError) as exc:
            self.message = str(exc)
            self.apply(None)
            return
        self.message = ""
        self.apply(report)

    def apply(self, report: Optional[dict[str, Any]]) -> None:
        self.report = report
        self._fit()
        self._alert(balance_value(report))

    def _track_fullscreen(self, win32: Any) -> None:
        """Hide the band while a fullscreen app owns the screen."""
        fullscreen = fullscreen_active(
            win32.user_notification_state(), win32.foreground_covers_monitor()
        )
        if fullscreen == self.fullscreen:
            return
        self.fullscreen = fullscreen
        if fullscreen:
            self.band.hide()
        else:
            self._fit()

    def _fit(self) -> None:
        if self.menu.open.is_set() or self.fullscreen:
            return
        variants = band_text_variants(self.report)
        self.band.fit(variants, self._color())

    def _color(self) -> tuple[int, int, int]:
        """Return the band colour at the current breath phase."""
        now = time.monotonic()
        return band_color(self.report, self.background, now, self.light, self.breathing)

    def _alert(self, value: Optional[float]) -> None:
        if alert_cleared(value):
            self.alerted = False
            return
        if alert_due(value, self.alerted):
            from .notify import send_low_balance

            self.alerted = send_low_balance(value)

    def open_report(self) -> None:
        from .cli import OUTPUT_DIR, OUTPUT_FILE

        path = Path(OUTPUT_DIR) / OUTPUT_FILE
        if path.exists():
            os.startfile(path)  # noqa: S606

    def show_menu(self) -> None:
        status = self.message or band_text(self.report)
        self.menu.show(self.band.hwnd, status, dark=not self.light)

    def _on_command(self, command: int) -> None:
        if command == ACTION_REFRESH:
            threading.Thread(target=self.refresh, daemon=True).start()
        elif command == ACTION_PAY:
            from .cli import open_url, pay_url_for

            url = pay_url_for(None)
            if url:
                open_url(url)
        elif command == ACTION_OPEN:
            self.open_report()
        elif command == ACTION_QUIT:
            self.quit_requested = True
            self.band.close()


def set_taskbar_alignment(side: str) -> None:
    """Write the Windows 11 taskbar alignment setting."""
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ALIGN_KEY) as key:
        winreg.SetValueEx(key, ALIGN_VALUE, 0, winreg.REG_DWORD, ALIGNMENTS[side])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epower-band", description="在 Windows 任务栏显示宿舍电费"
    )
    parser.add_argument(
        "--install-autostart", action="store_true", help="写入开机自启，然后退出"
    )
    parser.add_argument(
        "--uninstall-autostart", action="store_true", help="删除开机自启，然后退出"
    )
    parser.add_argument(
        "--taskbar-align",
        choices=sorted(ALIGNMENTS),
        help="设置 Windows 11 任务栏对齐，然后退出",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    from dotenv import load_dotenv

    from .autostart import install_autostart, uninstall_autostart
    from .bandlog import setup, silence_streams

    args = build_parser().parse_args(argv)
    silence_streams()
    if not WIN:
        print("epower-band 只支持 Windows", file=sys.stderr)
        return 1
    root = project_root()
    if root is not None:
        os.chdir(root)
    load_dotenv()

    if args.install_autostart:
        print(f"已写入开机自启：{install_autostart()}")
        return 0
    if args.taskbar_align:
        set_taskbar_alignment(args.taskbar_align)
        print(f"已设置任务栏对齐：{args.taskbar_align}")
        return 0
    if args.uninstall_autostart:
        removed = uninstall_autostart()
        print("已删除开机自启" if removed else "没有找到开机自启项")
        return 0

    from . import win32

    logger = setup()
    win32.enable_dpi_awareness()
    while True:
        app = TaskbarApp()
        code = app.run()
        if code == 0:
            return 0
        ready = win32.taskbar_present()
        logger.warning("band stopped (code %s, taskbar %s), rebuilding", code, ready)
        time.sleep(RECOVER_DELAY_SECONDS if ready else RESTART_DELAY_SECONDS)


def project_root() -> Optional[Path]:
    """Return the repository root when the package runs from a source tree."""
    root = Path(__file__).resolve().parents[2]
    return root if (root / "pyproject.toml").exists() else None


if __name__ == "__main__":
    sys.exit(main())
