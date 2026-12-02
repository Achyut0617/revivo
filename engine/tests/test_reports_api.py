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
