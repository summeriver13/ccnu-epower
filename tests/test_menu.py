import sys
import threading

import pytest

if sys.platform != "win32":
    pytest.skip("需要 Windows 的 ctypes.WinDLL", allow_module_level=True)

from epower import taskbar  # noqa: E402
from epower.menu import (  # noqa: E402
    ACTION_OPEN,
    ACTION_PAY,
    ACTION_REFRESH,
    BandMenu,
)
from epower.popup import (  # noqa: E402
    command_for,
    max_popup_width,
    popup_origin,
    popup_size,
    row_at,
)

REAL_LOAD_ALERTED = taskbar.load_alerted
REAL_SAVE_ALERTED = taskbar.save_alerted


class FakeBand:
    """Stand-in for Band that records every call."""

    def __init__(self) -> None:
        self.text = ""
        self.hwnd = 1
        self.shell = 2
        self.calls = []
        self.fitted = []
        self.colors = []
        self.backgrounds = []

    def repaint(self, color, background=None):
        self.calls.append("repaint")
        self.colors.append(color)
        self.backgrounds.append(background)

    def fit(self, texts, color):
        self.calls.append("fit")
        self.fitted.append(texts)
        self.colors.append(color)
        return texts[0]

    def keep_on_top(self):
        self.calls.append("keep")

    def hide(self):
        self.calls.append("hide")


class FakeMenu:
    """Stand-in for BandMenu that records the z-order lifts."""

    def __init__(self) -> None:
        self.open = threading.Event()
        self.raised = 0
        self.polls = 0
        self.status = ""

    def show(self, hwnd, status, dark=False):
        self.status = status

    def poll(self):
        self.polls += 1

    def raise_up(self):
        self.raised += 1


@pytest.fixture(autouse=True)
def desktop_not_fullscreen(monkeypatch):
    from epower import win32

    monkeypatch.setattr(win32, "user_notification_state", lambda: 5)
    monkeypatch.setattr(
        win32,
        "foreground_coverage",
        lambda anchor=None: win32.ForegroundCoverage(False, False),
    )


@pytest.fixture(autouse=True)
def isolated_alert_state(monkeypatch):
    from epower import taskbar

    monkeypatch.setattr(taskbar, "load_alerted", lambda: False)
    monkeypatch.setattr(taskbar, "save_alerted", lambda alerted: None)


@pytest.fixture(autouse=True)
def dark_taskbar(monkeypatch):
    """Keep theme detection off the host desktop."""
    from epower import taskbar

    monkeypatch.setattr(taskbar, "taskbar_is_light", lambda: False)


def build_app():
    from epower.taskbar import TaskbarApp

    app = TaskbarApp()
    # Pin the dark theme: CI runs on a light desktop, where the error red differs.
    app.light = False
    app.background = taskbar.DARK_TASKBAR
    app.band = FakeBand()
    app.menu = FakeMenu()
    return app


def test_rows_put_the_status_on_top_and_the_pay_entry_below_it():
    rows = BandMenu.rows("电费 ¥74.39")
    assert rows[0] == ("电费 ¥74.39", 0, True)
    assert rows[1] == (None, 0, False)
    assert ("去充值", ACTION_PAY, False) in rows
    assert ("立即刷新", ACTION_REFRESH, False) in rows
    assert ("打开报告", ACTION_OPEN, False) in rows


def test_popup_size_pads_the_widest_label():
    assert popup_size([10, 50, 0]) == (78, 78)


def test_popup_width_is_limited_by_the_work_area():
    assert max_popup_width((0, 0, 1920, 1080)) == 1872
    assert max_popup_width((0, 0, 100, 200)) == 52


def test_ellipsize_cuts_labels_to_the_width_budget(monkeypatch):
    from epower import popup

    monkeypatch.setattr(popup, "_text_width", lambda _dc, text: len(text) * 10)
    assert popup._ellipsize(0, "short", 100) == "short"
    assert popup._ellipsize(0, "abcdef", 45) == "abc…"
    assert popup._ellipsize(0, "abcdef", 5) == "…"


