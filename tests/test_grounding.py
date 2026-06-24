from __future__ import annotations

from datetime import UTC, datetime

from evaluator.contracts.evidence import Evidence
from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    Tolerance,
)
from evaluator.contracts.results import ObjectiveFieldResult
from evaluator.engines import (
    build_subjective_prompt,
    subjective_system_prompt,
    summarize_objective_evidence,
)


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


def _verified(field, claim, verified, label=AccuracyLabel.TRUE, source="openalex"):
    return ObjectiveFieldResult(
        field_name=field,
        claimed_value=claim,
        verified_value=verified,
        label=label,
        confidence=ConfidenceLabel.HIGH,
        tolerance_used=Tolerance.NUMERIC_PCT,
        evidence=[
            Evidence(
                source_name=source,
                source_url=f"https://example.com/{field}",
                fetched_at=_now(),
                supporting_value=verified,
            )
        ],
        computed_at=_now(),
    )


def _unverified(field, reason="fetch failed"):
    return ObjectiveFieldResult(
        field_name=field,
        claimed_value=None,
        label=AccuracyLabel.UNVERIFIED,
        confidence=ConfidenceLabel.LOW,
        reason=reason,
        computed_at=_now(),
    )


def test_summarize_renders_verified_rows() -> None:
    text = summarize_objective_evidence([
        _verified("h_index", 100, 105),
        _verified("total_citations", 80000, 82500),
    ])
    assert "h_index" in text
    assert "total_citations" in text
    assert "TRUE" in text
    assert "openalex" in text


def test_summarize_drops_unverified_by_default() -> None:
    text = summarize_objective_evidence([_verified("a", 1, 1), _unverified("b")])
    assert "a:" in text
    assert "b:" not in text


def test_summarize_includes_unverified_when_asked() -> None:
    text = summarize_objective_evidence(
        [_unverified("missing_field", reason="404 from openalex")],
        include_unverified=True,
    )
    assert "missing_field" in text
    assert "UNVERIFIED" in text


def test_summarize_empty_returns_placeholder() -> None:
    text = summarize_objective_evidence([])
    assert "no verified evidence" in text.lower()


def test_summarize_respects_max_items() -> None:
    rows = [_verified(f"f{i}", i, i) for i in range(60)]
    text = summarize_objective_evidence(rows, max_items=5)
    # 5 + the cap marker line
    assert text.count("\n") == 5


def test_build_prompt_contains_all_sections() -> None:
    prompt = build_subjective_prompt(
        field_name="relevance_score",
        entity_type=EntityType.RESEARCHER,
        entity_name="Richard Braatz",
        claimed_score="HIGH",
        claimed_rationale="published widely on SOH",
        topic_area="Second-life EV batteries",
        objective_results=[_verified("h_index", 100, 105)],
    )
    assert "researcher" in prompt
    assert "Richard Braatz" in prompt
    assert "relevance_score" in prompt
    assert "HIGH" in prompt
    assert "Second-life EV batteries" in prompt
    assert "published widely on SOH" in prompt
    assert "h_index" in prompt
    assert "Do not invent" in prompt


def test_build_prompt_optional_fields_omit_cleanly() -> None:
    prompt = build_subjective_prompt(
        field_name="x",
        entity_type=EntityType.STARTUP,
        entity_name="Y",
        claimed_score=None,
        claimed_rationale=None,
        topic_area=None,
        objective_results=[],
    )
    # No spurious "None" strings, no "Topic area:" line
    assert "Topic area" not in prompt
    assert "Claimed score" not in prompt
    assert "Claimed rationale" not in prompt
    assert "no verified evidence" in prompt.lower()


def test_build_prompt_truncates_long_rationale() -> None:
    long = "X" * 1000
    p = build_subjective_prompt(
        field_name="f",
        entity_type=EntityType.RESEARCHER,
        entity_name="n",
        claimed_score=None,
        claimed_rationale=long,
        topic_area=None,
        objective_results=[],
    )
    # 500-char cap + ellipsis
    assert "X" * 600 not in p
    assert "..." in p


def test_system_prompt_is_stable() -> None:
    s = subjective_system_prompt()
    assert "well_grounded" in s
    assert "partially_grounded" in s
    assert "unsupported" in s
    # Hard rules must be present
    assert "Never invent" in s
