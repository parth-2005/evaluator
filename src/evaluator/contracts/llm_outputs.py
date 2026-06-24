from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .labels import (
    AccuracyLabel,
    ConfidenceLabel,
    GroundednessLabel,
    MatchLabel,
    ScoreLabel,
)


# Every model below is the on-the-wire JSON shape we hand to constrained
# decoding (Ollama JSON-schema `format`, Gemini `response_schema`). They MUST
# be `extra="forbid"` so `model_json_schema()` emits
# `"additionalProperties": false` — otherwise the model can sneak in junk keys
# that bypass our label vocabulary.


class AccuracyLabelOutput(BaseModel):
    """LLM output for `label_objective`.

    The LLM does not fetch. Given (claimed_value, fetched_evidence) it labels
    only the match. Fetch lives in a separate Temporal activity (SPEC §2).
    """

    model_config = ConfigDict(extra="forbid")

    label: AccuracyLabel
    confidence: ConfidenceLabel
    reason: str = Field(min_length=1)


class MatchLabelOutput(BaseModel):
    """LLM output for the disambiguation step (SPEC §10).

    `ambiguous` is a first-class outcome — escalation routes it to a human.
    """

    model_config = ConfigDict(extra="forbid")

    match: MatchLabel
    confidence: ConfidenceLabel
    reason: str = Field(min_length=1)


class GroundednessLabelOutput(BaseModel):
    """LLM output for the subjective engine (SPEC §3, §7).

    Returns groundedness against verified evidence AND a reasonableness
    assessment of the upstream score. Never TRUE/FALSE — that vocabulary is
    reserved for the objective engine.
    """

    model_config = ConfigDict(extra="forbid")

    groundedness: GroundednessLabel
    assessed_score: ScoreLabel
    confidence: ConfidenceLabel
    rationale: str = Field(min_length=1)


class ExtractionOutput(BaseModel):
    """Small-tier extraction step (e.g. pulling a year, founder list, or
    funding figure out of a search snippet).
    """

    model_config = ConfigDict(extra="forbid")

    found: bool
    value: str | None = None
    reason: str = Field(min_length=1)
