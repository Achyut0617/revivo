"""Exit the engine when the app that started it is gone.

The desktop app starts the engine with `--parent-pid <its pid>` and kills it on a normal exit. If the
app crashes or is killed from Task Manager, nothing would stop the engine; this watchdog does.
"""
from __future__ import annotations

import os
import sys
import threading
from typing import Callable


def pid_alive(pid: int) -> bool:
    """True while process `pid` exists (and has not exited)."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # access denied: it exists, we just can't open it
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _exit() -> None:
    os._exit(0)  # no cleanup to do: jobs are already logged to backups/ step by step


def watch_parent(pid: int, on_gone: Callable[[], None] = _exit, every: float = 2.0) -> threading.Thread:
    """Check `pid` every `every` seconds in a daemon thread; call `on_gone` once when it has gone."""
    stop = threading.Event()

    def run():
        while not stop.wait(every):
            if not pid_alive(pid):
                on_gone()
                return

    t = threading.Thread(target=run, name="revivo-parent-watchdog", daemon=True)
    t.stop = stop  # type: ignore[attr-defined]  # lets tests end the thread
    t.start()
    return t
