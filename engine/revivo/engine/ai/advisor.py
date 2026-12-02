"""One call from a CHECK report to ranked, explained, catalog-safe advice."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..rulebook import Rulebook
from .findings import Finding, find_problems
from .learn import benefit
from .rank import rank
from .suggest import PACKAGE_KINDS, Suggestion, build_suggestions, hints_for


@dataclass
class Advice:
    findings: list[Finding]
    suggestions: list[Suggestion]
    hints: list[str] = field(default_factory=list)

    @property
    def plan(self) -> dict:
        """Body ready for POST /fix (same shape as FixPlan): every suggestion, best first."""
        remove, restrict, actions = [], [], []
        for s in self.suggestions:
            if s.action == "remove":
                remove += s.packages
            elif s.action == "restrict":
                restrict += s.packages
            else:
                actions.append(s.action)
        return {"remove": sorted(set(remove)), "restrict": sorted(set(restrict)), "actions": actions}

    def to_dict(self) -> dict:
        return {"findings": [f.to_dict() for f in self.findings],
                "suggestions": [s.to_dict() for s in self.suggestions],
                "hints": list(self.hints), "plan": self.plan}


def advise(report: dict, rb: Rulebook, selection, profile: dict | None = None,
           min_score: float = 0.0) -> Advice:
    brand_id = (report.get("device") or {}).get("brand_id", "unknown")
    findings = find_problems(report)
    sugg = build_suggestions(findings, rb, selection, brand_id)
    prof = profile or {}
    ranked = rank(sugg, lambda s: benefit(prof, s.action, s.prior))
    # defence in depth: build_suggestions already guarantees both conditions
    kept = [s for s in ranked if s.score > min_score and s.action in rb.actions
            and (s.action in PACKAGE_KINDS or not s.packages)]
    return Advice(findings, kept, hints_for(findings, rb))
