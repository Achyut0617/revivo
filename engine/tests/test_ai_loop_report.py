from revivo.engine.ai.advisor import advise
from revivo.engine.ai.loop import key_for, remember_fix, settle
from revivo.engine.ai.store import ProfileStore
from revivo.engine.fixes import FixPlan, StepResult
from revivo.engine.report import format_advice
from revivo.engine.rulebook import load_rulebook

RB = load_rulebook()
BEFORE = {"device": {"brand_id": "xiaomi", "model": "Redmi Note 11T"}, "score": 40, "storage_pct": 98,
          "anim": {"a": 1.0}, "bloat_present": ["x"]}
AFTER = dict(BEFORE, score=60, storage_pct=91, anim={"a": 0.5})
OK = [StepResult("x", "ok", "")]
FAIL = [StepResult("x", "failed", "")]


def test_key_for():
    assert key_for(BEFORE) == "xiaomi-redmi_note_11t"


def test_fix_then_check_round_trip(tmp_path):
    st = ProfileStore(tmp_path)
    assert remember_fix(st, BEFORE, FixPlan(["a"], [], ["anim_half"]), OK)
    prof = settle(st, AFTER)
    assert prof["pending"] is None and prof["history"][-1]["results"] == {"anim_half": True, "remove": True}
    assert st.load(key_for(BEFORE))["actions"]["remove"]["alpha"] == 1.0


def test_failed_fix_or_no_check_is_not_learned(tmp_path):
    st = ProfileStore(tmp_path)
    assert not remember_fix(st, BEFORE, FixPlan(["a"], []), FAIL)
    assert not remember_fix(st, None, FixPlan(["a"], []), OK)
    assert settle(st, AFTER)["history"] == []


def test_format_advice_lists_findings_fixes_and_tips():
    report = dict(BEFORE, battery_capacity_pct=46)
    text = format_advice(advise(report, RB, None).to_dict())
    assert text.startswith("Advice (worked out on this computer):")
    assert "!! Storage is nearly full — 98% of storage used" in text
    assert "1. " in text and "Tip: Software can't restore a worn battery" in text


def test_format_advice_healthy():
    assert "No problems found." in format_advice({"findings": [], "suggestions": [], "hints": []})


def test_format_advice_limits_rows():
    sugg = [{"why": f"w{i}."} for i in range(10)]
    text = format_advice({"findings": [{"severity": "low", "title": "t", "evidence": "e"}],
                          "suggestions": sugg, "hints": []}, limit=3)
    assert "3. w2." in text and "4. " not in text


def test_give_feedback_moves_the_ranking_for_this_phone(tmp_path):
    from revivo.engine.ai.loop import give_feedback, key_for
    from revivo.engine.ai.store import ProfileStore
    store = ProfileStore(tmp_path)
    report = {"device": {"brand_id": "xiaomi", "model": "21091116AI"}}
    give_feedback(store, report, "recompile", False)
    give_feedback(store, report, "anim_half", True)
    acts = store.load(key_for(report))["actions"]
    assert acts["anim_half"]["alpha"] > acts["recompile"]["alpha"]
    assert acts["recompile"]["beta"] > acts["anim_half"]["beta"]
