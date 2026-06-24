"""Run summary writer (SPEC §13).

Aggregates `EntityReport`s into a single run summary: computed vs claimed
completeness per entity, auto-approved vs routed-to-human counts, flagged
mismatches.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .json_report import EntityReport


@dataclass(frozen=True)
class EntitySummary:
    name: str
    entity_type: str
    auto_approved: int
    routed_to_human: int
    objective_total: int
    subjective_total: int
    computed_completeness: float | None
    claimed_completeness: float | None
    completeness_mismatch: bool


@dataclass(frozen=True)
class RunSummary:
    total_entities: int
    auto_approved_total: int
    routed_to_human_total: int
    completeness_mismatches: tuple[str, ...]
    per_entity: tuple[EntitySummary, ...]

    def to_dict(self) -> dict:
        return {
            "total_entities": self.total_entities,
            "auto_approved_total": self.auto_approved_total,
            "routed_to_human_total": self.routed_to_human_total,
            "completeness_mismatches": list(self.completeness_mismatches),
            "per_entity": [
                {
                    "name": e.name,
                    "entity_type": e.entity_type,
                    "auto_approved": e.auto_approved,
                    "routed_to_human": e.routed_to_human,
                    "objective_total": e.objective_total,
                    "subjective_total": e.subjective_total,
                    "computed_completeness": e.computed_completeness,
                    "claimed_completeness": e.claimed_completeness,
                    "completeness_mismatch": e.completeness_mismatch,
                }
                for e in self.per_entity
            ],
        }


def render_run_summary(reports: Iterable[EntityReport]) -> RunSummary:
    reports = list(reports)
    per_entity: list[EntitySummary] = []
    auto_total = 0
    routed_total = 0
    mismatches: list[str] = []

    for rep in reports:
        c = rep.completeness or {}
        es = EntitySummary(
            name=rep.name,
            entity_type=rep.entity_type,
            auto_approved=int(rep.counts.get("auto_approved", 0)),
            routed_to_human=int(rep.counts.get("routed_to_human", 0)),
            objective_total=int(rep.counts.get("objective_total", 0)),
            subjective_total=int(rep.counts.get("subjective_total", 0)),
            computed_completeness=c.get("computed"),
            claimed_completeness=c.get("claimed"),
            completeness_mismatch=bool(c.get("mismatch", False)),
        )
        per_entity.append(es)
        auto_total += es.auto_approved
        routed_total += es.routed_to_human
        if es.completeness_mismatch:
            mismatches.append(rep.name)

    return RunSummary(
        total_entities=len(reports),
        auto_approved_total=auto_total,
        routed_to_human_total=routed_total,
        completeness_mismatches=tuple(mismatches),
        per_entity=tuple(per_entity),
    )
