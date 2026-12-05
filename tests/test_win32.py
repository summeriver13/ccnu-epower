"""Tests for modules that load the Windows API at import time."""

import logging
import sys
import threading

import pytest

if sys.platform != "win32":
    pytest.skip("需要 Windows 的 ctypes.WinDLL", allow_module_level=True)

from epower import band as band_module  # noqa: E402
from epower import (
    notify,  # noqa: E402
    screen,  # noqa: E402
)
from epower.autostart import autostart_target  # noqa: E402
from epower.taskbar import taskbar_is_light  # noqa: E402


def test_taskbar_theme_is_a_bool():
    assert isinstance(taskbar_is_light(), bool)


def test_autostart_target_uses_pythonw():
    command = autostart_target()
    assert "pythonw.exe" in command.lower()
    assert "-m epower.taskbar" in command


def test_autostart_target_passes_the_env_file():
    command = autostart_target(r"C:\Users\a b\.env")
    assert '--env-file "C:\\Users\\a b\\.env"' in command


def test_autostart_target_without_an_env_file_has_no_flag():
    assert "--env-file" not in autostart_target()


def test_autostart_round_trip(monkeypatch):
    import contextlib
    import winreg

    from epower import autostart

    test_key = r"Software\ccnu-epower-test"
    monkeypatch.setattr(autostart, "AUTOSTART_KEY", test_key)
    monkeypatch.setattr(autostart, "AUTOSTART_NAME", "ccnu-epower-test")
    try:
        autostart.install_autostart()
        assert autostart.uninstall_autostart() is True
        assert autostart.uninstall_autostart() is False
    finally:
        with contextlib.suppress(FileNotFoundError):
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_key)


def test_band_rebuilds_the_font_when_the_dpi_changes(monkeypatch):
    deleted = []
    created = []

    class FakeGdi:
        def DeleteObject(self, obj):
            deleted.append(obj)
            return 1

        def CreateFontW(self, *_args):
            created.append(1)
            return 900

    class FakeUser32:
        def GetDpiForWindow(self, _hwnd):
            return 144

    monkeypatch.setattr(band_module, "gdi32", FakeGdi())
    monkeypatch.setattr(band_module, "user32", FakeUser32())
    window = band_module.Band("x", (255, 255, 255), (0, 0, 0))
    window.shell = 1
    window._dpi = 96
    window._font = 5
    assert window._update_dpi() is True
    assert deleted == [5]
    assert window._dpi == 144
    assert window._font == 900
    assert window._update_dpi() is False
    assert created == [1]


def test_band_close_releases_the_window_and_the_font(monkeypatch):
    destroyed = []
    deleted = []

    class FakeGdi:
        def DeleteObject(self, obj):
            deleted.append(obj)
            return 1

    class FakeUser32:
        def DestroyWindow(self, hwnd):
            destroyed.append(hwnd)
            return 1

    monkeypatch.setattr(band_module, "gdi32", FakeGdi())
    monkeypatch.setattr(band_module, "user32", FakeUser32())
    window = band_module.Band("x", (255, 255, 255), (0, 0, 0))
    window.hwnd = 10
    window._font = 5
    window.close()
    assert destroyed == [10]
    assert deleted == [5]
    assert window.hwnd is None
    assert window._font is None


def test_screen_capture_restores_the_bitmap_before_deleting(monkeypatch):
    calls = []

    class FakeGdi:
        def CreateDCW(self, *_args):
            return 1

        def CreateCompatibleDC(self, source):
            calls.append(("dc", source))
            return 2

        def CreateCompatibleBitmap(self, _source, _width, _height):
            return 3

        def SelectObject(self, dc, obj):
            calls.append(("select", dc, obj))
            return 99 if obj == 3 else 0

        def BitBlt(self, *_args):
            return 1

        def GetDIBits(self, *_args):
            calls.append(("dibits",))
            return 1

        def DeleteObject(self, obj):
            calls.append(("delete", obj))
            return 1

        def DeleteDC(self, dc):
            calls.append(("delete-dc", dc))
            return 1

    monkeypatch.setattr(screen, "gdi32", FakeGdi())
    assert screen._capture((0, 0, 1, 1)) is not None
    assert [call for call in calls if call[0] == "select"] == [
        ("select", 2, 3),
        ("select", 2, 99),
    ]
    assert calls[-4:] == [
        ("dibits",),
        ("delete", 3),
        ("delete-dc", 2),
        ("delete-dc", 1),
    ]
    selects = [index for index, call in enumerate(calls) if call[0] == "select"]
    bits = calls.index(("dibits",))
    assert selects[1] < bits < calls.index(("delete", 3))


