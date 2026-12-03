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
    assert d["devices"] == [{"serial": "FAKE11T5G", "state": "unauthorized"}]
    assert client.post("/checkup", headers=H).status_code == 409
