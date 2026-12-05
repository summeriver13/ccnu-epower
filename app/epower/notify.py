"""System notification for a low balance, sent through the tray balloon API."""

from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes
from typing import Optional

from .win32 import WNDCLASSW, WNDPROC, kernel32, user32

logger = logging.getLogger("ccnu_epower.band")

shell32 = ctypes.WinDLL("shell32", use_last_error=True)

CLASS_NAME = "EpowerNotify"
TITLE = "电费余额不足"
CALLBACK_MESSAGE = 0x0400 + 1
ICON_ID = 1
ICON_INFORMATION = 32516
BALLOON_TIMEOUT_MS = 10_000
BALLOON_LIFETIME_SECONDS = 15.0
TIP = "ccnu-epower"
NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_MESSAGE = 0x1
NIF_ICON = 0x2
NIF_TIP = 0x4
NIF_INFO = 0x10
NIIF_WARNING = 0x2
WM_APP = 0x8000
WM_CLOSE_NOTIFIER = WM_APP + 2
WINDOW_WAIT_SECONDS = 5.0
ERROR_CLASS_ALREADY_EXISTS = 1410


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_byte * 8),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeout", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", wintypes.HICON),
    ]


user32.LoadIconW.restype = wintypes.HICON
user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.PostMessageW.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]


class _Notifier:
    """Owns the tray icon that carries the balloon.

    Windows drops balloons of icons marked hidden, so the icon is shown while
    the balloon lives and removed afterwards. A window receives the messages,
    so one thread must both create it and run its message pump.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hwnd: Optional[int] = None
        self._added = False
        self._ready = threading.Event()
        self._proc = WNDPROC(self._wndproc)

    def send(self, title: str, message: str) -> bool:
        """Show a notification. Returns False when Windows refuses it."""
        with self._lock:
            if not self._ensure():
                return False
            data = self._data()
            data.uFlags = NIF_INFO
            data.szInfo = message[:255]
            data.szInfoTitle = title
            data.dwInfoFlags = NIIF_WARNING
            data.uTimeout = BALLOON_TIMEOUT_MS
            if not shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(data)):
                logger.warning("NIM_MODIFY failed: error %s", ctypes.get_last_error())
                return False
            timer = threading.Timer(BALLOON_LIFETIME_SECONDS, self.remove)
            timer.daemon = True
            timer.start()
            return True

    def remove(self) -> None:
        """Drop the tray icon and stop the window's message pump."""
        with self._lock:
            hwnd = self._hwnd
            if hwnd is None:
                return
            if self._added:
                data = self._data()
                if not shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(data)):
                    logger.warning(
                        "NIM_DELETE failed: error %s", ctypes.get_last_error()
                    )
                self._added = False
            self._hwnd = None
            if not user32.PostMessageW(hwnd, WM_CLOSE_NOTIFIER, 0, 0):
                logger.warning("PostMessageW failed: error %s", ctypes.get_last_error())

    def _ensure(self) -> bool:
        if self._hwnd is None and not self._create_window():
            return False
        if self._added:
            return True
        data = self._data()
        data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        data.uCallbackMessage = CALLBACK_MESSAGE
        data.hIcon = user32.LoadIconW(None, ICON_INFORMATION)
        data.szTip = TIP
        if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(data)):
            logger.warning("NIM_ADD failed: error %s", ctypes.get_last_error())
            return False
        self._added = True
        return True

    def _create_window(self) -> bool:
        """Start the window thread and wait until it publishes its handle."""
        self._ready.clear()
        thread = threading.Thread(
            target=self._window_thread, name="epower-notify", daemon=True
        )
        thread.start()
        if not self._ready.wait(WINDOW_WAIT_SECONDS):
            logger.warning(
                "notification window did not open in %.0fs", WINDOW_WAIT_SECONDS
            )
            return False
        return self._hwnd is not None

    def _window_thread(self) -> None:
        try:
            if not self._register():
                logger.warning(
                    "RegisterClassW failed: error %s", ctypes.get_last_error()
                )
                return
            instance = kernel32.GetModuleHandleW(None)
            hwnd = user32.CreateWindowExW(
                0, CLASS_NAME, "", 0, 0, 0, 0, 0, None, None, instance, None
            )
            if not hwnd:
                logger.warning(
                    "CreateWindowExW failed: error %s", ctypes.get_last_error()
                )
                return
            self._hwnd = hwnd
        finally:
            self._ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
        if self._hwnd == hwnd:
            self._hwnd = None

    def _register(self) -> bool:
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.lpszClassName = CLASS_NAME
        if user32.RegisterClassW(ctypes.byref(wc)):
            return True
        return ctypes.get_last_error() == ERROR_CLASS_ALREADY_EXISTS

    def _data(self) -> NOTIFYICONDATAW:
        data = NOTIFYICONDATAW()
        data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        data.hWnd = self._hwnd
        data.uID = ICON_ID
        return data

    def _wndproc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_CLOSE_NOTIFIER:
            user32.DestroyWindow(hwnd)
            user32.PostQuitMessage(0)
            return 0
        if msg == CALLBACK_MESSAGE:
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


_notifier: Optional[_Notifier] = None


def send_low_balance(value: float) -> bool:
    """Notify that the balance dropped below the alert threshold."""
    global _notifier
    if _notifier is None:
        _notifier = _Notifier()
    message = f"余额剩 {value:.2f} 元，请及时充值。"
    return _notifier.send(TITLE, message)
