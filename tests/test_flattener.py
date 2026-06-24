from __future__ import annotations

from pathlib import Path

from evaluator.contracts.claims import ClaimsLayer
from evaluator.contracts.labels import EntityType
from evaluator.contracts.records import (
    IPRecord,
    NormalizedEntity,
    Paper,
    Person,
    ResearcherDetail,
    StartupDetail,
)
from evaluator.normalize import flatten, load_field_map

ROOT = Path(__file__).resolve().parents[1]
RESEARCHER_FM = ROOT / "configs" / "fieldmap_researcher.yaml"
STARTUP_FM = ROOT / "configs" / "fieldmap_startup.yaml"


def _researcher(**detail_kwargs) -> NormalizedEntity:
    return NormalizedEntity(
        entity_type=EntityType.RESEARCHER,
        name="X",
        claims=ClaimsLayer(),
        researcher_detail=ResearcherDetail(**detail_kwargs),
    )


def _startup(**detail_kwargs) -> NormalizedEntity:
    return NormalizedEntity(
        entity_type=EntityType.STARTUP,
        name="X",
        claims=ClaimsLayer(),
        startup_detail=StartupDetail(**detail_kwargs),
    )


def test_scalar_mapping() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e = _researcher(researcher_name="X", h_index=120, total_citations=80000)
    flat = flatten(e, fm)
    assert flat["researcher_name"] == "X"
    assert flat["h_index"] == 120
    assert flat["total_citations"] == 80000


def test_scalar_skips_none_and_empty_strings() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e = _researcher(researcher_name="", h_index=None)
    flat = flatten(e, fm)
    assert "researcher_name" not in flat
    assert "h_index" not in flat


def test_split_string_semicolon() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e = _researcher(research_topics="topic A; topic B;  topic C ")
    flat = flatten(e, fm)
    assert flat["research_topics_1"] == "topic A"
    assert flat["research_topics_2"] == "topic B"
    assert flat["research_topics_3"] == "topic C"
    assert "research_topics_4" not in flat


def test_split_string_caps_at_max() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e = _researcher(research_topics="; ".join(f"t{i}" for i in range(20)))
    flat = flatten(e, fm)
    assert "research_topics_10" in flat
    assert "research_topics_11" not in flat


def test_split_list_of_strings() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e = _researcher(relevance_rationale=["a", "b", "c"])  # type: ignore[call-arg]
    flat = flatten(e, fm)
    assert flat["relevance_rationale_1"] == "a"
    assert flat["relevance_rationale_2"] == "b"
    assert flat["relevance_rationale_3"] == "c"


def test_array_of_dicts_paper_fanout() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e = _researcher(
        papers=[
            Paper(
                title="P1",
                year="2024",
                authors="A,B",
                abstract="abs1",
                url="u1",
                journal_or_conference="Nature",
                citations=12,
                impact_factor=4.5,
            ),
            Paper(title="P2", year="2023"),
        ]
    )
    flat = flatten(e, fm)
    assert flat["recent_relevant_paper_1"] == "P1"
    assert flat["paper_year_1"] == "2024"
    assert flat["Authors_paper_1"] == "A,B"
    assert flat["Abstract_1"] == "abs1"
    assert flat["URL_1"] == "u1"
    assert flat["journal_or_conference_1"] == "Nature"
    assert flat["number_citations_1"] == 12
    assert flat["journal_impact_factor_1"] == 4.5
    # Second paper present
    assert flat["recent_relevant_paper_2"] == "P2"
    # Missing attributes on second paper -> absent (not None)
    assert "Authors_paper_2" not in flat


def test_array_ip_records() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e = _researcher(
        ip_records=[
            IPRecord(title="T1", filing_year="2020", assignee="MIT", status="granted", url="u")
        ]
    )
    flat = flatten(e, fm)
    assert flat["recent_ip__title_1"] == "T1"
    assert flat["ip_filing_year_1"] == "2020"
    assert flat["ip_assignee_1"] == "MIT"
    assert flat["ip_status_1"] == "granted"
    assert flat["ip_url_1"] == "u"


def test_startup_single_target_rationale_passes_value_through() -> None:
    fm = load_field_map(STARTUP_FM, EntityType.STARTUP)
    e = _startup(startup_name="X", relevance_rationale="Single sentence rationale")
    flat = flatten(e, fm)
    assert flat["relevance_rationale"] == "Single sentence rationale"
    # The startup rubric does NOT have relevance_rationale_1, so no fanout.
    assert "relevance_rationale_1" not in flat


def test_startup_split_list_founders() -> None:
    # Real data: founders is list[str].
    fm = load_field_map(STARTUP_FM, EntityType.STARTUP)
    e = _startup(startup_name="X", founders=["A (CEO)", "B (CTO)"])
    flat = flatten(e, fm)
    assert flat["founder_1"] == "A (CEO)"
    assert flat["founder_2"] == "B (CTO)"


def test_startup_array_leadership_split_attributes_dicts() -> None:
    # Real data: leadership is list[dict {name, title}].
    fm = load_field_map(STARTUP_FM, EntityType.STARTUP)
    e = _startup(
        startup_name="X",
        leadership=[
            {"name": "Alice", "title": "CEO"},
            {"name": "Bob", "title": "CTO"},
        ],
    )
    flat = flatten(e, fm)
    assert flat["leadership_name_1"] == "Alice"
    assert flat["leadership_title_1"] == "CEO"
    assert flat["leadership_name_2"] == "Bob"
    assert flat["leadership_title_2"] == "CTO"


def test_startup_array_leadership_basemodel_items_also_work() -> None:
    # If a caller hands us BaseModel instances, the flattener model_dumps them.
    fm = load_field_map(STARTUP_FM, EntityType.STARTUP)
    e = _startup(
        startup_name="X",
        leadership=[Person(name="Alice"), Person(name="Bob")],
    )
    flat = flatten(e, fm)
    assert flat["leadership_name_1"] == "Alice"
    assert flat["leadership_name_2"] == "Bob"
    # Person.role doesn't map to leadership_title, so title fields stay absent.
    assert "leadership_title_1" not in flat


def test_flatten_rejects_mismatched_entity_type() -> None:
    fm_r = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    e_s = _startup(startup_name="X")
    import pytest

    with pytest.raises(ValueError):
        flatten(e_s, fm_r)
