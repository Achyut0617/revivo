"""End to end through the real Adb class: tools/fake_phone/adb stands in for a Redmi Note 11T."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from revivo.api.server import create_app
from revivo.engine.adb import Adb, device_status
from tests.test_api import H, RB, TOKEN, wait

FAKE = Path(__file__).resolve().parent.parent / "tools" / "fake_phone" / "adb"
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the fake adb is a Python script with a shebang")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_PHONE_STATE", str(tmp_path / "phone.json"))
    serial, _ = device_status(Adb(str(FAKE)).devices())
    adb = Adb(str(FAKE), serial)
    app = create_app(lambda: adb, RB, tmp_path / "data", TOKEN, adb_finder=lambda: str(FAKE))
    return TestClient(app, base_url="http://127.0.0.1:8765")


def test_check_fix_check_undo(client):
    assert client.get("/devices", headers=H).json()["serial"] == "FAKE11T5G"
    first = client.post("/checkup", headers=H).json()
    r = first["report"]
    assert r["device"]["brand_id"] == "xiaomi" and r["battery_capacity_pct"] == 46
    assert r["bloat_present"], "the fake phone ships with Xiaomi bloat"

    plan = client.get("/plan", headers=H).json()
    removed = [c["package"] for c in plan["ticked"] if c["action"] == "remove"]
    restricted = [c["package"] for c in plan["ticked"] if c["action"] == "restrict"]
    body = {"remove": removed, "restrict": restricted, "actions": ["anim_half"]}
    assert wait(client, client.post("/fix", json=body, headers=H).json()["job"])["status"] == "done"

    second = client.post("/checkup", headers=H).json()
    assert second["previous"]["score"] == first["report"]["score"]
    assert second["report"]["score"] > first["report"]["score"]
    assert sorted(second["report"]["bloat_present"]) == sorted(restricted)  # restricted apps stay installed
    assert set(second["report"]["anim"].values()) == {0.5}

    assert wait(client, client.post("/undo", headers=H).json()["job"])["status"] == "done"
    third = client.post("/checkup", headers=H).json()["report"]
    assert sorted(third["bloat_present"]) == sorted(r["bloat_present"])
    assert set(third["anim"].values()) == {1.0}
