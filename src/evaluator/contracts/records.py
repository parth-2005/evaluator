from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .claims import ClaimsLayer
from .labels import EntityType


class _Permissive(BaseModel):
    """Base for evidence-layer sub-records.

    Permissive on purpose: the canonical field list lives in the xlsx
    templates (SPEC §15), so the contract here must absorb fields we have not
    named yet without dropping them.
    """

    model_config = ConfigDict(extra="allow")


class Paper(_Permissive):
    title: str | None = None
    year: int | str | None = None
    authors: list[str] | str | None = None
    abstract: str | None = None
    url: str | None = None
    journal_or_conference: str | None = None
    citations: int | str | None = None
    impact_factor: float | str | None = None
    doi: str | None = None


class IPRecord(_Permissive):
    title: str | None = None
    filing_year: int | str | None = None
    assignee: str | None = None
    status: str | None = None
    url: str | None = None
    patent_number: str | None = None


class Person(_Permissive):
    name: str | None = None
    role: str | None = None
    url: str | None = None


class Investor(_Permissive):
    name: str | None = None
    type: str | None = None
    url: str | None = None


class ResearcherDetail(_Permissive):
    researcher_name: str | None = None
    university_organization_name: str | None = None
    department: str | None = None
    group_lab_name: str | None = None
    research_topics: str | None = None
    # Nested lists stay permissively typed: the real dossier JSONs sometimes
    # carry list[dict] (papers, ip_records) and sometimes list[str]; the
    # field list is meant to come from the xlsx (SPEC §15), so we don't
    # over-specify the inner shape here.
    papers: list[Any] = Field(default_factory=list)
    ip_records: list[Any] = Field(default_factory=list)
    h_index: int | str | None = None
    total_citations: int | str | None = None
    total_patents: int | str | None = None
    google_scholar_url: str | None = None
    affiliated_startup_list: list[Any] | str | None = None
    industry_affiliation: str | None = None


class StartupDetail(_Permissive):
    startup_name: str | None = None
    website: str | None = None
    year_founded: int | str | None = None
    geography: str | None = None
    employees: int | str | None = None
    stage: str | None = None
    stage_funding: str | None = None
    total_funding: str | None = None
    # Real data: founders/investors/customers come through as list[str];
    # leadership/awards/media/patents/case_studies/core_technologies/affiliated_labs
    # come through as list[dict]. Either shape is accepted.
    founders: list[Any] = Field(default_factory=list)
    leadership: list[Any] = Field(default_factory=list)
    investors: list[Any] = Field(default_factory=list)
    customers: list[Any] = Field(default_factory=list)
    patents: list[Any] = Field(default_factory=list)
    awards: list[Any] = Field(default_factory=list)
    media: list[Any] = Field(default_factory=list)
    case_studies: list[Any] = Field(default_factory=list)
    competitors: list[Any] = Field(default_factory=list)
    core_technologies: list[Any] | str | None = None
    moats: list[Any] | str | None = None
    key_risks: list[Any] | str | None = None
    affiliated_labs: list[Any] | str | None = None
    university_affiliation: str | None = None
    product_description: str | None = None
    value_proposition: str | None = None
    market_analysis: str | None = None
    technology_maturity: str | None = None
    current_geographic_footprint: str | None = None
    customer_traction_description: str | None = None
    # Subjective rationales: list[str] in researcher dossiers, often a string
    # in startup ones. Stored permissively; the flattener handles both shapes.
    relevance_rationale: list[Any] | str | None = None
    credibility_rationale: list[Any] | str | None = None


class Manifest(BaseModel):
    """Per-bundle manifest. `topic_area` is the relevance target for every
    relevance label this system emits (SPEC §4.1).
    """

    model_config = ConfigDict(extra="allow")

    query_id: str
    client_name: str | None = None
    topic_area: str
    entity_count: int | None = None
    files: list[dict[str, Any]] = Field(default_factory=list)


class NormalizedEntity(BaseModel):
    """Type-agnostic record post-normalization.

    Carries both layers separately:
      - `claims`  — upstream self-assessment (never trusted)
      - `researcher_detail` / `startup_detail` — evidence (we re-verify this)
    Exactly one detail field is populated, matching `entity_type`. The two
    fields are kept distinct rather than collapsed into a `Union` so that
    callers cannot accidentally read the wrong type without the validator
    flagging it.
    """

    model_config = ConfigDict(extra="allow")

    entity_type: EntityType
    name: str
    entity_id: str | None = None
    query_id: str | None = None
    topic_area: str | None = None
    client_name: str | None = None

    claims: ClaimsLayer

    researcher_detail: ResearcherDetail | None = None
    startup_detail: StartupDetail | None = None

    raw: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _exactly_one_detail_matches_type(self) -> NormalizedEntity:
        if self.entity_type is EntityType.RESEARCHER:
            if self.researcher_detail is None:
                raise ValueError("researcher entity requires researcher_detail")
            if self.startup_detail is not None:
                raise ValueError("researcher entity must not carry startup_detail")
        else:
            if self.startup_detail is None:
                raise ValueError("startup entity requires startup_detail")
            if self.researcher_detail is not None:
                raise ValueError("startup entity must not carry researcher_detail")
        return self

    @property
    def detail(self) -> ResearcherDetail | StartupDetail:
        return self.researcher_detail or self.startup_detail  # type: ignore[return-value]
