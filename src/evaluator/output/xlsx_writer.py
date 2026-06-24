"""xlsx writer (SPEC §13).

Opens the matching Expert / Startup template, walks rows, and fills the
review columns (`model value`, `accuracy determination`, `Verified Value`,
`confidence`, `source 1..3 name/url`) for each field we labelled. Writes
to `out_path` — the original template file is never modified.
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

import openpyxl

from ..contracts.labels import EntityType
from ..contracts.results import ObjectiveFieldResult, SubjectiveFieldResult


_DEFAULT_SHEETS = {
    EntityType.RESEARCHER: "Expert Detail Template",
    EntityType.STARTUP: "Startup Detail Template",
}

_REVIEW_COLUMNS = {
    "field": ("field", "field name"),
    "model_value": ("model value",),
    "accuracy": ("accuracy determination",),
    "verified_value": ("verified value",),
    "confidence": ("confidence",),
    "comment": ("comment",),
    "source_1_name": ("source 1 name",),
    "source_1_url": ("source 1 url",),
    "source_2_name": ("source 2 name",),
    "source_2_url": ("source 2 url",),
    "source_3_name": ("source 3 name",),
    "source_3_url": ("source 3 url",),
}


def _norm(s) -> str:
    return str(s).strip().lower() if s is not None else ""


def _find_header_row(ws) -> tuple[int, dict[str, int]]:
    for r, row in enumerate(ws.iter_rows(values_only=True), start=1):
        first = row[0] if row else None
        if isinstance(first, str) and first.strip().lower() in {"field", "field name"}:
            idx: dict[str, int] = {}
            for i, cell in enumerate(row):
                k = _norm(cell)
                if k and k not in idx:
                    idx[k] = i
            return r, idx
        if r > 10:
            break
    raise ValueError("could not locate header row in template")


def _resolve(idx: dict[str, int], aliases: tuple[str, ...]) -> int | None:
    for a in aliases:
        if a in idx:
            return idx[a]
    return None


def _render_value(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, (str, int, float, bool)):
        return str(v)
    return repr(v)


def fill_template_xlsx(
    *,
    template_path: str | Path,
    out_path: str | Path,
    entity_type: EntityType,
    objective_results: Mapping[str, ObjectiveFieldResult] | None = None,
    subjective_results: Mapping[str, SubjectiveFieldResult] | None = None,
    sheet_name: str | None = None,
) -> int:
    """Copy `template_path` to `out_path` and fill the review columns.

    Returns the number of rows written.
    `objective_results` + `subjective_results` are dicts keyed by
    `field_name`. Rows with no matching result are left untouched.
    """
    obj = dict(objective_results or {})
    sub = dict(subjective_results or {})
    sheet = sheet_name or _DEFAULT_SHEETS[entity_type]

    wb = openpyxl.load_workbook(template_path)
    try:
        if sheet not in wb.sheetnames:
            raise KeyError(f"sheet '{sheet}' not in {wb.sheetnames}")
        ws = wb[sheet]
        header_r, idx = _find_header_row(ws)

        i_field = _resolve(idx, _REVIEW_COLUMNS["field"])
        if i_field is None:
            raise ValueError("template missing Field column")
        i_model = _resolve(idx, _REVIEW_COLUMNS["model_value"])
        i_acc = _resolve(idx, _REVIEW_COLUMNS["accuracy"])
        i_verified = _resolve(idx, _REVIEW_COLUMNS["verified_value"])
        i_conf = _resolve(idx, _REVIEW_COLUMNS["confidence"])
        i_comment = _resolve(idx, _REVIEW_COLUMNS["comment"])
        i_src_pairs = [
            (
                _resolve(idx, _REVIEW_COLUMNS[f"source_{n}_name"]),
                _resolve(idx, _REVIEW_COLUMNS[f"source_{n}_url"]),
            )
            for n in (1, 2, 3)
        ]

        written = 0
        for r in range(header_r + 1, ws.max_row + 1):
            field_cell = ws.cell(row=r, column=i_field + 1).value
            if not isinstance(field_cell, str):
                continue
            name = field_cell.strip()
            if not name:
                continue

            o = obj.get(name)
            s = sub.get(name)
            if o is None and s is None:
                continue

            # Objective wins when both present (subjective fields are named
            # distinctly in the rubric so the dict-keying typically avoids
            # collisions).
            if o is not None:
                if i_model is not None:
                    ws.cell(row=r, column=i_model + 1).value = _render_value(o.claimed_value)
                if i_acc is not None:
                    ws.cell(row=r, column=i_acc + 1).value = o.label.value
                if i_verified is not None:
                    ws.cell(row=r, column=i_verified + 1).value = _render_value(o.verified_value)
                if i_conf is not None:
                    ws.cell(row=r, column=i_conf + 1).value = o.confidence.value
                if i_comment is not None and o.reason:
                    ws.cell(row=r, column=i_comment + 1).value = o.reason
                for (i_name, i_url), ev in zip(i_src_pairs, o.evidence[:3]):
                    if i_name is not None:
                        ws.cell(row=r, column=i_name + 1).value = ev.source_name
                    if i_url is not None and ev.source_url:
                        ws.cell(row=r, column=i_url + 1).value = ev.source_url
            elif s is not None:
                if i_model is not None:
                    ws.cell(row=r, column=i_model + 1).value = _render_value(s.claimed_score)
                if i_acc is not None:
                    ws.cell(row=r, column=i_acc + 1).value = s.groundedness.value
                if i_verified is not None and s.assessed_score is not None:
                    ws.cell(row=r, column=i_verified + 1).value = s.assessed_score.value
                if i_conf is not None:
                    ws.cell(row=r, column=i_conf + 1).value = s.confidence.value
                if i_comment is not None and s.rationale:
                    ws.cell(row=r, column=i_comment + 1).value = s.rationale[:500]

            written += 1

        wb.save(out_path)
        return written
    finally:
        wb.close()
