"""Opt-in live LLM tests.

These hit a real Ollama instance and/or the real Gemini API. They are
skipped by default; enable per-tier with:

    EVAL_RUN_LIVE_OLLAMA=1
    EVAL_RUN_LIVE_GEMINI=1

The point is small smoke-tests proving each tier returns a schema-valid
label object for a trivial prompt (SPEC §14 phase 2 test requirement).
"""

from __future__ import annotations

import os

import pytest

from evaluator.contracts.labels import AccuracyLabel, ConfidenceLabel
from evaluator.contracts.llm_outputs import AccuracyLabelOutput
from evaluator.llm import GeminiClient, LLMTier, OllamaClient
from evaluator.settings import get_settings


pytestmark = pytest.mark.live


@pytest.mark.skipif(
    not os.getenv("EVAL_RUN_LIVE_OLLAMA"),
    reason="set EVAL_RUN_LIVE_OLLAMA=1 to run against a real Ollama",
)
def test_ollama_live_smoke() -> None:
    s = get_settings()
    ollama = OllamaClient(
        tier=LLMTier.SMALL,
        model=s.ollama_small_model,
        base_url=s.ollama_base_url,
    )
    try:
        result = ollama.label(
            schema=AccuracyLabelOutput,
            system=(
                "You are a strict label producer. Respond ONLY with the JSON "
                "object matching the schema."
            ),
            user=(
                "Claim: the sky is blue. Evidence: photograph showing a blue "
                "sky. Label this match."
            ),
        )
    finally:
        ollama.close()
    assert isinstance(result.parsed, AccuracyLabelOutput)
    assert result.parsed.label in set(AccuracyLabel)
    assert result.parsed.confidence in set(ConfidenceLabel)


@pytest.mark.skipif(
    not os.getenv("EVAL_RUN_LIVE_GEMINI"),
    reason="set EVAL_RUN_LIVE_GEMINI=1 to run against the real Gemini API",
)
def test_gemini_live_smoke() -> None:
    s = get_settings()
    assert s.gemini_api_key is not None, "EVAL_GEMINI_API_KEY must be set"
    gem = GeminiClient(model=s.gemini_model, api_key=s.gemini_api_key.get_secret_value())
    result = gem.label(
        schema=AccuracyLabelOutput,
        system=(
            "You are a strict label producer. Respond ONLY with JSON matching "
            "the schema."
        ),
        user="Claim: water is wet. Evidence: water is wet. Label this match.",
    )
    assert isinstance(result.parsed, AccuracyLabelOutput)
    assert result.parsed.label in set(AccuracyLabel)
