from __future__ import annotations

from datetime import UTC, datetime

import pytest

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    EscalationAction,
    FormatLabel,
    Tolerance,
)
from evaluator.contracts.results import (
    CompletenessReport,
    EscalationDecision,
    FormatCheckResult,
)
from evaluator.feedback import FeedbackStore


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


def test_record_intermediate_raw_payload() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher", entity_id="e1")
    s.record_intermediate(
        run_id=rid,
        kind="custom_kind",
        name="some_field",
        payload={"foo": "bar"},
        entity_id="e1",
        entity_name="Alice",
    )
    rows = s.list_intermediate(run_id=rid, kind="custom_kind")
    assert len(rows) == 1
    assert rows[0].payload == {"foo": "bar"}
    assert rows[0].entity_name == "Alice"


def test_record_format_check_round_trip() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    r = FormatCheckResult(field_name="h_index", label=FormatLabel.VALID, reason=None)
    s.record_format_check(
        run_id=rid, entity_id="e1", entity_name="Alice", result=r
    )
    rows = s.list_intermediate(run_id=rid, kind="format_check")
    assert len(rows) == 1
    assert rows[0].name == "h_index"
    assert rows[0].payload["label"] == "valid"


def test_record_completeness_round_trip() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    cr = CompletenessReport(
        required_total=50, required_filled=44, computed=0.88, claimed=1.0, mismatch=True
    )
    s.record_completeness(
        run_id=rid, entity_id="e1", entity_name="Alice", report=cr
    )
    rows = s.list_intermediate(run_id=rid, kind="completeness")
    assert rows[0].payload["mismatch"] is True
    assert rows[0].payload["computed"] == 0.88


def test_record_escalation_round_trip() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    d = EscalationDecision(
        field_name="h_index",
        action=EscalationAction.ROUTE_TO_HUMAN,
        threshold_used=1.0,
        reason="default conservative",
    )
    s.record_escalation(
        run_id=rid, entity_id="e1", entity_name="Alice", decision=d
    )
    rows = s.list_intermediate(run_id=rid, kind="escalation")
    assert rows[0].name == "h_index"
    assert rows[0].payload["action"] == "route_to_human"


def test_record_entity_error_round_trip() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    s.record_entity_error(
        run_id=rid,
        entity_id="e1",
        entity_name="Alice",
        error=RuntimeError("kaboom"),
        traceback_str="Traceback (most recent call last):\n  ...\nRuntimeError: kaboom",
    )
    rows = s.list_intermediate(run_id=rid, kind="entity_error")
    assert rows[0].entity_name == "Alice"
    assert rows[0].payload["type"] == "RuntimeError"
    assert "kaboom" in rows[0].payload["message"]
    assert "kaboom" in rows[0].payload["traceback"]


def test_record_run_summary_round_trip() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="batch")
    summary = {"total_entities": 3, "auto_approved_total": 5, "routed_to_human_total": 10}
    s.record_run_summary(run_id=rid, summary_dict=summary)
    rows = s.list_intermediate(run_id=rid, kind="run_summary")
    assert rows[0].payload == summary


def test_list_intermediate_filters_by_kind() -> None:
    s = FeedbackStore()
    rid = s.record_run(entity_type="researcher")
    s.record_intermediate(run_id=rid, kind="a", payload={"i": 1})
    s.record_intermediate(run_id=rid, kind="b", payload={"i": 2})
    s.record_intermediate(run_id=rid, kind="a", payload={"i": 3})

    assert len(s.list_intermediate(run_id=rid)) == 3
    assert len(s.list_intermediate(run_id=rid, kind="a")) == 2
    assert len(s.list_intermediate(run_id=rid, kind="b")) == 1
