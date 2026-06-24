"""Tolerance-band comparators (SPEC §7 — "counts get tolerance bands +
timestamps, never exact match").

Each comparator takes `(claim, evidence)` and returns a `ToleranceResult`
carrying the right `AccuracyLabel` + `ConfidenceLabel` + a human-readable
reason. `compare(...)` dispatches by `Tolerance`.

The `UNVERIFIED`-not-`FALSE` rule (SPEC §2) is honoured: when a value can't
even be coerced to the expected type, we return `UNVERIFIED` + low
confidence rather than `FALSE`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from rapidfuzz import fuzz

from ..contracts.labels import AccuracyLabel, ConfidenceLabel, Tolerance


@dataclass(frozen=True)
class ToleranceResult:
    label: AccuracyLabel
    confidence: ConfidenceLabel
    reason: str


def _coerce_float(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().lstrip("~+").rstrip("kKmMbB")
        try:
            return float(s)
        except ValueError:
            return None
    return None


def compare_exact(claim: Any, evidence: Any) -> ToleranceResult:
    """String-exact (case-insensitive after strip) or numeric-exact.

    Used for DOIs, patent numbers, years, domains — identifiers that should
    match character-for-character (SPEC §7 — "DOIs, years, patent numbers,
    domains -> exact").
    """
    if claim is None or evidence is None:
        return ToleranceResult(
            AccuracyLabel.UNVERIFIED, ConfidenceLabel.LOW, "missing value"
        )

    c_num = _coerce_float(claim)
    e_num = _coerce_float(evidence)
    if c_num is not None and e_num is not None:
        if c_num == e_num:
            return ToleranceResult(
                AccuracyLabel.TRUE, ConfidenceLabel.HIGH, "numeric exact match"
            )
        return ToleranceResult(
            AccuracyLabel.FALSE,
            ConfidenceLabel.HIGH,
            f"numeric mismatch: {c_num} != {e_num}",
        )

    cs = str(claim).strip().lower()
    es = str(evidence).strip().lower()
    if not cs or not es:
        return ToleranceResult(
            AccuracyLabel.UNVERIFIED, ConfidenceLabel.LOW, "empty string"
        )
    if cs == es:
        return ToleranceResult(
            AccuracyLabel.TRUE, ConfidenceLabel.HIGH, "string exact match"
        )
    return ToleranceResult(
        AccuracyLabel.FALSE,
        ConfidenceLabel.HIGH,
        f"strings differ: {claim!r} vs {evidence!r}",
    )


def compare_numeric_pct(
    claim: Any, evidence: Any, *, tolerance_pct: float = 0.20
) -> ToleranceResult:
    """Within ±X% — for citation counts, funding figures, employee counts.

    Default ±20% reflects the SPEC §7 observation that "OpenAlex vs Semantic
    Scholar citation counts disagree ~2x" — i.e. two honest sources can
    disagree substantially. Drift above 2x the tolerance is `FALSE`.
    """
    c = _coerce_float(claim)
    e = _coerce_float(evidence)
    if c is None or e is None:
        return ToleranceResult(
            AccuracyLabel.UNVERIFIED, ConfidenceLabel.LOW, "non-numeric value"
        )
    if c == 0 and e == 0:
        return ToleranceResult(
            AccuracyLabel.TRUE, ConfidenceLabel.HIGH, "both zero"
        )
    denom = max(abs(c), abs(e))
    if denom == 0:
        return ToleranceResult(
            AccuracyLabel.PARTIAL, ConfidenceLabel.LOW, "ambiguous zero"
        )
    drift = abs(c - e) / denom
    if drift <= tolerance_pct:
        conf = (
            ConfidenceLabel.HIGH
            if drift <= tolerance_pct / 2
            else ConfidenceLabel.MEDIUM
        )
        return ToleranceResult(
            AccuracyLabel.TRUE,
            conf,
            f"drift {drift:.1%} within ±{tolerance_pct:.0%}",
        )
    if drift <= tolerance_pct * 2:
        return ToleranceResult(
            AccuracyLabel.PARTIAL,
            ConfidenceLabel.MEDIUM,
            f"drift {drift:.1%} above ±{tolerance_pct:.0%} but within 2x",
        )
    return ToleranceResult(
        AccuracyLabel.FALSE,
        ConfidenceLabel.HIGH,
        f"drift {drift:.1%} > 2x tolerance ±{tolerance_pct:.0%}",
    )


def compare_order_of_magnitude(claim: Any, evidence: Any) -> ToleranceResult:
    """Same order of magnitude -> TRUE; ~10x off -> PARTIAL; ~100x+ -> FALSE.

    For ballpark counts where the claim may be rounded heavily — e.g.
    "approximately 80k citations" vs OpenAlex's exact 82,341.
    """
    c = _coerce_float(claim)
    e = _coerce_float(evidence)
    if c is None or e is None:
        return ToleranceResult(
            AccuracyLabel.UNVERIFIED, ConfidenceLabel.LOW, "non-numeric value"
        )
    if c <= 0 or e <= 0:
        return ToleranceResult(
            AccuracyLabel.UNVERIFIED,
            ConfidenceLabel.LOW,
            "non-positive value (cannot compute log)",
        )
    log_drift = abs(math.log10(c) - math.log10(e))
    if log_drift < 1.0:
        return ToleranceResult(
            AccuracyLabel.TRUE,
            ConfidenceLabel.MEDIUM,
            f"same order of magnitude (log10 drift {log_drift:.2f})",
        )
    if log_drift < 2.0:
        return ToleranceResult(
            AccuracyLabel.PARTIAL,
            ConfidenceLabel.MEDIUM,
            f"~10x off (log10 drift {log_drift:.2f})",
        )
    return ToleranceResult(
        AccuracyLabel.FALSE,
        ConfidenceLabel.HIGH,
        f"~100x+ off (log10 drift {log_drift:.2f})",
    )


def compare_fuzzy_text(
    claim: Any, evidence: Any, *, threshold: int = 85
) -> ToleranceResult:
    """Title-like fuzzy match using `rapidfuzz.token_set_ratio`.

    The token-set ratio ignores word order and duplicate tokens, so it
    handles "Data-driven prediction of battery cycle life" vs "Battery cycle
    life prediction, data-driven" robustly.
    """
    if not isinstance(claim, str) or not isinstance(evidence, str):
        return ToleranceResult(
            AccuracyLabel.UNVERIFIED, ConfidenceLabel.LOW, "non-string value"
        )
    c, e = claim.strip(), evidence.strip()
    if not c or not e:
        return ToleranceResult(
            AccuracyLabel.UNVERIFIED, ConfidenceLabel.LOW, "empty string"
        )
    score = fuzz.token_set_ratio(c, e)
    if score >= threshold:
        conf = ConfidenceLabel.HIGH if score >= 95 else ConfidenceLabel.MEDIUM
        return ToleranceResult(
            AccuracyLabel.TRUE, conf, f"fuzzy score {score} >= {threshold}"
        )
    if score >= threshold - 15:
        return ToleranceResult(
            AccuracyLabel.PARTIAL,
            ConfidenceLabel.MEDIUM,
            f"fuzzy score {score} near threshold {threshold}",
        )
    return ToleranceResult(
        AccuracyLabel.FALSE,
        ConfidenceLabel.HIGH,
        f"fuzzy score {score} << threshold {threshold}",
    )


def compare(claim: Any, evidence: Any, tolerance: Tolerance) -> ToleranceResult:
    """Dispatch on `Tolerance`. The objective engine routes through here so
    per-field tolerance choices live in the routing table, not in callers.
    """
    if tolerance is Tolerance.EXACT:
        return compare_exact(claim, evidence)
    if tolerance is Tolerance.NUMERIC_PCT:
        return compare_numeric_pct(claim, evidence)
    if tolerance is Tolerance.ORDER_OF_MAGNITUDE:
        return compare_order_of_magnitude(claim, evidence)
    if tolerance is Tolerance.FUZZY_TEXT:
        return compare_fuzzy_text(claim, evidence)
    raise ValueError(f"unknown tolerance: {tolerance}")