def test_escape_asks_the_window_thread_to_close(monkeypatch):
    from epower import popup

    posted = []
    hidden = []

    class FakeUser32:
        pressed = False

        def GetAsyncKeyState(self, _key):
            return popup.PRESSED if self.pressed else 0

        def PostMessageW(self, hwnd, msg, wparam, lparam):
            posted.append((hwnd, msg, wparam, lparam))
            return 1

    fake = FakeUser32()
    monkeypatch.setattr(popup, "user32", fake)
    window = popup.MenuWindow()
    window.hwnd = 7
    window.rows = (("x", 0, False),)
    window._generation = 3
    monkeypatch.setattr(window, "hide", lambda: hidden.append(1))

    assert window.close_if_escape() is False
    fake.pressed = True
    assert window.close_if_escape() is True
    assert posted == [(7, popup.WM_CLOSE_POPUP, 0, 3)]
    assert hidden == []


def test_close_message_hides_the_popup_in_its_own_thread(monkeypatch):
    from epower import popup

    calls = []

    class FakeGdi:
        def DeleteObject(self, obj):
            calls.append(("delete", obj))
            return 1

    class FakeUser32:
        def GetCapture(self):
            return 7

        def ReleaseCapture(self):
            calls.append("release")
            return 1

        def ShowWindow(self, hwnd, command):
            calls.append(("show", hwnd, command))
            return 1

    monkeypatch.setattr(popup, "gdi32", FakeGdi())
    monkeypatch.setattr(popup, "user32", FakeUser32())
    window = popup.MenuWindow()
    window.hwnd = 7
    window.rows = (("x", 0, False),)
    window._font = 5
    window._generation = 4

    window._wndproc(7, popup.WM_CLOSE_POPUP, 0, 3)
    assert calls == []
    assert window.rows

    window._wndproc(7, popup.WM_CLOSE_POPUP, 0, 4)
    assert calls == ["release", ("show", 7, popup.SW_HIDE), ("delete", 5)]
    assert window.rows == ()
    assert window._font is None


def test_poll_clears_open_when_the_popup_is_not_visible(monkeypatch):
    menu = BandMenu(lambda command: None)
    menu.open.set()
    monkeypatch.setattr(menu._window, "visible", lambda: False)
    close_calls = []
    monkeypatch.setattr(
        menu._window,
        "close_if_escape",
        lambda: close_calls.append("escape") or False,
    )
    monkeypatch.setattr(
        menu._window,
        "close_if_pressed_outside",
        lambda: close_calls.append("outside") or False,
    )
    menu.poll()
    assert not menu.open.is_set()
    assert close_calls == []


def test_poll_clears_open_when_the_popup_has_no_rows(monkeypatch):
    menu = BandMenu(lambda command: None)
    menu.open.set()
    monkeypatch.setattr(menu._window, "visible", lambda: True)
    menu.poll()
    assert not menu.open.is_set()


def test_poll_keeps_open_while_the_popup_is_visible(monkeypatch):
    menu = BandMenu(lambda command: None)
    menu.open.set()
    menu._window.rows = (("x", 0, False),)
    monkeypatch.setattr(menu._window, "visible", lambda: True)
    monkeypatch.setattr(menu._window, "close_if_escape", lambda: False)
    monkeypatch.setattr(menu._window, "close_if_pressed_outside", lambda: False)
    menu.poll()
    assert menu.open.is_set()


def test_menu_window_visible_checks_the_hwnd(monkeypatch):
    from epower import popup

    class FakeUser32:
        def __init__(self, visible):
            self.visible = visible

        def IsWindowVisible(self, _hwnd):
            return self.visible

    window = popup.MenuWindow()
    assert window.visible() is False
    window.hwnd = 7
    monkeypatch.setattr(popup, "user32", FakeUser32(1))
    assert window.visible() is True
    monkeypatch.setattr(popup, "user32", FakeUser32(0))
    assert window.visible() is False


