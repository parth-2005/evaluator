from __future__ import annotations

import pytest

from evaluator.contracts.labels import ConfidenceLabel, EntityType
from evaluator.feedback import (
    DEFAULT_THRESHOLDS,
    FeedbackStore,
    FieldKind,
    ThresholdTable,
)


def test_defaults_are_conservative() -> None:
    # SPEC §11: start conservative — everything routes to human.
    t = ThresholdTable()
    for et in EntityType:
        for fk in FieldKind:
            assert t.get(et, fk) == 1.0


def test_set_overrides_get() -> None:
    t = ThresholdTable()
    t.set(EntityType.RESEARCHER, FieldKind.OBJECTIVE, 0.85)
    assert t.get(EntityType.RESEARCHER, FieldKind.OBJECTIVE) == 0.85
    # Other cells stay at default
    assert t.get(EntityType.STARTUP, FieldKind.OBJECTIVE) == 1.0


def test_set_rejects_out_of_range() -> None:
    t = ThresholdTable()
    with pytest.raises(ValueError):
        t.set(EntityType.RESEARCHER, FieldKind.OBJECTIVE, 1.5)
    with pytest.raises(ValueError):
        t.set(EntityType.RESEARCHER, FieldKind.OBJECTIVE, -0.1)


def test_confidence_meets_threshold_high_passes_default_not() -> None:
    t = ThresholdTable()
    # Default 1.0; HIGH = 0.9 < 1.0 -> does NOT meet
    assert not t.confidence_meets_threshold(
        EntityType.RESEARCHER, FieldKind.OBJECTIVE, ConfidenceLabel.HIGH
    )


def test_confidence_meets_threshold_after_lowering() -> None:
    t = ThresholdTable()
    t.set(EntityType.RESEARCHER, FieldKind.OBJECTIVE, 0.8)
    assert t.confidence_meets_threshold(
        EntityType.RESEARCHER, FieldKind.OBJECTIVE, ConfidenceLabel.HIGH
    )
    assert not t.confidence_meets_threshold(
        EntityType.RESEARCHER, FieldKind.OBJECTIVE, ConfidenceLabel.MEDIUM
    )


def test_load_from_store_picks_latest_snapshot_per_cell() -> None:
    store = FeedbackStore()
    # Older snapshot
    store.record_calibration_snapshot(
        entity_type="researcher",
        field_kind="objective",
        ece=0.1,
        accuracy=0.8,
        n=10,
        threshold=0.95,
    )
    # Newer snapshot for the same cell
    store.record_calibration_snapshot(
        entity_type="researcher",
        field_kind="objective",
        ece=0.05,
        accuracy=0.9,
        n=50,
        threshold=0.7,
    )
    t = ThresholdTable()
    t.load_from_store(store)
    assert t.get(EntityType.RESEARCHER, FieldKind.OBJECTIVE) == 0.7
    # Cell without snapshot stays at default
    assert t.get(EntityType.STARTUP, FieldKind.SUBJECTIVE) == 1.0
