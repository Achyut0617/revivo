"""Phone status, choosing one of several phones and Wi-Fi debugging, against the fake adb."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from revivo.api.server import create_app
from revivo.engine.phones import NO_PHONE, Phones, phone_status
from tests.test_api import H, RB, TOKEN

FAKE = Path(__file__).resolve().parent.parent / "tools" / "fake_phone" / "adb"


def test_status_messages():
    assert phone_status([], None) == (None, NO_PHONE)
    assert phone_status([("A", "device")], None) == ("A", "Connected (A)")
    assert "Allow USB debugging" in phone_status([("A", "unauthorized")], None)[1]
    assert "offline" in phone_status([("A", "offline")], None)[1]
    assert "USB permissions" in phone_status([("A", "no permissions")], None)[1]
    assert phone_status([("A", "weird")], None)[1] == "Phone state 'weird'. Reconnect the USB cable."


def test_one_ready_phone_wins_over_unready_ones():
    assert phone_status([("B", "unauthorized"), ("A", "device")], None) == ("A", "Connected (A)")


def test_two_ready_phones_need_a_choice():
    devs = [("A", "device"), ("B", "device")]
    assert phone_status(devs, None) == (None, "2 phones connected. Pick the one to work on.")
    assert phone_status(devs, "B") == ("B", "Connected (B)")
    assert phone_status(devs, "gone")[0] is None  # a chosen phone that left is forgotten


needs_fake = pytest.mark.skipif(sys.platform == "win32", reason="the fake adb is a Python script")


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_PHONE_STATE", str(tmp_path / "phone.json"))
    phones = Phones(lambda: str(FAKE))
    app = create_app(phones.adb, RB, tmp_path / "data", TOKEN, adb_finder=lambda: str(FAKE), phones=phones)
    return TestClient(app, base_url="http://127.0.0.1:8765"), monkeypatch


@needs_fake
def test_devices_tells_the_user_to_tap_allow(api):
    client, mp = api
    mp.setenv("FAKE_PHONE_DEVICES", "FAKE11T5G:unauthorized")
    d = client.get("/devices", headers=H).json()
    assert d["serial"] is None and "Allow USB debugging" in d["message"]
    assert d["devices"] == [{"serial": "FAKE11T5G", "state": "unauthorized", "model": None}]
    assert client.post("/checkup", headers=H).status_code == 409


@needs_fake
def test_pick_one_of_two_phones(api):
    client, mp = api
    mp.setenv("FAKE_PHONE_DEVICES", "FAKE11T5G:device,OTHER:device")
    d = client.get("/devices", headers=H).json()
    assert d["serial"] is None and "Pick" in d["message"] and len(d["devices"]) == 2
    assert client.post("/checkup", headers=H).status_code == 409
    assert client.post("/select", json={"serial": "NOPE"}, headers=H).status_code == 404
    assert client.post("/select", json={"serial": "OTHER"}, headers=H).json()["serial"] == "OTHER"
    assert client.get("/devices", headers=H).json()["serial"] == "OTHER"
    assert client.post("/checkup", headers=H).status_code == 200
    assert client.post("/select", json={"serial": "OTHER"}).status_code == 401


@needs_fake
def test_cannot_pick_an_unauthorized_phone(api):
    client, mp = api
    mp.setenv("FAKE_PHONE_DEVICES", "FAKE11T5G:device,LOCKED:unauthorized")
    assert client.post("/select", json={"serial": "LOCKED"}, headers=H).status_code == 404


@needs_fake
def test_wifi_pair_then_connect(api):
    client, mp = api
    mp.setenv("FAKE_PHONE_DEVICES", "NONE:offline")
    bad = client.post("/wireless/pair", json={"address": "192.168.1.5:37011", "code": "000000"}, headers=H)
    assert bad.status_code == 400 and "Wrong password" in bad.json()["error"]
    # connecting before pairing fails even though real adb exits 0
    r = client.post("/wireless/connect", json={"address": "192.168.1.5:5555"}, headers=H)
    assert r.status_code == 400 and "failed to connect" in r.json()["error"]
    ok = client.post("/wireless/pair", json={"address": "192.168.1.5:37011", "code": "123456"}, headers=H)
    assert ok.status_code == 200 and "Successfully paired" in ok.json()["message"]
    c = client.post("/wireless/connect", json={"address": "192.168.1.5:5555"}, headers=H).json()
    assert c["ok"] and c["serial"] == "192.168.1.5:5555"
    assert client.post("/checkup", headers=H).json()["report"]["device"]["brand_id"] == "xiaomi"


def test_wifi_input_is_checked_before_adb_runs(api):
    client, _ = api
    for body in [{"address": "192.168.1.5", "code": "123456"}, {"address": "1.2.3.4:5", "code": "12345"},
                 {"address": "-x:5", "code": "123456"}, {"address": "a b:5", "code": "123456"},
                 {"address": "1.2.3.4:5;rm", "code": "123456"}]:
        r = client.post("/wireless/pair", json=body, headers=H)
        assert r.status_code == 400 and "6-digit code" in r.json()["error"], body
    assert client.post("/wireless/connect", json={"address": "nope"}, headers=H).status_code == 400


def test_without_phones_manager_these_are_unsupported(tmp_path):
    from tests.test_api import phone
    c = TestClient(create_app(lambda: phone(), RB, tmp_path, TOKEN), base_url="http://127.0.0.1:8765")
    for path, body in [("/select", {"serial": "x"}), ("/wireless/pair", {}), ("/wireless/connect", {})]:
        assert c.post(path, json=body, headers=H).status_code == 501


@needs_fake
def test_devices_name_their_model(api):
    client, mp = api
    mp.setenv("FAKE_PHONE_DEVICES", "FAKE11T5G:device,OTHER:device,LOCKED:unauthorized")
    devs = client.get("/devices", headers=H).json()["devices"]
    assert [d["model"] for d in devs] == ["21091116AI", "21091116AI", None]
