from revivo.engine.ai.rank import explain, rank, risk_penalty, score, time_penalty
from revivo.engine.ai.suggest import Suggestion


def S(action, sev="medium", risk="safe", timeout=60, prior=0.5, pkgs=(), reversible=True):
    return Suggestion(action, action.title(), list(pkgs), ["bloat"], prior, risk, reversible, timeout, sev)


def test_penalties():
    assert risk_penalty("safe") == 0 and risk_penalty("caution") == 0.15 and risk_penalty("danger") == 0.4
    assert time_penalty(60) < time_penalty(1800) == 0.2


def test_severity_dominates():
    assert score(S("a", "high"), 0.5) > score(S("b", "low"), 0.9)


def test_risk_and_time_lower_score():
    assert score(S("a", risk="caution"), 0.8) < score(S("b"), 0.8)
    assert score(S("a", timeout=1800), 0.8) < score(S("b"), 0.8)


def test_rank_orders_and_explains():
    ss = rank([S("slow", timeout=1800), S("fast"), S("weak")],
              lambda s: (0.2, True) if s.action == "weak" else (0.8, False))
    assert [s.action for s in ss] == ["fast", "slow", "weak"]
    assert "usually helps (80%)" in ss[0].why
    assert "did not help much on this phone" in ss[2].why


def test_explain_counts_apps_and_irreversible():
    t = explain(S("remove", pkgs=["a", "b"], reversible=False), 0.7, True)
    assert "(2 apps)" in t and "helped on this phone before" in t and "can't be undone" in t


def test_ties_break_by_action_name():
    ss = rank([S("b"), S("a")], lambda s: (0.5, False))
    assert [s.action for s in ss] == ["a", "b"]
