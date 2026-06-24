from __future__ import annotations

from typing import Any, Callable

from ..contracts.labels import FormatLabel
from ..contracts.results import FormatCheckResult
from ..contracts.rubric import RubricEntry
from . import validators as _v
from .registry import FormatValidator, resolve_format_validator

CheckFn = Callable[[Any, str | None], tuple[bool, str]]

_DISPATCH: dict[FormatValidator, CheckFn] = {
    FormatValidator.YEAR_YYYY: _v.check_year_yyyy,
    FormatValidator.MONTH_MM: _v.check_month_mm,
    FormatValidator.URL: _v.check_url,
    FormatValidator.SCORE_ENUM: _v.check_score_enum,
    FormatValidator.PATENT_STATUS_ENUM: _v.check_patent_status_enum,
    FormatValidator.FUNDING_STAGE_ENUM: _v.check_funding_stage_enum,
    FormatValidator.NUMERIC_OR_RANGE: _v.check_numeric_or_range,
    FormatValidator.COMMA_LIST: _v.check_comma_list,
    FormatValidator.SEMICOLON_LIST: _v.check_semicolon_list,
    FormatValidator.PERSON_NAME: _v.check_person_name,
    FormatValidator.NON_EMPTY_TEXT: _v.check_non_empty_text,
    FormatValidator.UNKNOWN: _v.check_unknown,
}


def check_format(value: Any, entry: RubricEntry) -> FormatCheckResult:
    """Validate `value` against `entry.value_format`.

    Empty / missing values short-circuit to `INVALID` with a `missing` reason
    so completeness computation can treat presence and validity uniformly
    (SPEC §8 — a format-invalid required field lowers completeness).
    """

    if value is None:
        return FormatCheckResult(
            field_name=entry.field_name, label=FormatLabel.INVALID, reason="missing"
        )
    if isinstance(value, str) and not value.strip():
        return FormatCheckResult(
            field_name=entry.field_name, label=FormatLabel.INVALID, reason="empty"
        )

    validator = resolve_format_validator(entry.value_format)
    fn = _DISPATCH[validator]
    ok, reason = fn(value, entry.value_format)
    return FormatCheckResult(
        field_name=entry.field_name,
        label=FormatLabel.VALID if ok else FormatLabel.INVALID,
        reason=reason or None,
    )
