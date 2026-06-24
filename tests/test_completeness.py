from __future__ import annotations

from evaluator.contracts.labels import EntityType
from evaluator.contracts.rubric import RubricEntry
from evaluator.format import compute_completeness


def _entry(name: str, *, required: bool, value_format: str | None = None) -> RubricEntry:
    return RubricEntry(
        entity_type=EntityType.STARTUP,
        field_name=name,
        objective=True,
        required=required,
        value_format=value_format,
    )


def test_completeness_basic_two_of_three_required() -> None:
    entries = [
        _entry("a", required=True),
        _entry("b", required=True),
        _entry("c", required=True),
        _entry("d", required=False),  # ignored
    ]
    flat = {"a": "x", "b": "y", "d": "ignored"}
    r = compute_completeness(flat, entries)
    assert r.required_total == 3
    assert r.required_filled == 2
    assert abs(r.computed - (2 / 3)) < 1e-9


def test_completeness_empty_required_zero_denominator() -> None:
    r = compute_completeness({}, [_entry("a", required=False)])
    assert r.required_total == 0
    assert r.computed == 0.0


def test_completeness_format_invalid_does_not_count() -> None:
    entries = [
        _entry("year", required=True, value_format="YYYY"),
        _entry("name", required=True, value_format="First Last"),
    ]
    flat = {"year": "not-a-year", "name": "Richard Braatz"}
    r = compute_completeness(flat, entries)
    assert r.required_total == 2
    assert r.required_filled == 1  # only `name` counts


def test_completeness_skip_format_check() -> None:
    entries = [_entry("year", required=True, value_format="YYYY")]
    flat = {"year": "not-a-year"}
    r = compute_completeness(flat, entries, require_format_valid=False)
    assert r.required_filled == 1  # presence-only


def test_completeness_claim_within_threshold_no_mismatch() -> None:
    entries = [_entry(f"f{i}", required=True) for i in range(10)]
    flat = {f"f{i}": "x" for i in range(8)}  # 80%
    r = compute_completeness(flat, entries, claimed=0.85, mismatch_threshold=0.10)
    assert r.computed == 0.8
    assert r.claimed == 0.85
    assert r.mismatch is False


def test_completeness_claim_outside_threshold_mismatch() -> None:
    entries = [_entry(f"f{i}", required=True) for i in range(10)]
    flat = {f"f{i}": "x" for i in range(5)}  # 50%
    r = compute_completeness(flat, entries, claimed=0.92, mismatch_threshold=0.10)
    assert r.mismatch is True


def test_completeness_accepts_string_claim_as_percent() -> None:
    entries = [_entry(f"f{i}", required=True) for i in range(10)]
    flat = {f"f{i}": "x" for i in range(8)}
    r = compute_completeness(flat, entries, claimed="80")
    # "80" parsed as 80% -> 0.80 -> within 10% of 0.80
    assert r.claimed == 0.80
    assert r.mismatch is False


def test_completeness_unparseable_claim_yields_no_mismatch() -> None:
    entries = [_entry("f", required=True)]
    flat = {"f": "x"}
    r = compute_completeness(flat, entries, claimed="garbage")
    assert r.claimed is None
    assert r.mismatch is False


def test_completeness_empty_list_value_does_not_count_as_filled() -> None:
    entries = [_entry("items", required=True)]
    flat = {"items": []}
    r = compute_completeness(flat, entries)
    assert r.required_filled == 0
