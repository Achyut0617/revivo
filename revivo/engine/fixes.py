"""One-click fixes (logged before applying) and full undo."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .backup import BackupLog, mark_undone, pending_backups, write_entries
from .checks import ANIM_KEYS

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


def _step(adb, name, cmd, marker=None, timeout=60) -> StepResult:
    try:
        res = adb.shell(cmd, timeout=timeout)
        status = classify(res, marker)
        detail = BLOCKED_HINT if status == "blocked" else (res.out[:200] or "done")
    except Exception as e:  # one failing step never stops the others
        status, detail = "failed", str(e)
    return StepResult(name, status, detail)


def run_fixes(adb, bloat: list[dict], installed: list[str], backup_dir: Path,
              progress=lambda msg: None) -> list[StepResult]:
    log = BackupLog(backup_dir)
    have = set(installed)
    results: list[StepResult] = []

    def do(name, cmd, marker=None, timeout=60):
        progress(name + " ...")
        r = _step(adb, name, cmd, marker, timeout)
        results.append(r)
        progress(f"  {r.status}")

    for key in ANIM_KEYS:
        try:
            res = adb.shell(f"settings get global {key}")
        except Exception as e:
            res = None
            err = str(e)
        if res is None or not res.ok:
            results.append(StepResult(f"Animation {key}", "failed",
                                      f"Could not read current value: {res.out if res else err}"))
            continue
        old = res.out.strip()
        log.record("anim", key, None if old in ("", "null") else old)
        do(f"Animation {key} -> 0.5", f"settings put global {key} 0.5")

    for e in bloat:
        pkg = e["package"]
        if pkg not in have:
            continue
        if e["action"] == "remove":
            log.record("uninstall", pkg, None)
            do(f"Remove {pkg}", f"pm uninstall -k --user 0 {pkg}", "Success")
        else:
            log.record("appops", pkg, None)
            do(f"Restrict background {pkg}", f"cmd appops set {pkg} RUN_ANY_IN_BACKGROUND ignore")

    do("Clear app caches", "pm trim-caches 999G")
    do("Storage trim (fstrim)", "sm fstrim", timeout=300)
    do("Recompile apps (takes 10-20 min)", "cmd package compile -m speed-profile -a", timeout=1800)
    return results


def undo_all(adb, backup_dir: Path, progress=lambda msg: None) -> list[StepResult]:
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
                name, cmd, marker = f"Restore {target}", f"cmd package install-existing {target}", "installed"
            elif kind == "anim":
                name, marker = f"Animation {target} -> {old or 'default'}", None
                cmd = f"settings put global {target} {old}" if old else f"settings delete global {target}"
            else:
                name, cmd, marker = f"Allow background {target}", f"cmd appops set {target} RUN_ANY_IN_BACKGROUND allow", None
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
