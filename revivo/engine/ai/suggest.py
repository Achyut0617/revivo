"""Build fix suggestions for the findings, using only the action catalog and the phone's selection.

Safety gate: an action must exist in rb.actions and apply to this brand; remove/restrict suggestions
carry only packages that select_packages() ticked for this phone and that are not protected.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from ..rulebook import Rulebook, is_protected
from .findings import Finding

PACKAGE_KINDS = ("remove", "restrict")


@dataclass
class Suggestion:
    action: str
    title: str
    packages: list[str]
    findings: list[str]
    prior: float
    risk: str
    reversible: bool
    timeout: int
    severity: str = "low"
    score: float = 0.0
    why: str = ""
    hints: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _applies(action: dict, brand_id: str) -> bool:
    brands = action.get("brands", "all")
    return brands == "all" or brand_id in brands


def _packages(rb: Rulebook, selection, kind: str) -> list[str]:
    if selection is None:
        return []
    return sorted(c.package for c in selection.ticked if c.action == kind and not is_protected(rb, c.package))


def build_suggestions(findings: list[Finding], rb: Rulebook, selection, brand_id: str) -> list[Suggestion]:
    out: dict[str, Suggestion] = {}
    rank = {"high": 0, "medium": 1, "low": 2}
    for f in findings:
        rem = rb.remedies.get(f.id)
        if not rem or not f.fixable:
            continue
        for r in rem["actions"]:
            aid = r["action"]
            a = rb.actions.get(aid)
            if a is None or not _applies(a, brand_id):
                continue
            kind = a["kind"]
            pkgs = _packages(rb, selection, kind) if kind in PACKAGE_KINDS else []
            if kind in PACKAGE_KINDS and not pkgs:
                continue  # nothing ticked for this phone: no empty suggestion
            s = out.get(aid)
            if s is None:
                out[aid] = Suggestion(aid, a["title"], pkgs, [f.id], float(r["prior"]), a["risk"],
                                      bool(a["reversible"]), int(a["timeout"]), f.severity)
            else:
                if f.id not in s.findings:
                    s.findings.append(f.id)
                s.prior = max(s.prior, float(r["prior"]))
                if rank[f.severity] < rank[s.severity]:
                    s.severity = f.severity
    return list(out.values())


def hints_for(findings: list[Finding], rb: Rulebook) -> list[str]:
    seen: list[str] = []
    for f in findings:
        for h in (rb.remedies.get(f.id) or {}).get("hints", []):
            if h not in seen:
                seen.append(h)
    return seen
