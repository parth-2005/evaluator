"""Subjective engine (SPEC §3, §7) — `verify_subjective_field`.

Glues evidence summarization + grounded LLM judge into one
`SubjectiveFieldResult`. Never emits `TRUE`/`FALSE` — that vocabulary
belongs to the objective engine. Instead it produces a `GroundednessLabel`
plus an `assessed_score` from the LLM's view of the verified evidence.

LLM errors degrade to `unsupported` + `low` confidence so absence never
masquerades as an opinion (mirrors SPEC §2's `UNVERIFIED`-not-`FALSE` rule
for the subjective side).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Callable, Iterable

from ..contracts.labels import (
    ConfidenceLabel,
    EntityType,
    GroundednessLabel,
)
from ..contracts.llm_outputs import GroundednessLabelOutput
from ..contracts.results import ObjectiveFieldResult, SubjectiveFieldResult
from .grounding import build_subjective_prompt, subjective_system_prompt


def _now() -> datetime:
    return datetime.now(UTC)


def verify_subjective_field(
    *,
    field_name: str,
    entity_type: EntityType,
    entity_name: str,
    claimed_score: str | None,
    claimed_rationale: str | None,
    topic_area: str | None,
    objective_results: Iterable[ObjectiveFieldResult],
    llm_client: Any,
    include_unverified: bool = False,
    now: Callable[[], datetime] = _now,
) -> SubjectiveFieldResult:
    """Run the grounded LLM judge against the verified objective evidence.

    `llm_client` is anything satisfying `LLMClient`; in production it's the
    mid-tier (Ollama `gpt-oss-120b` or `nemotron`). Tests pass `FakeLLMClient`
    with a canned `GroundednessLabelOutput`.
    """
    user_prompt = build_subjective_prompt(
        field_name=field_name,
        entity_type=entity_type,
        entity_name=entity_name,
        claimed_score=claimed_score,
        claimed_rationale=claimed_rationale,
        topic_area=topic_area,
        objective_results=objective_results,
        include_unverified=include_unverified,
    )

    timestamp = now()
    try:
        result = llm_client.label(
            schema=GroundednessLabelOutput,
            system=subjective_system_prompt(),
            user=user_prompt,
            temperature=0.0,
        )
    except Exception as e:
        return SubjectiveFieldResult(
            field_name=field_name,
            claimed_score=claimed_score,
            assessed_score=None,
            groundedness=GroundednessLabel.UNSUPPORTED,
            confidence=ConfidenceLabel.LOW,
            rationale=f"LLM call failed: {e}",
            computed_at=timestamp,
        )

    parsed = result.parsed
    return SubjectiveFieldResult(
        field_name=field_name,
        claimed_score=claimed_score,
        assessed_score=parsed.assessed_score,
        groundedness=parsed.groundedness,
        confidence=parsed.confidence,
        rationale=parsed.rationale,
        computed_at=timestamp,
    )
