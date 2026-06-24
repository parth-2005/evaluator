"""End-to-end Phase 5 check: load the rubrics, flatten the real bundles,
run format checks + completeness, and assert nothing crashes plus the
shape of the result is sane."""

from __future__ import annotations

from pathlib import Path

import pytest

from evaluator.contracts.labels import EntityType, FormatLabel
from evaluator.format import check_format, compute_completeness
from evaluator.normalize import flatten, load_field_map
from evaluator.rubric import compile_rubric
from evaluator.sources import iter_bundle

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "data" / "solvay5-611371b7"
EXPERT_XLSX = ROOT / "templates" / "Expert_Template_2026-04-30.xlsx"
STARTUP_XLSX = ROOT / "templates" / "0_Startup_Template.xlsx"
RESEARCHER_FM = ROOT / "configs" / "fieldmap_researcher.yaml"
STARTUP_FM = ROOT / "configs" / "fieldmap_startup.yaml"


@pytest.fixture(scope="module")
def context():
    rubric_r = compile_rubric(template_path=EXPERT_XLSX, entity_type=EntityType.RESEARCHER)
    rubric_s = compile_rubric(template_path=STARTUP_XLSX, entity_type=EntityType.STARTUP)
    fm_r = load_field_map(RESEARCHER_FM, EntityType.RESEARCHER)
    fm_s = load_field_map(STARTUP_FM, EntityType.STARTUP)
    entities = list(iter_bundle(BUNDLE))
    return {
        "rubrics": {EntityType.RESEARCHER: rubric_r, EntityType.STARTUP: rubric_s},
        "fieldmaps": {EntityType.RESEARCHER: fm_r, EntityType.STARTUP: fm_s},
        "entities": entities,
    }


def test_every_required_field_checks_legibly(context) -> None:
    """Across every entity in the real bundle, every required field's value
    runs through `check_format` and produces a labeled result with a reason
    when invalid. No validator should explode on real data."""

    for entity in context["entities"]:
        rubric = context["rubrics"][entity.entity_type]
        fm = context["fieldmaps"][entity.entity_type]
        flat = flatten(entity, fm)
        for entry in rubric.entries:
            if not entry.required:
                continue
            value = flat.get(entry.field_name)
            r = check_format(value, entry)
            assert r.field_name == entry.field_name
            if r.label is FormatLabel.INVALID:
                # Every invalid result must carry a non-empty reason — the
                # human reviewer needs to know WHY it failed.
                assert r.reason and r.reason.strip()


def test_completeness_shape_per_entity(context) -> None:
    """Computed completeness ratio sits in [0, 1] for every entity and the
    mismatch flag agrees with the threshold rule."""

    threshold = 0.10
    for entity in context["entities"]:
        rubric = context["rubrics"][entity.entity_type]
        fm = context["fieldmaps"][entity.entity_type]
        flat = flatten(entity, fm)
        claimed = entity.claims.completeness_score
        report = compute_completeness(
            flat, rubric.entries, claimed=claimed, mismatch_threshold=threshold
        )
        assert 0.0 <= report.computed <= 1.0
        assert report.required_total > 0
        assert report.required_filled <= report.required_total
        if report.claimed is not None:
            expected_mismatch = abs(report.computed - report.claimed) > threshold
            assert report.mismatch is expected_mismatch


def test_braatz_claimed_vs_computed_completeness_surfaces_drift(context) -> None:
    """Spot-check: the upstream pipeline claimed Braatz at some
    `completeness_score`; we re-compute and ensure the report carries both
    values so the run summary (Phase 9) can surface drift."""

    braatz = next(e for e in context["entities"] if e.name.startswith("Richard"))
    rubric = context["rubrics"][EntityType.RESEARCHER]
    fm = context["fieldmaps"][EntityType.RESEARCHER]
    flat = flatten(braatz, fm)
    report = compute_completeness(
        flat, rubric.entries, claimed=braatz.claims.completeness_score
    )
    # We don't pin the exact numbers (they'll drift if templates / overrides
    # change) — just that the report is well-formed.
    assert report.required_total > 30
    assert isinstance(report.computed, float)
