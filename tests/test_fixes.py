import json
from revivo.engine.adb import CmdResult
from revivo.engine.backup import BackupLog, pending_backups
from revivo.engine.fixes import (run_fixes, undo_all, StepResult, BLOCKED_HINT, FixPlan,
                                 plan_from_selection, DEFAULT_ACTIONS)
from revivo.engine.rulebook import load_rulebook
from revivo.engine.selection import Candidate, Selection
from tests.fake_adb import FakeAdb

RB = load_rulebook()
BOTH = FixPlan(["com.miui.msa.global"], ["com.miui.cleaner"], list(DEFAULT_ACTIONS))
REMOVE_ONLY = FixPlan(["com.miui.msa.global"], [], list(DEFAULT_ACTIONS))
NONE = FixPlan([], [], list(DEFAULT_ACTIONS))
SEL = Selection(
    ticked=[Candidate("com.miui.msa.global", "remove", "tested", "Recommended", "ads"),
            Candidate("com.miui.cleaner", "restrict", "tested", "Recommended", "bg")],
    unticked=[Candidate("com.mi.globalbrowser", "remove", "uad", "Recommended", "browser")])


def test_fix_logs_before_uninstall(tmp_path):
    fake = FakeAdb({"settings get": "null", "pm uninstall": "Success", "": "ok"})
    run_fixes(fake, RB, BOTH, tmp_path)
    data = json.loads(pending_backups(tmp_path)[0].read_text())
    assert {"kind": "uninstall", "target": "com.miui.msa.global", "old": None} in data
    assert {"kind": "appops", "target": "com.miui.cleaner", "old": None} in data
    assert "pm uninstall -k --user 0 com.miui.msa.global" in fake.calls


def test_blocked_step_continues(tmp_path):
    fake = FakeAdb({"settings get": "1.0",
                    "settings put": CmdResult(False, "java.lang.SecurityException: Permission denial"),
                    "": "Success"})
    results = run_fixes(fake, RB, REMOVE_ONLY, tmp_path)
    anim = [r for r in results if r.name.startswith("Animation")]
    assert anim and all(r.status == "blocked" and r.detail == BLOCKED_HINT for r in anim)
    assert any(r.name.startswith("Remove") and r.status == "ok" for r in results)


def test_empty_plan_removes_nothing(tmp_path):
    fake = FakeAdb({"": "Success"})
    run_fixes(fake, RB, NONE, tmp_path)
    assert not any(c.startswith("pm uninstall") for c in fake.calls)


def test_uninstall_failure_reported(tmp_path):
    fake = FakeAdb({"pm uninstall": CmdResult(True, "Failure [not installed for 0]"), "": "Success"})
    results = run_fixes(fake, RB, REMOVE_ONLY, tmp_path)
    assert [r for r in results if r.name.startswith("Remove")][0].status == "failed"


def test_fix_twice_undo_restores_original(tmp_path):
    fake = FakeAdb({"settings get": "1.0", "": "Success"})
    run_fixes(fake, RB, NONE, tmp_path)
    fake.responses["settings get"] = "0.5"
    run_fixes(fake, RB, NONE, tmp_path)
    fake.calls.clear()
    undo_all(fake, RB, tmp_path)
    last_put = [c for c in fake.calls if c.startswith("settings put global window_animation_scale")][-1]
    assert last_put.endswith(" 1.0")
    assert pending_backups(tmp_path) == []


def test_undo_null_deletes_setting(tmp_path):
    BackupLog(tmp_path).record("anim", "window_animation_scale", None)
    fake = FakeAdb({"": ""})
    undo_all(fake, RB, tmp_path)
    assert "settings delete global window_animation_scale" in fake.calls


def test_undo_nothing(tmp_path):
    assert undo_all(FakeAdb({}), RB, tmp_path) == [StepResult("Undo", "skipped", "Nothing to undo.")]


def test_undo_restores_package(tmp_path):
    BackupLog(tmp_path).record("uninstall", "com.miui.msa.global", None)
    fake = FakeAdb({"cmd package install-existing": "Package com.miui.msa.global installed for user: 0"})
    res = undo_all(fake, RB, tmp_path)
    assert res[0].status == "ok"


