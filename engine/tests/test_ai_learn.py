import pytest

from revivo.engine.ai.learn import (benefit, judge, record_feedback, record_outcome, set_pending,
                                    summarize)
from revivo.engine.ai.store import fresh

BEFORE = {"score": 40, "storage_pct": 98, "ram_total_kb": 100, "ram_avail_kb": 10,
          "thermal_status": 0, "anim": {"a": 1.0}, "bloat_present": ["x", "y"]}
AFTER = {"score": 55, "storage_pct": 91, "ram_total_kb": 100, "ram_avail_kb": 20,
         "thermal_status": 0, "anim": {"a": 0.5}, "bloat_present": []}


def test_fresh_benefit_is_prior():
    assert benefit(fresh(), "remove", 0.6) == (0.6, False)


def test_benefit_moves_with_evidence():
    p = fresh()
    p["actions"]["remove"] = {"alpha": 3, "beta": 0}
    up, learned = benefit(p, "remove", 0.5)
    p["actions"]["remove"] = {"alpha": 0, "beta": 3}
    down, _ = benefit(p, "remove", 0.5)
    assert learned and up > 0.5 > down
    assert up == pytest.approx((3 + 1) / 5)


def test_summarize():
    s = summarize(BEFORE)
    assert s == {"score": 40, "storage_pct": 98, "ram_free_pct": 10, "thermal_status": 0,
                 "anim_max": 1.0, "bloat": 2}
    assert summarize({})["ram_free_pct"] is None


def test_judge_uses_targets_then_score():
    b, a = summarize(BEFORE), summarize(AFTER)
    assert all(judge(x, b, a) for x in ("remove", "trim_caches", "anim_half", "recompile"))
    same = dict(b)
    assert not judge("fstrim", b, same)
    assert judge("unknown_action", b, dict(b, score=41))


def test_outcome_updates_beliefs_and_history():
    p = fresh()
    set_pending(p, BEFORE, ["remove", "fstrim", "remove"])
    assert p["pending"]["actions"] == ["fstrim", "remove"]
    out = record_outcome(p, AFTER)
    assert out["results"] == {"fstrim": True, "remove": True}
    assert p["actions"]["remove"]["alpha"] == 1.0 and p["pending"] is None
    assert len(p["history"]) == 1


def test_no_improvement_counts_against():
    p = fresh()
    set_pending(p, BEFORE, ["anim_half"])
    record_outcome(p, BEFORE)
    assert p["actions"]["anim_half"] == {"alpha": 0.0, "beta": 1.0}


def test_no_pending_no_change():
    p = fresh()
    assert record_outcome(p, AFTER) is None and p["actions"] == {}


def test_feedback_weights():
    p = fresh()
    record_feedback(p, "recompile", False)
    record_feedback(p, "recompile", True)
    assert p["actions"]["recompile"] == {"alpha": 0.25, "beta": 0.5}
