import json
from revivo.engine.adb import CmdResult
from revivo.engine.backup import BackupLog, pending_backups
from revivo.engine.fixes import run_fixes, undo_all, StepResult, BLOCKED_HINT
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


def test_undo_on_dropped_connection_keeps_backup(tmp_path):   # review #1
    BackupLog(tmp_path).record("uninstall", "com.miui.msa.global", None)
    res = undo_all(FakeAdb({"": CmdResult(False, "adb.exe: no devices/emulators found")}), tmp_path)
    assert res[0].status == "failed"
    files = pending_backups(tmp_path)
    assert len(files) == 1
    assert json.loads(files[0].read_text())[0]["target"] == "com.miui.msa.global"


def test_undo_partial_failure_keeps_only_failed(tmp_path):
    log = BackupLog(tmp_path)
    log.record("uninstall", "a", None)
    log.record("uninstall", "b", None)
    fake = FakeAdb({"cmd package install-existing a": "Package a installed for user: 0",
                    "cmd package install-existing b": CmdResult(False, "no devices")})
    undo_all(fake, tmp_path)
    left = json.loads(pending_backups(tmp_path)[0].read_text())
    assert [e["target"] for e in left] == ["b"]


def test_anim_read_failure_not_logged(tmp_path):   # review #2
    fake = FakeAdb({"settings get": CmdResult(False, "adb.exe: no devices/emulators found"), "": "Success"})
    run_fixes(fake, BLOAT, [], tmp_path)
    files = pending_backups(tmp_path)
    data = json.loads(files[0].read_text()) if files else []
    assert not any(e["kind"] == "anim" for e in data)
    assert not any(c.startswith("settings put") for c in fake.calls)


def test_corrupt_backup_does_not_block_others(tmp_path):   # review #5
    BackupLog(tmp_path).record("uninstall", "a", None)
    (tmp_path / "fix-99999999-999999-999999.json").write_text("[{trunc")
    res = undo_all(FakeAdb({"": "Package a installed for user: 0"}), tmp_path)
    assert any(r.status == "ok" for r in res) and any(r.status == "failed" for r in res)
