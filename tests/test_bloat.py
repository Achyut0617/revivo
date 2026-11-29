import pytest
from phone_doctor.bloat import load_bloat, PROTECTED


def test_bundled_list_loads():
    assert any(e["package"] == "com.miui.msa.global" for e in load_bloat())


def test_bundled_list_has_no_protected():
    assert not {e["package"] for e in load_bloat()} & PROTECTED


def test_protected_rejected(tmp_path):
    p = tmp_path / "b.json"
    p.write_text('[{"package":"com.android.phone","action":"remove","reason":"x"}]')
    with pytest.raises(ValueError, match="com.android.phone"):
        load_bloat(p)


def test_provider_prefix_rejected(tmp_path):
    p = tmp_path / "b.json"
    p.write_text('[{"package":"com.android.providers.telephony","action":"remove","reason":"x"}]')
    with pytest.raises(ValueError):
        load_bloat(p)


def test_bad_action_rejected(tmp_path):
    p = tmp_path / "b.json"
    p.write_text('[{"package":"com.x","action":"delete","reason":"x"}]')
    with pytest.raises(ValueError):
        load_bloat(p)
