"""Catalog-driven fixes (logged before applying) and full undo (reads v1 backups too)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .backup import BackupLog, mark_undone, pending_backups, write_entries

DEFAULT_ACTIONS = ("anim_half", "trim_caches", "fstrim", "recompile")
BLOCKED_HINT = "Turn on 'USB debugging (Security settings)' in Developer options, then try again."


@dataclass
class StepResult:
    name: str
    status: str  # ok | failed | blocked | skipped
    detail: str


def classify(res, success_marker: str | None = None) -> str:
    low = res.out.lower()
    if "securityexception" in low or "permission denial" in low:
        return "blocked"
    if res.ok and (success_marker is None or success_marker in res.out):
        return "ok"
    return "failed"


def _step(adb, name, cmd, marker=None, timeout=60, hint=BLOCKED_HINT) -> StepResult:
    try:
        res = adb.shell(cmd, timeout=timeout)
        status = classify(res, marker)
        detail = hint if status == "blocked" else (res.out[:200] or "done")
    except Exception as e:  # one failing step never stops the others
        status, detail = "failed", str(e)
    return StepResult(name, status, detail)


@dataclass
class FixPlan:
    remove: list[str]
    restrict: list[str]
    actions: list[str] = field(default_factory=lambda: list(DEFAULT_ACTIONS))


def plan_from_selection(sel, ticked: set[str] | None = None) -> FixPlan:
    """Only packages offered by the selection can be planned; anything else is ignored."""
    cands = sel.ticked + sel.unticked
    chosen = {c.package for c in sel.ticked} if ticked is None else set(ticked)
    remove = sorted(c.package for c in cands if c.package in chosen and c.action == "remove")
    restrict = sorted(c.package for c in cands if c.package in chosen and c.action == "restrict")
    return FixPlan(remove, restrict, list(DEFAULT_ACTIONS))


def run_fixes(adb, rb, plan: FixPlan, backup_dir: Path, blocked_hint: str = BLOCKED_HINT,
              progress=lambda msg: None) -> list[StepResult]:
    acts = rb.actions
    log = BackupLog(backup_dir)
    results: list[StepResult] = []

    def do(name, cmd, marker=None, timeout=60):
        progress(name + " ...")
        r = _step(adb, name, cmd, marker, timeout, blocked_hint)
        results.append(r)
        progress(f"  {r.status}")

    if "anim_half" in plan.actions:
        a = acts["anim_half"]
        for key in a["keys"]:
            try:
                res = adb.shell(f"settings get global {key}")
                err = ""
            except Exception as e:
                res, err = None, str(e)
            if res is None or not res.ok:
                results.append(StepResult(f"Animation {key}", "failed",
                                          f"Could not read current value: {res.out if res else err}"))
                continue
            old = res.out.strip()
            log.record("anim", key, None if old in ("", "null") else old)
            do(f"Animation {key} -> {a['value']}", a["command"].format(key=key, value=a["value"]),
               timeout=a["timeout"])

    rm, rs = acts["remove"], acts["restrict"]
    for pkg in plan.remove:
        log.record("uninstall", pkg, None)
        do(f"Remove {pkg}", rm["command"].format(pkg=pkg), rm.get("success"), rm["timeout"])
    for pkg in plan.restrict:
        log.record("appops", pkg, None)
        do(f"Restrict background {pkg}", rs["command"].format(pkg=pkg), rs.get("success"), rs["timeout"])

    for aid in plan.actions:
        a = acts.get(aid)
        if a is None or a["kind"] != "shell":
            continue
        do(a["title"], a["command"], a.get("success"), a["timeout"])
    return results


def fix_step_count(rb, plan: FixPlan) -> int:
    """How many steps run_fixes will run for `plan` (for a progress bar)."""
    acts = rb.actions
    n = len(acts["anim_half"]["keys"]) if "anim_half" in plan.actions else 0
    n += len(plan.remove) + len(plan.restrict)
    return n + sum(1 for a in plan.actions if acts.get(a, {}).get("kind") == "shell")


def undo_step_count(backup_dir: Path) -> int:
    """How many changes undo_all will try to put back."""
    n = 0
    for f in pending_backups(backup_dir):
        try:
            n += len(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            n += 1
    return n


def undo_all(adb, rb, backup_dir: Path, progress=lambda msg: None) -> list[StepResult]:
    acts = rb.actions
    files = pending_backups(backup_dir)
    if not files:
        return [StepResult("Undo", "skipped", "Nothing to undo.")]
    results: list[StepResult] = []
    for f in files:
        try:
            entries = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            results.append(StepResult(f"Read backup {f.name}", "failed", f"Unreadable backup: {e}"))
            continue
        failed = []
        for e in reversed(entries):
            kind, target, old = e["kind"], e["target"], e["old"]
            if kind == "uninstall":
                name, marker = f"Restore {target}", acts["remove"].get("undo_success")
                cmd = acts["remove"]["undo"].format(pkg=target)
            elif kind == "anim":
                name, marker = f"Animation {target} -> {old or 'default'}", None
                cmd = (acts["anim_half"]["undo"].format(key=target, old=old) if old
                       else f"settings delete global {target}")
            else:
                name, marker = f"Allow background {target}", None
                cmd = acts["restrict"]["undo"].format(pkg=target)
            progress(name + " ...")
            r = _step(adb, name, cmd, marker)
            results.append(r)
            if r.status != "ok":
                failed.append(e)
        if failed:  # keep what still needs restoring, so UNDO can be retried
            write_entries(f, list(reversed(failed)))
        else:
            mark_undone(f)
    return results
