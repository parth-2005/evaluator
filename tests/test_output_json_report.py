from __future__ import annotations

import json
from datetime import UTC, datetime

from evaluator.contracts.evidence import Evidence
from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    EscalationAction,
    GroundednessLabel,
    ScoreLabel,
    Tolerance,
)
from evaluator.contracts.results import (
    CompletenessReport,
    EscalationDecision,
    ObjectiveFieldResult,
    SubjectiveFieldResult,
)
from evaluator.output import render_entity_report


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


def _obj(label, confidence):
    return ObjectiveFieldResult(
        field_name="h_index",
        claimed_value=120,
        verified_value=125,
        label=label,
        confidence=confidence,
        tolerance_used=Tolerance.NUMERIC_PCT,
        evidence=[
            Evidence(
                source_name="openalex",
                source_url="https://api.openalex.org/x",
                fetched_at=_now(),
                supporting_value=125,
            )
        ],
        computed_at=_now(),
    )


def _sub():
    return SubjectiveFieldResult(
        field_name="relevance_score",
        claimed_score="HIGH",
        assessed_score=ScoreLabel.HIGH,
        groundedness=GroundednessLabel.WELL_GROUNDED,
        confidence=ConfidenceLabel.HIGH,
        rationale="evidence aligns",
        computed_at=_now(),
    )


def test_report_shape() -> None:
    rep = render_entity_report(
        entity_type=EntityType.RESEARCHER,
        name="Richard Braatz",
        entity_id="e1",
        query_id="q1",
        topic_area="EV batteries",
        objective_results=[_obj(AccuracyLabel.TRUE, ConfidenceLabel.HIGH)],
        subjective_results=[_sub()],
        escalations=[
            EscalationDecision(
                field_name="h_index",
                action=EscalationAction.AUTO_APPROVE,
                threshold_used=0.8,
                reason="confidence ok",
            ),
            EscalationDecision(
                field_name="relevance_score",
                action=EscalationAction.ROUTE_TO_HUMAN,
                threshold_used=1.0,
                reason="default conservative",
            ),
        ],
        completeness=CompletenessReport(
            required_total=50, required_filled=47, computed=0.94, claimed=0.92, mismatch=False
        ),
    )
    assert rep.entity_type == "researcher"
    assert rep.name == "Richard Braatz"
    assert rep.counts == {
        "objective_total": 1,
        "subjective_total": 1,
        "auto_approved": 1,
        "routed_to_human": 1,
    }
    # Round-trip through JSON
    text = json.dumps(rep.to_dict())
    d = json.loads(text)
    assert d["completeness"]["computed"] == 0.94
    assert d["objective"][0]["label"] == "TRUE"


def test_report_handles_no_completeness() -> None:
    rep = render_entity_report(
        entity_type=EntityType.STARTUP,
        name="Recurrent",
    )
    assert rep.completeness is None
    assert rep.counts["objective_total"] == 0
    assert rep.counts["routed_to_human"] == 0


def test_report_serializes_datetimes_via_pydantic_mode_json() -> None:
    rep = render_entity_report(
        entity_type=EntityType.RESEARCHER,
        name="X",
        objective_results=[_obj(AccuracyLabel.TRUE, ConfidenceLabel.HIGH)],
    )
    # The mode="json" dump turns datetimes into ISO strings — must be JSON-serializable.
    text = json.dumps(rep.to_dict())
    assert "2026-06-24" in text
