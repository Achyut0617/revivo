"""Per-phone learning profile on disk: <base>/.revivo/ai/<brand>-<model>.json.

No serial numbers, nothing leaves the machine. A missing or corrupt file means a fresh profile.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

VERSION = 1
MAX_HISTORY = 50


def device_key(brand_id: str, model: str) -> str:
    raw = f"{brand_id or 'unknown'}-{model or 'unknown'}".lower()
    key = re.sub(r"[^a-z0-9_-]+", "_", raw).strip("_")
    return key[:80] or "unknown"


def fresh() -> dict:
    return {"version": VERSION, "actions": {}, "pending": None, "history": []}


def _valid(d) -> bool:
    if not isinstance(d, dict) or d.get("version") != VERSION:
        return False
    if not isinstance(d.get("actions"), dict) or not isinstance(d.get("history"), list):
        return False
    for v in d["actions"].values():
        if not isinstance(v, dict):
            return False
        for k in ("alpha", "beta"):
            if not isinstance(v.get(k), (int, float)) or v[k] < 0:
                return False
    return d.get("pending") is None or isinstance(d["pending"], dict)


class ProfileStore:
    def __init__(self, base_dir: Path):
        self.dir = Path(base_dir) / ".revivo" / "ai"

    def path(self, key: str) -> Path:
        safe = re.sub(r"[^a-z0-9_-]+", "_", key.lower()).strip("_")[:80] or "unknown"
        return self.dir / f"{safe}.json"

    def load(self, key: str) -> dict:
        try:
            d = json.loads(self.path(key).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return fresh()
        return d if _valid(d) else fresh()

    def save(self, key: str, profile: dict) -> Path:
        profile["history"] = profile.get("history", [])[-MAX_HISTORY:]
        self.dir.mkdir(parents=True, exist_ok=True)
        p = self.path(key)
        fd, tmp = tempfile.mkstemp(dir=self.dir, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(profile, fh, indent=1)
        os.replace(tmp, p)  # atomic: a crash never leaves half a file
        return p
