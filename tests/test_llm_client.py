from __future__ import annotations

import pytest

from evaluator.contracts.labels import AccuracyLabel, ConfidenceLabel, MatchLabel
from evaluator.contracts.llm_outputs import AccuracyLabelOutput, MatchLabelOutput
from evaluator.llm import FakeLLMClient, LLMClient, LLMTier


def test_fake_llm_client_satisfies_protocol() -> None:
    c = FakeLLMClient()
    assert isinstance(c, LLMClient)


def test_fake_llm_client_returns_canned() -> None:
    fake = FakeLLMClient(tier=LLMTier.SMALL, model="fake-small")
    canned = AccuracyLabelOutput(
        label=AccuracyLabel.TRUE,
        confidence=ConfidenceLabel.HIGH,
        reason="match",
    )
    fake.set_canned(AccuracyLabelOutput, canned)

    result = fake.label(
        schema=AccuracyLabelOutput, system="judge", user="claim vs evidence"
    )
    assert result.parsed == canned
    assert result.parsed.label is AccuracyLabel.TRUE
    assert result.tier is LLMTier.SMALL
    assert result.model == "fake-small"
    assert len(fake.calls) == 1
    assert fake.calls[0]["schema"] is AccuracyLabelOutput
    assert fake.calls[0]["user"] == "claim vs evidence"


def test_fake_llm_client_raises_without_canned() -> None:
    fake = FakeLLMClient()
    with pytest.raises(KeyError):
        fake.label(schema=AccuracyLabelOutput, system="x", user="y")


def test_fake_llm_client_rejects_mismatched_canned_type() -> None:
    fake = FakeLLMClient()
    match = MatchLabelOutput(
        match=MatchLabel.MATCH, confidence=ConfidenceLabel.HIGH, reason="ok"
    )
    with pytest.raises(TypeError):
        # Wrong schema for this canned object.
        fake.set_canned(AccuracyLabelOutput, match)  # type: ignore[arg-type]
