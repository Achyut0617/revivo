"""Learning loop helpers shared by the GUI: settle after CHECK, remember after FIX, feedback."""
from __future__ import annotations

from .learn import record_feedback, record_outcome, set_pending
from .store import ProfileStore, device_key


def key_for(report: dict) -> str:
    d = report.get("device") or {}
    return device_key(d.get("brand_id", ""), d.get("model", ""))


def settle(store: ProfileStore, report: dict) -> dict:
    """Load this phone's profile, learn from any pending FIX, save, and return the profile."""
    k = key_for(report)
    prof = store.load(k)
    if record_outcome(prof, report) is not None:
        store.save(k, prof)
    return prof


def remember_fix(store: ProfileStore, before_report: dict | None, plan, results) -> bool:
    """After FIX: if anything worked, the next CHECK will measure whether it helped."""
    if not before_report or not any(r.status == "ok" for r in results):
        return False
    applied = list(plan.actions) + (["remove"] if plan.remove else []) + (["restrict"] if plan.restrict else [])
    k = key_for(before_report)
    prof = store.load(k)
    set_pending(prof, before_report, applied)
    store.save(k, prof)
    return True


def give_feedback(store: ProfileStore, report: dict, action: str, accepted: bool) -> None:
    """👍 / 👎 on a suggestion: this phone's advisor ranks that action higher or lower next time."""
    k = key_for(report)
    prof = store.load(k)
    record_feedback(prof, action, accepted)
    store.save(k, prof)
