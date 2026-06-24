from __future__ import annotations

from datetime import UTC, datetime

import pytest

from evaluator.contracts.evidence import Evidence
from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    GroundednessLabel,
    ScoreLabel,
    Tolerance,
)
from evaluator.contracts.results import ObjectiveFieldResult, SubjectiveFieldResult
from evaluator.feedback import FeedbackStore


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


def test_record_run_returns_id() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher", entity_id="e1", topic_area="X")
    assert isinstance(rid, str) and len(rid) > 0


def test_record_objective_and_human_label_links() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    obj = ObjectiveFieldResult(
        field_name="h_index",
        claimed_value=120,
        verified_value=125,
        label=AccuracyLabel.TRUE,
        confidence=ConfidenceLabel.HIGH,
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
    fid = s.record_objective_result(run_id=rid, entity_type="researcher", result=obj)
    s.record_human_label(
        field_result_id=fid,
        human_label="TRUE",
        human_verified_value=125,
        human_confidence="high",
        reviewer_id="alice",
    )
    pairs = s.pairs_for_calibration(entity_type="researcher", field_kind="objective")
    assert pairs == [("TRUE", "high", "TRUE")]


def test_record_subjective_then_calibration_pair() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="startup")
    sub = SubjectiveFieldResult(
        field_name="relevance_score",
        claimed_score="HIGH",
        assessed_score=ScoreLabel.HIGH,
        groundedness=GroundednessLabel.WELL_GROUNDED,
        confidence=ConfidenceLabel.HIGH,
        rationale="evidence aligns",
        computed_at=_now(),
    )
    fid = s.record_subjective_result(run_id=rid, entity_type="startup", result=sub)
    s.record_human_label(
        field_result_id=fid,
        human_label="well_grounded",
        human_confidence="high",
    )
    pairs = s.pairs_for_calibration(entity_type="startup", field_kind="subjective")
    assert pairs == [("well_grounded", "high", "well_grounded")]


def test_pairs_empty_when_no_human_labels() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    obj = ObjectiveFieldResult(
        field_name="x",
        label=AccuracyLabel.UNVERIFIED,
        confidence=ConfidenceLabel.LOW,
        computed_at=_now(),
    )
    s.record_objective_result(run_id=rid, entity_type="researcher", result=obj)
    assert s.pairs_for_calibration(entity_type="researcher", field_kind="objective") == []


def test_list_field_results_for_run() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    for i in range(3):
        s.record_objective_result(
            run_id=rid,
            entity_type="researcher",
            result=ObjectiveFieldResult(
                field_name=f"f{i}",
                label=AccuracyLabel.TRUE,
                confidence=ConfidenceLabel.HIGH,
                computed_at=_now(),
            ),
        )
    rows = s.list_field_results(rid)
    assert len(rows) == 3
    assert {r.field_name for r in rows} == {"f0", "f1", "f2"}


def test_calibration_snapshot_round_trip() -> None:
    s = FeedbackStore()
    s.record_calibration_snapshot(
        entity_type="researcher",
        field_kind="objective",
        ece=0.05,
        accuracy=0.90,
        n=100,
        threshold=0.8,
    )
    snap = s.latest_calibration(entity_type="researcher", field_kind="objective")
    assert snap is not None
    assert snap.threshold == 0.8
    assert snap.n == 100
