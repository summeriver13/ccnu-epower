"""Win32 bindings for the taskbar band."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import NamedTuple, Optional, Tuple

Color = Tuple[int, int, int]

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(
    LRESULT, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t
)

WS_POPUP = 0x80000000
WS_CLIPSIBLINGS = 0x04000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
EX_STYLE = WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
HWND_TOPMOST = -1
SWP_NOACTIVATE = 0x0010
WM_MOUSEACTIVATE = 0x0021
GW_HWNDPREV = 3
MA_NOACTIVATE = 3
WM_DESTROY = 0x0002
WM_PAINT = 0x000F
WM_ERASEBKGND = 0x0014
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_PRINTCLIENT = 0x0318
DT_CENTER = 0x0001
DT_VCENTER = 0x0004
DT_SINGLELINE = 0x0020
TRANSPARENT = 1
SWP_SHOWWINDOW = 0x0040
SWP_HIDEWINDOW = 0x0080
SW_HIDE = 0


FONT_POINTS = 9
BAND_HEIGHT_AT_96DPI = 22
BAND_PADDING_AT_96DPI = 10
BAND_GAP_AT_96DPI = 10
PROCESS_PER_MONITOR_DPI_AWARE = -4

user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    ctypes.c_void_p,
]
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    ctypes.c_size_t,
    ctypes.c_ssize_t,
]
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.SetWindowPos.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.BeginPaint.restype = wintypes.HDC
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.FillRect.restype = ctypes.c_int
user32.FillRect.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.HBRUSH]
user32.DrawTextW.restype = ctypes.c_int
user32.DrawTextW.argtypes = [
    wintypes.HDC,
    wintypes.LPCWSTR,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.UINT,
]
user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.GetMessageW.argtypes = [
    ctypes.c_void_p,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
]
user32.TranslateMessage.argtypes = [ctypes.c_void_p]
user32.DispatchMessageW.restype = LRESULT
user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetProcessDPIAware.restype = wintypes.BOOL
user32.GetDpiForWindow.restype = wintypes.UINT
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.CreateFontW.restype = wintypes.HFONT
gdi32.CreateFontW.argtypes = [
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPCWSTR,
]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL
gdi32.GetTextExtentPoint32W.argtypes = [
    wintypes.HDC,
    wintypes.LPCWSTR,
    ctypes.c_int,
    ctypes.c_void_p,
]
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
MONITOR_DEFAULTTONEAREST = 2
GA_ROOT = 2
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
FULLSCREEN_TOLERANCE = 2
SHELL_CLASSES = (
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "EpowerTaskbarBand",
    "EpowerBandMenu",
    "EpowerNotify",
)
MB_OK = 0x00000000
MB_ICONINFORMATION = 0x00000040
GWL_STYLE = -16
WS_CAPTION = 0x00C00000

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetAncestor.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetShellWindow.restype = wintypes.HWND
user32.GetDesktopWindow.restype = wintypes.HWND
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsZoomed.restype = wintypes.BOOL
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.ShowWindow.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.MessageBoxW.argtypes = [
    wintypes.HWND,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.UINT,
]
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
shell32.SHQueryUserNotificationState.restype = ctypes.c_long
shell32.SHQueryUserNotificationState.argtypes = [ctypes.c_void_p]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
dwmapi.DwmGetWindowAttribute.argtypes = [
    wintypes.HWND,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


def _colorref(rgb: Color) -> int:
    return rgb[0] | (rgb[1] << 8) | (rgb[2] << 16)


def enable_dpi_awareness() -> bool:
    """Match the taskbar geometry by turning off DPI virtualisation."""
    context = ctypes.c_void_p(PROCESS_PER_MONITOR_DPI_AWARE)
    if user32.SetProcessDpiAwarenessContext(context):
        return True
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        if shcore.SetProcessDpiAwareness(2) == 0:
            return True
    except OSError:
        pass
    return bool(user32.SetProcessDPIAware())


def taskbar_present() -> bool:
    """Return True while the Explorer taskbar window exists."""
    shell = user32.FindWindowW("Shell_TrayWnd", None)
    if not shell:
        return False
    return bool(user32.FindWindowExW(shell, None, "TrayNotifyWnd", None))


def message_box(text: str, title: str = "ccnu-epower") -> None:
    """Show an info box; the band runs without a console."""
    user32.MessageBoxW(None, text, title, MB_OK | MB_ICONINFORMATION)


def user_notification_state() -> int:
    """Return the shell's idea of what the user is doing, or 0 when unknown."""
    state = ctypes.c_int(0)
    if shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
        return 0
    return state.value


def _monitor_info(hwnd: int) -> Optional[MONITORINFO]:
    """Return the monitor info for a window, or None when unavailable."""
    monitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    return info


