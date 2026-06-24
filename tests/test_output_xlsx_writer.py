from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import openpyxl
import pytest

from evaluator.contracts.evidence import Evidence
from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    GroundednessLabel,
    ScoreLabel,
    Tolerance,
)
from evaluator.contracts.results import ObjectiveFieldResult, SubjectiveFieldResult
from evaluator.output import fill_template_xlsx


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


def _template(path: Path, sheet: str) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append([])
    ws.append(
        [
            "Field",
            "Description",
            "approach",
            "Value Format",
            "Must-have",
            "model value",
            "accuracy determination",
            "Verified Value",
            "confidence",
            "comment",
            "source 1 name",
            "source 1 url",
            "source 2 name",
            "source 2 url",
        ]
    )
    ws.append(["h_index", "", "Scrape", "numeric", "1.0", "", "", "", "", "", "", "", "", ""])
    ws.append(["relevance_score", "", "LLM", "", "1.0", "", "", "", "", "", "", "", "", ""])
    ws.append(["unmapped_field", "", "Scrape", "", "1.0", "", "", "", "", "", "", "", "", ""])
    wb.save(path)
    return path


def test_writes_objective_fields_with_evidence(tmp_path: Path) -> None:
    tpl = _template(tmp_path / "tpl.xlsx", "Expert Detail Template")
    out = tmp_path / "out.xlsx"
    obj = {
        "h_index": ObjectiveFieldResult(
            field_name="h_index",
            claimed_value=120,
            verified_value=125,
            label=AccuracyLabel.TRUE,
            confidence=ConfidenceLabel.HIGH,
            tolerance_used=Tolerance.NUMERIC_PCT,
            evidence=[
                Evidence(
                    source_name="openalex",
                    source_url="https://api.openalex.org/x",
                    fetched_at=_now(),
                    supporting_value=125,
                )
            ],
            reason="drift 4% within ±20%",
            computed_at=_now(),
        )
    }
    n = fill_template_xlsx(
        template_path=tpl,
        out_path=out,
        entity_type=EntityType.RESEARCHER,
        objective_results=obj,
    )
    assert n == 1

    wb = openpyxl.load_workbook(out)
    ws = wb["Expert Detail Template"]
    # Row 3 = h_index
    assert ws.cell(row=3, column=6).value == "120"  # model value
    assert ws.cell(row=3, column=7).value == "TRUE"  # accuracy determination
    assert ws.cell(row=3, column=8).value == "125"   # verified value
    assert ws.cell(row=3, column=9).value == "high"  # confidence
    assert "drift" in (ws.cell(row=3, column=10).value or "")  # comment
    assert ws.cell(row=3, column=11).value == "openalex"  # source 1 name
    assert "openalex.org" in (ws.cell(row=3, column=12).value or "")  # source 1 url


def test_writes_subjective_fields(tmp_path: Path) -> None:
    tpl = _template(tmp_path / "tpl.xlsx", "Expert Detail Template")
    out = tmp_path / "out.xlsx"
    sub = {
        "relevance_score": SubjectiveFieldResult(
            field_name="relevance_score",
            claimed_score="HIGH",
            assessed_score=ScoreLabel.HIGH,
            groundedness=GroundednessLabel.WELL_GROUNDED,
            confidence=ConfidenceLabel.HIGH,
            rationale="rationale text",
            computed_at=_now(),
        )
    }
    n = fill_template_xlsx(
        template_path=tpl,
        out_path=out,
        entity_type=EntityType.RESEARCHER,
        subjective_results=sub,
    )
    assert n == 1

    wb = openpyxl.load_workbook(out)
    ws = wb["Expert Detail Template"]
    # Row 4 = relevance_score
    assert ws.cell(row=4, column=6).value == "HIGH"  # claimed_score -> model value
    assert ws.cell(row=4, column=7).value == "well_grounded"  # accuracy determination
    assert ws.cell(row=4, column=8).value == "HIGH"  # assessed_score -> verified value
    assert ws.cell(row=4, column=9).value == "high"


def test_unmapped_fields_left_alone(tmp_path: Path) -> None:
    tpl = _template(tmp_path / "tpl.xlsx", "Expert Detail Template")
    out = tmp_path / "out.xlsx"
    n = fill_template_xlsx(
        template_path=tpl,
        out_path=out,
        entity_type=EntityType.RESEARCHER,
        objective_results={},
        subjective_results={},
    )
    assert n == 0
    # And the original is untouched (we wrote to out_path).
    wb = openpyxl.load_workbook(out)
    ws = wb["Expert Detail Template"]
    assert ws.cell(row=3, column=7).value in (None, "")


def test_missing_sheet_raises(tmp_path: Path) -> None:
    p = tmp_path / "tpl.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Other"
    wb.save(p)
    with pytest.raises(KeyError):
        fill_template_xlsx(
            template_path=p,
            out_path=tmp_path / "out.xlsx",
            entity_type=EntityType.RESEARCHER,
        )


def test_fills_real_template_runs_without_error(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    template = root / "templates" / "Expert_Template_2026-04-30.xlsx"
    out = tmp_path / "filled.xlsx"
    obj = {
        "h_index": ObjectiveFieldResult(
            field_name="h_index",
            claimed_value=120,
            verified_value=125,
            label=AccuracyLabel.TRUE,
            confidence=ConfidenceLabel.HIGH,
            tolerance_used=Tolerance.NUMERIC_PCT,
            evidence=[
                Evidence(
                    source_name="openalex",
                    source_url="https://example.com",
                    fetched_at=_now(),
                    supporting_value=125,
                )
            ],
            computed_at=_now(),
        )
    }
    n = fill_template_xlsx(
        template_path=template,
        out_path=out,
        entity_type=EntityType.RESEARCHER,
        objective_results=obj,
    )
    assert n >= 1
    assert out.exists()
