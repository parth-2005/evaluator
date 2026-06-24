from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .evidence import Evidence
from .labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EscalationAction,
    FormatLabel,
    GroundednessLabel,
    MatchLabel,
    ScoreLabel,
    Tolerance,
)


class FormatCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_name: str
    label: FormatLabel
    reason: str | None = None


class ObjectiveFieldResult(BaseModel):
    """Result of the objective engine on one field.

    `label=UNVERIFIED` whenever fetch failed or no source confirmed/denied the
    claim — never `FALSE` for absence (SPEC §2, §15).
    """

    model_config = ConfigDict(extra="forbid")

    field_name: str
    claimed_value: Any | None = None
    verified_value: Any | None = None
    label: AccuracyLabel
    confidence: ConfidenceLabel
    tolerance_used: Tolerance = Tolerance.EXACT
    match_label: MatchLabel | None = None  # disambiguation / identity fields
    evidence: list[Evidence] = Field(default_factory=list)
    reason: str | None = None
    computed_at: datetime | None = None


class SubjectiveFieldResult(BaseModel):
    """Result of the subjective engine on one field.

    Judged as justification quality (`GroundednessLabel`) plus a reasonableness
    assessment of the claimed score. Never TRUE/FALSE.
    """

    model_config = ConfigDict(extra="forbid")

    field_name: str
    claimed_score: ScoreLabel | str | None = None
    assessed_score: ScoreLabel | None = None
    groundedness: GroundednessLabel
    confidence: ConfidenceLabel
    rationale: str = Field(min_length=1)
    evidence: list[Evidence] = Field(default_factory=list)
    computed_at: datetime | None = None


class CompletenessReport(BaseModel):
    """Computed completeness vs the upstream claim (SPEC §6)."""

    model_config = ConfigDict(extra="forbid")

    required_total: int
    required_filled: int
    computed: float
    claimed: float | None = None
    mismatch: bool = False


class EscalationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_name: str
    action: EscalationAction
    threshold_used: float
    reason: str
