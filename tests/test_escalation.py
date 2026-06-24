from __future__ import annotations

from datetime import UTC, datetime

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    EscalationAction,
    GroundednessLabel,
    ScoreLabel,
    Tolerance,
)
from evaluator.contracts.results import ObjectiveFieldResult, SubjectiveFieldResult
from evaluator.feedback import FieldKind, ThresholdTable, decide_escalation


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


def _obj(label, confidence):
    return ObjectiveFieldResult(
        field_name="h_index",
        label=label,
        confidence=confidence,
        tolerance_used=Tolerance.NUMERIC_PCT,
        computed_at=_now(),
    )


def _sub(grounded, confidence):
    return SubjectiveFieldResult(
        field_name="relevance_score",
        groundedness=grounded,
        confidence=confidence,
        rationale="x",
        computed_at=_now(),
    )


def test_unverified_always_routes_to_human() -> None:
    t = ThresholdTable()
    # Even at threshold 0.0, UNVERIFIED routes (SPEC §11).
    t.set(EntityType.RESEARCHER, FieldKind.OBJECTIVE, 0.0)
    d = decide_escalation(
        entity_type=EntityType.RESEARCHER,
        result=_obj(AccuracyLabel.UNVERIFIED, ConfidenceLabel.HIGH),
        thresholds=t,
    )
    assert d.action is EscalationAction.ROUTE_TO_HUMAN
    assert "UNVERIFIED" in d.reason


def test_unsupported_subjective_always_routes() -> None:
    t = ThresholdTable()
    t.set(EntityType.RESEARCHER, FieldKind.SUBJECTIVE, 0.0)
    d = decide_escalation(
        entity_type=EntityType.RESEARCHER,
        result=_sub(GroundednessLabel.UNSUPPORTED, ConfidenceLabel.HIGH),
        thresholds=t,
    )
    assert d.action is EscalationAction.ROUTE_TO_HUMAN
    assert "UNSUPPORTED" in d.reason


def test_default_threshold_routes_high_confidence_to_human() -> None:
    # Default 1.0; HIGH (0.9) doesn't meet -> route.
    t = ThresholdTable()
    d = decide_escalation(
        entity_type=EntityType.RESEARCHER,
        result=_obj(AccuracyLabel.TRUE, ConfidenceLabel.HIGH),
        thresholds=t,
    )
    assert d.action is EscalationAction.ROUTE_TO_HUMAN


def test_lowered_threshold_auto_approves() -> None:
    t = ThresholdTable()
    t.set(EntityType.RESEARCHER, FieldKind.OBJECTIVE, 0.8)
    d = decide_escalation(
        entity_type=EntityType.RESEARCHER,
        result=_obj(AccuracyLabel.TRUE, ConfidenceLabel.HIGH),
        thresholds=t,
    )
    assert d.action is EscalationAction.AUTO_APPROVE
    assert d.threshold_used == 0.8


def test_subjective_well_grounded_auto_approves_when_threshold_met() -> None:
    t = ThresholdTable()
    t.set(EntityType.STARTUP, FieldKind.SUBJECTIVE, 0.5)
    d = decide_escalation(
        entity_type=EntityType.STARTUP,
        result=_sub(GroundednessLabel.WELL_GROUNDED, ConfidenceLabel.HIGH),
        thresholds=t,
    )
    assert d.action is EscalationAction.AUTO_APPROVE
