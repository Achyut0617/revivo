import json
import shutil
from pathlib import Path

import pytest

from revivo.engine.rulebook import is_protected, load_rulebook

ROOT = Path(__file__).resolve().parent.parent
RB = load_rulebook() if (ROOT / "rulebook").exists() else None


def _copy(tmp_path) -> Path:
    dst = tmp_path / "rulebook"
    shutil.copytree(ROOT / "rulebook", dst)
    return dst


def test_loads_12_brands():
    rb = load_rulebook()
    assert len(rb.brands) == 12 and rb.brands["xiaomi"].status == "tested"


def test_only_xiaomi_tested():
    rb = load_rulebook()
    assert [b.id for b in rb.brands.values() if b.status == "tested"] == ["xiaomi"]


def test_uad_vendored():
    assert len(load_rulebook().uad) > 5000


def test_overrides_never_protected():
    rb = load_rulebook()
    for lists in rb.overrides["brands"].values():
        assert not any(is_protected(rb, p) for p in lists["remove"] + lists["restrict"])


def test_xiaomi_override_is_v1_list():
    x = load_rulebook().overrides["brands"]["xiaomi"]
    assert len(x["remove"]) == 19 and x["restrict"] == ["com.miui.cleaner", "com.miui.weather2"]
    assert "com.miui.msa.global" in x["remove"]


def test_remove_has_undo():
    a = load_rulebook().actions
    assert a["remove"]["undo"].startswith("cmd package install-existing")
    assert "--user 0" in a["remove"]["command"] and "--user 0" in a["restrict"]["command"]


def test_catalog_ids():
    assert set(load_rulebook().actions) == {"remove", "restrict", "anim_half", "trim_caches", "fstrim", "recompile"}


def test_protected_core_packages():
    rb = load_rulebook()
    assert is_protected(rb, "com.android.phone")
    assert is_protected(rb, "com.android.providers.telephony")
    assert not is_protected(rb, "com.miui.msa.global")


def test_brand_detect_values():
    b = load_rulebook().brands
    assert b["xiaomi"].detect == ["xiaomi", "redmi", "poco"] and b["pixel"].detect == ["google"]
    assert b["xiaomi"].skin_props == ["ro.mi.os.version.incremental", "ro.miui.ui.version.name"]
    assert len(b["xiaomi"].clean_paths) == 3


def test_bad_brand_file_rejected(tmp_path):
    root = _copy(tmp_path)
    f = root / "brands" / "xiaomi.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["status"] = "great"
    f.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ValueError, match="xiaomi"):
        load_rulebook(root)


def test_protected_in_override_rejected(tmp_path):
    root = _copy(tmp_path)
    f = root / "overrides.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["brands"]["xiaomi"]["remove"].append("com.android.phone")
    f.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ValueError, match="com.android.phone"):
        load_rulebook(root)


def test_bad_action_kind_rejected(tmp_path):
    root = _copy(tmp_path)
    f = root / "actions.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["remove"]["kind"] = "delete"
    f.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ValueError, match="actions"):
        load_rulebook(root)


def test_source_md_has_commit():
    assert "commit" in (ROOT / "rulebook/SOURCE.md").read_text(encoding="utf-8").lower()
