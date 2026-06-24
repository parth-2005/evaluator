from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluator.cli import main

ROOT = Path(__file__).resolve().parents[1]


def _isolate_env(monkeypatch, tmp_path: Path) -> None:
    """Force the CLI to write logs / db / out into the test's tmp dir."""
    monkeypatch.chdir(tmp_path)
    # Wipe any EVAL_* env vars so settings come from defaults.
    import os

    for k in list(os.environ):
        if k.startswith("EVAL_"):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("EVAL_DATA_DIR", str(ROOT / "data"))
    monkeypatch.setenv("EVAL_TEMPLATES_DIR", str(ROOT / "templates"))
    monkeypatch.setenv("EVAL_CONFIGS_DIR", str(ROOT / "configs"))
    monkeypatch.setenv("EVAL_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("EVAL_POSTGRES_DSN", f"sqlite:///{tmp_path / 'feedback.db'}")
    monkeypatch.setenv("EVAL_LOG_CONSOLE", "false")


def test_cli_requires_bundle_or_dossier(monkeypatch, tmp_path, capsys) -> None:
    _isolate_env(monkeypatch, tmp_path)
    with pytest.raises(SystemExit):
        main([])
    err = capsys.readouterr().err
    assert "bundle" in err.lower() or "dossier" in err.lower()


def test_cli_rejects_bundle_and_dossier_together(monkeypatch, tmp_path) -> None:
    _isolate_env(monkeypatch, tmp_path)
    with pytest.raises(SystemExit):
        main(
            [
                "--bundle",
                str(ROOT / "data" / "solvay5-611371b7"),
                "--dossier",
                str(
                    ROOT
                    / "data"
                    / "solvay5-611371b7"
                    / "researchers"
                    / "Richard_D._Braatz.json"
                ),
            ]
        )


def test_cli_dry_run_bundle_smoke(monkeypatch, tmp_path) -> None:
    _isolate_env(monkeypatch, tmp_path)
    exit_code = main(
        [
            "--bundle",
            str(ROOT / "data" / "solvay5-611371b7"),
            "--out-dir",
            str(tmp_path / "out"),
            "--dry-run",
            "--limit",
            "2",
            "--quiet",
            "--no-console-log",
            "--run-id",
            "cli-test-1",
        ]
    )
    assert exit_code == 0

    # Reports landed in --out-dir.
    out_dir = tmp_path / "out"
    json_files = list(out_dir.glob("*.json"))
    assert any("_run_summary_cli-test-1" in f.name for f in json_files)
    assert len(json_files) >= 3  # 2 entities + 1 summary

    # A log file (text + jsonl) was created.
    logs = list((tmp_path / "logs").glob("evaluator-*"))
    assert any(p.suffix == ".log" for p in logs)
    assert any(p.suffix == ".jsonl" for p in logs)


def test_cli_dry_run_single_dossier(monkeypatch, tmp_path) -> None:
    _isolate_env(monkeypatch, tmp_path)
    exit_code = main(
        [
            "--dossier",
            str(
                ROOT
                / "data"
                / "solvay5-611371b7"
                / "researchers"
                / "Richard_D._Braatz.json"
            ),
            "--out-dir",
            str(tmp_path / "out"),
            "--dry-run",
            "--quiet",
            "--no-console-log",
            "--run-id",
            "cli-test-single",
        ]
    )
    assert exit_code == 0
    # The single entity's JSON report exists.
    json_files = list((tmp_path / "out").glob("*.json"))
    assert any("Richard" in f.name for f in json_files)


def test_cli_entity_type_filter(monkeypatch, tmp_path) -> None:
    _isolate_env(monkeypatch, tmp_path)
    exit_code = main(
        [
            "--bundle",
            str(ROOT / "data" / "solvay5-611371b7"),
            "--out-dir",
            str(tmp_path / "out"),
            "--dry-run",
            "--entity-type",
            "startup",
            "--limit",
            "1",
            "--quiet",
            "--no-console-log",
            "--run-id",
            "cli-startup-filter",
        ]
    )
    assert exit_code == 0
    json_files = [
        f for f in (tmp_path / "out").glob("*.json") if "_run_summary" not in f.name
    ]
    assert len(json_files) == 1
    # Verify the report's entity_type is startup.
    d = json.loads(json_files[0].read_text(encoding="utf-8"))
    assert d["entity_type"] == "startup"


def test_cli_writes_run_summary_with_counts(monkeypatch, tmp_path) -> None:
    _isolate_env(monkeypatch, tmp_path)
    main(
        [
            "--bundle",
            str(ROOT / "data" / "solvay5-611371b7"),
            "--out-dir",
            str(tmp_path / "out"),
            "--dry-run",
            "--limit",
            "3",
            "--quiet",
            "--no-console-log",
            "--run-id",
            "cli-summary-test",
        ]
    )
    summary_files = list((tmp_path / "out").glob("_run_summary_*.json"))
    assert len(summary_files) == 1
    summary = json.loads(summary_files[0].read_text(encoding="utf-8"))
    assert summary["total_entities"] == 3
    assert isinstance(summary["completeness_mismatches"], list)
    assert isinstance(summary["per_entity"], list)
    assert len(summary["per_entity"]) == 3
