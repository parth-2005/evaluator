"""Activity-level tests + one end-to-end workflow test via Temporal's
time-skipping in-process environment."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from temporalio.client import Client
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    GroundednessLabel,
    ScoreLabel,
)
from evaluator.contracts.llm_outputs import GroundednessLabelOutput
from evaluator.engines import FetcherSet
from evaluator.fetchers.base import FetchResult
from evaluator.llm.client import LLMTier
from evaluator.llm.registry import FakeLLMClient, LLMRegistry
from evaluator.workflows import (
    HumanLabelInput,
    VerifyEntityInput,
    VerifyEntityWorkflow,
    WorkerContext,
    configure_activities,
    fetch_and_label_objective_field,
    label_subjective_field,
    reset_activity_context,
)
from evaluator.workflows.activities import ObjectiveActivityInput, SubjectiveActivityInput
from evaluator.workflows.verify_entity import FieldSpec


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


class _FakeOpenAlex:
    def __init__(self, payload):
        self._payload = payload

    def author_search(self, **kwargs):
        return FetchResult(
            source_name="openalex",
            source_url="https://api.openalex.org/x",
            fetched_at=_now(),
            payload=self._payload,
        )


# --- Direct activity tests --------------------------------------------------


def test_activities_require_configuration() -> None:
    reset_activity_context()
    with pytest.raises(RuntimeError):
        asyncio.run(
            fetch_and_label_objective_field(
                ObjectiveActivityInput(
                    entity_type="researcher",
                    field_name="h_index",
                    claim_value=120,
                    arg_context={"name": "X"},
                )
            )
        )


def test_objective_activity_happy_path() -> None:
    ctx = WorkerContext(
        fetchers=FetcherSet(
            openalex=_FakeOpenAlex({"results": [{"summary_stats": {"h_index": 120}}]})
        )
    )
    configure_activities(ctx)
    try:
        result = asyncio.run(
            fetch_and_label_objective_field(
                ObjectiveActivityInput(
                    entity_type="researcher",
                    field_name="h_index",
                    claim_value=120,
                    arg_context={"name": "Alice"},
                )
            )
        )
        assert result.label is AccuracyLabel.TRUE
        assert result.verified_value == 120
    finally:
        reset_activity_context()


def test_objective_activity_no_probe_is_unverified() -> None:
    configure_activities(WorkerContext(fetchers=FetcherSet()))
    try:
        result = asyncio.run(
            fetch_and_label_objective_field(
                ObjectiveActivityInput(
                    entity_type="researcher",
                    field_name="not_a_field",
                    claim_value="x",
                    arg_context={},
                )
            )
        )
        assert result.label is AccuracyLabel.UNVERIFIED
        assert "no objective probe" in (result.reason or "").lower()
    finally:
        reset_activity_context()


def test_objective_activity_unknown_entity_type_is_unverified() -> None:
    configure_activities(WorkerContext(fetchers=FetcherSet()))
    try:
        result = asyncio.run(
            fetch_and_label_objective_field(
                ObjectiveActivityInput(
                    entity_type="alien",
                    field_name="h_index",
                    claim_value=1,
                    arg_context={},
                )
            )
        )
        assert result.label is AccuracyLabel.UNVERIFIED
    finally:
        reset_activity_context()


def test_subjective_activity_happy_path() -> None:
    fake = FakeLLMClient(tier=LLMTier.MID, model="mid")
    fake.set_canned(
        GroundednessLabelOutput,
        GroundednessLabelOutput(
            groundedness=GroundednessLabel.WELL_GROUNDED,
            assessed_score=ScoreLabel.HIGH,
            confidence=ConfidenceLabel.HIGH,
            rationale="evidence supports the score",
        ),
    )
    registry = LLMRegistry(small=fake, mid=fake, large=fake)
    configure_activities(WorkerContext(fetchers=FetcherSet(), llm_registry=registry))
    try:
        r = asyncio.run(
            label_subjective_field(
                SubjectiveActivityInput(
                    field_name="relevance_score",
                    claimed_score="HIGH",
                    rationale_context="",
                    user_prompt="some prompt",
                )
            )
        )
        assert r.groundedness is GroundednessLabel.WELL_GROUNDED
        assert r.assessed_score is ScoreLabel.HIGH
    finally:
        reset_activity_context()


def test_subjective_activity_no_registry_is_unsupported_low() -> None:
    configure_activities(WorkerContext(fetchers=FetcherSet(), llm_registry=None))
    try:
        r = asyncio.run(
            label_subjective_field(
                SubjectiveActivityInput(
                    field_name="x", claimed_score=None, rationale_context="", user_prompt=""
                )
            )
        )
        assert r.groundedness is GroundednessLabel.UNSUPPORTED
        assert r.confidence is ConfidenceLabel.LOW
    finally:
        reset_activity_context()


# --- End-to-end workflow test through Temporal's test environment ---------


async def _run_workflow_e2e() -> dict:
    ctx = WorkerContext(
        fetchers=FetcherSet(
            openalex=_FakeOpenAlex({"results": [{"summary_stats": {"h_index": 120}}]})
        )
    )
    configure_activities(ctx)
    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="evaluator-test",
            workflows=[VerifyEntityWorkflow],
            activities=[fetch_and_label_objective_field, label_subjective_field],
        ):
            input = VerifyEntityInput(
                entity_type="researcher",
                name="Alice",
                fields=[
                    FieldSpec(
                        field_name="h_index",
                        objective=True,
                        claim_value=120,
                        arg_context={"name": "Alice"},
                    ),
                    # Field with no probe -> UNVERIFIED -> routed
                    FieldSpec(
                        field_name="not_a_field",
                        objective=True,
                        claim_value="x",
                        arg_context={},
                    ),
                ],
            )
            result = await env.client.execute_workflow(
                VerifyEntityWorkflow.run,
                input,
                id="verify-test-1",
                task_queue="evaluator-test",
            )
            return result


def test_workflow_end_to_end_objective_only() -> None:
    try:
        result = asyncio.run(_run_workflow_e2e())
        # The first field (h_index) verifies TRUE; the second (no probe) is
        # UNVERIFIED and routed.
        labels = [r["label"] for r in result.objective_results]
        assert AccuracyLabel.TRUE.value in labels
        assert AccuracyLabel.UNVERIFIED.value in labels
        assert "not_a_field" in result.routed_to_human
    finally:
        reset_activity_context()