def test_outside_click_also_posts_the_close(monkeypatch):
    from epower import popup

    posted = []

    class FakeUser32:
        def GetAsyncKeyState(self, key):
            return popup.PRESSED if key == popup.VK_LBUTTON else 0

        def GetCursorPos(self, ref):
            ref._obj.x = 50
            ref._obj.y = 50
            return 1

        def GetWindowRect(self, _hwnd, ref):
            box = ref._obj
            box.left, box.top, box.right, box.bottom = 0, 0, 10, 10
            return 1

        def PostMessageW(self, hwnd, msg, _wparam, lparam):
            posted.append((hwnd, msg, lparam))
            return 1

    monkeypatch.setattr(popup, "user32", FakeUser32())
    window = popup.MenuWindow()
    window.hwnd = 7
    window.rows = (("x", 0, False),)
    window._generation = 2
    assert window.close_if_pressed_outside() is True
    assert posted == [(7, popup.WM_CLOSE_POPUP, 2)]


def test_menu_window_releases_the_font_on_hide(monkeypatch):
    from epower import popup

    deleted = []

    class FakeGdi:
        def DeleteObject(self, obj):
            deleted.append(obj)
            return 1

    class FakeUser32:
        def GetCapture(self):
            return 0

        def ReleaseCapture(self):
            return 1

        def ShowWindow(self, _hwnd, _cmd):
            return 1

    monkeypatch.setattr(popup, "gdi32", FakeGdi())
    monkeypatch.setattr(popup, "user32", FakeUser32())
    window = popup.MenuWindow()
    window.hwnd = 10
    window._font = 5
    window.rows = (("x", 0, False),)
    window.hide()
    assert deleted == [5]
    assert window._font is None


def test_menu_window_replaces_the_font_before_a_new_show(monkeypatch):
    from epower import popup

    deleted = []
    created = []

    class FakeGdi:
        def DeleteObject(self, obj):
            deleted.append(obj)
            return 1

        def CreateFontW(self, *_args):
            created.append(1)
            return 100 + len(created)

    monkeypatch.setattr(popup, "gdi32", FakeGdi())
    window = popup.MenuWindow()
    window._dpi = 96
    window._set_font()
    first = window._font
    window._set_font()
    assert deleted == [first]
    assert window._font == first + 1


def test_popup_origin_flips_up_and_left_at_the_edges():
    work = (0, 0, 1920, 1080)
    assert popup_origin((100, 100), (120, 160), work) == (100, 100)
    assert popup_origin((1900, 1070), (120, 160), work) == (1780, 910)


def test_row_at_maps_points_to_rows():
    assert row_at((5, 0), (100, 156), 6) == 0
    assert row_at((5, 130), (100, 156), 6) == 5
    assert row_at((5, 200), (100, 156), 6) is None
    assert row_at((200, 20), (100, 156), 6) is None
    assert row_at((5, 20), (100, 0), 0) is None


def test_command_for_skips_separators_and_disabled_rows():
    rows = BandMenu.rows("电费 ¥74.39")
    assert command_for(rows, 0) == 0
    assert command_for(rows, 1) == 0
    assert command_for(rows, 3) == ACTION_PAY
    assert command_for(rows, None) == 0
    assert command_for(rows, 99) == 0


def test_step_stays_still_while_the_menu_is_open():
    app = build_app()
    app.menu.open.set()
    app._step(0)
    app._step(4)
    assert app.band.calls == []
    assert app.menu.raised == 2
    assert app.menu.polls == 2


def test_step_breathes_every_tick_and_refits_once_a_second(monkeypatch):
    from epower import win32

    app = build_app()
    monkeypatch.setattr(win32, "is_above", lambda window, other: True)
    app._step(0)
    app._step(1)
    assert app.band.calls == ["repaint", "fit", "repaint"]


def test_step_hides_the_band_while_fullscreen_and_restores_it(monkeypatch):
    from epower import win32

    app = build_app()
    monkeypatch.setattr(win32, "user_notification_state", lambda: 3)
    app._step(0)
    assert app.band.calls == ["hide"]
    assert app.fullscreen is True

    monkeypatch.setattr(win32, "user_notification_state", lambda: 5)
    app._step(1)
    assert app.band.calls == ["hide", "fit", "repaint"]
    assert app.fullscreen is False


