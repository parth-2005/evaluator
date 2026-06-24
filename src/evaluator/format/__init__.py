"""Format engine (SPEC §8).

Deterministic format validation that runs BEFORE any network fetch. The
engine emits a `FormatLabel` (valid / invalid) per field; format-invalid
required fields short-circuit completeness and can flip escalation to
`route_to_human` (SPEC §8).

Three pieces:
  - `FormatValidator` enum + `resolve_format_validator(value_format)` —
    parses the raw xlsx string into a validator key.
  - per-validator check functions in `validators.py`.
  - `check_format(value, entry)` entry point + `compute_completeness(...)`.
"""

from .check import check_format
from .completeness import compute_completeness
from .registry import (
    FormatValidator,
    resolve_format_validator,
)

__all__ = [
    "FormatValidator",
    "check_format",
    "compute_completeness",
    "resolve_format_validator",
]
