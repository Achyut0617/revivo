"""Human-readable report text and saving it to reports/."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

U = "unavailable"


def plural(n: int, word: str) -> str:
    """'1 app', '2 apps', '0 items'."""
    return f"{n} {word}{'' if n == 1 else 's'}"


def _gb(kb):
    return f"{kb / 1024 / 1024:.1f}" if kb is not None else U


def _v(x, suffix=""):
    return f"{x}{suffix}" if x is not None else U


def _brand_label(d: dict) -> str:
    m = (d.get("manufacturer") or "").strip()
    if not m:
        return d.get("brand_name") or "unknown"
    return m if m != m.lower() else m.title()


def device_lines(r: dict) -> list[str]:
    d = r.get("device")
    if not d:
        return []
    parts = [d.get("model") or "unknown model", _brand_label(d)]
    if d.get("skin") and d["skin"] != "unknown":
        parts.append(f"{d['skin']} {d.get('skin_version') or ''}".strip())
    if d.get("android"):
        parts.append(f"Android {d['android']}")
    lines = ["Phone: " + " · ".join(parts)]
    status = d.get("brand_status")
    if status == "community":
        lines.append("Brand support: community-tested")
    elif status == "unknown":
        lines.append("Brand support: unknown brand – generic lists only")
    lines += [f"Tip: {h}" for h in r.get("quirks") or []]
    return lines


def format_report(r: dict) -> str:
    lines = device_lines(r) + [f"Score: {r.get('score')}/100", ""]
    sp = r.get("storage_pct")
    warn = "  ⚠" if sp is not None and sp >= 85 else ""
    lines.append(f"Storage: {_gb(r.get('storage_used_kb'))} / {_gb(r.get('storage_total_kb'))} GB ({_v(sp, '%')}){warn}")
    lines.append(f"RAM free: {_gb(r.get('ram_avail_kb'))} / {_gb(r.get('ram_total_kb'))} GB")
    b = r.get("battery") or {}
    cap = r.get("battery_capacity_pct")
    cwarn = "  ⚠" if cap is not None and cap < 80 else ""
    lines.append(f"Battery: {_v(b.get('level'), '%')} · {_v(b.get('temp_c'), '°C')} · "
                 f"{b.get('health', 'unknown')} · capacity {_v(cap, '%')}{cwarn}")
    lines.append(f"Heat status: {_v(r.get('thermal_status'))}  (0 = normal, 2+ = phone is slowing down from heat)")
    anim = r.get("anim") or {}
    lines.append("Animations: " + (" / ".join(str(v) for v in anim.values()) if anim else U))
    bloat = r.get("bloat_present")
    if bloat is None:
        lines.append(f"Removable bloat: {U}")
        bloat = []
    else:
        lines.append(f"Removable bloat: {plural(len(bloat), 'app')}")
    lines += [f"  - {p}" for p in bloat]
    lines.append("Biggest apps:")
    top = r.get("top_apps") or []
    lines += [f"  {p} — {s // (1024 * 1024)} MB" for p, s in top] or [f"  {U}"]
    return "\n".join(lines)


_SEV = {"high": "!!", "medium": "! ", "low": "  "}


def format_advice(advice: dict, limit: int = 6) -> str:
    """Advice section for the CHECK report, from Advice.to_dict()."""
    lines = ["Advice (worked out on this computer):"]
    findings = advice.get("findings") or []
    if not findings:
        lines.append("  No problems found.")
        return "\n".join(lines)
    lines += [f" {_SEV.get(f['severity'], '  ')} {f['title']} — {f['evidence']}" for f in findings]
    sugg = (advice.get("suggestions") or [])[:limit]
    if sugg:
        lines.append("Best fixes first (FIX asks before changing anything):")
        lines += [f"  {i}. {s['why']}" for i, s in enumerate(sugg, 1)]
    lines += [f"  Tip: {h}" for h in advice.get("hints") or []]
    return "\n".join(lines)


def format_steps(results) -> str:
    lines = [f"[{r.status}] {r.name}" + (f"  → {r.detail}" if r.status != "ok" else "") for r in results]
    counts = {s: sum(r.status == s for r in results) for s in ("ok", "failed", "blocked", "skipped")}
    lines.append("")
    lines.append("Summary: " + ", ".join(f"{n} {s}" for s, n in counts.items() if n))
    return "\n".join(lines)


def save_report(text: str, reports_dir: Path, kind: str) -> Path:
    d = Path(reports_dir)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{datetime.now():%Y%m%d-%H%M%S}-{kind}.txt"
    p.write_text(text, encoding="utf-8")
    return p
