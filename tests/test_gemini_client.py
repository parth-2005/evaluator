from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    GroundednessLabel,
    ScoreLabel,
)
from evaluator.contracts.llm_outputs import (
    AccuracyLabelOutput,
    GroundednessLabelOutput,
)
from evaluator.llm import GeminiClient, LLMTier


@dataclass
class _FakeUsage:
    prompt_token_count: int = 11
    candidates_token_count: int = 7


@dataclass
class _FakeResponse:
    parsed: Any = None
    text: str = ""
    usage_metadata: _FakeUsage | None = None


@dataclass
class _FakeModels:
    response: _FakeResponse
    calls: list[dict] = field(default_factory=list)

    def generate_content(self, *, model: str, contents: Any, config: Any) -> _FakeResponse:
        self.calls.append({"model": model, "contents": contents, "config": config})
        return self.response


@dataclass
class _FakeGenAIClient:
    models: _FakeModels


def test_gemini_requires_api_key_when_no_client_injected() -> None:
    with pytest.raises(ValueError):
        GeminiClient(model="gemini-x")


def test_gemini_passes_schema_and_returns_parsed() -> None:
    canned = AccuracyLabelOutput(
        label=AccuracyLabel.PARTIAL,
        confidence=ConfidenceLabel.MEDIUM,
        reason="DOI resolves but title differs by one token",
    )
    fake_client = _FakeGenAIClient(
        models=_FakeModels(
            response=_FakeResponse(
                parsed=canned,
                text=canned.model_dump_json(),
                usage_metadata=_FakeUsage(),
            )
        )
    )

    gem = GeminiClient(model="gemini-2.5-pro", client=fake_client)
    result = gem.label(
        schema=AccuracyLabelOutput,
        system="judge",
        user="claim vs evidence",
        temperature=0.0,
    )

    # 1. Result carries the parsed pydantic instance
    assert result.parsed == canned
    assert result.tier is LLMTier.LARGE
    assert result.model == "gemini-2.5-pro"
    assert result.prompt_tokens == 11
    assert result.completion_tokens == 7

    # 2. Config carried our pydantic schema class through to the SDK
    assert len(fake_client.models.calls) == 1
    call = fake_client.models.calls[0]
    assert call["model"] == "gemini-2.5-pro"
    assert call["contents"] == "claim vs evidence"
    cfg = call["config"]
    # The client converts the pydantic class into a Gemini-acceptable
    # dict schema (stripping `additionalProperties`, inlining `$defs`).
    # Passing the pydantic class directly would 400 on real Gemini.
    schema_dict = cfg.response_schema
    assert isinstance(schema_dict, dict)
    assert set(schema_dict["properties"]) == {"label", "confidence", "reason"}
    assert set(schema_dict["required"]) == {"label", "confidence", "reason"}
    assert "additionalProperties" not in schema_dict
    assert "$defs" not in schema_dict
    # Enums are inlined (no $ref) into the property tree.
    label_prop = schema_dict["properties"]["label"]
    assert "$ref" not in label_prop
    assert "TRUE" in label_prop.get("enum", [])
    assert cfg.response_mime_type == "application/json"
    assert cfg.system_instruction == "judge"
    assert cfg.temperature == 0.0


def test_gemini_falls_back_to_text_when_parsed_missing() -> None:
    # SDK occasionally returns parsed=None — we then re-validate from .text.
    canned = GroundednessLabelOutput(
        groundedness=GroundednessLabel.WELL_GROUNDED,
        assessed_score=ScoreLabel.HIGH,
        confidence=ConfidenceLabel.HIGH,
        rationale="Evidence supports the score.",
    )
    fake_client = _FakeGenAIClient(
        models=_FakeModels(
            response=_FakeResponse(parsed=None, text=canned.model_dump_json())
        )
    )

    gem = GeminiClient(model="gemini-2.5-pro", client=fake_client)
    result = gem.label(
        schema=GroundednessLabelOutput,
        system="judge",
        user="evidence summary",
    )
    assert result.parsed == canned
