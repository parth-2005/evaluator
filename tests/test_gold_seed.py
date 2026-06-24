from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from evaluator.contracts.labels import EntityType
from evaluator.feedback import FeedbackStore, seed_gold_set_from_xlsx
from evaluator.feedback.models import FieldResultRow, HumanLabelRow


def _make_template(path: Path, sheet: str, rows: list[list]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    for row in rows:
        ws.append(row)
    wb.save(path)


def _researcher_template(tmp_path: Path) -> Path:
    p = tmp_path / "expert.xlsx"
    rows = [
        [],  # title row
        ["Field", "Description", "approach", "Value Format", "Must-have",
         "model value", "accuracy determination", "Verified Value",
         "confidence", "comment", "source 1 name", "source 1 url"],
        # Populated row -> seeded
        ["h_index", "", "Scrape", "numeric", "1.0",
         "120", "TRUE", "125", "high", "", "OpenAlex", "https://example.com"],
        # Empty review columns -> skipped
        ["total_citations", "", "Scrape", "numeric", "1.0",
         "", "", "", "", "", "", ""],
        # Verified Value populated but accuracy blank -> still seeded
        ["recent_relevant_paper_1", "", "Scrape+LLM", "Paper Title", "1.0",
         "X", "", "Real paper title", "", "", "", ""],
    ]
    _make_template(p, "Expert Detail Template", rows)
    return p


def test_seed_inserts_one_row_per_populated_field(tmp_path: Path) -> None:
    p = _researcher_template(tmp_path)
    store = FeedbackStore()
    n = seed_gold_set_from_xlsx(
        template_path=p,
        entity_type=EntityType.RESEARCHER,
        store=store,
    )
    assert n == 2  # h_index + recent_relevant_paper_1
    with store.session() as s:
        rows = s.query(FieldResultRow).all()
        labels = s.query(HumanLabelRow).all()
    assert len(rows) == 2
    assert len(labels) == 2
    field_names = {r.field_name for r in rows}
    assert field_names == {"h_index", "recent_relevant_paper_1"}
    # The row with accuracy 'TRUE' should carry that as the human label
    h_row = next(l for l in labels if l.human_verified_value == "125")
    assert h_row.human_label == "TRUE"
    assert h_row.human_confidence == "high"


def test_seed_links_into_calibration_pairs_only_with_predictions(tmp_path: Path) -> None:
    # Gold seeds have predicted_label "<gold>" and confidence "<gold>",
    # so they ARE returned by pairs_for_calibration (no special filter).
    # That's fine — the calibration job downstream can choose to ignore
    # them. This test pins the current behaviour so it's not silently
    # changed.
    p = _researcher_template(tmp_path)
    store = FeedbackStore()
    seed_gold_set_from_xlsx(
        template_path=p,
        entity_type=EntityType.RESEARCHER,
        store=store,
    )
    pairs = store.pairs_for_calibration(entity_type="researcher", field_kind="objective")
    # 2 seeded rows, each with one human label -> 2 pairs.
    assert len(pairs) == 2
    for p_, c_, h_ in pairs:
        assert p_ == "<gold>"
        assert c_ == "<gold>"


def test_seed_missing_review_columns_raises(tmp_path: Path) -> None:
    p = tmp_path / "bad.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Expert Detail Template"
    ws.append([])
    ws.append(["Field", "Description"])  # no review columns
    ws.append(["h_index", "x"])
    wb.save(p)
    store = FeedbackStore()
    with pytest.raises(ValueError):
        seed_gold_set_from_xlsx(
            template_path=p, entity_type=EntityType.RESEARCHER, store=store
        )


def test_seed_against_real_template_does_not_crash() -> None:
    # Real templates have no filled review columns yet, so n == 0.
    root = Path(__file__).resolve().parents[1]
    store = FeedbackStore()
    n = seed_gold_set_from_xlsx(
        template_path=root / "templates" / "Expert_Template_2026-04-30.xlsx",
        entity_type=EntityType.RESEARCHER,
        store=store,
    )
    assert isinstance(n, int)
    assert n >= 0
