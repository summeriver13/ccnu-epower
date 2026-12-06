"""Popup window for the band menu.

A native popup loses here. TrackPopupMenu needs a foreground owner, and the
band refuses activation on purpose, so the menu closes on the first outside
click. Raising the band each second then buries the menu under Explorer.

So the menu is a window of our own: topmost, never activated, painted here,
and dismissed by its own mouse capture.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Callable, List, Optional, Sequence, Tuple

from .win32 import (
    DT_SINGLELINE,
    DT_VCENTER,
    EX_STYLE,
    HWND_TOPMOST,
    PAINTSTRUCT,
    SWP_NOACTIVATE,
    SWP_SHOWWINDOW,
    TRANSPARENT,
    WM_DESTROY,
    WM_ERASEBKGND,
    WM_LBUTTONUP,
    WM_PAINT,
    WM_PRINTCLIENT,
    WNDCLASSW,
    WNDPROC,
    WS_CLIPSIBLINGS,
    WS_POPUP,
    _colorref,
    gdi32,
    kernel32,
    user32,
)

Row = Tuple[Optional[str], int, bool]
Bounds = Tuple[int, int, int, int]

CLASS_NAME = "EpowerBandMenu"
WM_KEYDOWN = 0x0100
WM_APP = 0x8000
WM_CLOSE_POPUP = WM_APP + 1
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_RBUTTONDOWN = 0x0204
WM_CAPTURECHANGED = 0x0215
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SW_HIDE = 0
DT_LEFT = 0x0000
MONITOR_DEFAULTTONEAREST = 2
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_ESCAPE = 0x1B
PRESSED = 0x8000
ELLIPSIS = "…"
SCREEN_MARGIN_AT_96DPI = 24

ROW_HEIGHT_AT_96DPI = 26
PADDING_AT_96DPI = 14
TEXT_POINTS = 9
DARK_BACKGROUND = (43, 43, 43)
LIGHT_BACKGROUND = (243, 243, 243)
DARK_TEXT = (240, 240, 240)
LIGHT_TEXT = (32, 32, 32)
DISABLED_TEXT = (130, 130, 130)
DARK_HOVER = (60, 60, 60)
LIGHT_HOVER = (222, 222, 222)
DARK_RULE = (80, 80, 80)
LIGHT_RULE = (200, 200, 200)

user32.SetCapture.restype = wintypes.HWND
user32.SetCapture.argtypes = [wintypes.HWND]
user32.ReleaseCapture.restype = wintypes.BOOL
user32.GetCapture.restype = wintypes.HWND
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.PostMessageW.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def popup_size(widths: Sequence[int], dpi: int = 96) -> Tuple[int, int]:
    """Return the popup size for the measured label widths."""
    pad = round(PADDING_AT_96DPI * dpi / 96)
    row = round(ROW_HEIGHT_AT_96DPI * dpi / 96)
    return max(widths, default=0) + 2 * pad, row * len(widths)


def max_popup_width(work: Bounds, dpi: int = 96) -> int:
    """Return the widest popup that still fits the work area."""
    margin = round(SCREEN_MARGIN_AT_96DPI * dpi / 96)
    return max(1, (work[2] - work[0]) - 2 * margin)


def _text_width(dc: int, text: str) -> int:
    size = wintypes.SIZE()
    gdi32.GetTextExtentPoint32W(dc, text, len(text), ctypes.byref(size))
    return size.cx


def _ellipsize(dc: int, text: str, limit: int) -> str:
    """Shorten a label to the width budget, marking the cut with an ellipsis."""
    if limit <= 0:
        return ""
    if _text_width(dc, text) <= limit:
        return text
    head = text
    while head and _text_width(dc, head + ELLIPSIS) > limit:
        head = head[:-1]
    return f"{head}{ELLIPSIS}" if head else ELLIPSIS


def popup_origin(
    cursor: Tuple[int, int], size: Tuple[int, int], work: Bounds
) -> Tuple[int, int]:
    """Place the popup at the cursor, flipped and clamped into the work area."""
    left, top, right, bottom = work
    x, y = cursor
    width, height = size
    if x + width > right:
        x -= width
    if y + height > bottom:
        y -= height
    return min(max(x, left), max(left, right - width)), min(
        max(y, top), max(top, bottom - height)
    )


def command_for(rows: Sequence[Row], index: Optional[int]) -> int:
    """Return the command id for a row, or zero for a separator or a miss."""
    if index is None or index < 0 or index >= len(rows):
        return 0
    label, value, disabled = rows[index]
    return 0 if disabled or not label else value


def row_at(point: Tuple[int, int], size: Tuple[int, int], count: int) -> Optional[int]:
    """Return the row under a client point, or None."""
    x, y = point
    width, height = size
    if count <= 0 or not (0 <= x < width and 0 <= y < height):
        return None
    return y * count // height


class MenuWindow:
    """The popup window itself."""

    def __init__(self) -> None:
        self.hwnd: Optional[int] = None
        self.rows: Sequence[Row] = ()
        self.labels: List[str] = []
        self.widths: List[int] = []
        self.hover = -1
        self.dark = True
        self.on_choose: Optional[Callable[[int], None]] = None
        self._generation = 0
        self._font: Optional[int] = None
        self._dpi = 96
        self._registered = False
        self._closing = False
        self._size = (0, 0)
        self._proc = WNDPROC(self._wndproc)

    def show(
        self,
        owner: Optional[int],
        rows: Sequence[Row],
        dark: bool,
        on_choose: Callable[[int], None],
    ) -> bool:
        """Place the popup at the cursor and take the mouse capture."""
        if not owner or not rows or not self._create(owner):
            return False
        self.rows = rows
        self.dark = dark
        self.on_choose = on_choose
        self.hover = -1
        self._generation += 1
        self._dpi = user32.GetDpiForWindow(owner) or 96
        self._set_font()
        work = self._work_area(owner)
        pad = round(PADDING_AT_96DPI * self._dpi / 96)
        limit = max(1, max_popup_width(work, self._dpi) - 2 * pad)
        self.labels, self.widths = self._measure(limit)
        self._size = popup_size(self.widths, self._dpi)
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        x, y = popup_origin((point.x, point.y), self._size, work)
        user32.SetWindowPos(
            self.hwnd,
            HWND_TOPMOST,
            x,
            y,
            self._size[0],
            self._size[1],
            SWP_SHOWWINDOW | SWP_NOACTIVATE,
        )
        user32.InvalidateRect(self.hwnd, None, True)
        user32.SetCapture(self.hwnd)
        return True

    def hide(self) -> None:
        """Drop the capture and take the popup off the screen."""
        if not self.hwnd:
            return
        self._closing = True
        try:
            if user32.GetCapture() == self.hwnd:
                user32.ReleaseCapture()
            user32.ShowWindow(self.hwnd, SW_HIDE)
        finally:
            self._closing = False
            self.rows = ()
            self.labels = []
            self.hover = -1
            self._delete_font()

    def visible(self) -> bool:
        """Return whether the popup is still on screen."""
        return bool(self.hwnd and user32.IsWindowVisible(self.hwnd))

    def close_if_pressed_outside(self) -> bool:
        """Close the popup when a mouse button goes down outside it."""
        if not self.hwnd or not self.rows:
            return False
        if not (
            user32.GetAsyncKeyState(VK_LBUTTON) & PRESSED
            or user32.GetAsyncKeyState(VK_RBUTTON) & PRESSED
        ):
            return False
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        box = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(box))
        if box.left <= point.x < box.right and box.top <= point.y < box.bottom:
            return False
        return self._request_close()

    def close_if_escape(self) -> bool:
        """Close the popup when Escape is down.

        The window never activates, so it cannot receive WM_KEYDOWN; the band
        tick polls the key instead.
        """
        if not self.hwnd or not self.rows:
            return False
        if not user32.GetAsyncKeyState(VK_ESCAPE) & PRESSED:
            return False
        return self._request_close()

    def _request_close(self) -> bool:
        """Ask the owning thread to hide the popup.

        GetCapture is per thread, so the band tick thread cannot release a
        capture held by the thread that created the window. Post the close
        into that thread's message loop and let its wndproc hide the window.
        """
        if not self.hwnd:
            return False
        return bool(user32.PostMessageW(self.hwnd, WM_CLOSE_POPUP, 0, self._generation))

    def raise_up(self) -> None:
        """Push the popup back to the top of the z-order."""
        if self.hwnd and self.rows:
            user32.SetWindowPos(
                self.hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOMOVE,
            )

    def _work_area(self, owner: int) -> Bounds:
        monitor = user32.MonitorFromWindow(owner, MONITOR_DEFAULTTONEAREST)
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return (0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        work = info.rcWork
        return (work.left, work.top, work.right, work.bottom)

    def _set_font(self) -> None:
        """Build the text font for the current DPI, releasing the old one."""
        self._delete_font()
        self._font = self._make_font()

    def _delete_font(self) -> None:
        if not self._font:
            return
        gdi32.DeleteObject(self._font)
        self._font = None

    def _make_font(self) -> int:
        return gdi32.CreateFontW(
            -round(TEXT_POINTS * self._dpi / 72),
            0,
            0,
            0,
            400,
            0,
            0,
            0,
            1,
            0,
            0,
            0,
            0,
            "Segoe UI",
        )

    def _measure(self, limit: int) -> Tuple[List[str], List[int]]:
        dc = gdi32.CreateCompatibleDC(None)
        old = gdi32.SelectObject(dc, self._font) if self._font else None
        labels: List[str] = []
        widths: List[int] = []
        try:
            for label, _, _ in self.rows:
                shown = _ellipsize(dc, label, limit) if label else ""
                labels.append(shown)
                widths.append(_text_width(dc, shown) if shown else 0)
        finally:
            if old:
                gdi32.SelectObject(dc, old)
            gdi32.DeleteDC(dc)
        return labels, widths

    def _create(self, owner: int) -> bool:
        if self.hwnd and user32.IsWindow(self.hwnd):
            return True
        self._register()
        self.hwnd = user32.CreateWindowExW(
            EX_STYLE,
            CLASS_NAME,
            CLASS_NAME,
            WS_POPUP | WS_CLIPSIBLINGS,
            0,
            0,
            0,
            0,
            owner,
            None,
            kernel32.GetModuleHandleW(None),
            None,
        )
        return bool(self.hwnd)

    def _register(self) -> None:
        if self._registered:
            return
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.lpszClassName = CLASS_NAME
        user32.RegisterClassW(ctypes.byref(wc))
        self._registered = True

    def _paint(self, hwnd: int) -> None:
        paint = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(paint))
        self._draw(hdc)
        user32.EndPaint(hwnd, ctypes.byref(paint))

    def _draw(self, hdc: int) -> None:
        background = DARK_BACKGROUND if self.dark else LIGHT_BACKGROUND
        text_colour = DARK_TEXT if self.dark else LIGHT_TEXT
        hover_colour = DARK_HOVER if self.dark else LIGHT_HOVER
        rule_colour = DARK_RULE if self.dark else LIGHT_RULE
        self._fill(hdc, (0, 0, self._size[0], self._size[1]), background)
        row_height = self._size[1] // max(len(self.rows), 1)
        pad = round(PADDING_AT_96DPI * self._dpi / 96)
        old = gdi32.SelectObject(hdc, self._font) if self._font else None
        gdi32.SetBkMode(hdc, TRANSPARENT)
        for index, (label, _, disabled) in enumerate(self.rows):
            top = index * row_height
            if not label:
                line = top + row_height // 2
                self._fill(hdc, (pad, line, self._size[0] - pad, line + 1), rule_colour)
                continue
            if index == self.hover and not disabled:
                self._fill(hdc, (0, top, self._size[0], top + row_height), hover_colour)
            gdi32.SetTextColor(
                hdc, _colorref(DISABLED_TEXT if disabled else text_colour)
            )
            shown = self.labels[index] if index < len(self.labels) else label
            box = wintypes.RECT(pad, top, self._size[0] - pad, top + row_height)
            user32.DrawTextW(
                hdc, shown, -1, ctypes.byref(box), DT_LEFT | DT_VCENTER | DT_SINGLELINE
            )
        if old:
            gdi32.SelectObject(hdc, old)

    def _fill(self, hdc: int, box: Bounds, colour: Tuple[int, int, int]) -> None:
        brush = gdi32.CreateSolidBrush(_colorref(colour))
        area = wintypes.RECT(*box)
        user32.FillRect(hdc, ctypes.byref(area), brush)
        gdi32.DeleteObject(brush)

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_CLOSE_POPUP:
            if lparam == self._generation:
                self.hide()
            return 0
        if msg == WM_KEYDOWN and wparam == VK_ESCAPE:
            self.hide()
            return 0
        if msg == WM_ERASEBKGND:
            return 1
        if msg == WM_PAINT:
            self._paint(hwnd)
            return 0
        if msg == WM_PRINTCLIENT:
            self._draw(wintypes.HDC(wparam))
            return 0
        if msg == WM_MOUSEMOVE:
            index = row_at(_client_point(lparam), self._size, len(self.rows))
            if index != self.hover:
                self.hover = index if index is not None else -1
                user32.InvalidateRect(hwnd, None, False)
            return 0
        if msg == WM_LBUTTONDOWN:
            if row_at(_client_point(lparam), self._size, len(self.rows)) is None:
                self.hide()
            return 0
        if msg == WM_RBUTTONDOWN:
            self.hide()
            return 0
        if msg == WM_LBUTTONUP:
            index = row_at(_client_point(lparam), self._size, len(self.rows))
            command = command_for(self.rows, index)
            choose = self.on_choose
            self.hide()
            if choose is not None:
                choose(command)
            return 0
        if msg == WM_CAPTURECHANGED:
            if not self._closing and self.rows:
                self.hide()
            return 0
        if msg == WM_DESTROY:
            self.hwnd = None
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _client_point(lparam: int) -> Tuple[int, int]:
    """Split a message lParam into client coordinates."""
    return ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short(
        (lparam >> 16) & 0xFFFF
    ).value
