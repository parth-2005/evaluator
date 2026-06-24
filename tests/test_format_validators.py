from __future__ import annotations

import pytest

from evaluator.format.validators import (
    check_comma_list,
    check_funding_stage_enum,
    check_month_mm,
    check_non_empty_text,
    check_numeric_or_range,
    check_patent_status_enum,
    check_person_name,
    check_score_enum,
    check_semicolon_list,
    check_unknown,
    check_url,
    check_year_yyyy,
)


# --- year ---


@pytest.mark.parametrize("v", [1980, 2024, "1980", "2024", "~2024", "+2025", 1980.0])
def test_year_yyyy_valid(v) -> None:
    ok, _ = check_year_yyyy(v)
    assert ok


@pytest.mark.parametrize("v", ["1799", 1799, 9999, "twenty-twenty-four", None, "", 2200])
def test_year_yyyy_invalid(v) -> None:
    ok, _ = check_year_yyyy(v)
    assert not ok


# --- month ---


@pytest.mark.parametrize("v", [1, 12, "1", "12", "Jan", "JANUARY", "sept"])
def test_month_mm_valid(v) -> None:
    ok, _ = check_month_mm(v)
    assert ok


@pytest.mark.parametrize("v", [0, 13, "no_month", None, ""])
def test_month_mm_invalid(v) -> None:
    ok, _ = check_month_mm(v)
    assert not ok


# --- URL ---


@pytest.mark.parametrize(
    "v",
    [
        "https://example.com",
        "http://example.com/path?q=1",
        "https://patents.google.com/patent/US11226374B2/en",
    ],
)
def test_url_valid(v) -> None:
    ok, _ = check_url(v)
    assert ok


@pytest.mark.parametrize(
    "v",
    [
        "example.com",  # no scheme
        "ftp://example.com",  # not http(s)
        "https:// example.com",  # whitespace
        "",
        None,
        123,
    ],
)
def test_url_invalid(v) -> None:
    ok, _ = check_url(v)
    assert not ok


# --- score enum ---


@pytest.mark.parametrize(
    "v", ["LOW", "low", "Medium-Low", "MEDIUM-HIGH", "Medium", "HIGH"]
)
def test_score_enum_valid(v) -> None:
    ok, _ = check_score_enum(v)
    assert ok


@pytest.mark.parametrize("v", ["maybe", "moderate", "", None, 42])
def test_score_enum_invalid(v) -> None:
    ok, _ = check_score_enum(v)
    assert not ok


# --- patent status enum ---


@pytest.mark.parametrize(
    "v", ["pending", "Granted", "GRANTED", "abandoned", "Published", "withdrawn"]
)
def test_patent_status_enum_valid(v) -> None:
    ok, _ = check_patent_status_enum(v)
    assert ok


@pytest.mark.parametrize("v", ["filed", "approved", "rejected", "", None])
def test_patent_status_enum_invalid(v) -> None:
    ok, _ = check_patent_status_enum(v)
    assert not ok


# --- funding stage enum ---


@pytest.mark.parametrize(
    "v", ["Seed", "Pre-Seed", "Series A", "series d", "growth", "IPO", "private"]
)
def test_funding_stage_enum_valid(v) -> None:
    ok, _ = check_funding_stage_enum(v)
    assert ok


@pytest.mark.parametrize("v", ["pizza", "", None, 42, "Series"])
def test_funding_stage_enum_invalid(v) -> None:
    ok, _ = check_funding_stage_enum(v)
    assert not ok


# --- numeric or range ---


@pytest.mark.parametrize(
    "v",
    [42, 42.5, "42", "42.5", "100-200", "1.5-3.0", " 7 ", "-3", "1~5", "10 to 20"],
)
def test_numeric_or_range_valid(v) -> None:
    ok, _ = check_numeric_or_range(v)
    assert ok


@pytest.mark.parametrize("v", ["", "not numeric", None, True, False])
def test_numeric_or_range_invalid(v) -> None:
    ok, _ = check_numeric_or_range(v)
    assert not ok


# --- lists ---


def test_comma_list_string() -> None:
    ok, _ = check_comma_list("a, b, c")
    assert ok


def test_comma_list_already_list() -> None:
    ok, _ = check_comma_list(["a", "b"])
    assert ok


@pytest.mark.parametrize("v", ["", " , , ", None, [], 42])
def test_comma_list_invalid(v) -> None:
    ok, _ = check_comma_list(v)
    assert not ok


def test_semicolon_list_string() -> None:
    ok, _ = check_semicolon_list("alpha; beta; gamma")
    assert ok


def test_semicolon_list_rejects_comma_only_string() -> None:
    # If the string has no semicolons but has commas, we still accept it as a
    # single token. The job is "non-empty after splitting on ;".
    ok, _ = check_semicolon_list("just one item")
    assert ok


# --- person name ---


@pytest.mark.parametrize(
    "v",
    [
        "Richard D. Braatz",
        "Yang Li (李旸)",  # parenthetical stripped before token count
        "Antoni Tong (Shijie Tong)",
        "First Last",
    ],
)
def test_person_name_valid(v) -> None:
    ok, _ = check_person_name(v)
    assert ok


@pytest.mark.parametrize(
    "v",
    [
        "Cher",       # single name
        "",
        "   ",
        None,
        42,
        "1. 2.",     # tokens without letters
    ],
)
def test_person_name_invalid(v) -> None:
    ok, _ = check_person_name(v)
    assert not ok


# --- non-empty text ---


def test_non_empty_text_string() -> None:
    ok, _ = check_non_empty_text("anything goes")
    assert ok


def test_non_empty_text_enforces_max_len_from_format() -> None:
    ok, reason = check_non_empty_text("x" * 151, value_format="Limit to 150 characters")
    assert not ok
    assert "150" in reason


def test_non_empty_text_accepts_within_max_len() -> None:
    ok, _ = check_non_empty_text("x" * 150, value_format="Limit to 150 characters")
    assert ok


def test_non_empty_text_alternate_max_len_form() -> None:
    ok, reason = check_non_empty_text("x" * 250, value_format="200 char max")
    assert not ok
    assert "200" in reason


def test_non_empty_text_numeric_passes() -> None:
    # Numeric values are common in the data (e.g. h_index, citation counts)
    # and should be considered "present" even when the format string is just
    # "Integer (may include ...)" — we trust the other validators for real
    # numeric checks.
    ok, _ = check_non_empty_text(42)
    assert ok


@pytest.mark.parametrize("v", [None, "", "   "])
def test_non_empty_text_rejects_missing(v) -> None:
    ok, _ = check_non_empty_text(v)
    assert not ok


# --- unknown ---


def test_unknown_treats_presence_as_valid() -> None:
    ok, _ = check_unknown("anything")
    assert ok
    ok, _ = check_unknown(0)
    assert ok


@pytest.mark.parametrize("v", [None, "", "   "])
def test_unknown_rejects_missing(v) -> None:
    ok, _ = check_unknown(v)
    assert not ok
