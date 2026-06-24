from __future__ import annotations

from pathlib import Path

import pytest

from evaluator.rubric.overrides import ObjectivityOverrides, load_objectivity_overrides


def test_missing_file_returns_empty(tmp_path: Path) -> None:
    o = load_objectivity_overrides(tmp_path / "does_not_exist.yaml")
    assert o == ObjectivityOverrides.empty()
    assert o.objective == {}
    assert o.hybrid == {}


def test_load_yaml_round_trip(tmp_path: Path) -> None:
    p = tmp_path / "overrides.yaml"
    p.write_text(
        """
objectivity:
  research_topics_1: true
  bogus_field: false
hybrid:
  moats: true
""",
        encoding="utf-8",
    )
    o = load_objectivity_overrides(p)
    assert o.objective == {"research_topics_1": True, "bogus_field": False}
    assert o.hybrid == {"moats": True}


def test_empty_sections_ok(tmp_path: Path) -> None:
    p = tmp_path / "empty.yaml"
    p.write_text("objectivity: {}\nhybrid: {}\n", encoding="utf-8")
    o = load_objectivity_overrides(p)
    assert o.objective == {}


def test_malformed_top_level_raises(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("- not a mapping\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_objectivity_overrides(p)


def test_objectivity_section_must_be_mapping(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("objectivity:\n  - field_a\n  - field_b\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_objectivity_overrides(p)


def test_shipped_researcher_overrides_load() -> None:
    # Sanity-check the file we ship.
    root = Path(__file__).resolve().parents[1]
    o = load_objectivity_overrides(root / "configs" / "objectivity_researcher.yaml")
    assert o.objective.get("research_topics_1") is True
    assert o.objective.get("researcher_name") is True


def test_shipped_startup_overrides_load() -> None:
    root = Path(__file__).resolve().parents[1]
    o = load_objectivity_overrides(root / "configs" / "objectivity_startup.yaml")
    assert o == ObjectivityOverrides.empty()
