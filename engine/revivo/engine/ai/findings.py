"""Turn a CHECK report into named problems with severity and evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from ..report import plural

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
HUGE_APP_BYTES = 2 * 1024 ** 3


@dataclass
class Finding:
    id: str
    severity: str  # high | medium | low
    title: str
    evidence: str
    fixable: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


def _storage(r: dict):
    sp = r.get("storage_pct")
    if sp is None or sp < 75:
        return None
    sev = "high" if sp >= 90 else "medium" if sp >= 85 else "low"
    return Finding("storage_full", sev, "Storage is nearly full", f"{sp}% of storage used")


def _battery_worn(r: dict):
    cap = r.get("battery_capacity_pct")
    if cap is None or cap >= 80:
        return None
    sev = "high" if cap < 60 else "medium"
    return Finding("battery_worn", sev, "Battery is worn",
                   f"battery holds {cap}% of its original charge", fixable=False)


def _battery_hot(r: dict):
    t = (r.get("battery") or {}).get("temp_c")
    if t is None or t < 42:
        return None
    return Finding("battery_hot", "medium", "Battery is hot", f"battery at {t}°C")


def _thermal(r: dict):
    th = r.get("thermal_status")
    if th is None or th < 2:
        return None
    return Finding("overheating", "high" if th >= 3 else "medium", "Phone is slowing down from heat",
                   f"thermal status {th}")


def _low_ram(r: dict):
    tot, av = r.get("ram_total_kb"), r.get("ram_avail_kb")
    if not tot or av is None:
        return None
    free = av / tot
    if free >= 0.15:
        return None
    return Finding("low_ram", "high" if free < 0.10 else "medium", "Free memory is low",
                   f"{round(free * 100)}% of RAM free")


def _animations(r: dict):
    anim = r.get("anim") or {}
    slow = [v for v in anim.values() if v is not None and v > 0.5]
    if not slow:
        return None
    return Finding("slow_animations", "low", "Animations are slower than needed",
                   f"animation scale {max(slow)}x")


def _bloat(r: dict):
    bloat = r.get("bloat_present") or []
    if not bloat:
        return None
    sev = "medium" if len(bloat) >= 10 else "low"
    return Finding("bloat", sev, "Removable bloat is installed", f"{plural(len(bloat), 'app')} can be removed safely")


def _huge_app(r: dict):
    top = r.get("top_apps") or []
    if not top:
        return None
    pkg, size = max(top, key=lambda p: p[1])
    if size < HUGE_APP_BYTES:
        return None
    return Finding("huge_app", "low", "One app uses a lot of space",
                   f"{pkg} uses {size / 1024 ** 3:.1f} GB", fixable=False)


DETECTORS = (_storage, _battery_worn, _battery_hot, _thermal, _low_ram, _animations, _bloat, _huge_app)


def find_problems(report: dict) -> list[Finding]:
    """Every detector is independent; a missing value just means that problem can't be judged."""
    out = []
    for det in DETECTORS:
        try:
            f = det(report)
        except (TypeError, ValueError, ZeroDivisionError):
            f = None
        if f:
            out.append(f)
    return sorted(out, key=lambda f: SEVERITY_ORDER[f.severity])
