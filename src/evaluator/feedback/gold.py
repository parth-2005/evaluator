"""Gold-set seeding from the xlsx templates (SPEC §11).

> "seed a gold set from any filled `Verified Value` cells."

For each row in the template, if the human-review columns (`accuracy
determination` + `Verified Value`) are populated, treat that as a ground-
truth label and persist it as a `HumanLabelRow` attached to a synthetic
`FieldResultRow`. The calibration job reads off the same tables, so seed
labels participate in ECE / agreement immediately.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import openpyxl

from ..contracts.labels import EntityType
from .store import FeedbackStore


_REVIEW_COLUMNS = {
    "field": ("field", "field name"),
    "model_value": ("model value",),
    "accuracy": ("accuracy determination",),
    "verified_value": ("verified value",),
    "confidence": ("confidence",),
    "source_1_name": ("source 1 name",),
    "source_1_url": ("source 1 url",),
}


def _find_header_row(rows) -> tuple[int, dict[str, int]]:
    for r, row in enumerate(rows, start=1):
        if not row:
            continue
        first = row[0]
        if isinstance(first, str) and first.strip().lower() in {"field", "field name"}:
            idx: dict[str, int] = {}
            for i, cell in enumerate(row):
                key = (str(cell).strip().lower() if cell is not None else "")
                if key:
                    idx[key] = i
            return r, idx
        if r > 10:
            break
    raise ValueError("could not locate header row")


def _resolve(idx: dict[str, int], aliases: tuple[str, ...]) -> int | None:
    for a in aliases:
        if a in idx:
            return idx[a]
    return None


def seed_gold_set_from_xlsx(
    *,
    template_path: str | Path,
    entity_type: EntityType,
    sheet_name: str | None = None,
    store: FeedbackStore,
    run_id: str | None = None,
    field_kind: str = "objective",
) -> int:
    """Walk the template, persist each row with a populated `Verified Value`
    cell as a `HumanLabelRow` against a synthetic `FieldResultRow`. Returns
    the count of seeded labels.

    `run_id` is shared across the whole seed batch so the calibration job
    can distinguish gold-set rows from production predictions if it cares
    (it doesn't have to — both contribute to ECE the same way).
    """
    default_sheets = {
        EntityType.RESEARCHER: "Expert Detail Template",
        EntityType.STARTUP: "Startup Detail Template",
    }
    sheet = sheet_name or default_sheets[entity_type]

    wb = openpyxl.load_workbook(template_path, data_only=True, read_only=True)
    try:
        if sheet not in wb.sheetnames:
            raise KeyError(f"sheet '{sheet}' not in {wb.sheetnames}")
        ws = wb[sheet]
        rows = list(ws.iter_rows(values_only=True))
        header_r, idx = _find_header_row(rows[:10])

        i_field = _resolve(idx, _REVIEW_COLUMNS["field"])
        i_model = _resolve(idx, _REVIEW_COLUMNS["model_value"])
        i_acc = _resolve(idx, _REVIEW_COLUMNS["accuracy"])
        i_verified = _resolve(idx, _REVIEW_COLUMNS["verified_value"])
        i_conf = _resolve(idx, _REVIEW_COLUMNS["confidence"])
        i_src_name = _resolve(idx, _REVIEW_COLUMNS["source_1_name"])
        i_src_url = _resolve(idx, _REVIEW_COLUMNS["source_1_url"])

        if i_field is None or i_acc is None or i_verified is None:
            raise ValueError(
                f"template '{sheet}' missing required review columns "
                "(Field / accuracy determination / Verified Value)"
            )

        rid = run_id or store.record_run(
            entity_type=entity_type.value,
            entity_id="gold-seed",
            topic_area="<gold>",
        )

        seeded = 0
        for row in rows[header_r:]:
            if not row:
                continue
            field_name = row[i_field] if i_field is not None and i_field < len(row) else None
            verified_value = row[i_verified] if i_verified < len(row) else None
            accuracy_det = row[i_acc] if i_acc < len(row) else None
            if not isinstance(field_name, str) or not field_name.strip():
                continue
            if (
                verified_value in (None, "")
                and (accuracy_det in (None, ""))
            ):
                continue

            model_value = row[i_model] if i_model is not None and i_model < len(row) else None
            confidence = row[i_conf] if i_conf is not None and i_conf < len(row) else None
            source_name = row[i_src_name] if i_src_name is not None and i_src_name < len(row) else None
            source_url = row[i_src_url] if i_src_url is not None and i_src_url < len(row) else None

            # Synthesize a FieldResultRow for this gold seed, then attach the
            # human label. The predicted_* columns are empty (gold rows have
            # no model prediction by definition); calibration ignores rows
            # without predictions when computing ECE.
            with store.session() as s:
                from .models import FieldResultRow, HumanLabelRow

                fr = FieldResultRow(
                    run_id=rid,
                    entity_type=entity_type.value,
                    field_name=field_name.strip(),
                    field_kind=field_kind,
                    model_value=model_value,
                    predicted_label="<gold>",
                    predicted_confidence="<gold>",
                    verified_value=verified_value,
                    evidence_json=None,
                    tolerance_used=None,
                    created_at=datetime.now(UTC),
                )
                s.add(fr)
                s.flush()  # populate fr.id
                s.add(
                    HumanLabelRow(
                        field_result_id=fr.id,
                        human_label=(str(accuracy_det).strip() if accuracy_det else "PRESENT"),
                        human_verified_value=verified_value,
                        human_confidence=(str(confidence).strip() if confidence else None),
                        reviewer_id="gold-seed",
                        sources_json=(
                            [{"name": source_name, "url": source_url}]
                            if source_name or source_url
                            else None
                        ),
                        created_at=datetime.now(UTC),
                    )
                )
                s.commit()
            seeded += 1

        return seeded
    finally:
        wb.close()
