from revivo.engine.ai.advisor import advise
from revivo.engine.ai.store import fresh
from revivo.engine.rulebook import load_rulebook
from revivo.engine.selection import Candidate, Selection

RB = load_rulebook()
REPORT = {"device": {"brand_id": "xiaomi"}, "storage_pct": 98, "battery_capacity_pct": 46,
          "ram_total_kb": 100, "ram_avail_kb": 12, "anim": {"a": 1.0},
          "bloat_present": ["com.miui.msa.global"], "top_apps": []}
SEL = Selection([Candidate("com.miui.msa.global", "remove", "tested", "Recommended", ""),
                 Candidate("com.miui.analytics", "restrict", "tested", "Recommended", "")], [])


def test_advice_for_redmi_like_phone():
    adv = advise(REPORT, RB, SEL, fresh())
    acts = [s.action for s in adv.suggestions]
    assert acts[0] == "remove"  # high-severity storage + bloat, strong prior
    assert {"trim_caches", "anim_half", "restrict", "recompile"} <= set(acts)
    assert any("battery" in h for h in adv.hints)
    assert all(s.why for s in adv.suggestions)


def test_plan_shape_matches_fix_body():
    plan = advise(REPORT, RB, SEL).plan
    assert plan["remove"] == ["com.miui.msa.global"]
    assert plan["restrict"] == ["com.miui.analytics"]
    assert "remove" not in plan["actions"] and "trim_caches" in plan["actions"]


def test_learning_changes_order():
    base = [s.action for s in advise(REPORT, RB, SEL, fresh()).suggestions]
    p = fresh()
    p["actions"]["remove"] = {"alpha": 0, "beta": 20}
    learned = [s.action for s in advise(REPORT, RB, SEL, p).suggestions]
    assert learned.index("remove") > base.index("remove")


def test_min_score_filters():
    adv = advise(REPORT, RB, SEL, min_score=0.5)
    assert all(s.score > 0.5 for s in adv.suggestions)


def test_healthy_phone_gets_nothing():
    adv = advise({"device": {"brand_id": "xiaomi"}, "storage_pct": 40}, RB, SEL)
    assert adv.findings == [] and adv.suggestions == [] and adv.plan == {"remove": [], "restrict": [], "actions": []}


def test_to_dict_is_json_ready():
    import json
    json.dumps(advise(REPORT, RB, SEL).to_dict())
