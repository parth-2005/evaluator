from __future__ import annotations

import pytest
from pydantic import ValidationError

from evaluator.contracts.claims import ClaimsLayer
from evaluator.contracts.labels import EntityType
from evaluator.contracts.records import (
    IPRecord,
    Investor,
    Manifest,
    NormalizedEntity,
    Paper,
    Person,
    ResearcherDetail,
    StartupDetail,
)


def test_researcher_record_roundtrip() -> None:
    rec = NormalizedEntity(
        entity_type=EntityType.RESEARCHER,
        name="Richard D. Braatz",
        query_id="611371b7",
        claims=ClaimsLayer(relevance_score="Medium-High", credibility_score="High"),
        researcher_detail=ResearcherDetail(
            researcher_name="Richard D. Braatz",
            university_organization_name="MIT",
            h_index=120,
            total_citations=80000,
            papers=[Paper(title="Onboard SOH estimation", year=2024, citations=42)],
            ip_records=[
                IPRecord(title="Battery diagnostic method", filing_year=2023, status="pending")
            ],
        ),
    )
    assert rec.entity_type is EntityType.RESEARCHER
    assert isinstance(rec.detail, ResearcherDetail)
    assert rec.detail.papers[0].title == "Onboard SOH estimation"


def test_startup_record_roundtrip() -> None:
    rec = NormalizedEntity(
        entity_type=EntityType.STARTUP,
        name="Recurrent",
        query_id="611371b7",
        claims=ClaimsLayer(relevance_score="High", credibility_score="Medium"),
        startup_detail=StartupDetail(
            startup_name="Recurrent",
            website="https://recurrentauto.com",
            year_founded=2020,
            founders=[Person(name="Scott Case")],
            investors=[Investor(name="Madrona Venture Group")],
        ),
    )
    assert isinstance(rec.detail, StartupDetail)
    assert rec.detail.founders[0].name == "Scott Case"


def test_researcher_with_startup_detail_raises() -> None:
    with pytest.raises(ValidationError):
        NormalizedEntity(
            entity_type=EntityType.RESEARCHER,
            name="x",
            claims=ClaimsLayer(),
            startup_detail=StartupDetail(startup_name="x"),
        )


def test_researcher_missing_detail_raises() -> None:
    with pytest.raises(ValidationError):
        NormalizedEntity(
            entity_type=EntityType.RESEARCHER,
            name="x",
            claims=ClaimsLayer(),
        )


def test_startup_with_both_details_raises() -> None:
    with pytest.raises(ValidationError):
        NormalizedEntity(
            entity_type=EntityType.STARTUP,
            name="x",
            claims=ClaimsLayer(),
            researcher_detail=ResearcherDetail(researcher_name="x"),
            startup_detail=StartupDetail(startup_name="x"),
        )


def test_claims_layer_accepts_extra_fields() -> None:
    # Upstream pipeline keeps adding scores; claims must be permissive.
    c = ClaimsLayer(
        relevance_score="High",
        model_relevance="Medium",
        strategic_fit_score="Medium",
        made_up_future_field=0.42,  # type: ignore[call-arg]
    )
    assert c.model_extra is not None
    assert c.model_extra["made_up_future_field"] == 0.42


def test_detail_keeps_unknown_fields() -> None:
    # Field list is meant to come from xlsx (SPEC §15); detail can't drop keys.
    d = ResearcherDetail(
        researcher_name="x",
        h_index=10,
        some_new_thing="ok",  # type: ignore[call-arg]
    )
    assert d.model_extra is not None
    assert d.model_extra["some_new_thing"] == "ok"


def test_manifest_minimal() -> None:
    m = Manifest(query_id="abc", topic_area="Second-life EV batteries")
    assert m.topic_area == "Second-life EV batteries"
    assert m.files == []
