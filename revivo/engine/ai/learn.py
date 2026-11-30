"""Beta-belief learning per action, from measured before/after outcomes and user feedback."""
from __future__ import annotations

from datetime import datetime

PRIOR_STRENGTH = 2.0
REJECT_WEIGHT = 0.5
ACCEPT_WEIGHT = 0.25

# Which measured metric shows an action worked. Anything else counts on the score going up.
TARGETS = {
    "remove": ("storage_pct", "ram_free_pct", "bloat"),
    "restrict": ("ram_free_pct", "thermal_status"),
    "trim_caches": ("storage_pct",),
    "fstrim": ("storage_pct",),
    "anim_half": ("anim_max",),
    "recompile": ("ram_free_pct",),
}


def benefit(profile: dict, action: str, prior: float) -> tuple[float, bool]:
    """(estimated benefit 0-1, whether this phone has any evidence for it)."""
    b = (profile.get("actions") or {}).get(action)
    if not b or (b["alpha"] + b["beta"]) == 0:
        return prior, False
    a, n = b["alpha"], b["alpha"] + b["beta"]
    return (a + PRIOR_STRENGTH * prior) / (n + PRIOR_STRENGTH), True


def summarize(report: dict) -> dict:
    """The few numbers learning compares; safe on partial reports."""
    tot, av = report.get("ram_total_kb"), report.get("ram_avail_kb")
    anim = [v for v in (report.get("anim") or {}).values() if isinstance(v, (int, float))]
    return {
        "score": report.get("score"),
        "storage_pct": report.get("storage_pct"),
        "ram_free_pct": round(av / tot * 100) if tot and av is not None else None,
        "thermal_status": report.get("thermal_status"),
        "anim_max": max(anim) if anim else None,
        "bloat": len(report.get("bloat_present") or []),
    }


def _improved(metric: str, before: dict, after: dict) -> bool:
    b, a = before.get(metric), after.get(metric)
    if b is None or a is None:
        return False
    if metric == "storage_pct":
        return a <= b - 1
    if metric == "ram_free_pct":
        return a >= b + 1
    return a < b  # anim_max, thermal_status, bloat


def judge(action: str, before: dict, after: dict) -> bool:
    if any(_improved(m, before, after) for m in TARGETS.get(action, ())):
        return True
    bs, as_ = before.get("score"), after.get("score")
    return bs is not None and as_ is not None and as_ > bs


def _bump(profile: dict, action: str, key: str, w: float) -> None:
    b = profile.setdefault("actions", {}).setdefault(action, {"alpha": 0.0, "beta": 0.0})
    b[key] = round(b[key] + w, 4)


def set_pending(profile: dict, before_report: dict, actions: list[str]) -> None:
    profile["pending"] = {"before": summarize(before_report), "actions": sorted(set(actions)),
                          "at": datetime.now().isoformat(timespec="seconds")}


def record_outcome(profile: dict, after_report: dict) -> dict | None:
    """Settle a pending FIX with the CHECK that followed it. Returns the outcome, or None."""
    pend = profile.get("pending")
    if not pend:
        return None
    after = summarize(after_report)
    results = {a: judge(a, pend["before"], after) for a in pend["actions"]}
    for a, ok in results.items():
        _bump(profile, a, "alpha" if ok else "beta", 1.0)
    outcome = {"at": datetime.now().isoformat(timespec="seconds"), "before": pend["before"],
               "after": after, "results": results}
    profile.setdefault("history", []).append(outcome)
    profile["pending"] = None
    return outcome


def record_feedback(profile: dict, action: str, accepted: bool) -> None:
    if accepted:
        _bump(profile, action, "alpha", ACCEPT_WEIGHT)
    else:
        _bump(profile, action, "beta", REJECT_WEIGHT)
