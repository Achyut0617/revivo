from pathlib import Path

from revivo.engine.detect import detect, match_brand, parse_getprop
from revivo.engine.rulebook import load_rulebook
from tests.fake_adb import FakeAdb

RB = load_rulebook()
FIX = Path(__file__).resolve().parent / "fixtures"
USERS = "Users:\n\tUserInfo{0:Owner:c13} running\n\tUserInfo{10:Work profile:10b0}"


def fixture(name):
    return (FIX / f"getprop_{name}.txt").read_bytes().decode("utf-8")


def test_redmi_is_xiaomi():
    assert match_brand(RB, "Redmi", "Xiaomi") == "xiaomi"


def test_poco_is_xiaomi():
    assert match_brand(RB, "POCO", "Xiaomi") == "xiaomi"


def test_manufacturer_fallback():
    assert match_brand(RB, "", "samsung") == "samsung"


def test_hmd_global_is_nokia():
    assert match_brand(RB, "", "HMD Global") == "nokia"


def test_unknown():
    assert match_brand(RB, "Fairphone", "Fairphone") == "unknown"


def test_crlf():
    p = parse_getprop("[ro.product.brand]: [Redmi]\r\n[ro.build.version.release]: [13]\r\n")
    assert p["ro.product.brand"] == "Redmi" and p["ro.build.version.release"] == "13"


def test_garbage_lines_ignored():
    assert parse_getprop("hello\n[a]: [b]\n[broken\n") == {"a": "b"}


def test_detect_redmi_fixture():
    d = detect(FakeAdb({"getprop": fixture("redmi"), "pm list users": USERS}), RB)
    assert (d.brand_id, d.android, d.users) == ("xiaomi", "13", [0, 10])
    assert d.skin_version.startswith("OS1.0") and d.model == "21091116AI"


def test_poco_skin_falls_back_to_second_prop():
    d = detect(FakeAdb({"getprop": fixture("poco"), "pm list users": USERS}), RB)
    assert d.brand_id == "xiaomi" and d.skin_version == "V140"


def test_samsung_crlf_fixture():
    d = detect(FakeAdb({"getprop": fixture("samsung"), "pm list users": USERS}), RB)
    assert (d.brand_id, d.skin, d.android) == ("samsung", "One UI", "14")


def test_oneplus_fixture():
    assert detect(FakeAdb({"getprop": fixture("oneplus"), "pm list users": USERS}), RB).brand_id == "oneplus"


def test_fairphone_unknown_skin():
    d = detect(FakeAdb({"getprop": fixture("fairphone"), "pm list users": USERS}), RB)
    assert (d.brand_id, d.skin, d.skin_version) == ("unknown", "unknown", "")


def test_detect_empty_getprop():
    d = detect(FakeAdb({"getprop": fixture("empty"), "pm list users": ""}), RB)
    assert d.brand_id == "unknown" and d.users == [0]


def test_detect_survives_failed_commands():
    d = detect(FakeAdb({}), RB)
    assert d.brand_id == "unknown"


def test_redmi_skin_is_hyperos():
    d = detect(FakeAdb({"getprop": fixture("redmi"), "pm list users": USERS}), RB)
    assert d.skin == "HyperOS"


def test_poco_old_skin_is_miui():
    d = detect(FakeAdb({"getprop": fixture("poco"), "pm list users": USERS}), RB)
    assert d.skin == "MIUI"
