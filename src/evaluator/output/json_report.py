"""Per-entity JSON report (SPEC §13).

`render_entity_report` produces a single JSON-friendly dict per entity
with every objective/subjective field's labels, confidence, verified
value, tolerance, evidence, and the escalation outcome.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from ..contracts.labels import EntityType, EscalationAction
from ..contracts.results import (
    CompletenessReport,
    EscalationDecision,
    ObjectiveFieldResult,
    SubjectiveFieldResult,
)


@dataclass(frozen=True)
class EntityReport:
    """Dataclass mirror of the JSON shape, handy for in-process consumers."""

    entity_type: str
    name: str
    entity_id: str | None
    query_id: str | None
    topic_area: str | None
    objective: list[dict]
    subjective: list[dict]
    escalations: list[dict]
    completeness: dict | None
    counts: dict

    def to_dict(self) -> dict:
        return {
            "entity_type": self.entity_type,
            "name": self.name,
            "entity_id": self.entity_id,
            "query_id": self.query_id,
            "topic_area": self.topic_area,
            "objective": self.objective,
            "subjective": self.subjective,
            "escalations": self.escalations,
            "completeness": self.completeness,
            "counts": self.counts,
        }


def render_entity_report(
    *,
    entity_type: EntityType,
    name: str,
    entity_id: str | None = None,
    query_id: str | None = None,
    topic_area: str | None = None,
    objective_results: Iterable[ObjectiveFieldResult] = (),
    subjective_results: Iterable[SubjectiveFieldResult] = (),
    escalations: Iterable[EscalationDecision] = (),
    completeness: CompletenessReport | None = None,
) -> EntityReport:
    """Bundle a single entity's verification into a JSON-friendly dict.

    `model_dump(mode="json")` handles datetime / enum serialization so
    consumers can `json.dumps(report.to_dict())` straight through.
    """
    obj_list = [r.model_dump(mode="json") for r in objective_results]
    sub_list = [r.model_dump(mode="json") for r in subjective_results]
    esc_list = [e.model_dump(mode="json") for e in escalations]
    counts = {
        "objective_total": len(obj_list),
        "subjective_total": len(sub_list),
        "auto_approved": sum(
            1 for e in escalations if e.action is EscalationAction.AUTO_APPROVE
        ),
        "routed_to_human": sum(
            1 for e in escalations if e.action is EscalationAction.ROUTE_TO_HUMAN
        ),
    }
    return EntityReport(
        entity_type=entity_type.value,
        name=name,
        entity_id=entity_id,
        query_id=query_id,
        topic_area=topic_area,
        objective=obj_list,
        subjective=sub_list,
        escalations=esc_list,
        completeness=(
            completeness.model_dump(mode="json") if completeness is not None else None
        ),
        counts=counts,
    )
