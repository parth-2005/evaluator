"""Temporal activity definitions.

Activities are the I/O units: fetching, labelling, disambiguating. They are
registered with a Temporal worker; the workflow body calls them via
`workflow.execute_activity(...)`.

Per Temporal's contract activities must be module-level, but they need
runtime access to fetcher/LLM dependencies. We solve that with a single
`WorkerContext` configured at worker startup via `configure_activities(...)`
— a small singleton, but pragmatic and easy to reset in tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from temporalio import activity

from ..contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    GroundednessLabel,
    ScoreLabel,
)
from ..contracts.llm_outputs import GroundednessLabelOutput
from ..contracts.results import ObjectiveFieldResult, SubjectiveFieldResult
from ..engines.objective import verify_objective_field
from ..engines.routing import FetcherSet, ObjectiveProbe, probe_for
from ..llm.client import LLMTier


@dataclass
class WorkerContext:
    """Holds fetchers + LLM registry for use by activities. Construct once
    at worker startup and pass to `configure_activities(...)`.
    """

    fetchers: FetcherSet
    llm_registry: Any | None = None  # `LLMRegistry` — Any to avoid circular imports
    extras: dict = field(default_factory=dict)


_CTX: WorkerContext | None = None


def configure_activities(ctx: WorkerContext) -> None:
    """Install the per-worker context. Idempotent; safe to call from tests."""
    global _CTX
    _CTX = ctx


def reset_activity_context() -> None:
    """Clear the per-worker context. Tests call this in teardown."""
    global _CTX
    _CTX = None


def _require_ctx() -> WorkerContext:
    if _CTX is None:
        raise RuntimeError(
            "activities used without configure_activities(...) — "
            "call it at worker startup."
        )
    return _CTX


# --- Objective field activity ---------------------------------------------


@dataclass
class ObjectiveActivityInput:
    """Pickle-friendly arg for the activity. We avoid sending fetchers
    over the wire — they live in `WorkerContext`."""

    entity_type: str
    field_name: str
    claim_value: Any
    arg_context: dict


@activity.defn(name="evaluator.fetch_and_label_objective_field")
async def fetch_and_label_objective_field(
    payload: ObjectiveActivityInput,
) -> ObjectiveFieldResult:
    """One field, one fetch, one labelled result.

    Workflow code calls this with the rubric field's name + claim value; we
    look up the probe and run `verify_objective_field`. Fetch failure /
    missing probe both become `UNVERIFIED` + low confidence — never `FALSE`
    (SPEC §2).
    """
    ctx = _require_ctx()
    try:
        entity_type = EntityType(payload.entity_type)
    except ValueError:
        return ObjectiveFieldResult(
            field_name=payload.field_name,
            claimed_value=payload.claim_value,
            label=AccuracyLabel.UNVERIFIED,
            confidence=ConfidenceLabel.LOW,
            reason=f"unknown entity_type: {payload.entity_type!r}",
            computed_at=datetime.now(UTC),
        )
    probe: ObjectiveProbe | None = probe_for(entity_type, payload.field_name)
    if probe is None:
        return ObjectiveFieldResult(
            field_name=payload.field_name,
            claimed_value=payload.claim_value,
            label=AccuracyLabel.UNVERIFIED,
            confidence=ConfidenceLabel.LOW,
            reason=f"no objective probe configured for field {payload.field_name!r}",
            computed_at=datetime.now(UTC),
        )

    return verify_objective_field(
        probe=probe,
        claim_value=payload.claim_value,
        arg_context=payload.arg_context,
        fetchers=ctx.fetchers,
    )


# --- Subjective field activity --------------------------------------------


@dataclass
class SubjectiveActivityInput:
    field_name: str
    claimed_score: str | None
    rationale_context: str  # rendered evidence summary
    user_prompt: str        # caller-built; lets the workflow stay deterministic


@activity.defn(name="evaluator.label_subjective_field")
async def label_subjective_field(
    payload: SubjectiveActivityInput,
) -> SubjectiveFieldResult:
    """Subjective labelling via the mid-tier LLM (SPEC §9.1).

    The workflow assembles the evidence summary deterministically; this
    activity does the constrained-decoding call. Falls back to
    `UNVERIFIED`-equivalent (`unsupported` + low confidence) on any LLM
    error so absence never becomes `FALSE`.
    """
    ctx = _require_ctx()
    if ctx.llm_registry is None:
        return SubjectiveFieldResult(
            field_name=payload.field_name,
            claimed_score=payload.claimed_score,
            assessed_score=None,
            groundedness=GroundednessLabel.UNSUPPORTED,
            confidence=ConfidenceLabel.LOW,
            rationale="no LLM registry configured",
            computed_at=datetime.now(UTC),
        )

    client = ctx.llm_registry.get(LLMTier.MID)
    system = (
        "You judge whether the claimed score is grounded in the verified "
        "evidence. Output `well_grounded`, `partially_grounded`, or "
        "`unsupported`, plus your own assessed ScoreLabel and a confidence. "
        "Never invent evidence."
    )
    try:
        result = client.label(
            schema=GroundednessLabelOutput,
            system=system,
            user=payload.user_prompt,
            temperature=0.0,
        )
    except Exception as e:
        return SubjectiveFieldResult(
            field_name=payload.field_name,
            claimed_score=payload.claimed_score,
            assessed_score=None,
            groundedness=GroundednessLabel.UNSUPPORTED,
            confidence=ConfidenceLabel.LOW,
            rationale=f"LLM call failed: {e}",
            computed_at=datetime.now(UTC),
        )

    parsed = result.parsed
    return SubjectiveFieldResult(
        field_name=payload.field_name,
        claimed_score=payload.claimed_score,
        assessed_score=parsed.assessed_score,
        groundedness=parsed.groundedness,
        confidence=parsed.confidence,
        rationale=parsed.rationale,
        computed_at=datetime.now(UTC),
    )
