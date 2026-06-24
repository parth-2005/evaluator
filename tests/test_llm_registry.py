from __future__ import annotations

import pytest

from evaluator.contracts.labels import AccuracyLabel, ConfidenceLabel
from evaluator.contracts.llm_outputs import AccuracyLabelOutput
from evaluator.llm import FakeLLMClient, LLMRegistry, LLMTier, build_llm_registry
from evaluator.settings import Settings


def test_build_registry_raises_without_gemini_key(monkeypatch, tmp_path) -> None:
    import os

    for k in list(os.environ):
        if k.startswith("EVAL_"):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.chdir(tmp_path)
    s = Settings()
    assert s.gemini_api_key is None
    with pytest.raises(RuntimeError):
        build_llm_registry(s)


def test_registry_get_dispatches_by_tier() -> None:
    small = FakeLLMClient(tier=LLMTier.SMALL, model="s")
    mid = FakeLLMClient(tier=LLMTier.MID, model="m")
    large = FakeLLMClient(tier=LLMTier.LARGE, model="l")
    reg = LLMRegistry(small=small, mid=mid, large=large)

    assert reg.get(LLMTier.SMALL) is small
    assert reg.get(LLMTier.MID) is mid
    assert reg.get(LLMTier.LARGE) is large


def test_registry_round_trip_through_fake() -> None:
    fake = FakeLLMClient(tier=LLMTier.SMALL, model="s")
    canned = AccuracyLabelOutput(
        label=AccuracyLabel.UNVERIFIED,
        confidence=ConfidenceLabel.LOW,
        reason="fetch failed; absence is never FALSE",
    )
    fake.set_canned(AccuracyLabelOutput, canned)

    reg = LLMRegistry(small=fake, mid=fake, large=fake)
    client = reg.get(LLMTier.SMALL)
    result = client.label(schema=AccuracyLabelOutput, system="s", user="u")
    assert result.parsed.label is AccuracyLabel.UNVERIFIED
