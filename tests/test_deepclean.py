import json

import pytest

from revivo.engine.adb import CmdResult
from revivo.engine.backup import BackupLog
from revivo.engine.deepclean import CleanItem, clean, is_allowed_path, removed_packages, scan
from revivo.engine.rulebook import load_rulebook
from tests.fake_adb import FakeAdb

XIAOMI = load_rulebook().brands["xiaomi"]
MIUI_LOG = ["/sdcard/MIUI/debug_log"]


@pytest.mark.parametrize("p", [
    "/sdcard/DCIM/Camera", "/sdcard/DCIM", "/sdcard/Android/media/com.whatsapp", "/sdcard/Download",
    "/sdcard/../data/app", "/data/ota_package", "/sdcard/Pictures/Screenshots", "/sdcard/Documents",
    "/sdcard/Music", "/sdcard", "/sdcard/", "/sdcard/Android/data", "/sdcard/Android/data/com.x/files",
    "/sdcard/Android/data/com.x/cache/../../com.y", "/sdcard/Android/data/com.x/cache; rm -rf /sdcard",
    "/sdcard/Android/data/com.x'/cache", "/sdcard/DCIM/.thumbnails/../Camera", "",
])
def test_refused(p):
    assert not is_allowed_path(p, set(), MIUI_LOG)


def test_allowed_kinds():
    assert is_allowed_path("/sdcard/Android/data/com.x/cache", set(), [])
    assert is_allowed_path("/sdcard/DCIM/.thumbnails", set(), [])
    assert is_allowed_path("/sdcard/Pictures/.thumbnails", set(), [])
    assert is_allowed_path("/sdcard/Android/data/com.miui.msa.global", {"com.miui.msa.global"}, [])
    assert not is_allowed_path("/sdcard/Android/data/com.whatsapp", {"com.miui.msa.global"}, [])
    assert is_allowed_path("/sdcard/MIUI/debug_log", set(), MIUI_LOG)


def test_brand_path_cannot_reach_photos():
    assert not is_allowed_path("/sdcard/DCIM/Camera", set(), ["/sdcard/DCIM/Camera"])
    assert not is_allowed_path("/sdcard/Android/media/com.whatsapp", set(), ["/sdcard/Android/media/com.whatsapp"])


def test_clean_skips_disallowed():
    fake = FakeAdb({"": ""})
    res = clean(fake, [CleanItem("/sdcard/DCIM/Camera", 10, "brand")], set(), [])
    assert res[0].status == "skipped" and not any(c.startswith("rm") for c in fake.calls)


def test_clean_kind_from_path_not_caller():
    fake = FakeAdb({"": ""})
    clean(fake, [CleanItem("/sdcard/Android/data/com.whatsapp", 10, "leftover")], set(), [])
    assert not any(c.startswith("rm") for c in fake.calls)


def test_clean_commands():
    fake = FakeAdb({"": ""})
    res = clean(fake, [CleanItem("/sdcard/Android/data/com.x/cache", 5, "cache"),
                       CleanItem("/sdcard/Android/data/com.gone", 5, "leftover"),
                       CleanItem("/sdcard/MIUI/debug_log", 5, "brand")], {"com.gone"}, MIUI_LOG)
    assert fake.calls == ["rm -rf '/sdcard/Android/data/com.x/cache'/*",
                          "rm -rf '/sdcard/Android/data/com.gone'",
                          "rm -rf '/sdcard/MIUI/debug_log'/*"]
    assert all(r.status == "ok" for r in res)


def test_clean_failure_reported():
    fake = FakeAdb({"rm": CmdResult(False, "no devices")})
    res = clean(fake, [CleanItem("/sdcard/DCIM/.thumbnails", 5, "thumbnails")], set(), [])
    assert res[0].status == "failed"


DU = ("120\t/sdcard/Android/data/com.x/cache\n"
      "0\t/sdcard/Android/data/com.empty/cache\n"
      "900\t/sdcard/Android/data/com.gone/cache\n"
      "3000\t/sdcard/Android/data/com.gone\n"
      "50\t/sdcard/DCIM/.thumbnails\n"
      "2000\t/sdcard/MIUI/debug_log\n"
      "du: /sdcard/Movies/.thumbnails: No such file or directory\n")


def test_scan_sorted_and_classified():
    fake = FakeAdb({"du -sk": DU, "pm list packages": "package:com.x\npackage:com.empty"})
    items = scan(fake, XIAOMI, {"com.gone"})
    assert [(i.path, i.kind) for i in items] == [
        ("/sdcard/Android/data/com.gone", "leftover"),
        ("/sdcard/MIUI/debug_log", "brand"),
        ("/sdcard/Android/data/com.x/cache", "cache"),
        ("/sdcard/DCIM/.thumbnails", "thumbnails"),
    ]


def test_scan_skips_leftover_of_reinstalled_app():
    fake = FakeAdb({"du -sk": DU, "pm list packages": "package:com.x\npackage:com.gone"})
    items = scan(fake, XIAOMI, {"com.gone"})
    assert ("/sdcard/Android/data/com.gone", "leftover") not in [(i.path, i.kind) for i in items]
    assert ("/sdcard/Android/data/com.gone/cache", "cache") in [(i.path, i.kind) for i in items]


def test_scan_no_brand():
    fake = FakeAdb({"du -sk": "10\t/sdcard/Android/data/com.x/cache\n", "pm list packages": ""})
    assert [i.kind for i in scan(fake, None, set())] == ["cache"]


def test_removed_packages_from_backups(tmp_path):
    BackupLog(tmp_path).record("uninstall", "com.a", None)
    (tmp_path / "undone").mkdir()
    (tmp_path / "undone" / "fix-1.json").write_text(json.dumps(
        [{"kind": "uninstall", "target": "com.b", "old": None}, {"kind": "anim", "target": "x", "old": None}]))
    (tmp_path / "fix-bad.json").write_text("[{trunc")
    assert removed_packages(tmp_path) == {"com.a", "com.b"}


def test_removed_packages_no_dir(tmp_path):
    assert removed_packages(tmp_path / "missing") == set()


@pytest.mark.parametrize("p", [
    "/sdcard/dcim/Camera", "/sdcard/Dcim/Camera", "/sdcard/WhatsApp/Media", "/sdcard/whatsapp",
    "/sdcard/Android/data", "/sdcard/Android", "/sdcard/Android/obb", "/sdcard/Android/obb/com.game",
    "/sdcard/download", "/sdcard/ANDROID/MEDIA/com.whatsapp",
])
def test_brand_path_cannot_reach_protected_any_case(p):   # final review I-1
    assert not is_allowed_path(p, set(), [p])
