from __future__ import annotations

import pytest
from pydantic import ValidationError

from evaluator.contracts.labels import EntityType, FieldApproach, Tolerance
from evaluator.contracts.rubric import RubricEntry


def test_rubric_entry_minimal_researcher() -> None:
    e = RubricEntry(
        entity_type=EntityType.RESEARCHER,
        field_name="h_index",
        required=True,
        objective=True,
        value_format="numeric",
        tolerance=Tolerance.NUMERIC_PCT,
        approach=FieldApproach.SCRAPE,
        source_route=["openalex"],
    )
    assert e.tolerance is Tolerance.NUMERIC_PCT
    assert e.approach is FieldApproach.SCRAPE


def test_rubric_entry_minimal_startup_hybrid() -> None:
    # Sub/Obj entry from the startup template (SPEC §4.2).
    e = RubricEntry(
        entity_type=EntityType.STARTUP,
        field_name="moats",
        objective=True,
        hybrid=True,
        value_format="semi-colon separated list",
        tolerance=Tolerance.FUZZY_TEXT,
    )
    assert e.hybrid is True
    assert e.approach is None  # startup template has no approach column


def test_rubric_entry_forbids_extra() -> None:
    with pytest.raises(ValidationError):
        RubricEntry(
            entity_type=EntityType.STARTUP,
            field_name="x",
            objective=True,
            unknown_column="oops",  # type: ignore[call-arg]
        )
