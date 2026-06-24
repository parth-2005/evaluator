from __future__ import annotations

import pytest

from evaluator.contracts.labels import AccuracyLabel, ConfidenceLabel, Tolerance
from evaluator.engines.tolerance import (
    compare,
    compare_exact,
    compare_fuzzy_text,
    compare_numeric_pct,
    compare_order_of_magnitude,
)


# --- exact ---


def test_exact_string_match() -> None:
    r = compare_exact("ABC-123", "abc-123")
    assert r.label is AccuracyLabel.TRUE
    assert r.confidence is ConfidenceLabel.HIGH


def test_exact_string_mismatch() -> None:
    r = compare_exact("ABC", "DEF")
    assert r.label is AccuracyLabel.FALSE


def test_exact_numeric_match() -> None:
    assert compare_exact(2024, "2024").label is AccuracyLabel.TRUE
    assert compare_exact(2024, 2024.0).label is AccuracyLabel.TRUE


def test_exact_missing_is_unverified_not_false() -> None:
    # SPEC §2 non-negotiable.
    assert compare_exact(None, "x").label is AccuracyLabel.UNVERIFIED
    assert compare_exact("x", None).label is AccuracyLabel.UNVERIFIED


# --- numeric_pct ---


def test_numeric_pct_within_tolerance_high_confidence() -> None:
    # 100 vs 110 -> drift 10/110 = 9.09%; default tolerance 20%, half is 10%.
    # 9.09% < 10% -> HIGH confidence.
    r = compare_numeric_pct(100, 110)
    assert r.label is AccuracyLabel.TRUE
    assert r.confidence is ConfidenceLabel.HIGH


def test_numeric_pct_above_half_tolerance_is_medium() -> None:
    # 100 vs 125 -> drift 25/125 = 20% (exactly at tolerance) -> TRUE/MEDIUM.
    r = compare_numeric_pct(100, 125)
    assert r.label is AccuracyLabel.TRUE
    assert r.confidence is ConfidenceLabel.MEDIUM


def test_numeric_pct_tight_drift_is_high_confidence() -> None:
    r = compare_numeric_pct(100, 102)
    assert r.label is AccuracyLabel.TRUE
    assert r.confidence is ConfidenceLabel.HIGH


def test_numeric_pct_drift_above_tolerance_but_within_2x_is_partial() -> None:
    r = compare_numeric_pct(80000, 120000)  # 33% drift; 2*20% = 40%
    assert r.label is AccuracyLabel.PARTIAL


def test_numeric_pct_drift_above_2x_is_false() -> None:
    r = compare_numeric_pct(100, 1000)
    assert r.label is AccuracyLabel.FALSE
    assert r.confidence is ConfidenceLabel.HIGH


def test_numeric_pct_non_numeric_is_unverified() -> None:
    assert compare_numeric_pct("abc", 100).label is AccuracyLabel.UNVERIFIED
    assert compare_numeric_pct(100, "abc").label is AccuracyLabel.UNVERIFIED


def test_numeric_pct_both_zero_is_true() -> None:
    assert compare_numeric_pct(0, 0).label is AccuracyLabel.TRUE


# --- order_of_magnitude ---


def test_oom_same_order() -> None:
    # 80000 vs 82500: same order
    r = compare_order_of_magnitude(80000, 82500)
    assert r.label is AccuracyLabel.TRUE


def test_oom_10x_off_is_partial() -> None:
    r = compare_order_of_magnitude(100, 1500)
    assert r.label is AccuracyLabel.PARTIAL


def test_oom_100x_off_is_false() -> None:
    r = compare_order_of_magnitude(100, 20000)
    assert r.label is AccuracyLabel.FALSE


def test_oom_non_positive_is_unverified() -> None:
    assert compare_order_of_magnitude(0, 10).label is AccuracyLabel.UNVERIFIED
    assert compare_order_of_magnitude(-1, 10).label is AccuracyLabel.UNVERIFIED


# --- fuzzy_text ---


def test_fuzzy_exact_string_is_true_high() -> None:
    r = compare_fuzzy_text("Battery cycle life prediction", "Battery cycle life prediction")
    assert r.label is AccuracyLabel.TRUE
    assert r.confidence is ConfidenceLabel.HIGH


def test_fuzzy_reordered_tokens_still_match() -> None:
    r = compare_fuzzy_text(
        "battery cycle life prediction",
        "prediction battery cycle life",
    )
    # token_set_ratio normalizes word order -> should be high.
    assert r.label is AccuracyLabel.TRUE


def test_fuzzy_near_threshold_is_partial() -> None:
    r = compare_fuzzy_text(
        "Battery cycle life prediction",
        "Battery something prediction model",
    )
    # Expect PARTIAL or FALSE depending on score; either way not TRUE.
    assert r.label in (AccuracyLabel.PARTIAL, AccuracyLabel.FALSE)


def test_fuzzy_no_match() -> None:
    r = compare_fuzzy_text("XYZ ABC", "Completely unrelated content here")
    assert r.label is AccuracyLabel.FALSE


def test_fuzzy_non_string_is_unverified() -> None:
    assert compare_fuzzy_text(123, "x").label is AccuracyLabel.UNVERIFIED


# --- dispatcher ---


@pytest.mark.parametrize(
    "tol",
    [
        Tolerance.EXACT,
        Tolerance.NUMERIC_PCT,
        Tolerance.ORDER_OF_MAGNITUDE,
        Tolerance.FUZZY_TEXT,
    ],
)
def test_dispatcher_covers_every_tolerance(tol) -> None:
    # Won't raise even for weird inputs — each branch is reachable.
    r = compare(100, 100, tol)
    assert r.label in set(AccuracyLabel)
