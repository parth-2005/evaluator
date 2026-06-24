"""Normalizer — maps a typed `NormalizedEntity` to a flat
`dict[field_name, value]` keyed by the rubric field names.

The mapping rules are declarative (YAML), per SPEC §4.3 / §15:
field names come from the xlsx, never hard-coded.
"""

from .fieldmap import (
    ArrayMap,
    FieldMap,
    ScalarMap,
    SplitMap,
    load_field_map,
)
from .flattener import flatten

__all__ = [
    "ArrayMap",
    "FieldMap",
    "ScalarMap",
    "SplitMap",
    "flatten",
    "load_field_map",
]
