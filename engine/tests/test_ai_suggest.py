from revivo.engine.ai.findings import Finding
from revivo.engine.ai.suggest import build_suggestions, hints_for
from revivo.engine.rulebook import load_rulebook
from revivo.engine.selection import Candidate, Selection

RB = load_rulebook()


def cand(pkg, action="remove"):
    return Candidate(pkg, action, "tested", "Recommended", "")


SEL = Selection(ticked=[cand("com.miui.msa.global"), cand("com.miui.analytics", "restrict")],
                unticked=[cand("com.facebook.katana")])


def F(fid, sev="medium", fixable=True):
    return Finding(fid, sev, fid, "", fixable)


def by_action(ss):
    return {s.action: s for s in ss}


def test_bloat_gives_remove_and_restrict_from_ticked_only():
    ss = by_action(build_suggestions([F("bloat")], RB, SEL, "xiaomi"))
    assert ss["remove"].packages == ["com.miui.msa.global"]
    assert ss["restrict"].packages == ["com.miui.analytics"]
    assert "com.facebook.katana" not in ss["remove"].packages  # unticked never suggested


def test_same_action_from_two_findings_is_merged():
    ss = by_action(build_suggestions([F("storage_full", "high"), F("bloat", "low")], RB, SEL, "xiaomi"))
    rm = ss["remove"]
    assert rm.findings == ["storage_full", "bloat"]
    assert rm.prior == 0.8 and rm.severity == "high"


def test_nothing_ticked_means_no_package_suggestion():
    ss = by_action(build_suggestions([F("bloat")], RB, Selection([], []), "unknown"))
    assert "remove" not in ss and "restrict" not in ss


def test_no_selection_still_gives_shell_and_setting_actions():
    ss = by_action(build_suggestions([F("storage_full"), F("slow_animations")], RB, None, "xiaomi"))
    assert {"trim_caches", "fstrim", "anim_half"} <= set(ss)
    assert "remove" not in ss


def test_unfixable_findings_give_no_actions_but_hints():
    fs = [F("battery_worn", "high", fixable=False)]
    assert build_suggestions(fs, RB, SEL, "xiaomi") == []
    assert any("battery" in h for h in hints_for(fs, RB))


def test_suggestion_carries_catalog_facts():
    s = by_action(build_suggestions([F("low_ram")], RB, SEL, "xiaomi"))["recompile"]
    a = RB.actions["recompile"]
    assert (s.title, s.risk, s.reversible, s.timeout) == (a["title"], a["risk"], a["reversible"], a["timeout"])
