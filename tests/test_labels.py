from __future__ import annotations

import pytest

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    EscalationAction,
    FieldApproach,
    FormatLabel,
    GroundednessLabel,
    MatchLabel,
    ScoreLabel,
    Tolerance,
)


def test_score_label_values_use_hyphenated_form():
    # SPEC §6 spells "MEDIUM-LOW" / "MEDIUM-HIGH" with a hyphen — the wire
    # value must match exactly even though the Python member is underscored.
    assert ScoreLabel.MEDIUM_LOW.value == "MEDIUM-LOW"
    assert ScoreLabel.MEDIUM_HIGH.value == "MEDIUM-HIGH"
    assert ScoreLabel("HIGH") is ScoreLabel.HIGH


def test_unverified_is_distinct_from_false():
    # Single most damaging bug, per SPEC §2: never collapse absence to FALSE.
    assert AccuracyLabel.UNVERIFIED is not AccuracyLabel.FALSE
    assert AccuracyLabel.UNVERIFIED.value == "UNVERIFIED"


def test_entity_type_values():
    assert EntityType.RESEARCHER.value == "researcher"
    assert EntityType.STARTUP.value == "startup"


def test_field_approach_matches_template_column():
    # Researcher template uses these literal strings.
    assert FieldApproach.SCRAPE_LLM.value == "Scrape+LLM"


@pytest.mark.parametrize(
    ("enum_cls", "expected_count"),
    [
        (FormatLabel, 2),
        (AccuracyLabel, 4),
        (MatchLabel, 3),
        (ConfidenceLabel, 3),
        (ScoreLabel, 5),
        (GroundednessLabel, 3),
        (EscalationAction, 2),
        (EntityType, 2),
        (Tolerance, 4),
        (FieldApproach, 3),
    ],
)
def test_enum_membership_counts(enum_cls: type, expected_count: int) -> None:
    assert len(list(enum_cls)) == expected_count
