import json
from phone_doctor.adb import CmdResult
from phone_doctor.backup import BackupLog, pending_backups
from phone_doctor.fixes import run_fixes, undo_all, StepResult, BLOCKED_HINT
from tests.fake_adb import FakeAdb

BLOAT = [{"package": "com.miui.msa.global", "action": "remove", "reason": "ads"},
         {"package": "com.miui.cleaner", "action": "restrict", "reason": "bg"}]


def test_fix_logs_before_uninstall(tmp_path):
    fake = FakeAdb({"settings get": "null", "pm uninstall": "Success", "": "ok"})
    run_fixes(fake, BLOAT, ["com.miui.msa.global", "com.miui.cleaner"], tmp_path)
    data = json.loads(pending_backups(tmp_path)[0].read_text())
    assert {"kind": "uninstall", "target": "com.miui.msa.global", "old": None} in data
    assert {"kind": "appops", "target": "com.miui.cleaner", "old": None} in data
    assert "pm uninstall -k --user 0 com.miui.msa.global" in fake.calls


def test_blocked_step_continues(tmp_path):
    fake = FakeAdb({"settings get": "1.0",
                    "settings put": CmdResult(False, "java.lang.SecurityException: Permission denial"),
                    "": "Success"})
    results = run_fixes(fake, BLOAT, ["com.miui.msa.global"], tmp_path)
    anim = [r for r in results if r.name.startswith("Animation")]
    assert anim and all(r.status == "blocked" and r.detail == BLOCKED_HINT for r in anim)
    assert any(r.name.startswith("Remove") and r.status == "ok" for r in results)


def test_not_installed_is_skipped(tmp_path):
    fake = FakeAdb({"": "Success"})
    run_fixes(fake, BLOAT, [], tmp_path)
    assert not any(c.startswith("pm uninstall") for c in fake.calls)


def test_uninstall_failure_reported(tmp_path):
    fake = FakeAdb({"pm uninstall": CmdResult(True, "Failure [not installed for 0]"), "": "Success"})
    results = run_fixes(fake, BLOAT, ["com.miui.msa.global"], tmp_path)
    assert [r for r in results if r.name.startswith("Remove")][0].status == "failed"


def test_fix_twice_undo_restores_original(tmp_path):
    fake = FakeAdb({"settings get": "1.0", "": "Success"})
    run_fixes(fake, BLOAT, [], tmp_path)
    fake.responses["settings get"] = "0.5"
    run_fixes(fake, BLOAT, [], tmp_path)
    fake.calls.clear()
    undo_all(fake, tmp_path)
    last_put = [c for c in fake.calls if c.startswith("settings put global window_animation_scale")][-1]
    assert last_put.endswith(" 1.0")
    assert pending_backups(tmp_path) == []


def test_undo_null_deletes_setting(tmp_path):
    BackupLog(tmp_path).record("anim", "window_animation_scale", None)
    fake = FakeAdb({"": ""})
    undo_all(fake, tmp_path)
    assert "settings delete global window_animation_scale" in fake.calls


def test_undo_nothing(tmp_path):
    assert undo_all(FakeAdb({}), tmp_path) == [StepResult("Undo", "skipped", "Nothing to undo.")]


def test_undo_restores_package(tmp_path):
    BackupLog(tmp_path).record("uninstall", "com.miui.msa.global", None)
    fake = FakeAdb({"cmd package install-existing": "Package com.miui.msa.global installed for user: 0"})
    res = undo_all(fake, tmp_path)
    assert res[0].status == "ok"
