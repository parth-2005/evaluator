from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ClaimsLayer(BaseModel):
    """Upstream pipeline's self-assessment.

    Treated as UNVERIFIED ASSERTIONS, never as ground truth (SPEC §1). The
    upstream pipeline emits a growing set of scores/ratings; we tolerate any
    additional keys without coercing or dropping them.
    """

    model_config = ConfigDict(extra="allow")

    relevance_score: str | None = None
    credibility_score: str | None = None
    completeness_score: float | str | None = None
    confidence_level: str | None = None
    shortlisted: bool | None = None

    model_relevance: str | None = None
    model_credibility: str | None = None
    strategic_fit_score: str | None = None
    integration_feasibility_score: str | None = None
    commercialization_experience_score: str | None = None

    criteria_score: float | None = None
