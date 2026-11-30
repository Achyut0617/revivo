from revivo.engine.ai.findings import find_problems

HEALTHY = {
    "storage_pct": 50, "battery_capacity_pct": 95, "battery": {"temp_c": 30.0},
    "thermal_status": 0, "ram_total_kb": 8_000_000, "ram_avail_kb": 3_000_000,
    "anim": {"a": 0.5, "b": 0.5, "c": 0.5}, "bloat_present": [], "top_apps": [("com.x", 100)],
}

# The real Redmi from v1: 98% storage, 46% battery, 13 bloat apps, animations at 1.0
REDMI = {
    "storage_pct": 98, "battery_capacity_pct": 46, "battery": {"temp_c": 33.0},
    "thermal_status": 0, "ram_total_kb": 6_000_000, "ram_avail_kb": 500_000,
    "anim": {"a": 1.0, "b": 1.0, "c": 1.0}, "bloat_present": [f"p{i}" for i in range(13)],
    "top_apps": [("com.big", 3 * 1024 ** 3)],
}


def ids(fs):
    return [f.id for f in fs]


def test_healthy_phone_has_no_findings():
    assert find_problems(HEALTHY) == []


def test_redmi_findings_and_order():
    fs = find_problems(REDMI)
    assert set(ids(fs)) == {"storage_full", "battery_worn", "low_ram", "slow_animations", "bloat", "huge_app"}
    sev = [f.severity for f in fs]
    assert sev == sorted(sev, key={"high": 0, "medium": 1, "low": 2}.get)
    by = {f.id: f for f in fs}
    assert by["storage_full"].severity == "high" and "98%" in by["storage_full"].evidence
    assert by["battery_worn"].fixable is False
    assert by["bloat"].severity == "medium"


def test_storage_bands():
    for pct, sev in ((75, "low"), (85, "medium"), (90, "high")):
        assert find_problems({"storage_pct": pct})[0].severity == sev
    assert find_problems({"storage_pct": 74}) == []


def test_heat():
    fs = find_problems({"thermal_status": 3, "battery": {"temp_c": 45.0}})
    assert ids(fs) == ["overheating", "battery_hot"]


def test_empty_report_is_fine():
    assert find_problems({}) == []


def test_bad_values_dont_crash():
    assert find_problems({"ram_total_kb": "x", "ram_avail_kb": 1, "top_apps": [("a", "b")]}) == []
