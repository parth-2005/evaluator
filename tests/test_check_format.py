from __future__ import annotations

from evaluator.contracts.labels import EntityType, FormatLabel
from evaluator.contracts.rubric import RubricEntry
from evaluator.format import check_format


def _entry(field: str, value_format: str | None = None, required: bool = True) -> RubricEntry:
    return RubricEntry(
        entity_type=EntityType.RESEARCHER,
        field_name=field,
        objective=True,
        required=required,
        value_format=value_format,
    )


def test_check_format_year_valid() -> None:
    r = check_format(2020, _entry("paper_year_1", "YYYY"))
    assert r.label is FormatLabel.VALID
    assert r.field_name == "paper_year_1"


def test_check_format_year_invalid() -> None:
    r = check_format(99, _entry("paper_year_1", "YYYY"))
    assert r.label is FormatLabel.INVALID
    assert r.reason and "1800" in r.reason


def test_check_format_missing_short_circuits() -> None:
    r = check_format(None, _entry("paper_year_1", "YYYY"))
    assert r.label is FormatLabel.INVALID
    assert r.reason == "missing"


def test_check_format_empty_string_short_circuits() -> None:
    r = check_format("   ", _entry("researcher_name", "First Last"))
    assert r.label is FormatLabel.INVALID
    assert r.reason == "empty"


def test_check_format_score_enum() -> None:
    fmt = "Choose one: LOW, MEDIUM-LOW, MEDIUM, MEDIUM-HIGH, HIGH"
    assert check_format("HIGH", _entry("relevance_score", fmt)).label is FormatLabel.VALID
    assert check_format("Medium-High", _entry("relevance_score", fmt)).label is FormatLabel.VALID
    assert check_format("maybe", _entry("relevance_score", fmt)).label is FormatLabel.INVALID


def test_check_format_url() -> None:
    assert (
        check_format("https://example.com", _entry("URL_1", "URL")).label
        is FormatLabel.VALID
    )
    assert (
        check_format("example.com", _entry("URL_1", "URL")).label is FormatLabel.INVALID
    )
