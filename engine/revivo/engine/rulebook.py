"""Load and validate the shared JSON rulebook (rulebook/)."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema


@dataclass
class Brand:
    id: str
    display_name: str
    detect: list[str]
    skin_name: str
    skin_props: list[str]
    package_prefixes: list[str]
    quirks: list[dict]
    clean_paths: list[str]
    status: str
    skin_prop_names: dict[str, str] = field(default_factory=dict)


@dataclass
class Rulebook:
    uad: dict[str, dict]
    brands: dict[str, Brand]
    overrides: dict
    protected: frozenset[str]
    protected_prefixes: tuple[str, ...]
    actions: dict[str, dict] = field(default_factory=dict)
    remedies: dict[str, dict] = field(default_factory=dict)


def default_root() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return base / "rulebook"


def is_protected(rb: Rulebook, pkg: str) -> bool:
    return pkg in rb.protected or pkg.startswith(rb.protected_prefixes)


def _load(path: Path, schema_path: Path | None, label: str):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{label}: cannot read {path.name}: {e}") from e
    if schema_path is not None:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        try:
            jsonschema.validate(data, schema)
        except jsonschema.ValidationError as e:
            where = "/".join(str(p) for p in e.absolute_path) or "(top)"
            raise ValueError(f"{label}: {where}: {e.message}") from e
    return data


def load_rulebook(root: Path | None = None) -> Rulebook:
    root = Path(root or default_root())
    sch = root / "schemas"
    brands: dict[str, Brand] = {}
    for f in sorted((root / "brands").glob("*.json")):
        d = _load(f, sch / "brand.schema.json", f"brand {f.stem}")
        if d["id"] != f.stem:
            raise ValueError(f"brand {f.stem}: id '{d['id']}' does not match file name")
        brands[d["id"]] = Brand(d["id"], d["display_name"], [v.lower() for v in d["detect"]],
                                d["skin"]["name"], d["skin"]["props"], d["package_prefixes"],
                                d["quirks"], d["clean_paths"], d["status"],
                                d["skin"].get("prop_names", {}))
    prot = _load(root / "protected.json", sch / "protected.schema.json", "protected")
    rb = Rulebook(
        uad=_load(root / "uad_lists.json", None, "uad_lists"),
        brands=brands,
        overrides=_load(root / "overrides.json", sch / "overrides.schema.json", "overrides"),
        protected=frozenset(prot["packages"]),
        protected_prefixes=tuple(prot["prefixes"]),
        actions=_load(root / "actions.json", sch / "actions.schema.json", "actions"),
        remedies=_load(root / "remedies.json", sch / "remedies.schema.json", "remedies"),
    )
    for bid, lists in rb.overrides["brands"].items():
        if bid not in brands:
            raise ValueError(f"overrides: unknown brand '{bid}'")
        for pkg in lists["remove"] + lists["restrict"]:
            if is_protected(rb, pkg):
                raise ValueError(f"overrides: protected package in {bid} list: {pkg}")
    for aid, a in rb.actions.items():
        if a["reversible"] and not a["undo"]:
            raise ValueError(f"actions: {aid} is reversible but has no undo")
    for fid, rem in rb.remedies.items():
        for r in rem["actions"]:
            if r["action"] not in rb.actions:
                raise ValueError(f"remedies: {fid} names unknown action '{r['action']}'")
    return rb
