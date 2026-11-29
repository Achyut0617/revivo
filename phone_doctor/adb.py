"""Find/download ADB and run shell commands on the phone."""
from __future__ import annotations

import shutil
import subprocess
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

PLATFORM_TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


@dataclass
class CmdResult:
    ok: bool
    out: str


def _run(args: list[str], timeout: int) -> CmdResult:
    try:
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return CmdResult(False, "timed out")
    except OSError as e:
        return CmdResult(False, str(e))
    return CmdResult(p.returncode == 0, ((p.stdout or "") + (p.stderr or "")).strip())


class Adb:
    def __init__(self, adb_path: str, serial: str | None = None):
        self.adb_path = adb_path
        self.serial = serial

    def shell(self, cmd: str, timeout: int = 60) -> CmdResult:
        args = [self.adb_path]
        if self.serial:
            args += ["-s", self.serial]
        return _run(args + ["shell", cmd], timeout)

    def devices(self) -> list[tuple[str, str]]:
        return parse_devices(_run([self.adb_path, "devices"], 30).out)


def parse_devices(text: str) -> list[tuple[str, str]]:
    result = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.startswith(("List of", "*")):
            result.append((parts[0], parts[1]))
    return result


def device_status(devices: list[tuple[str, str]]) -> tuple[str | None, str]:
    if not devices:
        return None, "No phone found. Connect USB and turn on USB debugging."
    if len(devices) > 1:
        return None, "More than one device found. Connect only one phone."
    serial, state = devices[0]
    if state == "device":
        return serial, f"Connected ({serial})"
    if state == "unauthorized":
        return None, "Unlock your phone and tap 'Allow USB debugging' on the prompt."
    if state == "offline":
        return None, "Phone is offline. Unplug and reconnect the USB cable."
    return None, f"Phone state '{state}'. Reconnect the USB cable."


def find_adb(base: Path) -> str | None:
    on_path = shutil.which("adb")
    if on_path:
        return on_path
    local = Path(base) / "tools" / "platform-tools" / "adb.exe"
    return str(local) if local.exists() else None


def download_platform_tools(base: Path) -> str:
    tools = Path(base) / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    zpath = tools / "platform-tools.zip"
    urllib.request.urlretrieve(PLATFORM_TOOLS_URL, zpath)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(tools)
    zpath.unlink()
    return str(tools / "platform-tools" / "adb.exe")
