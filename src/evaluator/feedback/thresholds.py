"""Per-(entity_type, field_kind) escalation thresholds (SPEC §11).

`ThresholdTable` maps to a confidence floor in [0, 1]. A field result whose
confidence rank (low=0.3, medium=0.6, high=0.9) meets the threshold AND
whose label is not `UNVERIFIED` may auto-approve; otherwise it routes to a
human reviewer.

We ship conservative defaults: 1.0 everywhere, meaning *everything routes
to human until calibration earns the handoff* (SPEC §11 — "starting
conservative (everything routes to human)").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from ..contracts.labels import ConfidenceLabel, EntityType


class FieldKind(StrEnum):
    OBJECTIVE = "objective"
    SUBJECTIVE = "subjective"


# Confidence -> numeric, used for threshold comparisons.
CONFIDENCE_NUMERIC: dict[str, float] = {
    ConfidenceLabel.LOW.value: 0.3,
    ConfidenceLabel.MEDIUM.value: 0.6,
    ConfidenceLabel.HIGH.value: 0.9,
}


# SPEC §11: start conservative — every cell requires >= HIGH (1.0 = no
# auto-approval). Calibration lowers the threshold per cell once ECE clears.
DEFAULT_THRESHOLDS: dict[tuple[EntityType, FieldKind], float] = {
    (EntityType.RESEARCHER, FieldKind.OBJECTIVE): 1.0,
    (EntityType.RESEARCHER, FieldKind.SUBJECTIVE): 1.0,
    (EntityType.STARTUP, FieldKind.OBJECTIVE): 1.0,
    (EntityType.STARTUP, FieldKind.SUBJECTIVE): 1.0,
}


@dataclass
class ThresholdTable:
    """Mutable per-cell threshold table.

    Persistence is intentionally outside the class — the calibration job
    writes `CalibrationSnapshot.threshold` and `ThresholdTable.load_from_store`
    re-hydrates from the latest snapshot per cell.
    """

    overrides: dict[tuple[EntityType, FieldKind], float] = field(default_factory=dict)
    defaults: dict[tuple[EntityType, FieldKind], float] = field(
        default_factory=lambda: dict(DEFAULT_THRESHOLDS)
    )

    def get(self, entity_type: EntityType, field_kind: FieldKind) -> float:
        key = (entity_type, field_kind)
        if key in self.overrides:
            return self.overrides[key]
        return self.defaults.get(key, 1.0)

    def set(
        self,
        entity_type: EntityType,
        field_kind: FieldKind,
        value: float,
    ) -> None:
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"threshold must be in [0, 1], got {value}")
        self.overrides[(entity_type, field_kind)] = value

    def confidence_meets_threshold(
        self,
        entity_type: EntityType,
        field_kind: FieldKind,
        confidence: ConfidenceLabel,
    ) -> bool:
        numeric = CONFIDENCE_NUMERIC.get(confidence.value, 0.0)
        return numeric >= self.get(entity_type, field_kind)

    def load_from_store(self, store) -> None:
        """Replace overrides with the latest persisted thresholds (per cell)."""
        for et in EntityType:
            for fk in FieldKind:
                snap = store.latest_calibration(
                    entity_type=et.value, field_kind=fk.value
                )
                if snap is not None and snap.threshold is not None:
                    self.overrides[(et, fk)] = float(snap.threshold)
