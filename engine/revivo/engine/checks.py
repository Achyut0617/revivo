"""Read phone health over ADB and turn it into a report + score."""
from __future__ import annotations

import json
import re

ANIM_KEYS = ("window_animation_scale", "transition_animation_scale", "animator_duration_scale")
_HEALTH = {2: "good", 3: "overheat", 4: "dead", 5: "over voltage", 7: "cold"}
_BATT = "/sys/class/power_supply/battery/"


def _int(s):
    try:
        return int(str(s).strip())
    except (TypeError, ValueError):
        return None


def parse_df(text: str):
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 6 and (parts[-1] == "/data" or parts[-1].startswith("/data/")):
            total, used = _int(parts[1]), _int(parts[2])
            if total and used is not None:
                return used, total
    return None


def parse_meminfo(text: str):
    vals = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", text, re.M))
    if "MemTotal" in vals and "MemAvailable" in vals:
        return int(vals["MemTotal"]), int(vals["MemAvailable"])
    return None


def parse_battery(text: str) -> dict:
    vals = dict(re.findall(r"^\s*(level|health|temperature):\s*(-?\d+)", text, re.M))
    level, health, temp = _int(vals.get("level")), _int(vals.get("health")), _int(vals.get("temperature"))
    return {"level": level,
            "temp_c": temp / 10 if temp is not None else None,
            "health": _HEALTH.get(health, "unknown")}


def battery_capacity_pct(full: str, design: str):
    f, d = _int(full), _int(design)
    if f is None or not d:
        return None
    return round(f / d * 100)


def parse_thermal(text: str):
    m = re.search(r"Thermal Status:\s*(\d+)", text)
    return int(m.group(1)) if m else None


def parse_anim(value: str) -> float:
    try:
        return float(value.strip())
    except (AttributeError, ValueError):
        return 1.0


def parse_diskstats(text: str) -> list[tuple[str, int]]:
    names = re.search(r"^Package Names:\s*(\[.*\])", text, re.M)
    sizes = re.search(r"^App Sizes:\s*(\[.*\])", text, re.M)
    if not names or not sizes:
        return []
    try:
        pairs = list(zip(json.loads(names.group(1)), json.loads(sizes.group(1))))
    except ValueError:
        return []
    return sorted(pairs, key=lambda p: p[1], reverse=True)[:10]


def compute_score(r: dict) -> int:
    score = 100
    sp = r.get("storage_pct")
    if sp is not None:
        score -= 40 if sp > 90 else 25 if sp > 85 else 10 if sp > 75 else 0
    cap = r.get("battery_capacity_pct")
    if cap is not None and cap < 80:
        score -= 15
    th = r.get("thermal_status")
    if th is not None and th >= 2:
        score -= 10
    score -= min(20, len(r.get("bloat_present") or []))
    tot, av = r.get("ram_total_kb"), r.get("ram_avail_kb")
    if tot and av is not None and av / tot < 0.15:
        score -= 10
    return max(0, min(100, score))


def run_checks(adb, rb) -> dict:
    from .detect import detect
    from .selection import select_packages

    probe = adb.shell("echo ok")
    if not probe.ok or probe.out.strip() != "ok":
        raise RuntimeError(f"Phone not connected or not ready: {probe.out}")
    sh = lambda c: adb.shell(c).out
    df = parse_df(sh("df -k /data"))
    mem = parse_meminfo(sh("cat /proc/meminfo"))
    full, design = adb.shell(f"cat {_BATT}charge_full"), adb.shell(f"cat {_BATT}charge_full_design")
    pm = adb.shell("pm list packages --user 0")
    installed = [l.split(":", 1)[1].strip() for l in pm.out.splitlines()
                 if l.startswith("package:")] if pm.ok else []
    device = detect(adb, rb)
    brand = rb.brands.get(device.brand_id)
    sel = select_packages(rb, device, installed) if pm.ok else None
    r = {
        "device": device.to_dict() | {
            "brand_name": brand.display_name if brand else "unknown",
            "brand_status": brand.status if brand else "unknown"},
        "selection": {"ticked": len(sel.ticked), "unticked": len(sel.unticked)} if sel else None,
        "quirks": [q["hint"] for q in brand.quirks] if brand else [],
        "storage_used_kb": df[0] if df else None,
        "storage_total_kb": df[1] if df else None,
        "storage_pct": round(df[0] / df[1] * 100) if df else None,
        "ram_total_kb": mem[0] if mem else None,
        "ram_avail_kb": mem[1] if mem else None,
        "battery": parse_battery(sh("dumpsys battery")),
        "battery_capacity_pct": battery_capacity_pct(full.out, design.out) if full.ok and design.ok else None,
        "thermal_status": parse_thermal(sh("dumpsys thermalservice")),
        "anim": {k: parse_anim(sh(f"settings get global {k}")) for k in ANIM_KEYS},
        "installed": installed,
        "bloat_present": [c.package for c in sel.ticked] if sel else None,
        "top_apps": parse_diskstats(sh("dumpsys diskstats")),
    }
    r["score"] = compute_score(r)
    return r
