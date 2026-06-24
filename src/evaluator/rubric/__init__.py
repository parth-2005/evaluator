"""Rubric compiler — one compiler, two sheets (SPEC §4.2).

Reads the Expert / Startup template xlsx and emits a list of `RubricEntry`s
plus diagnostics about skipped rows and duplicates. The compiler stays
type-agnostic; per-type behaviour (which sheet, which columns, how to derive
objectivity) lives in this module's small lookup tables.
"""

from .compiler import (
    DEFAULT_SHEET,
    CompiledRubric,
    compile_rubric,
)
from .overrides import (
    ObjectivityOverrides,
    load_objectivity_overrides,
)

__all__ = [
    "DEFAULT_SHEET",
    "CompiledRubric",
    "ObjectivityOverrides",
    "compile_rubric",
    "load_objectivity_overrides",
]
