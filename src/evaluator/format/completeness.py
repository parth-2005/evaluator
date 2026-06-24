from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ..contracts.labels import FormatLabel
from ..contracts.results import CompletenessReport
from ..contracts.rubric import RubricEntry
from .check import check_format

# Drift tolerance for claimed-vs-computed completeness (SPEC §6 — "report it
# and compare to the upstream `completeness_score` claim — flag mismatches").
# 0.10 = 10 percentage points. Stays conservative; tunable per project.
DEFAULT_MISMATCH_THRESHOLD = 0.10


def _normalize_claimed(claimed: float | str | None) -> float | None:
    if claimed is None:
        return None
    if isinstance(claimed, (int, float)):
        return float(claimed)
    if isinstance(claimed, str):
        s = claimed.strip().rstrip("%")
        try:
            v = float(s)
        except ValueError:
            return None
        # Tolerate "92" meaning 92% — anything > 1.0 we assume is a percent.
        if v > 1.0:
            v = v / 100.0
        return v
    return None


def compute_completeness(
    flat: dict[str, Any],
    rubric_entries: Iterable[RubricEntry],
    *,
    claimed: float | str | None = None,
    require_format_valid: bool = True,
    mismatch_threshold: float = DEFAULT_MISMATCH_THRESHOLD,
) -> CompletenessReport:
    """Compute completeness over the required fields (SPEC §6).

    `completeness = (# required fields populated with a non-placeholder,
    format-valid value) / (# required fields)`.

    A field counts as "filled" when:
      - `flat[field_name]` exists, AND
      - the value is not an empty string / empty list, AND
      - (when `require_format_valid`) `check_format` returns VALID.

    A mismatch with the upstream `completeness_score` claim is flagged when
    |computed - claimed| > `mismatch_threshold`.
    """

    required = [e for e in rubric_entries if e.required]
    total = len(required)
    filled = 0
    for entry in required:
        value = flat.get(entry.field_name)
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, (list, dict)) and not value:
            continue
        if require_format_valid:
            r = check_format(value, entry)
            if r.label is FormatLabel.INVALID:
                continue
        filled += 1

    computed = (filled / total) if total else 0.0
    claimed_norm = _normalize_claimed(claimed)
    mismatch = False
    if claimed_norm is not None:
        mismatch = abs(computed - claimed_norm) > mismatch_threshold

    return CompletenessReport(
        required_total=total,
        required_filled=filled,
        computed=computed,
        claimed=claimed_norm,
        mismatch=mismatch,
    )
