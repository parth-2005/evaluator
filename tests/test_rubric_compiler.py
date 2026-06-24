from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from evaluator.contracts.labels import EntityType, FieldApproach
from evaluator.rubric import (
    CompiledRubric,
    ObjectivityOverrides,
    compile_rubric,
)
from evaluator.rubric.compiler import (
    _normalize_approach,
    _parse_obj_sub,
    _parse_required,
)

ROOT = Path(__file__).resolve().parents[1]
EXPERT_XLSX = ROOT / "templates" / "Expert_Template_2026-04-30.xlsx"
STARTUP_XLSX = ROOT / "templates" / "0_Startup_Template.xlsx"


# ---- helpers (unit-level) ---------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("LLM", FieldApproach.LLM),
        ("scrape", FieldApproach.SCRAPE),
        ("Scrape + LLM", FieldApproach.SCRAPE_LLM),
        ("Scrape+LLM", FieldApproach.SCRAPE_LLM),
        ("LLM (innovation graph future)", FieldApproach.LLM),
        ("approach", None),  # header echo
        ("", None),
        (None, None),
        ("something else", None),
    ],
)
def test_normalize_approach(raw, expected) -> None:
    resolved, _ = _normalize_approach(raw)
    assert resolved == expected


@pytest.mark.parametrize(
    ("raw", "expected_obj", "expected_hybrid"),
    [
        ("Obj", True, False),
        ("Subj", False, False),
        ("Sub/Obj", True, True),
        ("Sub/ Obj", True, True),  # spec writes Sub/Obj, real template has the space
        ("nonsense", None, False),
        ("", None, False),
        (None, None, False),
    ],
)
def test_parse_obj_sub(raw, expected_obj, expected_hybrid) -> None:
    obj, hybrid, _ = _parse_obj_sub(raw)
    assert obj == expected_obj
    assert hybrid == expected_hybrid


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (1.0, True),
        (1, True),
        ("1.0", True),
        ("1", True),
        (None, False),
        ("", False),
        (0, False),
        (0.0, False),
        ("#REF!", False),
        ("yes", True),
        ("no", False),
    ],
)
def test_parse_required(raw, expected) -> None:
    assert _parse_required(raw) is expected


# ---- integration against the shipped templates -----------------------------


def test_compile_researcher_template() -> None:
    result = compile_rubric(template_path=EXPERT_XLSX, entity_type=EntityType.RESEARCHER)
    assert isinstance(result, CompiledRubric)

    # The shipped template has ~112 unique fields after de-dup; we don't pin
    # the exact count so future edits don't break the test.
    assert 100 <= len(result.entries) <= 130

    # Specific anchor fields exist and have the expected shape.
    by_name = result.by_name
    assert "researcher_name" in by_name
    assert by_name["researcher_name"].required is True
    assert by_name["researcher_name"].approach is FieldApproach.LLM

    assert "h_index" in by_name
    assert by_name["h_index"].entity_type is EntityType.RESEARCHER

    assert "total_citations" in by_name
    assert "google_scholar_url" in by_name

    # Paper rows use Scrape+LLM (with spaces in the source).
    assert "recent_relevant_paper_1" in by_name
    assert by_name["recent_relevant_paper_1"].approach is FieldApproach.SCRAPE_LLM
    assert by_name["recent_relevant_paper_1"].required is True

    # Patent rows: lowercase "scrape" in source.
    assert "recent_ip__title_1" in by_name
    assert by_name["recent_ip__title_1"].approach is FieldApproach.SCRAPE

    # 'approach' (innovation graph future) variant lands as LLM.
    assert "startup_affiliation_1" in by_name
    assert by_name["startup_affiliation_1"].approach is FieldApproach.LLM


def test_researcher_objectivity_derivation_no_overrides() -> None:
    # Without overrides: Scrape -> objective; LLM -> subjective.
    result = compile_rubric(template_path=EXPERT_XLSX, entity_type=EntityType.RESEARCHER)
    by_name = result.by_name

    # Scrape -> objective
    assert by_name["recent_ip__title_1"].objective is True
    assert by_name["recent_relevant_paper_1"].objective is True  # Scrape+LLM

    # LLM -> subjective (without overrides applied)
    assert by_name["research_topics_1"].objective is False
    assert by_name["researcher_name"].objective is False


def test_researcher_overrides_flip_objectivity() -> None:
    # With overrides (as shipped) research_topics flips to objective.
    overrides = ObjectivityOverrides(
        objective={"research_topics_1": True, "researcher_name": True}
    )
    result = compile_rubric(
        template_path=EXPERT_XLSX,
        entity_type=EntityType.RESEARCHER,
        overrides=overrides,
    )
    by_name = result.by_name
    assert by_name["research_topics_1"].objective is True
    assert by_name["researcher_name"].objective is True
    # Untouched field stays where the approach says.
    assert by_name["research_topics_2"].objective is False


