"""Rank suggestions: severity x benefit x (1 - risk penalty) x (1 - time penalty)."""
from __future__ import annotations

from typing import Callable

from .suggest import Suggestion

SEVERITY_WEIGHT = {"high": 1.0, "medium": 0.6, "low": 0.3}
RISK_PENALTY = {"safe": 0.0, "caution": 0.15}
OTHER_RISK_PENALTY = 0.4
MAX_TIME_PENALTY = 0.2


def risk_penalty(risk: str) -> float:
    return RISK_PENALTY.get(risk, OTHER_RISK_PENALTY)


def time_penalty(timeout: int) -> float:
    return min(MAX_TIME_PENALTY, max(0, timeout) / 9000)


def score(s: Suggestion, benefit: float) -> float:
    sev = SEVERITY_WEIGHT.get(s.severity, 0.3)
    return round(sev * benefit * (1 - risk_penalty(s.risk)) * (1 - time_penalty(s.timeout)), 4)


def explain(s: Suggestion, benefit: float, learned: bool) -> str:
    what = s.title
    if s.packages:
        what += f" ({len(s.packages)} app{'s' if len(s.packages) != 1 else ''})"
    because = ", ".join(f.replace("_", " ") for f in s.findings)
    source = "helped on this phone before" if learned and benefit >= 0.5 else \
        "did not help much on this phone" if learned else "usually helps"
    tail = "" if s.reversible else "; can't be undone, but changes no user data"
    return f"{what}: {because}; {source} ({round(benefit * 100)}%){tail}."


def rank(suggestions: list[Suggestion], benefit_of: Callable[[Suggestion], tuple[float, bool]]) -> list[Suggestion]:
    """benefit_of returns (benefit 0-1, learned?) for a suggestion."""
    for s in suggestions:
        b, learned = benefit_of(s)
        s.score = score(s, b)
        s.why = explain(s, b, learned)
    return sorted(suggestions, key=lambda s: (-s.score, s.action))
