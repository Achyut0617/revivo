import json
import shutil
from pathlib import Path

import pytest

from revivo.engine.ai.findings import DETECTORS, find_problems
from revivo.engine.rulebook import load_rulebook

ROOT = Path(__file__).resolve().parent.parent
RB = load_rulebook()


def _copy(tmp_path) -> Path:
    dst = tmp_path / "rulebook"
    shutil.copytree(ROOT / "rulebook", dst)
    return dst


def _edit(root, fn):
    f = root / "remedies.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    fn(d)
    f.write_text(json.dumps(d), encoding="utf-8")


def test_every_remedy_action_is_in_catalog():
    for rem in RB.remedies.values():
        for r in rem["actions"]:
            assert r["action"] in RB.actions


def test_every_finding_has_a_remedy_entry():
    everything = {"storage_pct": 99, "battery_capacity_pct": 10, "battery": {"temp_c": 50.0},
                  "thermal_status": 4, "ram_total_kb": 100, "ram_avail_kb": 1, "anim": {"a": 1.0},
                  "bloat_present": ["x"], "top_apps": [("big", 5 * 1024 ** 3)]}
    found = {f.id for f in find_problems(everything)}
    assert len(found) == len(DETECTORS)
    assert found <= set(RB.remedies)


def test_unfixable_findings_have_no_actions():
    assert RB.remedies["battery_worn"]["actions"] == []
    assert RB.remedies["huge_app"]["actions"] == []


def test_unknown_action_rejected(tmp_path):
    root = _copy(tmp_path)
    _edit(root, lambda d: d["bloat"]["actions"].append({"action": "factory_reset", "prior": 0.9}))
    with pytest.raises(ValueError, match="unknown action 'factory_reset'"):
        load_rulebook(root)


def test_prior_out_of_range_rejected(tmp_path):
    root = _copy(tmp_path)
    _edit(root, lambda d: d["bloat"]["actions"][0].update(prior=1.5))
    with pytest.raises(ValueError, match="remedies"):
        load_rulebook(root)
