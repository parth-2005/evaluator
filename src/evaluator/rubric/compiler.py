from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl

from ..contracts.labels import EntityType, FieldApproach
from ..contracts.rubric import RubricEntry
from .overrides import ObjectivityOverrides

DEFAULT_SHEET: dict[EntityType, str] = {
    EntityType.RESEARCHER: "Expert Detail Template",
    EntityType.STARTUP: "Startup Detail Template",
}

# Column aliases (lower-cased + stripped) for each canonical column. We tolerate
# either template's naming convention.
_COL_FIELD = ("field", "field name")
_COL_DESC = ("description",)
_COL_APPROACH = ("approach",)  # researcher only
_COL_VALUE_FORMAT = ("value format",)
_COL_REQUIRED = ("must-have", "required?")
_COL_OBJ_SUB = ("objective or subjective",)  # startup only

# Number of consecutive blank rows after which we assume the data section has
# ended. The templates have ~900 trailing blanks; we don't need to scan them.
_BLANK_RUN_TERMINATOR = 25


@dataclass(frozen=True)
class CompiledRubric:
    entity_type: EntityType
    entries: list[RubricEntry]
    skipped_section_rows: list[tuple[int, str]] = field(default_factory=list)
    duplicate_field_names: list[str] = field(default_factory=list)
    unknown_approach_rows: list[tuple[int, str]] = field(default_factory=list)
    unknown_obj_sub_rows: list[tuple[int, str]] = field(default_factory=list)

    @property
    def by_name(self) -> dict[str, RubricEntry]:
        return {e.field_name: e for e in self.entries}


# ---- normalization helpers --------------------------------------------------


def _norm_header(s: Any) -> str:
    return str(s).strip().lower() if s is not None else ""


def _find_header_row(rows: Iterable[tuple]) -> tuple[int, tuple]:
    """Locate the row whose first cell is `Field` or `Field name`."""
    for r, row in enumerate(rows, start=1):
        if not row:
            continue
        first = row[0]
        if isinstance(first, str) and first.strip().lower() in _COL_FIELD:
            return r, row
        if r > 10:
            break
    raise ValueError("rubric template: could not locate a header row in the first 10 rows")


def _build_column_index(header_row: tuple) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, cell in enumerate(header_row):
        key = _norm_header(cell)
        if key and key not in idx:
            idx[key] = i
    return idx


def _resolve_col(col_idx: dict[str, int], aliases: tuple[str, ...]) -> int | None:
    for a in aliases:
        if a in col_idx:
            return col_idx[a]
    return None


def _cell(row: tuple, i: int | None) -> Any:
    if i is None or i >= len(row):
        return None
    return row[i]


def _is_blank_row(row: tuple) -> bool:
    return all(c is None or (isinstance(c, str) and not c.strip()) for c in row)


def _is_section_row(row: tuple) -> bool:
    """A section header row: first cell populated, rest of the meaningful
    columns blank. We check just the first ~6 columns to stay tolerant of
    review-side cells that may have stray text.
    """
    if not row:
        return False
    first = row[0]
    if not (isinstance(first, str) and first.strip()):
        return False
    rest = row[1:6]
    return all(c is None or (isinstance(c, str) and not c.strip()) for c in rest)


def _normalize_field_name(raw: Any) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.startswith("#"):  # '#REF!' style errors
        return None
    return s


def _parse_required(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v) == 1.0
    s = str(v).strip()
    if not s or s.startswith("#"):
        return False
    try:
        return float(s) == 1.0
    except ValueError:
        return s.lower() in {"yes", "true", "y", "required"}


def _normalize_approach(raw: Any) -> tuple[FieldApproach | None, str | None]:
    """Map a raw `approach` cell to a `FieldApproach`.

    Returns (resolved, raw_for_diagnostics). `resolved=None` means we did not
    recognize the value — the caller records it for the diagnostic list.

    Real-world inputs we've seen in the researcher template:
      'LLM', 'Scrape + LLM', 'scrape', 'LLM (innovation graph future)',
      'approach' (a misplaced header echo).
    """
    if raw is None:
        return (None, None)
    s = str(raw).strip()
    if not s:
        return (None, None)
    # Header echo — happens when the column header literal leaks into a data row.
    if s.lower() == "approach":
        return (None, None)
    # Strip parenthetical qualifiers like "LLM (innovation graph future)".
    head = s.split("(")[0].strip().lower().replace(" ", "")
    if head == "llm":
        return (FieldApproach.LLM, s)
    if head == "scrape":
        return (FieldApproach.SCRAPE, s)
    if head == "scrape+llm":
        return (FieldApproach.SCRAPE_LLM, s)
    return (None, s)


def _parse_obj_sub(raw: Any) -> tuple[bool | None, bool, str | None]:
    """Parse the startup template's `Objective or Subjective` cell.

    Returns (objective, hybrid, raw_for_diagnostics). `objective=None` means
    unrecognized.

    Real-world inputs: 'Obj', 'Subj', 'Sub/ Obj' (note the space — SPEC writes
    'Sub/Obj').
    """
    if raw is None:
        return (None, False, None)
    s = str(raw).strip()
    if not s:
        return (None, False, None)
    head = s.lower().replace(" ", "")
    if head == "obj":
        return (True, False, s)
    if head == "subj":
        return (False, False, s)
    if head in {"sub/obj", "obj/sub"}:
        # SPEC §4.2: treat as objective for fact-checking embedded claims,
        # subjective for framing — "a hybrid flag".
        return (True, True, s)
    return (None, False, s)


