import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from revivo.api.server import create_app
from revivo.engine.adb import CmdResult
from revivo.engine.backup import BackupLog
from revivo.engine.rulebook import load_rulebook
from tests.fake_adb import FakeAdb

RB = load_rulebook()
TOKEN = "t0ken"
H = {"X-Revivo-Token": TOKEN}
REDMI = (Path(__file__).resolve().parent / "fixtures" / "getprop_redmi.txt").read_text(encoding="utf-8")


def phone():
    fake = FakeAdb({"echo ok": "ok", "getprop": REDMI, "pm list users": "UserInfo{0:Owner:c13}",
                    "pm list packages --user 0": "package:com.miui.msa.global\npackage:com.android.phone",
                    "settings get": "1.0", "pm uninstall": "Success",
                    "du -sk": "100\t/sdcard/Android/data/com.x/cache\n", "": ""})
    fake.serial = "abc"
    return fake


@pytest.fixture
def setup(tmp_path):
    state = {"adb": phone()}
    app = create_app(lambda: state["adb"], RB, tmp_path, TOKEN)
    return TestClient(app, base_url="http://127.0.0.1:8765"), state, tmp_path


def wait(client, job):
    for _ in range(200):
        j = client.get(f"/jobs/{job}", headers=H).json()
        if j["status"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_no_token_401(setup):
    client, _, _ = setup
    assert client.get("/devices").status_code == 401


def test_wrong_token_401(setup):
    client, _, _ = setup
    assert client.get("/devices", headers={"X-Revivo-Token": "nope"}).status_code == 401


def test_bad_host_403(setup):
    client, _, _ = setup
    r = client.get("/devices", headers={"Host": "evil.example", "X-Revivo-Token": TOKEN})
    assert r.status_code == 403


def test_bad_host_with_port_403(setup):
    client, _, _ = setup
    assert client.get("/devices", headers={"Host": "evil.example:8765", **H}).status_code == 403


def test_localhost_host_ok(setup):
    client, _, _ = setup
    assert client.get("/devices", headers={"Host": "localhost:8765", **H}).status_code == 200


def test_bad_host_blocks_fix_before_engine(setup):
    client, state, _ = setup
    client.post("/fix", json={"remove": ["com.miui.msa.global"], "restrict": [], "actions": []},
                headers={"Host": "evil.example", **H})
    assert state["adb"].calls == []


def test_no_cors_headers(setup):
    client, _, _ = setup
    r = client.get("/devices", headers={**H, "Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_devices_ok(setup):
    client, _, _ = setup
    assert client.get("/devices", headers=H).json()["serial"] == "abc"


def test_devices_none(setup):
    client, state, _ = setup
    state["adb"] = None
    j = client.get("/devices", headers=H).json()
    assert j["serial"] is None and "No phone" in j["message"]


def test_check_ok(setup):
    client, _, _ = setup
    j = client.post("/check", headers=H).json()
    assert j["device"]["brand_id"] == "xiaomi" and j["bloat_present"] == ["com.miui.msa.global"]


def test_check_without_phone_409(setup):
    client, state, _ = setup
    state["adb"] = None
    assert client.post("/check", headers=H).status_code == 409


def test_check_disconnected_409(setup):
    client, state, _ = setup
    state["adb"] = FakeAdb({"echo ok": CmdResult(False, "no devices")})
    assert client.post("/check", headers=H).status_code == 409


def test_plan(setup):
    client, _, _ = setup
    j = client.get("/plan", headers=H).json()
    assert [c["package"] for c in j["ticked"]] == ["com.miui.msa.global"] and j["unticked"] == []


def test_plan_lists_default_catalog_actions(setup):
    client, _, _ = setup
    acts = client.get("/plan", headers=H).json()["actions"]
    assert [a["id"] for a in acts] == ["anim_half", "trim_caches", "fstrim", "recompile"]
    assert all(set(a) == {"id", "title", "risk"} and a["title"] for a in acts)
    assert all(a["id"] in RB.actions and RB.actions[a["id"]]["kind"] in ("setting", "shell") for a in acts)


def test_plan_actions_respect_brand_limits(tmp_path):
    rb = load_rulebook()
    rb.actions["fstrim"] = dict(rb.actions["fstrim"], brands=["samsung"])  # pretend fstrim is Samsung-only
    app = create_app(lambda: phone(), rb, tmp_path, TOKEN)
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    ids = [a["id"] for a in c.get("/plan", headers=H).json()["actions"]]
    assert "fstrim" not in ids and "anim_half" in ids


def test_plan_actions_are_accepted_by_fix(setup):
    client, _, _ = setup
    ids = [a["id"] for a in client.get("/plan", headers=H).json()["actions"]]
    r = client.post("/fix", json={"remove": [], "restrict": [], "actions": ids}, headers=H)
    assert r.status_code == 200 and wait(client, r.json()["job"])["status"] == "done"


def test_fix_rejects_unselected_package(setup):
    client, state, _ = setup
    r = client.post("/fix", json={"remove": ["com.android.phone"], "restrict": [], "actions": []}, headers=H)
    assert r.status_code == 400
    assert not any(c.startswith("pm uninstall") for c in state["adb"].calls)


def test_fix_rejects_unknown_action(setup):
    client, _, _ = setup
    r = client.post("/fix", json={"remove": [], "restrict": [], "actions": ["rm_everything"]}, headers=H)
    assert r.status_code == 400


def test_fix_job_completes(setup):
    client, state, tmp = setup
    r = client.post("/fix", json={"remove": ["com.miui.msa.global"], "restrict": [], "actions": ["trim_caches"]},
                    headers=H)
    j = wait(client, r.json()["job"])
    assert j["status"] == "done" and any(x["name"] == "Remove com.miui.msa.global" for x in j["results"])
    assert "pm uninstall -k --user 0 com.miui.msa.global" in state["adb"].calls
    assert list((tmp / "backups").glob("fix-*.json"))


def test_undo_job(setup):
    client, _, tmp = setup
    BackupLog(tmp / "backups").record("uninstall", "com.miui.msa.global", None)
    j = wait(client, client.post("/undo", headers=H).json()["job"])
    assert j["status"] == "done" and j["results"]


def test_unknown_job_404(setup):
    client, _, _ = setup
    assert client.get("/jobs/nope", headers=H).status_code == 404


def test_deepclean_scan(setup):
    client, _, _ = setup
    items = client.post("/deepclean/scan", headers=H).json()
    assert items == [{"path": "/sdcard/Android/data/com.x/cache", "kb": 100, "kind": "cache"}]


def test_deepclean_refuses_photos(setup):
    client, state, _ = setup
    r = client.post("/deepclean/clean", json={"paths": ["/sdcard/DCIM/Camera"]}, headers=H)
    assert r.status_code == 400 and not any(c.startswith("rm") for c in state["adb"].calls)


def test_deepclean_clean_job(setup):
    client, state, _ = setup
    j = wait(client, client.post("/deepclean/clean", json={"paths": ["/sdcard/Android/data/com.x/cache"]},
                                 headers=H).json()["job"])
    assert j["status"] == "done" and "rm -rf '/sdcard/Android/data/com.x/cache'/*" in state["adb"].calls


def test_reports(setup):
    client, _, tmp = setup
    (tmp / "reports").mkdir()
    (tmp / "reports" / "20261129-120000-check.txt").write_text("x")
    assert client.get("/reports", headers=H).json() == ["20261129-120000-check.txt"]
