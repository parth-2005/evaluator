"""Phase 4 integration — flatten real dossier JSONs and assert that key
rubric fields populate correctly. These tests are the proof that the
fieldmap configs match the live data."""

from __future__ import annotations

from pathlib import Path

import pytest

from evaluator.contracts.labels import EntityType
from evaluator.normalize import flatten, load_field_map
from evaluator.sources import iter_bundle

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "data" / "solvay5-611371b7"
RESEARCHER_FM = ROOT / "configs" / "fieldmap_researcher.yaml"
STARTUP_FM = ROOT / "configs" / "fieldmap_startup.yaml"


@pytest.fixture(scope="module")
def entities():
    return list(iter_bundle(BUNDLE))


def test_braatz_flatten(entities) -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    braatz = next(e for e in entities if e.name.startswith("Richard"))
    flat = flatten(braatz, fm)

    # Scalar identity
    assert flat["researcher_name"] == "Richard D. Braatz"
    assert "Massachusetts Institute" in flat["university_organization_name"]

    # Score (claim) echoed into the flat output for the subjective engine.
    # The detail layer's score is an upstream rationale-derived score; the
    # claims layer carries the upstream pipeline's higher-level score. We
    # echo the detail value because that's what the rubric field name maps
    # to — both are "claims" we verify later.
    assert flat["relevance_score"]
    assert flat["credibility_score"]

    # Semicolon split
    assert flat["research_topics_1"].startswith("Control theory")
    assert "research_topics_2" in flat

    # List split
    assert flat["relevance_rationale_1"].startswith("Research spans")
    assert flat["credibility_rationale_1"].startswith("Elected to U.S.")

    # Paper array fanout
    assert "Data-driven prediction" in flat["recent_relevant_paper_1"]
    assert flat["paper_year_1"] == "2019"
    assert "K.A. Severson" in flat["Authors_paper_1"]
    assert flat["number_citations_1"] == 2000
    assert flat["journal_or_conference_1"] == "Nature Energy"

    # IP array fanout
    assert flat["recent_ip__title_1"].startswith("Data-Driven Model")
    assert flat["ip_status_1"] == "granted"
    assert "MIT" in flat["ip_assignee_1"] or "Massachusetts Institute" in flat["ip_assignee_1"]


def test_recurrent_flatten(entities) -> None:
    fm = load_field_map(STARTUP_FM, EntityType.STARTUP)
    rec = next(e for e in entities if e.name == "Recurrent")
    flat = flatten(rec, fm)

    # `detail.startup_name` may include legal-entity disambiguation
    # ("Recurrent (Recurrent Motors, Inc.)").
    assert flat["startup_name"].startswith("Recurrent")
    assert flat["website"]
    assert flat["year_founded"]

    # founders is list[str]
    assert flat["founder_1"].startswith("Scott Case")

    # leadership is list[dict] -> name/title fanout
    assert "leadership_name_1" in flat
    assert "leadership_title_1" in flat

    # awards is list[dict] {name, year}
    assert "award_1_name" in flat
    assert "award_1_year" in flat

    # media is list[dict] {title, month, year}
    assert "media_1_name" in flat
    assert "media_1_year" in flat

    # patents is list[dict] {title, number, year, status, url}
    assert "patent_1_title" in flat
    assert "patent_1_status" in flat

    # case_studies is list[dict] {customer, description}
    assert "case_study_1" in flat
    assert "case_study_1_description" in flat

    # core_technologies is list[dict] {name, details}
    assert "core_technology_1" in flat
    assert "technology_1_details" in flat

    # affiliated_labs is list[dict] {lab_name, institution}
    assert "affiliated_labs_groups_1" in flat
    assert "researcher_affiliation_1" in flat

    # single-target rationale carries the raw value through
    assert flat["relevance_rationale"]

    # list-string split
    assert flat["investor_1"]
    assert flat["customer_1"]
    assert flat["moat_1"]
    assert flat["key_risk_1"]
    assert flat["competitor_1"]


def test_full_bundle_no_crashes(entities) -> None:
    """Every entity in the real bundle flattens without raising."""
    fm_r = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    fm_s = load_field_map(STARTUP_FM, EntityType.STARTUP)

    counts: dict[str, list[int]] = {"researcher": [], "startup": []}
    for e in entities:
        fm = fm_r if e.entity_type is EntityType.RESEARCHER else fm_s
        flat = flatten(e, fm)
        counts[e.entity_type.value].append(len(flat))

    # Every entity should land at least a few populated fields.
    assert all(n > 5 for n in counts["researcher"])
    assert all(n > 5 for n in counts["startup"])
