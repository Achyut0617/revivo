from tests.test_api import H, setup  # noqa: F401  (setup is a fixture)


def test_read_saved_report(setup):
    client, _, base = setup
    saved = client.post("/checkup", headers=H).json()["saved"]
    r = client.get(f"/reports/{saved}", headers=H).json()
    assert r["name"] == saved and r["text"].startswith("Phone:")


def test_report_name_is_guarded(setup):
    client, _, base = setup
    (base / "secret.txt").write_text("token")
    for bad in ["..%2Fsecret.txt", "a.json", "x y.txt", ".txt", "a.txt.bak"]:
        assert client.get(f"/reports/{bad}", headers=H).status_code in (400, 404), bad
    assert client.get("/reports/none-check.txt", headers=H).status_code == 404
    assert client.get("/reports/none-check.txt").status_code == 401


def test_checkup_reports_change_since_last_check(setup):
    client, _, _ = setup
    first = client.post("/checkup", headers=H).json()
    assert first["previous"] is None
    second = client.post("/checkup", headers=H).json()
    assert second["previous"]["score"] == first["report"]["score"]
    assert len(second["previous"]["at"]) == 19  # 2026-12-02T10:15:00
    assert "(+0 since " in second["text"]


def test_previous_check_survives_an_engine_restart(tmp_path):
    from fastapi.testclient import TestClient

    from revivo.api.server import create_app
    from tests.test_api import RB, TOKEN, phone

    def client():
        return TestClient(create_app(lambda: phone(), RB, tmp_path, TOKEN), base_url="http://127.0.0.1:8765")

    score = client().post("/checkup", headers=H).json()["report"]["score"]
    assert client().post("/checkup", headers=H).json()["previous"]["score"] == score


def test_fix_undo_and_clean_save_reports(setup):
    from tests.test_api import wait
    client, _, base = setup
    plan = client.get("/plan", headers=H).json()
    body = {"remove": [plan["ticked"][0]["package"]], "restrict": [], "actions": []}
    j = wait(client, client.post("/fix", json=body, headers=H).json()["job"])
    assert j["status"] == "done" and j["log"][-1].startswith("Report saved: ")
    wait(client, client.post("/undo", headers=H).json()["job"])
    names = client.get("/reports", headers=H).json()
    assert any(n.endswith("-fix.txt") for n in names) and any(n.endswith("-undo.txt") for n in names)
    fix = next(n for n in names if n.endswith("-fix.txt"))
    assert "Summary: 1 ok" in client.get(f"/reports/{fix}", headers=H).json()["text"]