def test_screen_capture_survives_a_failed_bitmap(monkeypatch):
    deleted = []

    class FakeGdi:
        def CreateDCW(self, *_args):
            return 1

        def CreateCompatibleDC(self, _source):
            return 2

        def CreateCompatibleBitmap(self, _source, _width, _height):
            return 0

        def DeleteDC(self, dc):
            deleted.append(dc)
            return 1

    monkeypatch.setattr(screen, "gdi32", FakeGdi())
    assert screen._capture((0, 0, 4, 4)) is None
    assert deleted == [2, 1]


def test_notify_creates_the_window_on_its_pump_thread(monkeypatch):
    class FakeUser32:
        def __init__(self):
            self.created_on = None
            self.pumped_on = None
            self.pumping = threading.Event()
            self.quit = threading.Event()

        def CreateWindowExW(self, *_args):
            self.created_on = threading.get_ident()
            return 100

        def GetMessageW(self, _message, _hwnd, _low, _high):
            self.pumped_on = threading.get_ident()
            self.pumping.set()
            self.quit.wait(5.0)
            return 0

        def TranslateMessage(self, _message):
            return 1

        def DispatchMessageW(self, _message):
            return 0

    fake = FakeUser32()
    monkeypatch.setattr(notify, "user32", fake)
    monkeypatch.setattr(notify._Notifier, "_register", lambda self: True)
    notifier = notify._Notifier()
    try:
        assert notifier._create_window() is True
        assert fake.pumping.wait(5.0)
        assert fake.created_on == fake.pumped_on
        assert fake.created_on != threading.get_ident()
    finally:
        fake.quit.set()


def test_notify_remove_deletes_the_icon_and_posts_the_close(monkeypatch):
    calls = []

    class FakeShell32:
        def Shell_NotifyIconW(self, action, _data):
            calls.append(("icon", action))
            return 1

    class FakeUser32:
        def PostMessageW(self, hwnd, msg, _wparam, _lparam):
            calls.append(("post", hwnd, msg))
            return 1

    monkeypatch.setattr(notify, "shell32", FakeShell32())
    monkeypatch.setattr(notify, "user32", FakeUser32())
    notifier = notify._Notifier()
    notifier._hwnd = 100
    notifier._added = True
    notifier.remove()
    assert ("icon", notify.NIM_DELETE) in calls
    assert ("post", 100, notify.WM_CLOSE_NOTIFIER) in calls
    assert notifier._hwnd is None
    assert notifier._added is False


def test_notify_truncates_a_long_message(monkeypatch):
    from epower import notify

    seen = []

    class FakeShell32:
        def Shell_NotifyIconW(self, _action, data):
            seen.append(data._obj.szInfo)
            return 1

    class FakeTimer:
        def __init__(self, *_args):
            self.daemon = False

        def start(self):
            return None

    monkeypatch.setattr(notify, "shell32", FakeShell32())
    monkeypatch.setattr(notify._Notifier, "_ensure", lambda self: True)
    monkeypatch.setattr(notify.threading, "Timer", FakeTimer)
    notifier = notify._Notifier()
    assert notifier.send("title", "x" * 300) is True
    assert len(seen) == 1
    assert len(seen[0]) == 255


def test_notify_add_failure_is_logged(monkeypatch, caplog):
    class FakeShell32:
        def Shell_NotifyIconW(self, _action, _data):
            return 0

    class FakeUser32:
        def LoadIconW(self, _instance, _icon):
            return 1

    monkeypatch.setattr(notify, "shell32", FakeShell32())
    monkeypatch.setattr(notify, "user32", FakeUser32())
    notifier = notify._Notifier()
    notifier._hwnd = 100
    caplog.set_level(logging.WARNING, logger="ccnu_epower.band")
    assert notifier._ensure() is False
    assert "NIM_ADD" in caplog.text
