from revivo.engine.fixes import FixPlan
from revivo.gui.app import device_from_report, fix_summary, size_text


def test_fix_summary():
    assert fix_summary(FixPlan(["a", "b"], ["c"])) == "2 apps will be removed, 1 restricted"


def test_fix_summary_singular():
    assert fix_summary(FixPlan(["a"], [])) == "1 app will be removed, 0 restricted"


def test_size_text():
    assert size_text(512) == "512 KB" and size_text(2048) == "2.0 MB" and size_text(3 * 1024 * 1024) == "3.00 GB"


def test_device_from_report():
    d = device_from_report({"device": {"brand_id": "xiaomi", "brand_raw": "Redmi", "manufacturer": "Xiaomi",
                                       "model": "m", "android": "13", "skin": "HyperOS", "skin_version": "OS1",
                                       "users": [0], "brand_name": "Xiaomi", "brand_status": "tested"}})
    assert d.brand_id == "xiaomi" and d.users == [0]
