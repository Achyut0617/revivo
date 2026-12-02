"""Choose which installed apps FIX offers, following the user-approved selection policy.

Candidates = installed for user 0 - protected - UAD Expert/Unsafe.
  tested brand   : ticked = exactly the brand's overrides.json lists
  community brand: ticked = UAD Recommended with the brand's prefixes + Carrier Recommended
  unknown brand  : ticked = nothing
Anything ticked whose UAD neededBy names an installed app that stays is unticked with a warning.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .detect import DeviceInfo
from .rulebook import Rulebook, is_protected

SHOWN = ("Recommended", "Advanced")


@dataclass
class Candidate:
    package: str
    action: str  # remove | restrict
    source: str  # tested | uad
    removal: str
    description: str
    warning: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Selection:
    ticked: list[Candidate]
    unticked: list[Candidate]


def _first_line(text: str) -> str:
    return (text or "").strip().splitlines()[0] if (text or "").strip() else ""


def select_packages(rb: Rulebook, device: DeviceInfo, installed: list[str]) -> Selection:
    have = set(installed)
    brand = rb.brands.get(device.brand_id)
    notes = rb.overrides.get("notes", {})
    tested = rb.overrides["brands"].get(device.brand_id) if brand and brand.status == "tested" else None

    cands: dict[str, Candidate] = {}
    tick: set[str] = set()

    if tested is not None:
        for action in ("remove", "restrict"):
            for pkg in tested[action]:
                if pkg in have and not is_protected(rb, pkg):
                    entry = rb.uad.get(pkg, {})
                    cands[pkg] = Candidate(pkg, action, "tested", entry.get("removal", "Tested"),
                                           notes.get(pkg) or _first_line(entry.get("description", "")))
                    tick.add(pkg)

    prefixes = tuple(brand.package_prefixes) if brand else ()
    for pkg in sorted(have):
        entry = rb.uad.get(pkg)
        if pkg in cands or entry is None or entry.get("removal") not in SHOWN or is_protected(rb, pkg):
            continue
        cands[pkg] = Candidate(pkg, "remove", "uad", entry["removal"], _first_line(entry.get("description", "")))
        if (tested is None and brand is not None and entry["removal"] == "Recommended"
                and (pkg.startswith(prefixes) or entry.get("list") == "Carrier")):
            tick.add(pkg)

    def kept_dependents(pkg: str) -> list[str]:
        needed = rb.uad.get(pkg, {}).get("neededBy", [])
        return sorted(p for p in needed if p in have and p not in tick)

    changed = True
    while changed:  # unticking one app can make another one's dependent stay
        changed = False
        for pkg in sorted(tick):
            if kept_dependents(pkg):
                tick.discard(pkg)
                changed = True

    for pkg, c in cands.items():
        deps = kept_dependents(pkg)
        if deps:
            c.warning = "Needed by " + ", ".join(deps) + " (installed and not being removed)"

    ticked = [cands[p] for p in sorted(cands) if p in tick]
    unticked = [cands[p] for p in sorted(cands) if p not in tick]
    return Selection(ticked, unticked)
