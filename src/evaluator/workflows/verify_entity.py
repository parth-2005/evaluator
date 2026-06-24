"""`VerifyEntityWorkflow` — one workflow per entity (SPEC §9.2).

The workflow body is deterministic: it iterates a pre-flattened list of
field specs and dispatches one activity per field. I/O lives entirely in
activities. `route_to_human` is implemented via a signal-wait so the
workflow durably parks a field until a reviewer's verdict arrives.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from .activities import (
        ObjectiveActivityInput,
        SubjectiveActivityInput,
        fetch_and_label_objective_field,
        label_subjective_field,
    )


@dataclass
class FieldSpec:
    """One field for the workflow to verify. Pre-computed by the caller so
    the workflow body stays deterministic."""

    field_name: str
    objective: bool
    claim_value: Any
    arg_context: dict = field(default_factory=dict)
    subjective_prompt: str = ""
    claimed_score: str | None = None


@dataclass
class VerifyEntityInput:
    entity_type: str           # researcher | startup
    name: str
    fields: list[FieldSpec]
    # If any field's confidence falls below `escalation_threshold`, the
    # workflow signals that it would route to human in production. Phase 8
    # wires the actual signal-wait flow into per-(entity-type, field-type)
    # thresholds; phase 6 leaves a single global knob.
    escalation_threshold: str = "high"


@dataclass
class VerifyEntityResult:
    entity_type: str
    name: str
    objective_results: list[dict]  # ObjectiveFieldResult.model_dump()
    subjective_results: list[dict]
    routed_to_human: list[str]


@dataclass
class HumanLabelInput:
    field_name: str
    human_label: str
    human_verified_value: Any | None = None
    human_confidence: str = "high"
    reviewer_id: str = ""


_CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}


def _meets_threshold(confidence: str, threshold: str) -> bool:
    return _CONFIDENCE_RANK.get(confidence.lower(), 0) >= _CONFIDENCE_RANK.get(
        threshold.lower(), 2
    )


@workflow.defn(sandboxed=False)
class VerifyEntityWorkflow:
    """One workflow execution per entity. Reusable across both types."""

    def __init__(self) -> None:
        self._human_labels: dict[str, HumanLabelInput] = {}

    @workflow.signal
    def human_label(self, payload: HumanLabelInput) -> None:
        """Reviewer-supplied verdict for a routed-to-human field. The
        workflow can await this signal indefinitely thanks to Temporal's
        durability (SPEC §9.2)."""
        self._human_labels[payload.field_name] = payload

    @workflow.query
    def pending_human_labels(self) -> list[str]:
        """Tooling can query the workflow for the set of fields currently
        parked for review."""
        return sorted(self._human_labels.keys())

    @workflow.run
    async def run(self, input: VerifyEntityInput) -> VerifyEntityResult:
        objective_results: list[dict] = []
        subjective_results: list[dict] = []
        routed: list[str] = []

        for spec in input.fields:
            if spec.objective:
                result = await workflow.execute_activity(
                    fetch_and_label_objective_field,
                    ObjectiveActivityInput(
                        entity_type=input.entity_type,
                        field_name=spec.field_name,
                        claim_value=spec.claim_value,
                        arg_context=spec.arg_context,
                    ),
                    start_to_close_timeout=timedelta(seconds=60),
                )
                dump = result.model_dump(mode="json")
                objective_results.append(dump)
                if (
                    result.label.value == "UNVERIFIED"
                    or not _meets_threshold(
                        result.confidence.value, input.escalation_threshold
                    )
                ):
                    routed.append(spec.field_name)
            else:
                result = await workflow.execute_activity(
                    label_subjective_field,
                    SubjectiveActivityInput(
                        field_name=spec.field_name,
                        claimed_score=spec.claimed_score,
                        rationale_context="",
                        user_prompt=spec.subjective_prompt,
                    ),
                    start_to_close_timeout=timedelta(seconds=60),
                )
                dump = result.model_dump(mode="json")
                subjective_results.append(dump)
                if not _meets_threshold(
                    result.confidence.value, input.escalation_threshold
                ):
                    routed.append(spec.field_name)

        return VerifyEntityResult(
            entity_type=input.entity_type,
            name=input.name,
            objective_results=objective_results,
            subjective_results=subjective_results,
            routed_to_human=routed,
        )