def test_step_hides_on_a_busy_fullscreen_on_the_same_monitor(monkeypatch):
    from epower import win32

    app = build_app()
    monkeypatch.setattr(win32, "user_notification_state", lambda: 2)
    monkeypatch.setattr(
        win32,
        "foreground_coverage",
        lambda anchor=None: win32.ForegroundCoverage(False, True),
    )
    app._step(0)
    assert app.band.calls == ["hide"]
    assert app.fullscreen is True


def test_step_keeps_the_band_on_a_busy_fullscreen_on_another_monitor(monkeypatch):
    from epower import win32

    app = build_app()
    monkeypatch.setattr(win32, "user_notification_state", lambda: 2)
    monkeypatch.setattr(
        win32,
        "foreground_coverage",
        lambda anchor=None: win32.ForegroundCoverage(False, False),
    )
    monkeypatch.setattr(win32, "is_above", lambda window, other: True)
    app._step(0)
    assert "hide" not in app.band.calls
    assert app.fullscreen is False
    assert app.band.calls == ["repaint", "fit"]


def test_step_follows_a_taskbar_theme_switch(monkeypatch):
    from epower import taskbar, win32

    app = build_app()
    app.light = False
    app.background = taskbar.DARK_TASKBAR
    monkeypatch.setattr(win32, "is_above", lambda window, other: True)
    monkeypatch.setattr(taskbar, "taskbar_is_light", lambda: True)
    app._step(0)
    assert app.light is True
    assert app.background == taskbar.LIGHT_TASKBAR
    assert app.band.backgrounds[0] == taskbar.LIGHT_TASKBAR


def test_alert_state_survives_a_restart(monkeypatch, tmp_path):
    from epower import cli, taskbar

    monkeypatch.setattr(cli, "output_dir", lambda: str(tmp_path))
    assert REAL_LOAD_ALERTED() is False
    REAL_SAVE_ALERTED(True)
    assert REAL_LOAD_ALERTED() is True
    REAL_SAVE_ALERTED(False)
    assert REAL_LOAD_ALERTED() is False
    assert not (tmp_path / taskbar.ALERT_STATE_FILE).exists()


def test_broken_alert_state_is_ignored(monkeypatch, tmp_path):
    from epower import cli, taskbar

    monkeypatch.setattr(cli, "output_dir", lambda: str(tmp_path))
    (tmp_path / taskbar.ALERT_STATE_FILE).write_text("not json", encoding="utf-8")
    assert REAL_LOAD_ALERTED() is False


def test_low_balance_alert_is_persisted_once(monkeypatch):
    from epower import notify, taskbar

    saved = []
    sent = []
    monkeypatch.setattr(taskbar, "save_alerted", saved.append)
    monkeypatch.setattr(
        notify, "send_low_balance", lambda value: sent.append(value) or True
    )
    app = build_app()
    app.apply(report_payload(money=5.0))
    assert app.alerted is True
    assert saved == [True]
    assert sent == [5.0]

    app.apply(report_payload(money=50.0))
    assert app.alerted is False
    assert saved == [True, False]


def test_restart_skips_the_alert_until_the_balance_recovers(monkeypatch):
    from epower import notify, taskbar

    sent = []
    monkeypatch.setattr(taskbar, "load_alerted", lambda: True)
    monkeypatch.setattr(notify, "send_low_balance", lambda value: sent.append(value))
    app = build_app()
    assert app.alerted is True
    app.apply(report_payload(money=5.0))
    assert sent == []


def test_fit_is_skipped_while_fullscreen():
    app = build_app()
    app.fullscreen = True
    app._fit()
    assert app.band.calls == []


def test_fit_is_skipped_while_the_menu_is_open():
    app = build_app()
    app.menu.open.set()
    app._fit()
    assert app.band.calls == []


def report_payload(money=74.39):
    return {"balance": {"remain_money": money}, "errors": []}


