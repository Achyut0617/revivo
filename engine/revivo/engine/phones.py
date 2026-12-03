"""Which phone Revivo talks to: real connection status, choosing one of several, Wi-Fi debugging."""
from __future__ import annotations

import re
import threading
from typing import Callable

from .adb import Adb, CmdResult, _run

ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,252}:\d{1,5}")
PAIR_CODE = re.compile(r"\d{6}")

NO_PHONE = "No phone found. Connect USB and turn on USB debugging."
STATE_HELP = {
    "unauthorized": "Unlock your phone and tap 'Allow USB debugging' on the prompt.",
    "offline": "Phone is offline. Unplug and reconnect the USB cable.",
    "no permissions": "This computer can't open the phone yet (USB permissions). See the setup guide.",
}


def phone_status(devices: list[tuple[str, str]], chosen: str | None) -> tuple[str | None, str]:
    """(serial to use, message) for what `adb devices` shows and the phone the user picked."""
    if not devices:
        return None, NO_PHONE
    ready = [s for s, st in devices if st == "device"]
    if chosen in ready:
        return chosen, f"Connected ({chosen})"
    if len(ready) == 1:
        return ready[0], f"Connected ({ready[0]})"
    if len(ready) > 1:
        return None, f"{len(ready)} phones connected. Pick the one to work on."
    serial, state = devices[0]
    return None, STATE_HELP.get(state, f"Phone state '{state}'. Reconnect the USB cable.")


class Phones:
    """The engine's view of attached phones. `find()` returns the adb path (None = no ADB)."""

    def __init__(self, find: Callable[[], str | None]):
        self.find = find
        self.chosen: str | None = None
        self._lock = threading.Lock()

    def _list(self) -> tuple[str | None, list[tuple[str, str]]]:
        path = self.find()
        return path, (Adb(path).devices() if path else [])

    def status(self) -> dict:
        path = self.find()
        rows = Adb(path).devices_long() if path else []
        devs = [(r["serial"], r["state"]) for r in rows]
        with self._lock:
            serial, message = phone_status(devs, self.chosen)
        return {"serial": serial, "message": message, "devices": rows}

    def adb(self) -> Adb | None:
        path, devs = self._list()
        with self._lock:
            serial, _ = phone_status(devs, self.chosen)
        return Adb(path, serial) if path and serial else None

    def select(self, serial: str) -> bool:
        """Work on `serial` from now on; False if no ready phone has that serial."""
        _, devs = self._list()
        if (serial, "device") not in devs:
            return False
        with self._lock:
            self.chosen = serial
        return True

    def pair(self, address: str, code: str) -> CmdResult:
        """`adb pair` with the address and 6-digit code from Wireless debugging → Pair with code."""
        if not ADDRESS.fullmatch(address or "") or not PAIR_CODE.fullmatch(code or ""):
            return CmdResult(False, "Use the IP address:port and 6-digit code shown under 'Pair with pairing code'.")
        path = self.find()
        if not path:
            return CmdResult(False, "ADB is not installed yet.")
        r = _run([path, "pair", address, code], 30)
        return CmdResult(r.ok and "Successfully paired" in r.out, r.out or "No answer from adb pair.")

    def connect(self, address: str) -> CmdResult:
        """`adb connect` to the IP address:port shown on the Wireless debugging screen; picks that phone."""
        if not ADDRESS.fullmatch(address or ""):
            return CmdResult(False, "Use the IP address:port shown on the Wireless debugging screen.")
        path = self.find()
        if not path:
            return CmdResult(False, "ADB is not installed yet.")
        r = _run([path, "connect", address], 30)
        ok = "connected to" in r.out and "failed" not in r.out.lower()  # adb exits 0 even when it fails
        if ok:
            with self._lock:
                self.chosen = address
        return CmdResult(ok, r.out or "No answer from adb connect.")
