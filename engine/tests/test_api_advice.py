import json

from revivo.engine.ai.store import ProfileStore
from tests.test_api import H, setup, wait  # noqa: F401  (setup is a fixture)

def profile(tmp_path):
    st = ProfileStore(tmp_path)
    files = list(st.dir.glob("*.json")) if st.dir.exists() else []
    assert len(files) <= 1
    return json.loads(files[0].read_text(encoding="utf-8")) if files else None


def test_advice_returns_ranked_safe_plan(setup):
    client, _, _ = setup
    r = client.get("/advice", headers=H)
    assert r.status_code == 200
    a = r.json()
    assert {"slow_animations", "bloat"} <= {f["id"] for f in a["findings"]}
    acts = [s["action"] for s in a["suggestions"]]
    assert "anim_half" in acts and "remove" in acts
    assert a["plan"]["remove"] == ["com.miui.msa.global"]
    assert "com.android.phone" not in json.dumps(a["suggestions"])  # protected never suggested
    scores = [s["score"] for s in a["suggestions"]]
    assert scores == sorted(scores, reverse=True)


def test_advice_plan_is_accepted_by_fix(setup):
    client, _, _ = setup
    plan = client.get("/advice", headers=H).json()["plan"]
    r = client.post("/fix", headers=H, json=plan)
    assert r.status_code == 200
    assert wait(client, r.json()["job"])["status"] == "done"


def test_fix_then_check_learns(setup):
    client, _, tmp = setup
    client.post("/check", headers=H)
    job = client.post("/fix", headers=H, json={"actions": ["anim_half"]}).json()["job"]
    wait(client, job)
    p = profile(tmp)
    assert p["pending"]["actions"] == ["anim_half"]
    client.post("/check", headers=H)
    p = profile(tmp)
    assert p["pending"] is None and len(p["history"]) == 1
    assert "anim_half" in p["actions"]


def test_fix_without_prior_check_sets_no_pending(setup):
    client, _, tmp = setup
    job = client.post("/fix", headers=H, json={"actions": ["anim_half"]}).json()["job"]
    wait(client, job)
    assert profile(tmp) is None


def test_feedback(setup):
    client, _, tmp = setup
    assert client.post("/advice/feedback", headers=H, json={"action": "recompile", "accepted": False}).json() == {"ok": True}
    assert profile(tmp)["actions"]["recompile"] == {"alpha": 0.0, "beta": 0.5}


def test_feedback_unknown_action_400(setup):
    client, _, _ = setup
    r = client.post("/advice/feedback", headers=H, json={"action": "factory_reset", "accepted": True})
    assert r.status_code == 400


def test_advice_needs_token_and_phone(setup):
    client, state, _ = setup
    assert client.get("/advice").status_code == 401
    state["adb"] = None
    assert client.get("/advice", headers=H).status_code == 409
