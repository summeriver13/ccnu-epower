"""Run-at-logon entry for the band."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "ccnu-epower-band"


def autostart_target() -> str:
    """Return the command line that starts the band at logon."""
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    executable = windowless if windowless.exists() else python
    return subprocess.list2cmdline([str(executable), "-m", "epower.taskbar"])


def install_autostart() -> str:
    """Write the Run key and return the command it stores."""
    import winreg

    command = autostart_target()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as key:
        winreg.SetValueEx(key, AUTOSTART_NAME, 0, winreg.REG_SZ, command)
    return command


def uninstall_autostart() -> bool:
    """Remove the Run key, reporting whether it existed."""
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, AUTOSTART_NAME)
    except FileNotFoundError:
        return False
    return True