def _derive_objectivity_from_approach(approach: FieldApproach | None) -> bool:
    # SPEC §4.2: Scrape / Scrape+LLM -> objective, LLM -> subjective.
    return approach in (FieldApproach.SCRAPE, FieldApproach.SCRAPE_LLM)


# ---- main entry point -------------------------------------------------------


def compile_rubric(
    *,
    template_path: str | Path,
    entity_type: EntityType,
    sheet_name: str | None = None,
    overrides: ObjectivityOverrides | None = None,
) -> CompiledRubric:
    """Parse one template sheet into a `CompiledRubric`.

    - `sheet_name` defaults to the canonical sheet for the type.
    - `overrides` flips objectivity per field (SPEC §4.2). Always wins over
       both the column and the approach-derived default.
    - The compiler is tolerant: blank rows, section headers, `#REF!` cells,
       duplicates, unknown approach strings — all are skipped or normalized,
       and a diagnostic list is attached to the result.
    """
    overrides = overrides or ObjectivityOverrides.empty()
    sheet = sheet_name or DEFAULT_SHEET[entity_type]

    wb = openpyxl.load_workbook(template_path, data_only=True, read_only=True)
    try:
        if sheet not in wb.sheetnames:
            raise KeyError(f"sheet '{sheet}' not in {Path(template_path).name}: {wb.sheetnames}")
        ws = wb[sheet]

        # Header autodetect — `read_only` sheets can be iterated, but `[r]`
        # subscripting is not supported, so we cache the first ~10 rows.
        rows_cache: list[tuple] = []
        for r, row in enumerate(ws.iter_rows(values_only=True), start=1):
            rows_cache.append(row)
            if r >= 10:
                break

        header_r, header_row = _find_header_row(rows_cache)
        col_idx = _build_column_index(header_row)

        i_field = _resolve_col(col_idx, _COL_FIELD)
        i_desc = _resolve_col(col_idx, _COL_DESC)
        i_approach = _resolve_col(col_idx, _COL_APPROACH)
        i_value_format = _resolve_col(col_idx, _COL_VALUE_FORMAT)
        i_required = _resolve_col(col_idx, _COL_REQUIRED)
        i_obj_sub = _resolve_col(col_idx, _COL_OBJ_SUB)

        if i_field is None:
            raise ValueError(f"no Field column found in {sheet}")
        if entity_type is EntityType.RESEARCHER and i_approach is None:
            raise ValueError(
                f"researcher template '{sheet}' is missing the `approach` column"
            )
        if entity_type is EntityType.STARTUP and i_obj_sub is None:
            raise ValueError(
                f"startup template '{sheet}' is missing the `Objective or Subjective` column"
            )

        entries: list[RubricEntry] = []
        seen: set[str] = set()
        duplicates: list[str] = []
        section_rows: list[tuple[int, str]] = []
        unknown_approach: list[tuple[int, str]] = []
        unknown_obj_sub: list[tuple[int, str]] = []
        blank_streak = 0

        # Walk every row including the cached ones (after the header).
        all_rows: list[tuple[int, tuple]] = list(enumerate(rows_cache, start=1))
        # Continue iterating beyond the cached prefix.
        for r, row in enumerate(ws.iter_rows(values_only=True, min_row=len(rows_cache) + 1),
                                start=len(rows_cache) + 1):
            all_rows.append((r, row))

        for r, row in all_rows:
            if r <= header_r:
                continue

            if _is_blank_row(row):
                blank_streak += 1
                if blank_streak >= _BLANK_RUN_TERMINATOR:
                    break
                continue
            blank_streak = 0

            if _is_section_row(row):
                section_rows.append((r, str(row[0]).strip()))
                continue

            name = _normalize_field_name(_cell(row, i_field))
            if name is None:
                # Row has data elsewhere but no usable field name — junk.
                continue

            if name in seen:
                duplicates.append(name)
                continue
            seen.add(name)

            description = _cell(row, i_desc)
            description = str(description).strip() if isinstance(description, str) else (
                str(description) if description is not None else None
            )
            value_format = _cell(row, i_value_format)
            value_format = str(value_format).strip() if isinstance(value_format, str) else (
                str(value_format) if value_format is not None else None
            )
            required = _parse_required(_cell(row, i_required))

            # Objectivity resolution differs by entity_type.
            approach: FieldApproach | None = None
            objective: bool
            hybrid = False
            if entity_type is EntityType.RESEARCHER:
                approach, raw_approach = _normalize_approach(_cell(row, i_approach))
                if raw_approach is not None and approach is None:
                    unknown_approach.append((r, raw_approach))
                objective = _derive_objectivity_from_approach(approach)
            else:
                obj_val, hybrid, raw_obj = _parse_obj_sub(_cell(row, i_obj_sub))
                if raw_obj is not None and obj_val is None:
                    unknown_obj_sub.append((r, raw_obj))
                # Default unknown to objective so we fail-loud during checking
                # rather than silently dropping the field.
                objective = True if obj_val is None else obj_val

            # Overrides always win.
            if name in overrides.objective:
                objective = overrides.objective[name]
            if name in overrides.hybrid:
                hybrid = overrides.hybrid[name]

            entries.append(
                RubricEntry(
                    entity_type=entity_type,
                    field_name=name,
                    description=description,
                    required=required,
                    objective=objective,
                    hybrid=hybrid,
                    value_format=value_format,
                    approach=approach,
                )
            )

        return CompiledRubric(
            entity_type=entity_type,
            entries=entries,
            skipped_section_rows=section_rows,
            duplicate_field_names=duplicates,
            unknown_approach_rows=unknown_approach,
            unknown_obj_sub_rows=unknown_obj_sub,
        )
    finally:
        wb.close()
