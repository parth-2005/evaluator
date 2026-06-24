from __future__ import annotations

from enum import StrEnum


class FormatValidator(StrEnum):
    """One key per format check (SPEC §8).

    The raw `value_format` strings in the xlsx are messy and inconsistent —
    `Choose one: LOW...`, `Select one: Seed...`, `pending, abandoned, granted`,
    `numeric <XX> or range <XX-XX>`, `Limit to 150 characters`, etc. The
    resolver below collapses them onto this small set so the engines stay
    deterministic and testable.
    """

    YEAR_YYYY = "year_yyyy"
    MONTH_MM = "month_mm"
    URL = "url"
    SCORE_ENUM = "score_enum"
    PATENT_STATUS_ENUM = "patent_status_enum"
    FUNDING_STAGE_ENUM = "funding_stage_enum"
    NUMERIC_OR_RANGE = "numeric_or_range"
    COMMA_LIST = "comma_list"
    SEMICOLON_LIST = "semicolon_list"
    PERSON_NAME = "person_name"
    NON_EMPTY_TEXT = "non_empty_text"
    # No useful `value_format` cell — we can still treat the value as
    # non-empty text by default, but mark it so callers know format
    # resolution gave up.
    UNKNOWN = "unknown"


def resolve_format_validator(value_format: str | None) -> FormatValidator:
    """Map a raw value-format string from the xlsx to a `FormatValidator`.

    Tolerance is deliberately broad: real-world cells include
    `'Choose one: LOW, MEDIUM-LOW, MEDIUM, MEDIUM-HIGH, HIGH'`,
    `'pending, abandoned, granted, withdrawn, ceased, published,'` (trailing
    comma!), `'Select one: Seed, Series A, Series B, etc.'`,
    `'numeric <XX> or range <XX-XX>'`,
    `'Integer (may include "~" or "+" to indicate estimates)'`,
    `'Limit to 150 characters'`, `'200 char max'`, etc.

    The catch-all is `NON_EMPTY_TEXT` (titles, descriptions, role
    annotations) — those still get a useful non-empty-string check.
    """
    if not value_format:
        return FormatValidator.UNKNOWN
    s = value_format.strip().lower()

    if s == "yyyy":
        return FormatValidator.YEAR_YYYY
    if s == "mm":
        return FormatValidator.MONTH_MM
    if s in {"url", "full url"}:
        return FormatValidator.URL

    # Score enum: "Choose one: LOW, MEDIUM-LOW, MEDIUM, MEDIUM-HIGH, HIGH"
    if "low" in s and "medium" in s and "high" in s:
        return FormatValidator.SCORE_ENUM

    # Patent-status enum: either the "Choose one: Pending, Published, ..."
    # form or the raw "pending, abandoned, granted, ..." form.
    if "pending" in s and ("granted" in s or "abandoned" in s or "published" in s):
        return FormatValidator.PATENT_STATUS_ENUM

    # Funding-stage enum: "Select one: Seed, Series A, Series B, etc."
    if s.startswith("select one:") and ("seed" in s or "series" in s):
        return FormatValidator.FUNDING_STAGE_ENUM

    # Numeric or numeric range
    if "numeric" in s and "range" in s:
        return FormatValidator.NUMERIC_OR_RANGE
    if s.startswith("integer"):
        return FormatValidator.NUMERIC_OR_RANGE
    if s.startswith("number ") or s.startswith("number("):
        return FormatValidator.NUMERIC_OR_RANGE

    # Lists
    if "semi-colon separated" in s or "semicolon separated" in s:
        return FormatValidator.SEMICOLON_LIST
    if ("comma" in s and "separated list" in s) or "separate by comma" in s:
        return FormatValidator.COMMA_LIST

    if s == "first last":
        return FormatValidator.PERSON_NAME

    # Catch-all: titles, names, descriptions, "Limit to N characters",
    # "Organization name (role)", "City, State, Country", etc.
    return FormatValidator.NON_EMPTY_TEXT
