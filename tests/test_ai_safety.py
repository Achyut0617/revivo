"""The anti-goals of the AI layer, tried through every path."""
import json
import random

import pytest

from revivo.engine.ai.advisor import advise
from revivo.engine.ai.store import ProfileStore, fresh
from revivo.engine.rulebook import is_protected, load_rulebook
from revivo.engine.selection import Candidate, Selection
from tests.test_api import H, setup  # noqa: F401

RB = load_rulebook()
WORST = {"device": {"brand_id": "xiaomi", "model": "m"}, "storage_pct": 99, "battery_capacity_pct": 30,
         "battery": {"temp_c": 48.0}, "thermal_status": 4, "ram_total_kb": 100, "ram_avail_kb": 1,
         "anim": {"a": 1.0}, "bloat_present": ["x"] * 20, "top_apps": [("big", 9 * 1024 ** 3)]}


def C(pkg, action="remove"):
    return Candidate(pkg, action, "uad", "Recommended", "")


def test_protected_package_smuggled_into_ticked_is_never_suggested():
    sel = Selection([C("com.android.phone"), C("com.android.vending", "restrict"), C("com.ok.app")], [])
    adv = advise(WORST, RB, sel, fresh())
    pkgs = [p for s in adv.suggestions for p in s.packages] + adv.plan["remove"] + adv.plan["restrict"]
    assert pkgs and all(not is_protected(RB, p) for p in pkgs)
    assert "com.ok.app" in pkgs


def test_unticked_packages_never_suggested():
    sel = Selection([], [C("com.unticked.a"), C("com.unticked.b", "restrict")])
    adv = advise(WORST, RB, sel, fresh())
    assert adv.plan["remove"] == [] and adv.plan["restrict"] == []


def test_every_action_is_in_catalog_even_with_poisoned_profile():
    p = fresh()
    p["actions"] = {"factory_reset": {"alpha": 999, "beta": 0}, "wipe_data": {"alpha": 999, "beta": 0}}
    adv = advise(WORST, RB, Selection([C("com.ok.app")], []), p)
    assert {s.action for s in adv.suggestions} <= set(RB.actions)
    assert set(adv.plan["actions"]) <= {a for a, v in RB.actions.items() if v["kind"] in ("setting", "shell")}


def test_brand_restricted_action_dropped():
    rb = load_rulebook()
    rb.actions["anim_half"] = dict(rb.actions["anim_half"], brands=["samsung"])
    adv = advise(WORST, rb, None, fresh())
    assert "anim_half" not in {s.action for s in adv.suggestions}


@pytest.mark.parametrize("seed", range(25))
def test_random_reports_never_crash_or_escape(seed):
    rnd = random.Random(seed)
    junk = [None, -1, 0, 50, 99, 1e9, "x", [], {}]
    r = {k: rnd.choice(junk) for k in ("storage_pct", "battery_capacity_pct", "thermal_status",
                                       "ram_total_kb", "ram_avail_kb")}
    r["device"] = {"brand_id": rnd.choice(list(RB.brands) + ["unknown"])}
    adv = advise(r, RB, Selection([C("com.android.settings"), C("com.ok.app")], []), fresh())
    assert "com.android.settings" not in json.dumps(adv.to_dict())


def test_profile_never_holds_serial(setup):
    client, state, tmp = setup
    state["adb"].serial = "SERIAL-123456"
    client.post("/advice/feedback", headers=H, json={"action": "fstrim", "accepted": True})
    st = ProfileStore(tmp)
    for f in st.dir.iterdir():
        assert "SERIAL-123456" not in f.name and "SERIAL-123456" not in f.read_text(encoding="utf-8")


def test_corrupt_profile_still_gives_advice(setup):
    client, _, tmp = setup
    d = tmp / ".revivo" / "ai"
    d.mkdir(parents=True)
    for name in ("xiaomi-22041216i.json", "xiaomi-.json", "xiaomi.json"):
        (d / name).write_text("not json", encoding="utf-8")
    r = client.get("/advice", headers=H)
    assert r.status_code == 200 and r.json()["suggestions"]


def test_fix_rejects_advice_tampered_with(setup):
    client, _, _ = setup
    plan = client.get("/advice", headers=H).json()["plan"]
    plan["remove"].append("com.android.phone")
    assert client.post("/fix", headers=H, json=plan).status_code == 400
