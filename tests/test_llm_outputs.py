from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    GroundednessLabel,
    MatchLabel,
    ScoreLabel,
)
from evaluator.contracts.llm_outputs import (
    AccuracyLabelOutput,
    ExtractionOutput,
    GroundednessLabelOutput,
    MatchLabelOutput,
)


def test_accuracy_output_schema_is_json_and_forbids_extras() -> None:
    # This schema is what Ollama / Gemini constrained-decoding ingests.
    schema = AccuracyLabelOutput.model_json_schema()
    json.dumps(schema)  # must round-trip cleanly
    assert schema["additionalProperties"] is False
    assert "label" in schema["properties"]
    assert "confidence" in schema["properties"]
    assert "reason" in schema["properties"]


def test_accuracy_output_rejects_unknown_label() -> None:
    with pytest.raises(ValidationError):
        AccuracyLabelOutput(label="maybe", confidence="high", reason="x")  # type: ignore[arg-type]


def test_accuracy_output_requires_nonempty_reason() -> None:
    with pytest.raises(ValidationError):
        AccuracyLabelOutput(
            label=AccuracyLabel.TRUE,
            confidence=ConfidenceLabel.HIGH,
            reason="",
        )


def test_accuracy_output_rejects_extra_keys() -> None:
    with pytest.raises(ValidationError):
        AccuracyLabelOutput(  # type: ignore[call-arg]
            label=AccuracyLabel.TRUE,
            confidence=ConfidenceLabel.HIGH,
            reason="ok",
            sneaky_extra_key="boom",
        )


def test_match_output_round_trip() -> None:
    o = MatchLabelOutput(
        match=MatchLabel.AMBIGUOUS,
        confidence=ConfidenceLabel.LOW,
        reason="Two ORCID candidates with overlapping affiliations",
    )
    assert MatchLabelOutput.model_validate_json(o.model_dump_json()) == o


def test_groundedness_output_round_trip() -> None:
    o = GroundednessLabelOutput(
        groundedness=GroundednessLabel.PARTIALLY_GROUNDED,
        assessed_score=ScoreLabel.MEDIUM,
        confidence=ConfidenceLabel.MEDIUM,
        rationale="Two of four cited papers exist; two unverifiable.",
    )
    assert GroundednessLabelOutput.model_validate_json(o.model_dump_json()) == o


def test_extraction_output_allows_no_value_when_not_found() -> None:
    o = ExtractionOutput(found=False, value=None, reason="No match in snippet")
    assert o.found is False


def test_groundedness_schema_emits_score_enum() -> None:
    schema = GroundednessLabelOutput.model_json_schema()
    # The enum surfaces inside the JSON schema via $defs (pydantic v2).
    rendered = json.dumps(schema)
    assert "MEDIUM-HIGH" in rendered
    assert "well_grounded" in rendered
