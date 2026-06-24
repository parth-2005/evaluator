"""End-to-end runner tests in dry-run mode — exercises Phases 3, 4, 5, 8, 9
against the real bundle without touching the network.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from evaluator.contracts.labels import EntityType
from evaluator.feedback import FeedbackStore
from evaluator.runner import RunnerInputs, run_evaluation
from evaluator.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Settings rooted at the repo so configs/templates are findable, but
    with the out / log paths pointing at the test's tmpdir."""
    return Settings(
        data_dir=ROOT / "data",
        templates_dir=ROOT / "templates",
        configs_dir=ROOT / "configs",
        log_dir=tmp_path / "logs",
    )


@pytest.fixture
def store() -> FeedbackStore:
    return FeedbackStore("sqlite:///:memory:")


def test_dry_run_against_real_bundle(tmp_path, settings, store) -> None:
    out_dir = tmp_path / "out"
    inputs = RunnerInputs(
        out_dir=out_dir,
        run_id="test-run-1",
        dry_run=True,
        bundle_dir=ROOT / "data" / "solvay5-611371b7",
        limit=3,  # smoke
    )
    outputs = run_evaluation(inputs, settings=settings, store=store)

    assert outputs.summary is not None
    assert outputs.summary.total_entities == 3
    assert len(outputs.reports) == 3
    assert outputs.failed_entities == []

    # In dry-run, no objective / subjective results are produced.
    for r in outputs.reports:
        assert r.objective == []
        assert r.subjective == []
        # Completeness still computed.
        assert r.completeness is not None
        assert 0.0 <= r.completeness["computed"] <= 1.0

    # JSON reports written + a run summary file.
    json_files = list(out_dir.glob("*.json"))
    assert any(f.name.startswith("_run_summary_") for f in json_files)
    # 3 entity reports + 1 run summary
    assert len(json_files) >= 4

    # Intermediate-log persistence: format checks + completeness rows exist.
    fc_rows = store.list_intermediate(run_id="test-run-1", kind="format_check")
    assert len(fc_rows) > 0
    comp_rows = store.list_intermediate(run_id="test-run-1", kind="completeness")
    assert len(comp_rows) == 3  # one per entity

    # The full run summary persisted too.
    summary_rows = store.list_intermediate(run_id="test-run-1", kind="run_summary")
    assert len(summary_rows) == 1
    assert summary_rows[0].payload["total_entities"] == 3


def test_dry_run_filters_by_entity_type(tmp_path, settings, store) -> None:
    inputs = RunnerInputs(
        out_dir=tmp_path / "out",
        run_id="test-filter",
        dry_run=True,
        bundle_dir=ROOT / "data" / "solvay5-611371b7",
        entity_type=EntityType.STARTUP,
        limit=2,
    )
    outputs = run_evaluation(inputs, settings=settings, store=store)
    assert outputs.summary.total_entities == 2
    for r in outputs.reports:
        assert r.entity_type == "startup"


def test_dry_run_single_dossier(tmp_path, settings, store) -> None:
    inputs = RunnerInputs(
        out_dir=tmp_path / "out",
        run_id="test-single",
        dry_run=True,
        dossier_path=ROOT
        / "data"
        / "solvay5-611371b7"
        / "researchers"
        / "Richard_D._Braatz.json",
    )
    outputs = run_evaluation(inputs, settings=settings, store=store)
    assert outputs.summary.total_entities == 1
    assert outputs.reports[0].name == "Richard D. Braatz"


def test_dry_run_writes_xlsx_per_entity(tmp_path, settings, store) -> None:
    inputs = RunnerInputs(
        out_dir=tmp_path / "out",
        run_id="test-xlsx",
        dry_run=True,
        bundle_dir=ROOT / "data" / "solvay5-611371b7",
        entity_type=EntityType.RESEARCHER,
        limit=1,
    )
    outputs = run_evaluation(inputs, settings=settings, store=store)
    xlsx_files = list((tmp_path / "out").glob("*.xlsx"))
    assert len(xlsx_files) == 1


def test_dry_run_per_entity_error_does_not_kill_batch(tmp_path, settings, store, monkeypatch) -> None:
    """Force _verify_entity to fail on the first entity; the second still completes."""
    inputs = RunnerInputs(
        out_dir=tmp_path / "out",
        run_id="test-error",
        dry_run=True,
        bundle_dir=ROOT / "data" / "solvay5-611371b7",
        limit=2,
    )

    from evaluator import runner as _runner

    real = _runner._verify_entity
    call_count = {"n": 0}

    def flaky(**kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("simulated entity failure")
        return real(**kwargs)

    monkeypatch.setattr(_runner, "_verify_entity", flaky)

    outputs = run_evaluation(inputs, settings=settings, store=store)
    assert len(outputs.failed_entities) == 1
    assert len(outputs.reports) == 1
    # The error landed in the intermediate logs.
    err_rows = store.list_intermediate(run_id="test-error", kind="entity_error")
    assert len(err_rows) == 1
    assert err_rows[0].payload["type"] == "RuntimeError"
    assert "simulated" in err_rows[0].payload["message"]
