from __future__ import annotations

from pathlib import Path

import pytest

from evaluator.contracts.labels import EntityType
from evaluator.normalize import load_field_map
from evaluator.normalize.fieldmap import ArrayMap, ScalarMap, SplitMap

ROOT = Path(__file__).resolve().parents[1]
RESEARCHER_FM = ROOT / "configs" / "fieldmap_researcher.yaml"
STARTUP_FM = ROOT / "configs" / "fieldmap_startup.yaml"


def test_load_researcher_fieldmap() -> None:
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    assert fm.entity_type is EntityType.RESEARCHER

    scalar_by_key = {s.detail_key: s.flat_field for s in fm.scalar}
    assert scalar_by_key["researcher_name"] == "researcher_name"
    assert scalar_by_key["h_index"] == "h_index"

    split_by_key = {s.detail_key: s for s in fm.split}
    assert split_by_key["research_topics"].pattern == "research_topics_{i}"
    assert split_by_key["research_topics"].delimiter == ";"
    assert split_by_key["research_topics"].max_items == 10
    assert split_by_key["relevance_rationale"].max_items == 5

    array_by_key = {a.detail_key: a for a in fm.array}
    papers = array_by_key["papers"]
    assert papers.max_items == 4
    attrs = {a.item_key: a.flat_pattern for a in papers.attributes}
    assert attrs["title"] == "recent_relevant_paper_{i}"
    assert attrs["year"] == "paper_year_{i}"


def test_load_startup_fieldmap() -> None:
    fm = load_field_map(STARTUP_FM, EntityType.STARTUP)
    assert fm.entity_type is EntityType.STARTUP

    split_by_key = {s.detail_key: s for s in fm.split}
    # Single-target form: no {i} in pattern.
    assert split_by_key["relevance_rationale"].pattern == "relevance_rationale"
    assert "{i}" not in split_by_key["relevance_rationale"].pattern
    assert split_by_key["founders"].max_items == 4

    array_by_key = {a.detail_key: a for a in fm.array}
    leadership = array_by_key["leadership"]
    attrs = {a.item_key: a.flat_pattern for a in leadership.attributes}
    assert attrs["name"] == "leadership_name_{i}"
    assert attrs["title"] == "leadership_title_{i}"

    awards = array_by_key["awards"]
    awards_attrs = {a.item_key: a.flat_pattern for a in awards.attributes}
    assert awards_attrs["name"] == "award_{i}_name"
    assert awards_attrs["year"] == "award_{i}_year"


def test_fieldmap_malformed_raises(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("- not a mapping\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_field_map(p, EntityType.STARTUP)


def test_fieldmap_array_must_be_list(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("array: not_a_list\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_field_map(p, EntityType.STARTUP)


def test_split_default_delimiter_is_semicolon() -> None:
    # When delimiter is omitted in YAML we default to ';'.
    fm = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    rr = next(s for s in fm.split if s.detail_key == "relevance_rationale")
    assert rr.delimiter == ";"


def test_explicit_null_delimiter_treats_string_as_single_value(tmp_path: Path) -> None:
    p = tmp_path / "fm.yaml"
    p.write_text(
        "split:\n  - detail_key: foo\n    pattern: 'foo_{i}'\n    max: 3\n    delimiter: null\n",
        encoding="utf-8",
    )
    fm = load_field_map(p, EntityType.STARTUP)
    assert fm.split[0].delimiter is None