def test_researcher_dedupe_records_duplicates() -> None:
    # The shipped template has a duplicated paper_4 block — 7 duplicate names.
    result = compile_rubric(template_path=EXPERT_XLSX, entity_type=EntityType.RESEARCHER)
    assert len(result.duplicate_field_names) >= 5
    assert any("paper_4" in d or "number_citations_4" in d for d in result.duplicate_field_names)
    # No duplicate names in the resulting entries.
    names = [e.field_name for e in result.entries]
    assert len(names) == len(set(names))


def test_researcher_section_rows_skipped() -> None:
    result = compile_rubric(template_path=EXPERT_XLSX, entity_type=EntityType.RESEARCHER)
    section_labels = [s for _, s in result.skipped_section_rows]
    assert "Overview" in section_labels
    assert "Evaluation" in section_labels
    assert "Publications & IP" in section_labels
    assert "Commercialization" in section_labels


def test_compile_startup_template() -> None:
    result = compile_rubric(template_path=STARTUP_XLSX, entity_type=EntityType.STARTUP)
    by_name = result.by_name

    assert "startup_name" in by_name
    sn = by_name["startup_name"]
    assert sn.required is True
    assert sn.objective is True
    assert sn.hybrid is False
    # Startup template has no approach column.
    assert sn.approach is None

    assert by_name["year_founded"].value_format == "YYYY"
    assert by_name["year_founded"].objective is True

    assert by_name["website"].required is True
    assert by_name["founder_1"].required is True
    assert by_name["investor_1"].required is True
    assert by_name["award_1_name"].required is False

    # Section headers are skipped.
    section_labels = [s for _, s in result.skipped_section_rows]
    assert "Basic Info" in section_labels
    assert "Evaluation" in section_labels


def test_startup_sub_obj_marks_hybrid() -> None:
    # Some startup fields in the real template carry 'Sub/ Obj' — they should
    # come through as objective=True AND hybrid=True.
    result = compile_rubric(template_path=STARTUP_XLSX, entity_type=EntityType.STARTUP)
    hybrid_fields = [e.field_name for e in result.entries if e.hybrid]
    # If none materialize, the template no longer has Sub/Obj rows — fail-loud.
    assert hybrid_fields, "expected at least one Sub/Obj hybrid field in the startup template"
    for f in hybrid_fields:
        assert result.by_name[f].objective is True


def test_startup_overrides_force_hybrid() -> None:
    overrides = ObjectivityOverrides(hybrid={"founder_1": True})
    result = compile_rubric(
        template_path=STARTUP_XLSX,
        entity_type=EntityType.STARTUP,
        overrides=overrides,
    )
    assert result.by_name["founder_1"].hybrid is True


# ---- error paths ------------------------------------------------------------


def test_missing_sheet_raises(tmp_path: Path) -> None:
    # Build a workbook with only a junk sheet.
    p = tmp_path / "junk.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Not The Sheet"
    wb.save(p)
    with pytest.raises(KeyError):
        compile_rubric(template_path=p, entity_type=EntityType.RESEARCHER)


def test_missing_header_row_raises(tmp_path: Path) -> None:
    p = tmp_path / "no_header.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Expert Detail Template"
    ws.append(["nothing", "useful", "here"])
    ws.append(["still", "no", "header"])
    wb.save(p)
    with pytest.raises(ValueError):
        compile_rubric(template_path=p, entity_type=EntityType.RESEARCHER)


def test_researcher_template_missing_approach_column_raises(tmp_path: Path) -> None:
    p = tmp_path / "no_approach.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Expert Detail Template"
    ws.append([])
    ws.append(["Field", "Description", "Value Format", "Must-have"])  # no approach col
    ws.append(["x", "desc", "YYYY", "1.0"])
    wb.save(p)
    with pytest.raises(ValueError):
        compile_rubric(template_path=p, entity_type=EntityType.RESEARCHER)


def test_startup_template_missing_obj_sub_column_raises(tmp_path: Path) -> None:
    p = tmp_path / "no_obj_sub.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Startup Detail Template"
    ws.append([])
    ws.append(["Field name", "Description", "Value Format", "Required?"])  # no Obj/Subj col
    ws.append(["x", "desc", "YYYY", "1.0"])
    wb.save(p)
    with pytest.raises(ValueError):
        compile_rubric(template_path=p, entity_type=EntityType.STARTUP)
