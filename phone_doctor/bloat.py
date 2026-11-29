"""Curated HyperOS bloat list with a hard 'never touch' guard."""
from __future__ import annotations

import json
import sys
from pathlib import Path

PROTECTED = frozenset({
    "com.android.phone", "com.android.mms", "com.google.android.apps.messaging", "com.android.camera",
    "com.android.settings", "com.miui.securitycenter", "com.miui.securitycore", "com.android.vending",
    "com.miui.home", "com.google.android.gms", "com.android.updater", "com.miui.packageinstaller",
    "com.google.android.packageinstaller", "com.google.android.inputmethod.latin", "com.android.systemui",
    "com.android.contacts", "com.google.android.dialer", "com.xiaomi.joyose", "android",
    "com.android.server.telecom", "com.google.android.contacts",
})
PROTECTED_PREFIXES = ("com.android.providers.",)
ACTIONS = ("remove", "restrict")


def is_protected(pkg: str) -> bool:
    return pkg in PROTECTED or pkg.startswith(PROTECTED_PREFIXES)


def default_path() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "phone_doctor" / "bloat_hyperos.json"


def load_bloat(path: Path | None = None) -> list[dict]:
    entries = json.loads(Path(path or default_path()).read_text(encoding="utf-8"))
    for e in entries:
        if is_protected(e["package"]):
            raise ValueError(f"Protected package in bloat list: {e['package']}")
        if e.get("action") not in ACTIONS:
            raise ValueError(f"Invalid action for {e['package']}: {e.get('action')}")
    return entries