def test_loop_keeps_running_after_an_unexpected_error(monkeypatch, caplog):
    from epower import taskbar

    app = build_app()
    calls = []

    def flaky_refresh():
        calls.append(1)
        if len(calls) == 1:
            raise AttributeError("'NoneType' object has no attribute 'get'")
        app._stop.set()

    monkeypatch.setattr(app, "refresh", flaky_refresh)
    monkeypatch.setattr(taskbar, "next_refresh_minutes", lambda report, **kw: 0.0)
    app._loop()
    assert len(calls) == 2
    assert app.report is None
    assert "band refresh failed" in caplog.text


def test_tick_keeps_running_after_an_unexpected_error(monkeypatch):
    app = build_app()
    calls = []

    def flaky_step(tick):
        calls.append(tick)
        if len(calls) == 1:
            raise RuntimeError("boom")
        app._stop.set()

    monkeypatch.setattr(app, "_step", flaky_step)
    app._tick()
    assert calls == [0, 1]


def test_refresh_keeps_the_last_report_when_collect_raises(monkeypatch):
    from epower import cli

    app = build_app()
    previous = report_payload()
    app.report = previous

    def boom():
        raise AttributeError("'NoneType' object has no attribute 'get'")

    monkeypatch.setattr(cli, "collect_once", boom)
    with pytest.raises(AttributeError):
        app.refresh()
    assert app.report is previous


def test_refresh_skips_while_another_refresh_is_running(monkeypatch):
    from epower import cli

    app = build_app()
    started = threading.Event()
    release = threading.Event()
    calls = []

    def slow_collect():
        calls.append(1)
        started.set()
        assert release.wait(5.0)
        return report_payload()

    monkeypatch.setattr(cli, "collect_once", slow_collect)
    worker = threading.Thread(target=app.refresh)
    worker.start()
    try:
        assert started.wait(5.0)
        app.refresh()
    finally:
        release.set()
        worker.join(5.0)
    assert len(calls) == 1
    assert app.report == report_payload()


def test_refresh_failure_keeps_the_last_report_and_marks_it_stale(monkeypatch):
    from epower import cli
    from epower.errors import NetworkError
    from epower.widget import COLOR_LOW

    app = build_app()
    app.breathing = False
    previous = report_payload()
    app.apply(previous)

    def boom():
        raise NetworkError("boom")

    monkeypatch.setattr(cli, "collect_once", boom)
    app.refresh()
    assert app.report is previous
    assert app.failed is True
    assert app.message == "boom"
    assert app.band.fitted[-1][0] == "电费 ¥74.39 ⚠"
    assert app.band.colors[-1] == COLOR_LOW


def test_first_refresh_failure_shows_the_error_in_red(monkeypatch):
    from epower import cli
    from epower.errors import NetworkError
    from epower.widget import COLOR_ERROR

    app = build_app()

    def boom():
        raise NetworkError("boom")

    monkeypatch.setattr(cli, "collect_once", boom)
    app.refresh()
    assert app.report is None
    assert app.failed is True
    assert app.band.fitted[-1][0] == "电费 取数失败"
    assert app.band.colors[-1] == COLOR_ERROR


def test_success_clears_the_failure_state(monkeypatch):
    from epower import cli
    from epower.errors import NetworkError

    app = build_app()
    calls = []

    def collect():
        calls.append(1)
        if len(calls) == 1:
            raise NetworkError("boom")
        return report_payload()

    monkeypatch.setattr(cli, "collect_once", collect)
    app.refresh()
    assert app.failed is True
    app.refresh()
    assert app.failed is False
    assert app.message == ""
    assert app.report == report_payload()
    assert app.band.fitted[-1][0] == "电费 ¥74.39"


def test_menu_shows_the_same_failure_as_the_band(monkeypatch):
    from epower import cli
    from epower.errors import NetworkError

    app = build_app()
    app.apply(report_payload())

    def boom():
        raise NetworkError("boom")

    monkeypatch.setattr(cli, "collect_once", boom)
    app.refresh()
    app.show_menu()
    assert "⚠" in app.band.fitted[-1][0]
    assert app.menu.status == "boom"
