from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class ObjectivityOverrides:
    """Per-field objectivity overrides (SPEC §4.2).

    `objective` maps field_name -> bool. The compiler applies these AFTER
    the template-derived objectivity, so an override always wins.

    `hybrid` maps field_name -> bool. Used to flag startup-template
    Sub/Obj fields explicitly when the override list wants to set them
    without retreading the column-parse logic.
    """

    objective: Mapping[str, bool] = field(default_factory=dict)
    hybrid: Mapping[str, bool] = field(default_factory=dict)

    @classmethod
    def empty(cls) -> ObjectivityOverrides:
        return cls()


def load_objectivity_overrides(path: str | Path) -> ObjectivityOverrides:
    """Load overrides from a YAML file shaped as:

        objectivity:
          field_name_1: true
          field_name_2: false
        hybrid:
          field_name_3: true

    A missing file returns the empty set. A malformed file raises.
    """

    p = Path(path)
    if not p.exists():
        return ObjectivityOverrides.empty()

    with p.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    if not isinstance(raw, dict):
        raise ValueError(f"{p}: expected a mapping at the top level, got {type(raw).__name__}")

    objective = raw.get("objectivity", {}) or {}
    hybrid = raw.get("hybrid", {}) or {}

    if not isinstance(objective, dict):
        raise ValueError(f"{p}: `objectivity` must be a mapping")
    if not isinstance(hybrid, dict):
        raise ValueError(f"{p}: `hybrid` must be a mapping")

    return ObjectivityOverrides(
        objective={str(k): bool(v) for k, v in objective.items()},
        hybrid={str(k): bool(v) for k, v in hybrid.items()},
    )
