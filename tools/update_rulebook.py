"""Refresh rulebook/uad_lists.json from UAD-ng (GPL-3.0) and record the pinned commit.

Usage: python tools/update_rulebook.py [commit-sha]   (default: latest commit on main)
Prints how many packages were added, removed, or changed removal tier.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

REPO = "Universal-Debloater-Alliance/universal-android-debloater-next-generation"
LIST_PATH = "resources/assets/uad_lists.json"
ROOT = Path(__file__).resolve().parent.parent / "rulebook"


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "revivo-rulebook-updater"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def latest_commit() -> tuple[str, str]:
    data = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits/main"))
    return data["sha"], data["commit"]["committer"]["date"]


def diff(old: dict, new: dict) -> tuple[int, int, int]:
    added = len(new.keys() - old.keys())
    removed = len(old.keys() - new.keys())
    changed = sum(1 for k in new.keys() & old.keys() if new[k].get("removal") != old[k].get("removal"))
    return added, removed, changed


def main(argv: list[str]) -> None:
    if len(argv) > 1:
        sha, when = argv[1], "unknown"
    else:
        sha, when = latest_commit()
    raw = _get(f"https://raw.githubusercontent.com/{REPO}/{sha}/{LIST_PATH}")
    new = json.loads(raw)
    target = ROOT / "uad_lists.json"
    old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    target.write_text(json.dumps(new, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    (ROOT / "SOURCE.md").write_text(
        "# Rulebook data sources\n\n"
        "## uad_lists.json\n"
        f"- Source: https://github.com/{REPO} (`{LIST_PATH}`)\n"
        f"- Commit: `{sha}` (committed {when})\n"
        f"- Vendored on: {date.today().isoformat()}\n"
        "- Licence: GPL-3.0 (Universal Android Debloater Next Generation contributors)\n"
        f"- Packages: {len(new)}\n\n"
        "Refresh with `python tools/update_rulebook.py`.\n\n"
        "## Everything else in rulebook/\n"
        "Written by the Revivo project (GPL-3.0). `overrides.json` holds the lists tested on real phones.\n",
        encoding="utf-8")
    a, r, c = diff(old, new)
    print(f"UAD-ng {sha[:7]}: {len(new)} packages (+{a} added, -{r} removed, {c} changed tier)")


if __name__ == "__main__":
    main(sys.argv)
