from revivo.engine.report import format_report, format_steps, save_report
from revivo.engine.fixes import StepResult

BASE = {"storage_used_kb": 30000000, "storage_total_kb": 52000000, "storage_pct": 58,
        "ram_total_kb": 5800000, "ram_avail_kb": 2000000,
        "battery": {"level": 64, "temp_c": 35.2, "health": "good"}, "battery_capacity_pct": 90,
        "thermal_status": 0, "anim": {"window_animation_scale": 1.0, "transition_animation_scale": 1.0,
                                      "animator_duration_scale": 1.0},
        "installed": [], "bloat_present": ["com.miui.msa.global"], "top_apps": [("com.x", 104857600)],
        "score": 80}
NONE = {k: None for k in BASE} | {"battery": {"level": None, "temp_c": None, "health": "unknown"},
                                   "anim": {}, "installed": [], "bloat_present": [], "top_apps": [], "score": 100}


def test_format_unavailable():
    assert "capacity unavailable" in format_report(NONE)


def test_storage_warning():
    t = format_report({**BASE, "storage_pct": 87, "storage_used_kb": 45000000, "storage_total_kb": 52000000})
    assert "(87%)  ⚠" in t


def test_lines():
    t = format_report(BASE)
    assert "Score: 80/100" in t and "com.miui.msa.global" in t and "com.x — 100 MB" in t


def test_steps():
    assert "[ok] Remove a" in format_steps([StepResult("Remove a", "ok", "Success")])


def test_save(tmp_path):
    p = save_report("hi", tmp_path, "check")
    assert p.read_text(encoding="utf-8") == "hi" and p.name.endswith("-check.txt")


def test_bloat_unavailable():
    assert "Removable bloat: unavailable" in format_report({**BASE, "bloat_present": None})



def dev(status, **kw):
    d = {"brand_id": "x", "brand_raw": "", "manufacturer": "Xiaomi", "model": "21091116AI", "android": "13",
         "skin": "HyperOS", "skin_version": "OS1.0.1.0.TGBINXM", "users": [0], "brand_name": "Xiaomi / Redmi / POCO",
         "brand_status": status}
    d.update(kw)
    return BASE | {"device": d, "quirks": []}


def test_phone_line_tested():
    out = format_report(dev("tested"))
    assert out.splitlines()[0] == "Phone: 21091116AI · Xiaomi · HyperOS OS1.0.1.0.TGBINXM · Android 13"
    assert "Brand support" not in out


def test_community_line():
    out = format_report(dev("community", manufacturer="samsung", model="SM-A546E", skin="One UI", skin_version="60101"))
    assert "Brand support: community-tested" in out.splitlines()[1]


def test_unknown_line():
    out = format_report(dev("unknown", manufacturer="Fairphone", model="FP4", skin="unknown", skin_version=""))
    assert out.splitlines()[0] == "Phone: FP4 · Fairphone · Android 13"
    assert "Brand support: unknown brand – generic lists only" in out


def test_quirk_hints_listed():
    r = dev("community") | {"quirks": ["Samsung Knox may block some removals."]}
    assert "Tip: Samsung Knox may block some removals." in format_report(r)


def test_report_without_device_still_works():
    assert format_report(BASE).startswith("Score:")


def test_plural():
    from revivo.engine.report import plural
    assert plural(1, "app") == "1 app"
    assert plural(0, "item") == "0 items"
    assert plural(13, "app") == "13 apps"


def test_one_bloat_app_is_singular():
    from revivo.engine.ai.findings import find_problems
    from revivo.engine.report import format_report
    r = {"bloat_present": ["com.miui.msa.global"], "score": 90}
    assert "Removable bloat: 1 app\n" in format_report(r) + "\n"
    assert any(f.evidence == "1 app can be removed safely" for f in find_problems(r))
