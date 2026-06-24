"""Per-field escalation decision (SPEC §11).

> confidence >= threshold[entity_type][field_type] AND label != UNVERIFIED
>   -> auto_approve, else route_to_human

This module is the single source of truth for that rule so the workflow
and any future tooling agree on what auto-approves vs. parks.
"""

from __future__ import annotations

from ..contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    EscalationAction,
    GroundednessLabel,
)
from ..contracts.results import (
    EscalationDecision,
    ObjectiveFieldResult,
    SubjectiveFieldResult,
)
from .thresholds import FieldKind, ThresholdTable


def decide_escalation(
    *,
    entity_type: EntityType,
    result: ObjectiveFieldResult | SubjectiveFieldResult,
    thresholds: ThresholdTable,
) -> EscalationDecision:
    """Returns an `EscalationDecision` for the result.

    Hard routes-to-human:
      - Objective `UNVERIFIED` (absence is never auto-approved).
      - Subjective `UNSUPPORTED` (no grounded opinion).
    Otherwise apply the (entity_type, field_kind) threshold to the
    confidence.
    """
    if isinstance(result, ObjectiveFieldResult):
        kind = FieldKind.OBJECTIVE
        # SPEC §11: UNVERIFIED never auto-approves.
        if result.label is AccuracyLabel.UNVERIFIED:
            return EscalationDecision(
                field_name=result.field_name,
                action=EscalationAction.ROUTE_TO_HUMAN,
                threshold_used=thresholds.get(entity_type, kind),
                reason="objective label is UNVERIFIED",
            )
        confidence = result.confidence
    else:
        kind = FieldKind.SUBJECTIVE
        if result.groundedness is GroundednessLabel.UNSUPPORTED:
            return EscalationDecision(
                field_name=result.field_name,
                action=EscalationAction.ROUTE_TO_HUMAN,
                threshold_used=thresholds.get(entity_type, kind),
                reason="subjective groundedness is UNSUPPORTED",
            )
        confidence = result.confidence

    meets = thresholds.confidence_meets_threshold(entity_type, kind, confidence)
    threshold = thresholds.get(entity_type, kind)
    if meets:
        return EscalationDecision(
            field_name=result.field_name,
            action=EscalationAction.AUTO_APPROVE,
            threshold_used=threshold,
            reason=(
                f"confidence={confidence.value} meets threshold {threshold:.2f} "
                f"for ({entity_type.value}, {kind.value})"
            ),
        )
    return EscalationDecision(
        field_name=result.field_name,
        action=EscalationAction.ROUTE_TO_HUMAN,
        threshold_used=threshold,
        reason=(
            f"confidence={confidence.value} below threshold {threshold:.2f} "
            f"for ({entity_type.value}, {kind.value})"
        ),
    )
