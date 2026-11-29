from revivo.engine.detect import DeviceInfo
from revivo.engine.rulebook import Brand, Rulebook, load_rulebook
from revivo.engine.selection import select_packages


def uad(removal="Recommended", lst="Oem", needed_by=(), desc="d"):
    return {"removal": removal, "list": lst, "neededBy": list(needed_by), "dependencies": [], "description": desc}


def brand(bid, prefixes, status="community"):
    return Brand(bid, bid, [bid], "skin", [], prefixes, [], [], status)


BRANDS = {
    "samsung": brand("samsung", ["com.samsung", "com.sec."]),
    "xiaomi": brand("xiaomi", ["com.miui", "com.xiaomi", "com.mi."], "tested"),
    "oneplus": brand("oneplus", ["com.oneplus", "com.oplus"]),
    "oppo_realme": brand("oppo_realme", ["com.oppo", "com.oplus"]),
}
BASE_UAD = {
    "com.samsung.android.bixby.agent": uad(),
    "com.samsung.android.adv": uad("Advanced"),
    "com.samsung.android.exp": uad("Expert"),
    "com.samsung.android.uns": uad("Unsafe"),
    "com.att.myatt": uad(lst="Carrier"),
    "com.google.android.videos": uad(lst="Google"),
    "com.miui.msa.global": uad(),
    "com.mi.globalbrowser": uad(),
    "com.miui.cleaner": uad(),
    "com.oplus.games": uad(),
    "com.android.vending": uad(lst="Google"),
}


def make_rb(uad_over=None, overrides=None):
    return Rulebook(
        uad={**BASE_UAD, **(uad_over or {})},
        brands=BRANDS,
        overrides=overrides or {"brands": {"xiaomi": {"remove": ["com.miui.msa.global"], "restrict": ["com.miui.cleaner"]}},
                                "notes": {"com.miui.cleaner": "Cleaner: keep but stop running in background"}},
        protected=frozenset({"com.android.vending", "com.android.phone"}),
        protected_prefixes=("com.android.providers.",),
        actions={},
    )


RB = make_rb()
ALL = sorted(BASE_UAD)


def dev(bid):
    return DeviceInfo(bid, bid, bid, "m", "14", "skin", "", [0])


def names(cands):
    return {c.package for c in cands}


def test_tested_brand_ticks_exactly_override():
    s = select_packages(RB, dev("xiaomi"), ["com.miui.msa.global", "com.mi.globalbrowser", "com.miui.cleaner"])
    assert names(s.ticked) == {"com.miui.msa.global", "com.miui.cleaner"}
    assert "com.mi.globalbrowser" in names(s.unticked)
    cleaner = next(c for c in s.ticked if c.package == "com.miui.cleaner")
    assert cleaner.action == "restrict" and cleaner.source == "tested"
    assert cleaner.description.startswith("Cleaner")


def test_community_ticks_brand_and_carrier_only():
    s = select_packages(RB, dev("samsung"), ["com.samsung.android.bixby.agent", "com.att.myatt", "com.google.android.videos"])
    assert names(s.ticked) == {"com.samsung.android.bixby.agent", "com.att.myatt"}
    assert names(s.unticked) == {"com.google.android.videos"}
    assert all(c.action == "remove" and c.source == "uad" for c in s.ticked)


def test_other_brand_oem_unticked():
    s = select_packages(RB, dev("samsung"), ["com.miui.msa.global"])
    assert s.ticked == [] and names(s.unticked) == {"com.miui.msa.global"}


def test_advanced_never_ticked():
    s = select_packages(RB, dev("samsung"), ["com.samsung.android.adv"])
    assert s.ticked == [] and names(s.unticked) == {"com.samsung.android.adv"}


def test_expert_unsafe_hidden():
    s = select_packages(RB, dev("samsung"), ["com.samsung.android.exp", "com.samsung.android.uns"])
    assert s.ticked == [] and s.unticked == []


def test_unknown_brand_ticks_nothing():
    s = select_packages(RB, dev("unknown"), ALL)
    assert s.ticked == []
    assert "com.att.myatt" in names(s.unticked) and "com.samsung.android.bixby.agent" in names(s.unticked)


def test_protected_never_shown():
    s = select_packages(RB, dev("samsung"), ["com.android.vending"])
    assert s.ticked == [] and s.unticked == []


def test_protected_never_shown_for_tested_brand():
    s = select_packages(RB, dev("xiaomi"), ["com.android.vending"])
    assert s.ticked == [] and s.unticked == []


def test_not_in_uad_not_shown():
    assert select_packages(RB, dev("samsung"), ["com.example.mine"]).unticked == []


def test_needed_by_kept_package_warns():
    rb = make_rb({"com.samsung.a": uad(needed_by=["com.samsung.b"]), "com.samsung.b": uad("Expert")})
    s = select_packages(rb, dev("samsung"), ["com.samsung.a", "com.samsung.b"])
    a = next(c for c in s.unticked if c.package == "com.samsung.a")
    assert a.warning and "com.samsung.b" in a.warning and s.ticked == []


def test_needed_by_removed_package_still_ticked():
    rb = make_rb({"com.samsung.a": uad(needed_by=["com.samsung.b"]), "com.samsung.b": uad()})
    s = select_packages(rb, dev("samsung"), ["com.samsung.a", "com.samsung.b"])
    assert names(s.ticked) == {"com.samsung.a", "com.samsung.b"}


def test_needed_by_not_installed_ignored():
    rb = make_rb({"com.samsung.a": uad(needed_by=["com.samsung.gone"])})
    s = select_packages(rb, dev("samsung"), ["com.samsung.a"])
    assert names(s.ticked) == {"com.samsung.a"} and s.ticked[0].warning is None


def test_shared_prefix_counts_for_both():
    for b in ("oneplus", "oppo_realme"):
        assert names(select_packages(RB, dev(b), ["com.oplus.games"]).ticked) == {"com.oplus.games"}


def test_not_installed_ignored():
    assert select_packages(RB, dev("samsung"), []).ticked == []


def test_sorted_by_package():
    s = select_packages(RB, dev("unknown"), ALL)
    assert [c.package for c in s.unticked] == sorted(c.package for c in s.unticked)


V1_REDMI_INSTALLED = [
    "com.miui.msa.global", "com.miui.analytics", "com.miui.daemon", "com.xiaomi.mipicks", "com.mi.globalbrowser",
    "com.miui.videoplayer", "com.miui.player", "com.miui.yellowpage", "com.miui.hybrid", "com.miui.bugreport",
    "com.xiaomi.glgm", "com.mi.globalminusscreen", "com.facebook.appmanager", "com.miui.cleaner",
]


def test_real_rulebook_redmi_matches_v1():
    s = select_packages(load_rulebook(), dev("xiaomi"), V1_REDMI_INSTALLED)
    assert names(s.ticked) == set(V1_REDMI_INSTALLED)
