import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from revivo.api.server import HISTORY_KEEP, create_app, history_point
from revivo.engine.phones import Phones
from tests.test_api import H, RB, TOKEN, setup, wait  # noqa: F401  (setup is a fixture)

FAKE = Path(__file__).resolve().parent.parent / "tools" / "fake_phone" / "adb"


def test_history_point_picks_the_chartable_numbers():
    r = {"score": 70, "storage_pct": 91, "ram_total_kb": 1000, "ram_avail_kb": 133,
         "battery_capacity_pct": 46, "bloat_present": ["a", "b"]}
    assert history_point(r, "2026-12-03T10:00:00") == {
        "at": "2026-12-03T10:00:00", "score": 70, "storage_pct": 91, "ram_free_pct": 13,
        "battery_capacity_pct": 46, "bloat": 2}
    empty = history_point({"score": 50}, "t")
    assert empty["ram_free_pct"] is None and empty["bloat"] == 0


def test_no_history_before_a_check(setup):
    client, _, _ = setup
    assert client.get("/history", headers=H).json() == {"phone": None, "points": []}
    assert client.get("/history").status_code == 401


def test_each_check_adds_a_point_and_old_ones_drop_off(setup):
    client, _, _ = setup
    for _ in range(3):
        client.post("/checkup", headers=H)
    h = client.get("/history", headers=H).json()
    assert h["phone"] and len(h["points"]) == 3
    assert all(p["score"] == h["points"][0]["score"] for p in h["points"])
    assert HISTORY_KEEP >= 50


@pytest.mark.skipif(sys.platform == "win32", reason="the fake adb is a Python script")
def test_history_shows_a_fix_helping(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_PHONE_STATE", str(tmp_path / "phone.json"))
    phones = Phones(lambda: str(FAKE))
    c = TestClient(create_app(phones.adb, RB, tmp_path / "d", TOKEN, adb_finder=lambda: str(FAKE), phones=phones),
                   base_url="http://127.0.0.1:8765")
    c.post("/checkup", headers=H)
    plan = c.get("/plan", headers=H).json()
    body = {"remove": [x["package"] for x in plan["ticked"] if x["action"] == "remove"], "restrict": [], "actions": []}
    wait(c, c.post("/fix", json=body, headers=H).json()["job"])
    c.post("/checkup", headers=H)
    before, after = c.get("/history", headers=H).json()["points"]
    assert after["score"] > before["score"] and after["bloat"] < before["bloat"]
    assert after["storage_pct"] <= before["storage_pct"]


def test_check_history_does_not_touch_the_advisors_fix_history(setup):
    client, _, base = setup
    client.post("/checkup", headers=H)
    client.post("/checkup", headers=H)
    import json
    prof = json.loads(next((base / ".revivo" / "ai").glob("*.json")).read_text())
    assert len(prof["checks"]) == 2
    assert prof.get("history", []) == []


def test_fix_job_reports_progress(setup):
    client, _, _ = setup
    plan = client.get("/plan", headers=H).json()
    body = {"remove": [p["package"] for p in plan["ticked"][:2]], "restrict": [], "actions": ["anim_half"]}
    from tests.test_api import RB
    steps = len(RB.actions["anim_half"]["keys"]) + len(body["remove"])  # every animation key + each app
    j = wait(client, client.post("/fix", json=body, headers=H).json()["job"])
    assert j["progress"] == {"done": steps, "total": steps}
    u = wait(client, client.post("/undo", headers=H).json()["job"])
    assert u["progress"] == {"done": steps, "total": steps}


def test_step_counts():
    from revivo.engine.fixes import FixPlan, fix_step_count, undo_step_count
    from tests.test_api import RB
    assert fix_step_count(RB, FixPlan([], [], [])) == 0
    keys = len(RB.actions["anim_half"]["keys"])
    assert fix_step_count(RB, FixPlan(["a"], ["b"], ["anim_half", "recompile", "nope"])) == keys + 1 + 1 + 1
    assert undo_step_count(Path("/nonexistent-dir")) == 0


def test_jobs_without_a_total_have_no_progress(tmp_path):
    from fastapi.testclient import TestClient
    from revivo.api.server import create_app
    from tests.test_api import RB, TOKEN, phone
    c = TestClient(create_app(lambda: phone(), RB, tmp_path, TOKEN, adb_finder=lambda: None,
                              adb_downloader=lambda log: "/x/adb"), base_url="http://127.0.0.1:8765")
    j = wait(c, c.post("/setup/adb", headers=H).json()["job"])
    assert "progress" not in j
