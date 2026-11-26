import sys
import threading

import pytest

from epower.menu import ACTION_OPEN, ACTION_PAY, ACTION_REFRESH, BandMenu
from epower.popup import command_for, popup_origin, popup_size, row_at

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


class FakeBand:
    """Stand-in for Band that records every call."""

    def __init__(self) -> None:
        self.text = ""
        self.hwnd = 1
        self.shell = 2
        self.calls = []

    def repaint(self, color):
        self.calls.append("repaint")

    def fit(self, texts, color):
        self.calls.append("fit")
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

    def poll(self):
        self.polls += 1

    def raise_up(self):
        self.raised += 1


@pytest.fixture(autouse=True)
def desktop_not_fullscreen(monkeypatch):
    from epower import win32

    monkeypatch.setattr(win32, "user_notification_state", lambda: 5)
    monkeypatch.setattr(win32, "foreground_covers_monitor", lambda: False)


def build_app():
    from epower.taskbar import TaskbarApp

    app = TaskbarApp()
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
