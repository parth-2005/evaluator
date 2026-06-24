from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .labels import EntityType, FieldApproach, Tolerance


class RubricEntry(BaseModel):
    """One field-spec compiled from an xlsx template (SPEC §5).

    The compiler (Phase 3) produces a list of these from the Expert / Startup
    template sheet. Strict on extras so a stray spreadsheet column cannot
    silently flow through as untyped state.
    """

    model_config = ConfigDict(extra="forbid")

    entity_type: EntityType
    field_name: str
    description: str | None = None
    required: bool = False
    objective: bool
    # Startup "Sub/Obj" — verify embedded factual claims, judge framing as
    # subjective (SPEC §4.2). For researchers this stays False.
    hybrid: bool = False
    value_format: str | None = None  # raw string from template column
    format_validator: str | None = None  # resolved validator key (Phase 5)
    source_route: list[str] = Field(default_factory=list)
    tolerance: Tolerance = Tolerance.EXACT
    approach: FieldApproach | None = None  # researcher-only column
    notes: str | None = None
