"""Which phone Revivo talks to: real connection status, choosing one of several, Wi-Fi debugging."""
from __future__ import annotations

import re
import threading
from typing import Callable

from .adb import Adb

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
        _, devs = self._list()
        with self._lock:
            serial, message = phone_status(devs, self.chosen)
        return {"serial": serial, "message": message,
                "devices": [{"serial": s, "state": st} for s, st in devs]}

    def adb(self) -> Adb | None:
        path, devs = self._list()
        with self._lock:
            serial, _ = phone_status(devs, self.chosen)
        return Adb(path, serial) if path and serial else None
