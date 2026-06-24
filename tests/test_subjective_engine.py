from __future__ import annotations

from datetime import UTC, datetime

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    GroundednessLabel,
    ScoreLabel,
    Tolerance,
)
from evaluator.contracts.llm_outputs import GroundednessLabelOutput
from evaluator.contracts.results import ObjectiveFieldResult
from evaluator.engines import verify_subjective_field
from evaluator.llm.client import LLMTier
from evaluator.llm.registry import FakeLLMClient


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


def _verified(field, claim, verified, label=AccuracyLabel.TRUE):
    return ObjectiveFieldResult(
        field_name=field,
        claimed_value=claim,
        verified_value=verified,
        label=label,
        confidence=ConfidenceLabel.HIGH,
        tolerance_used=Tolerance.NUMERIC_PCT,
        computed_at=_now(),
    )


# --- Grounded researcher fixture --------------------------------------------


def test_grounded_researcher_relevance_well_grounded() -> None:
    fake = FakeLLMClient(tier=LLMTier.MID)
    fake.set_canned(
        GroundednessLabelOutput,
        GroundednessLabelOutput(
            groundedness=GroundednessLabel.WELL_GROUNDED,
            assessed_score=ScoreLabel.HIGH,
            confidence=ConfidenceLabel.HIGH,
            rationale="h_index, citations, and relevant papers all verified.",
        ),
    )

    objective_results = [
        _verified("h_index", 120, 125),
        _verified("total_citations", 80000, 82500),
        _verified("recent_relevant_paper_1", "Data-driven prediction", "Data-driven prediction"),
    ]
    r = verify_subjective_field(
        field_name="relevance_score",
        entity_type=EntityType.RESEARCHER,
        entity_name="Richard Braatz",
        claimed_score="HIGH",
        claimed_rationale="Highly cited in second-life batteries",
        topic_area="Second-life EV batteries",
        objective_results=objective_results,
        llm_client=fake,
        now=_now,
    )
    assert r.groundedness is GroundednessLabel.WELL_GROUNDED
    assert r.assessed_score is ScoreLabel.HIGH
    assert r.confidence is ConfidenceLabel.HIGH
    assert "verified" in r.rationale.lower()
    # The LLM saw the verified evidence
    call = fake.calls[0]
    assert "h_index" in call["user"]
    assert "Richard Braatz" in call["user"]
    assert "Second-life EV batteries" in call["user"]


# --- Ungrounded researcher fixture ------------------------------------------


def test_ungrounded_researcher_unsupported() -> None:
    fake = FakeLLMClient(tier=LLMTier.MID)
    fake.set_canned(
        GroundednessLabelOutput,
        GroundednessLabelOutput(
            groundedness=GroundednessLabel.UNSUPPORTED,
            assessed_score=ScoreLabel.LOW,
            confidence=ConfidenceLabel.MEDIUM,
            rationale="No verified evidence supports a HIGH relevance score.",
        ),
    )
    # Claim is HIGH but no verified evidence exists (all UNVERIFIED).
    r = verify_subjective_field(
        field_name="relevance_score",
        entity_type=EntityType.RESEARCHER,
        entity_name="X",
        claimed_score="HIGH",
        claimed_rationale=None,
        topic_area="Second-life EV batteries",
        objective_results=[],
        llm_client=fake,
        now=_now,
    )
    assert r.groundedness is GroundednessLabel.UNSUPPORTED
    assert r.assessed_score is ScoreLabel.LOW
    assert "no verified evidence" in fake.calls[0]["user"].lower()


# --- Grounded startup fixture -----------------------------------------------


def test_grounded_startup_credibility_partially_grounded() -> None:
    fake = FakeLLMClient(tier=LLMTier.MID)
    fake.set_canned(
        GroundednessLabelOutput,
        GroundednessLabelOutput(
            groundedness=GroundednessLabel.PARTIALLY_GROUNDED,
            assessed_score=ScoreLabel.MEDIUM,
            confidence=ConfidenceLabel.MEDIUM,
            rationale="Website live, but no patents or media verified.",
        ),
    )
    objective_results = [
        _verified("website", True, True, label=AccuracyLabel.TRUE),
    ]
    r = verify_subjective_field(
        field_name="credibility_score",
        entity_type=EntityType.STARTUP,
        entity_name="Recurrent",
        claimed_score="HIGH",
        claimed_rationale=None,
        topic_area=None,
        objective_results=objective_results,
        llm_client=fake,
        now=_now,
    )
    assert r.groundedness is GroundednessLabel.PARTIALLY_GROUNDED


# --- LLM error path ---------------------------------------------------------


class _BrokenLLM:
    tier = LLMTier.MID
    model = "broken"

    def label(self, **kwargs):
        raise RuntimeError("upstream LLM error")


def test_llm_error_yields_unsupported_low_not_an_opinion() -> None:
    # Mirrors SPEC §2 UNVERIFIED-not-FALSE rule on the subjective side.
    r = verify_subjective_field(
        field_name="relevance_score",
        entity_type=EntityType.RESEARCHER,
        entity_name="X",
        claimed_score="HIGH",
        claimed_rationale=None,
        topic_area=None,
        objective_results=[],
        llm_client=_BrokenLLM(),
        now=_now,
    )
    assert r.groundedness is GroundednessLabel.UNSUPPORTED
    assert r.confidence is ConfidenceLabel.LOW
    assert "LLM call failed" in r.rationale
