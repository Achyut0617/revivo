from revivo.engine.adb import CmdResult
from revivo.engine.checks import (parse_df, parse_meminfo, parse_battery, battery_capacity_pct,
                                 parse_thermal, parse_anim, parse_diskstats, compute_score, run_checks)
from tests.fake_adb import FakeAdb

DF = "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/block/dm-8 52000000 45000000 7000000 87% /data"


def test_parse_df(): assert parse_df(DF) == (45000000, 52000000)
def test_parse_df_garbage(): assert parse_df("df: /data: Permission denied") is None
def test_parse_meminfo(): assert parse_meminfo("MemTotal: 5800000 kB\nMemFree: 1 kB\nMemAvailable: 900000 kB") == (5800000, 900000)
def test_parse_battery(): assert parse_battery("  level: 64\n  health: 2\n  temperature: 352\n") == {"level": 64, "temp_c": 35.2, "health": "good"}
def test_capacity(): assert battery_capacity_pct("3900000", "5000000") == 78
def test_capacity_denied(): assert battery_capacity_pct("cat: Permission denied", "5000000") is None
def test_thermal(): assert parse_thermal("Thermal Status: 2\n") == 2
def test_anim_null(): assert parse_anim("null") == 1.0
def test_diskstats_missing(): assert parse_diskstats("") == []


def test_diskstats():
    t = 'Package Names: ["a","b"]\nApp Sizes: [100,300]\n'
    assert parse_diskstats(t) == [("b", 300), ("a", 100)]


def test_score_full_storage_and_bloat():
    r = {"storage_pct": 92, "battery_capacity_pct": 78, "thermal_status": 0,
         "bloat_present": ["x"] * 25, "ram_total_kb": 100, "ram_avail_kb": 50}
    assert compute_score(r) == 100 - 40 - 15 - 20


def test_score_all_unknown():
    assert compute_score({"storage_pct": None, "battery_capacity_pct": None, "thermal_status": None,
                          "bloat_present": [], "ram_total_kb": None, "ram_avail_kb": None}) == 100


def test_run_checks_with_fake():
    fake = FakeAdb({"echo ok": "ok", "df -k /data": DF, "cat /proc/meminfo": "MemTotal: 100 kB\nMemAvailable: 50 kB",
                    "dumpsys battery": "level: 50\nhealth: 2\ntemperature: 300",
                    "cat /sys/class/power_supply": CmdResult(False, "Permission denied"),
                    "dumpsys thermalservice": "Thermal Status: 0", "settings get": "null",
                    "pm list packages": "package:com.miui.msa.global\npackage:com.android.phone",
                    "dumpsys diskstats": ""})
    r = run_checks(fake, ["com.miui.msa.global", "com.mi.globalbrowser"])
    assert r["battery_capacity_pct"] is None
    assert r["bloat_present"] == ["com.miui.msa.global"]
    assert r["storage_pct"] == 87 and isinstance(r["score"], int)


def test_run_checks_disconnected_raises():
    import pytest
    fake = FakeAdb({"echo ok": CmdResult(False, "adb.exe: no devices/emulators found")})
    with pytest.raises(RuntimeError, match="not connected"):
        run_checks(fake, [])


def test_parse_df_hyperos_mount():
    t = ("Filesystem       1K-blocks     Used Available Use% Mounted on\n"
         "/dev/block/dm-41  49813472 48603648   1112676  98% /data/user/0")
    assert parse_df(t) == (48603648, 49813472)


def test_run_checks_lists_user0_only():
    fake = FakeAdb({"echo ok": "ok", "pm list packages --user 0": "package:com.miui.msa.global",
                    "pm list packages": CmdResult(False, "SecurityException: Shell does not have permission to access user 10"),
                    "": ""})
    r = run_checks(fake, ["com.miui.msa.global"])
    assert r["bloat_present"] == ["com.miui.msa.global"]


def test_pm_failure_bloat_unavailable():   # review #4
    fake = FakeAdb({"echo ok": "ok", "df -k /data": DF,
                    "pm list packages": CmdResult(False, "adb.exe: device not found"), "": ""})
    r = run_checks(fake, ["com.miui.msa.global"])
    assert r["bloat_present"] is None and r["installed"] == []