def test_undo_on_dropped_connection_keeps_backup(tmp_path):   # review #1
    BackupLog(tmp_path).record("uninstall", "com.miui.msa.global", None)
    res = undo_all(FakeAdb({"": CmdResult(False, "adb.exe: no devices/emulators found")}), RB, tmp_path)
    assert res[0].status == "failed"
    files = pending_backups(tmp_path)
    assert len(files) == 1
    assert json.loads(files[0].read_text())[0]["target"] == "com.miui.msa.global"


def test_undo_partial_failure_keeps_only_failed(tmp_path):
    log = BackupLog(tmp_path)
    log.record("uninstall", "a", None)
    log.record("uninstall", "b", None)
    fake = FakeAdb({"cmd package install-existing --user 0 a": "Package a installed for user: 0",
                    "cmd package install-existing --user 0 b": CmdResult(False, "no devices")})
    undo_all(fake, RB, tmp_path)
    left = json.loads(pending_backups(tmp_path)[0].read_text())
    assert [e["target"] for e in left] == ["b"]


def test_anim_read_failure_not_logged(tmp_path):   # review #2
    fake = FakeAdb({"settings get": CmdResult(False, "adb.exe: no devices/emulators found"), "": "Success"})
    run_fixes(fake, RB, NONE, tmp_path)
    files = pending_backups(tmp_path)
    data = json.loads(files[0].read_text()) if files else []
    assert not any(e["kind"] == "anim" for e in data)
    assert not any(c.startswith("settings put") for c in fake.calls)


def test_corrupt_backup_does_not_block_others(tmp_path):   # review #5
    BackupLog(tmp_path).record("uninstall", "a", None)
    (tmp_path / "fix-99999999-999999-999999.json").write_text("[{trunc")
    res = undo_all(FakeAdb({"": "Package a installed for user: 0"}), RB, tmp_path)
    assert any(r.status == "ok" for r in res) and any(r.status == "failed" for r in res)


def test_restrict_uses_user0(tmp_path):
    fake = FakeAdb({"settings get": "1.0", "": "Success"})
    run_fixes(fake, RB, BOTH, tmp_path)
    assert "cmd appops set --user 0 com.miui.cleaner RUN_ANY_IN_BACKGROUND ignore" in fake.calls


def test_actions_subset_only(tmp_path):
    fake = FakeAdb({"": "Success"})
    run_fixes(fake, RB, FixPlan([], [], ["trim_caches"]), tmp_path)
    assert fake.calls == ["pm trim-caches 999G"]


def test_v1_backup_still_undoes(tmp_path):
    (tmp_path / "fix-20261129-145247-535116.json").write_text(json.dumps(
        [{"kind": "anim", "target": "window_animation_scale", "old": "1.0"},
         {"kind": "uninstall", "target": "com.miui.msa.global", "old": None},
         {"kind": "appops", "target": "com.miui.cleaner", "old": None}]))
    fake = FakeAdb({"cmd package install-existing": "Package com.miui.msa.global installed for user: 0", "": ""})
    res = undo_all(fake, RB, tmp_path)
    assert len(res) == 3 and all(r.status == "ok" for r in res) and pending_backups(tmp_path) == []
    assert "cmd package install-existing --user 0 com.miui.msa.global" in fake.calls
    assert "cmd appops set --user 0 com.miui.cleaner RUN_ANY_IN_BACKGROUND allow" in fake.calls
    assert "settings put global window_animation_scale 1.0" in fake.calls


def test_plan_only_ticked():
    p = plan_from_selection(SEL, ticked={"com.miui.msa.global"})
    assert p.remove == ["com.miui.msa.global"] and p.restrict == []
    assert p.actions == list(DEFAULT_ACTIONS)


def test_plan_default_uses_selection_ticked():
    p = plan_from_selection(SEL)
    assert p.remove == ["com.miui.msa.global"] and p.restrict == ["com.miui.cleaner"]


def test_plan_can_tick_unticked_candidate():
    assert plan_from_selection(SEL, ticked={"com.mi.globalbrowser"}).remove == ["com.mi.globalbrowser"]


def test_plan_ignores_unknown_package():
    assert plan_from_selection(SEL, ticked={"com.android.phone"}).remove == []


def test_brand_hint_used(tmp_path):
    fake = FakeAdb({"settings get": "1.0",
                    "settings put": CmdResult(False, "java.lang.SecurityException: Permission denial"),
                    "": "Success"})
    res = run_fixes(fake, RB, NONE, tmp_path, blocked_hint="Samsung Knox may block")
    assert any(r.status == "blocked" and r.detail == "Samsung Knox may block" for r in res)
