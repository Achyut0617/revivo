"""Find/download ADB and run shell commands on the phone."""
from __future__ import annotations

import shutil
import subprocess
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

_PT_BASE = "https://dl.google.com/android/repository/platform-tools-latest-{}.zip"
PLATFORM_TOOLS_URL = _PT_BASE.format("windows")  # kept for older callers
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

    def devices_long(self) -> list[dict]:
        """`adb devices -l`: [{serial, state, model}] (model is None when adb doesn't say)."""
        return parse_devices_long(_run([self.adb_path, "devices", "-l"], 30).out)


def parse_devices_long(text: str) -> list[dict]:
    """Rows of `adb devices -l`, e.g. 'FAKE11T5G  device usb:1-1 product:x model:21091116AI device:y'."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2 or line.startswith(("List of", "*")):
            continue
        extra = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
        model = extra.get("model")
        out.append({"serial": parts[0], "state": parts[1], "model": model.replace("_", " ") if model else None})
    return out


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


def platform_tools_url(platform: str = sys.platform) -> str:
    """Google's official platform-tools zip for this OS (windows, darwin or linux)."""
    if platform == "win32":
        return _PT_BASE.format("windows")
    return _PT_BASE.format("darwin" if platform == "darwin" else "linux")


def adb_name(platform: str = sys.platform) -> str:
    return "adb.exe" if platform == "win32" else "adb"


def local_adb(base: Path, platform: str = sys.platform) -> Path:
    """Where Revivo keeps its own copy of ADB: <base>/tools/platform-tools/adb(.exe)."""
    return Path(base) / "tools" / "platform-tools" / adb_name(platform)


def find_adb(base: Path) -> str | None:
    on_path = shutil.which("adb")
    if on_path:
        return on_path
    local = local_adb(base)
    return str(local) if local.exists() else None


def progress_logger(log, step: int = 25):
    """A urlretrieve reporthook that logs "Downloaded 25%", "50%"... once per step."""
    seen = {"next": step}

    def hook(blocks: int, block_size: int, total: int) -> None:
        if total <= 0:
            return
        pct = min(100, blocks * block_size * 100 // total)
        while pct >= seen["next"] and seen["next"] <= 100:
            log(f"Downloaded {seen['next']}% of {total / 1048576:.1f} MB")
            seen["next"] += step

    return hook


def download_platform_tools(base: Path, url: str | None = None, fetch=urllib.request.urlretrieve,
                            log=None) -> str:
    """Download and unzip Google's platform-tools into <base>/tools; returns the adb path.
    `log` (optional) gets progress lines while downloading."""
    tools = Path(base) / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    zpath = tools / "platform-tools.zip"
    if log is None:
        fetch(url or platform_tools_url(), zpath)
    else:
        fetch(url or platform_tools_url(), zpath, progress_logger(log))
        log("Unpacking...")
    try:
        with zipfile.ZipFile(zpath) as z:
            root = tools.resolve()
            for name in z.namelist():  # refuse entries that would land outside tools/
                if not (tools / name).resolve().is_relative_to(root):
                    raise RuntimeError(f"Unsafe path in platform-tools zip: {name}")
            z.extractall(tools)
    finally:
        zpath.unlink(missing_ok=True)
    adb = local_adb(base)
    if not adb.exists():
        raise RuntimeError("platform-tools downloaded, but adb was not inside it")
    if sys.platform != "win32":  # zipfile drops the executable bit
        for f in adb.parent.iterdir():
            if f.is_file():
                f.chmod(f.stat().st_mode | 0o111)
    return str(adb)