def monitor_rect(hwnd: int) -> Tuple[int, int, int, int]:
    """Return the full bounds of the monitor that holds the window."""
    info = _monitor_info(hwnd)
    if info is None:
        return (0, 0, 0, 0)
    box = info.rcMonitor
    return (box.left, box.top, box.right, box.bottom)


def _monitor_work_rect(hwnd: int) -> Tuple[int, int, int, int]:
    """Return the work area of the monitor that holds the window."""
    info = _monitor_info(hwnd)
    if info is None:
        return (0, 0, 0, 0)
    box = info.rcWork
    return (box.left, box.top, box.right, box.bottom)


class ForegroundCoverage(NamedTuple):
    """Where the foreground root sits relative to the band's monitor."""

    covers_monitor: bool
    on_monitor: bool


def foreground_coverage(anchor: Optional[int] = None) -> ForegroundCoverage:
    """Measure the foreground root against the monitor that holds anchor.

    The anchor is the band or taskbar window. When it is missing, the
    foreground window's own monitor is the reference.
    """
    root = _foreground_root()
    if not root:
        return ForegroundCoverage(False, False)
    reference = anchor or root
    monitor = monitor_rect(reference)
    if monitor == (0, 0, 0, 0):
        return ForegroundCoverage(False, False)
    on_monitor = monitor_rect(root) == monitor
    bounds = _dwm_window_rect(root) or _window_rect(root)
    covers = _covers_monitor(root, bounds, monitor, reference)
    return ForegroundCoverage(covers, on_monitor)


def _foreground_root() -> Optional[int]:
    """Return the visible, uncloaked root of the foreground window."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    shell = user32.GetShellWindow()
    desktop = user32.GetDesktopWindow()
    if hwnd in (shell, desktop):
        return None
    root = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
    if root in (shell, desktop):
        return None
    if not user32.IsWindowVisible(root) or user32.IsIconic(root):
        return None
    if _class_name(root) in SHELL_CLASSES:
        return None
    if _is_cloaked(root):
        return None
    return root


def _class_name(hwnd: int) -> str:
    """Return the window class name."""
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, name, len(name))
    return name.value


def _is_cloaked(hwnd: int) -> bool:
    """Return True when DWM cloaks the window, as for suspended UWP apps."""
    cloaked = wintypes.DWORD()
    result = dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    return result == 0 and bool(cloaked.value)


def _dwm_window_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    """Return the visible frame bounds DWM uses, or None when unavailable."""
    box = wintypes.RECT()
    result = dwmapi.DwmGetWindowAttribute(
        hwnd,
        DWMWA_EXTENDED_FRAME_BOUNDS,
        ctypes.byref(box),
        ctypes.sizeof(box),
    )
    if result != 0 or box.right <= box.left or box.bottom <= box.top:
        return None
    return (box.left, box.top, box.right, box.bottom)


def _covers_monitor(
    hwnd: int,
    bounds: Tuple[int, int, int, int],
    monitor: Tuple[int, int, int, int],
    reference: int,
) -> bool:
    """Return True when bounds fill monitor, guarding a plain maximized window."""
    if _is_plain_maximized(hwnd, monitor, reference):
        return False
    left, top, right, bottom = bounds
    mleft, mtop, mright, mbottom = monitor
    return (
        left <= mleft + FULLSCREEN_TOLERANCE
        and top <= mtop + FULLSCREEN_TOLERANCE
        and right >= mright - FULLSCREEN_TOLERANCE
        and bottom >= mbottom - FULLSCREEN_TOLERANCE
        and right > left
        and bottom > top
    )


def _is_plain_maximized(
    hwnd: int,
    monitor: Tuple[int, int, int, int],
    reference: int,
) -> bool:
    """Return True for a maximized captioned window when the taskbar hides.

    With auto-hide the work area equals the monitor, so a maximized window
    looks exactly like a fullscreen one. QUNS_BUSY still covers real fullscreen
    apps on the same monitor; this guard only protects the geometry fallback.
    """
    if not user32.IsZoomed(hwnd):
        return False
    if not user32.GetWindowLongW(hwnd, GWL_STYLE) & WS_CAPTION:
        return False
    return _monitor_work_rect(reference) == monitor


def _window_rect(hwnd: int) -> Tuple[int, int, int, int]:
    box = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(box))
    return (box.left, box.top, box.right, box.bottom)


user32.GetCursorPos.argtypes = [ctypes.c_void_p]


def is_above(window: Optional[int], other: int) -> bool:
    """Return True when window sits above other in the z-order."""
    if not window:
        return True
    current = user32.GetWindow(other, GW_HWNDPREV)
    while current:
        if current == window:
            return True
        current = user32.GetWindow(current, GW_HWNDPREV)
    return False
