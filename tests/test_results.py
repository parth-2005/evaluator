from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from evaluator.contracts.evidence import Evidence
from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EscalationAction,
    FormatLabel,
    GroundednessLabel,
    ScoreLabel,
    Tolerance,
)
from evaluator.contracts.results import (
    CompletenessReport,
    EscalationDecision,
    FormatCheckResult,
    ObjectiveFieldResult,
    SubjectiveFieldResult,
)


def test_objective_unverified_carries_no_evidence_is_legal() -> None:
    # Fetch failure path: UNVERIFIED + low confidence + no evidence.
    r = ObjectiveFieldResult(
        field_name="total_citations",
        claimed_value=80000,
        label=AccuracyLabel.UNVERIFIED,
        confidence=ConfidenceLabel.LOW,
        tolerance_used=Tolerance.ORDER_OF_MAGNITUDE,
        reason="OpenAlex fetch timed out",
    )
    assert r.label is AccuracyLabel.UNVERIFIED
    assert r.evidence == []


def test_objective_with_evidence() -> None:
    ev = Evidence(
        source_name="openalex",
        source_url="https://api.openalex.org/authors/A123",
        fetched_at=datetime.now(UTC),
        supporting_value=82500,
        tolerance_band="±20%",
    )
    r = ObjectiveFieldResult(
        field_name="total_citations",
        claimed_value=80000,
        verified_value=82500,
        label=AccuracyLabel.TRUE,
        confidence=ConfidenceLabel.HIGH,
        tolerance_used=Tolerance.NUMERIC_PCT,
        evidence=[ev],
    )
    assert r.evidence[0].source_name == "openalex"
    assert r.verified_value == 82500


def test_subjective_requires_rationale() -> None:
    r = SubjectiveFieldResult(
        field_name="relevance_score",
        claimed_score="Medium-High",
        assessed_score=ScoreLabel.MEDIUM_HIGH,
        groundedness=GroundednessLabel.WELL_GROUNDED,
        confidence=ConfidenceLabel.HIGH,
        rationale="Verified papers cover SOH/RUL for second-life batteries.",
    )
    assert r.groundedness is GroundednessLabel.WELL_GROUNDED


def test_subjective_empty_rationale_rejected() -> None:
    with pytest.raises(ValidationError):
        SubjectiveFieldResult(
            field_name="x",
            groundedness=GroundednessLabel.UNSUPPORTED,
            confidence=ConfidenceLabel.LOW,
            rationale="",
        )


def test_format_check_result() -> None:
    f = FormatCheckResult(field_name="year_founded", label=FormatLabel.INVALID, reason="not 4 digits")
    assert f.label is FormatLabel.INVALID


def test_completeness_report() -> None:
    c = CompletenessReport(
        required_total=20, required_filled=15, computed=0.75, claimed=0.92, mismatch=True
    )
    assert c.mismatch is True


def test_escalation_decision() -> None:
    e = EscalationDecision(
        field_name="h_index",
        action=EscalationAction.ROUTE_TO_HUMAN,
        threshold_used=0.9,
        reason="confidence low",
    )
    assert e.action is EscalationAction.ROUTE_TO_HUMAN
