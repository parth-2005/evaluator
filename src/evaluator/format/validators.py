"""Per-validator check functions.

Each function returns `(ok: bool, reason: str)`. Functions are deliberately
forgiving on type (the upstream pipeline emits ints, floats, and strings
interchangeably for years and counts) but strict on shape (e.g. URLs need a
scheme + netloc; person names need at least two tokens).

Empty / missing values are NOT validated here — `check_format` short-circuits
them as `INVALID` with a `missing` reason. That keeps every validator below
focused on the format question only.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

# Valid score-label spellings — both the hyphenated SPEC form and the
# common "Medium-High" mixed-case spelling seen in real upstream output.
_SCORE_VALUES = {
    "low",
    "medium-low",
    "medium",
    "medium-high",
    "high",
    # Tolerate underscore spellings just in case.
    "medium_low",
    "medium_high",
}

# Patent statuses we accept (lowercased; the xlsx lists pending/granted/
# abandoned/published/withdrawn/ceased; the "Choose one:" variant adds
# Inactive).
_PATENT_STATUSES = {
    "pending",
    "granted",
    "abandoned",
    "published",
    "withdrawn",
    "ceased",
    "inactive",
    "expired",
}

# Funding stages we accept (lowercased). Loose on purpose — the "etc."
# escape hatch in the xlsx means anything stage-like is plausible.
_FUNDING_STAGES_BASE = {
    "pre-seed",
    "preseed",
    "seed",
    "series a",
    "series b",
    "series c",
    "series d",
    "series e",
    "series f",
    "series g",
    "growth",
    "growth equity",
    "ipo",
    "public",
    "acquired",
    "private",
    "bootstrap",
    "bootstrapped",
}

_URL_RE = re.compile(r"^https?://", re.IGNORECASE)

_PERSON_NAME_TOKEN = re.compile(r"[A-Za-zÀ-ɏͰ-῿Ⰰ-￿]")


def _coerce_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        return None
    if isinstance(value, str):
        s = value.strip().lstrip("~+")
        try:
            return int(s)
        except ValueError:
            try:
                f = float(s)
                if f.is_integer():
                    return int(f)
            except ValueError:
                return None
    return None


def _coerce_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip().lstrip("~+")
        # Drop trailing 'k' / 'M' multipliers for plausibility only — the
        # objective engine handles unit normalization. Here we just need
        # to recognize it as numeric.
        s = s.rstrip("kKmMbB")
        try:
            return float(s)
        except ValueError:
            return None
    return None


# --- year ---


def check_year_yyyy(value: Any, _value_format: str | None = None) -> tuple[bool, str]:
    n = _coerce_int(value)
    if n is None:
        return False, f"not an integer year: {value!r}"
    current = datetime.now().year
    if n < 1800 or n > current + 5:
        return False, f"year {n} outside plausible range 1800..{current + 5}"
    return True, ""


# --- month ---


_MONTH_NAMES = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def check_month_mm(value: Any, _value_format: str | None = None) -> tuple[bool, str]:
    n = _coerce_int(value)
    if n is not None:
        if 1 <= n <= 12:
            return True, ""
        return False, f"month {n} outside 1..12"
    if isinstance(value, str):
        s = value.strip().lower()
        if s in _MONTH_NAMES:
            return True, ""
    return False, f"not a month: {value!r}"


# --- URL ---


def check_url(value: Any, _value_format: str | None = None) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"not a string: {type(value).__name__}"
    s = value.strip()
    if not s:
        return False, "empty"
    if not _URL_RE.match(s):
        return False, "missing http(s):// scheme"
    parsed = urlparse(s)
    if not parsed.netloc:
        return False, "no host component"
    if " " in s:
        return False, "contains whitespace"
    return True, ""


# --- score enum ---


def check_score_enum(value: Any, _value_format: str | None = None) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"not a string: {type(value).__name__}"
    s = value.strip().lower()
    if s in _SCORE_VALUES:
        return True, ""
    return False, f"not in score enum: {value!r}"


# --- patent status enum ---


def check_patent_status_enum(
    value: Any, _value_format: str | None = None
) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"not a string: {type(value).__name__}"
    s = value.strip().lower()
    if s in _PATENT_STATUSES:
        return True, ""
    return False, f"not a recognized patent status: {value!r}"


# --- funding stage enum ---


def check_funding_stage_enum(
    value: Any, _value_format: str | None = None
) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"not a string: {type(value).__name__}"
    s = value.strip().lower()
    if s in _FUNDING_STAGES_BASE:
        return True, ""
    # Match "Series X" where X is any letter
    if re.fullmatch(r"series\s+[a-z]", s):
        return True, ""
    return False, f"not a recognized funding stage: {value!r}"


# --- numeric or numeric range ---

_RANGE_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[-–~to]+\s*(-?\d+(?:\.\d+)?)\s*$")


def check_numeric_or_range(
    value: Any, _value_format: str | None = None
) -> tuple[bool, str]:
    # Single numeric
    if isinstance(value, bool):
        return False, "bool is not a numeric value"
    if isinstance(value, (int, float)):
        return True, ""
    if not isinstance(value, str):
        return False, f"not numeric or string: {type(value).__name__}"
    s = value.strip()
    if not s:
        return False, "empty"
    # range form
    if _RANGE_RE.match(s):
        return True, ""
    n = _coerce_float(s)
    if n is not None:
        return True, ""
    return False, f"not numeric or range: {value!r}"


# --- delimited lists ---


def _check_delimited_list(value: Any, delim: str) -> tuple[bool, str]:
    if isinstance(value, list):
        items = [str(x).strip() for x in value]
        items = [x for x in items if x]
        if items:
            return True, ""
        return False, "empty list"
    if not isinstance(value, str):
        return False, f"not a string or list: {type(value).__name__}"
    parts = [p.strip() for p in value.split(delim)]
    parts = [p for p in parts if p]
    if not parts:
        return False, f"no non-empty tokens after splitting on {delim!r}"
    return True, ""


def check_comma_list(value: Any, _value_format: str | None = None) -> tuple[bool, str]:
    return _check_delimited_list(value, ",")


def check_semicolon_list(
    value: Any, _value_format: str | None = None
) -> tuple[bool, str]:
    return _check_delimited_list(value, ";")


# --- person name ---


def check_person_name(value: Any, _value_format: str | None = None) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"not a string: {type(value).__name__}"
    s = value.strip()
    if not s:
        return False, "empty"
    # Strip parenthetical annotations: "Yang Li (李旸)", "Scott Case (Co-founder)"
    s_for_tokens = re.sub(r"\(.*?\)", "", s).strip()
    tokens = s_for_tokens.split()
    if len(tokens) < 2:
        return False, f"fewer than 2 name tokens after stripping parentheticals: {value!r}"
    # Each token must contain at least one letter (so "..." or "1." don't pass)
    for t in tokens:
        if not _PERSON_NAME_TOKEN.search(t):
            return False, f"token {t!r} has no letters"
    return True, ""


# --- non-empty text ---

_LIMIT_RE = re.compile(r"limit\s+(?:to\s+)?(\d+)\s+char", re.IGNORECASE)
_CHAR_MAX_RE = re.compile(r"(\d+)\s+char\s+max", re.IGNORECASE)


def _parse_max_len(value_format: str | None) -> int | None:
    if not value_format:
        return None
    for pat in (_LIMIT_RE, _CHAR_MAX_RE):
        m = pat.search(value_format)
        if m:
            return int(m.group(1))
    return None


def check_non_empty_text(value: Any, value_format: str | None = None) -> tuple[bool, str]:
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return False, "empty string"
        max_len = _parse_max_len(value_format)
        if max_len is not None and len(s) > max_len:
            return False, f"length {len(s)} exceeds limit {max_len}"
        return True, ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True, ""
    if isinstance(value, list) and value:
        return True, ""
    if value is None:
        return False, "missing"
    return True, ""


# --- unknown ---


def check_unknown(value: Any, _value_format: str | None = None) -> tuple[bool, str]:
    # No useful format string was given. Treat presence as valid; absence as
    # invalid. (We deliberately don't reject everything here because the
    # rubric carries many fields whose Value Format cell is blank, and
    # rejecting all of them would tank completeness.)
    if value is None:
        return False, "missing"
    if isinstance(value, str) and not value.strip():
        return False, "empty"
    return True, ""
