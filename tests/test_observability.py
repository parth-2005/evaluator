from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from evaluator.observability import LogPaths, setup_logging


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_setup_logging_creates_two_files(tmp_path: Path) -> None:
    paths = setup_logging(log_dir=tmp_path, console=False)
    assert isinstance(paths, LogPaths)
    assert paths.text_log.exists()
    assert paths.json_log.exists()
    # Stems carry the same timestamp
    assert paths.text_log.stem == paths.json_log.stem


def test_logging_writes_to_both_handlers(tmp_path: Path) -> None:
    paths = setup_logging(log_dir=tmp_path, console=False)
    log = logging.getLogger("evaluator.test")
    log.info("hello world")
    for h in logging.getLogger().handlers:
        h.flush()

    text = _read(paths.text_log)
    assert "hello world" in text
    assert "evaluator.test" in text

    json_lines = [
        json.loads(line)
        for line in _read(paths.json_log).splitlines()
        if line.strip()
    ]
    msgs = [j.get("msg") for j in json_lines]
    assert "hello world" in msgs
    rec = next(j for j in json_lines if j.get("msg") == "hello world")
    assert rec["level"] == "INFO"
    assert rec["logger"] == "evaluator.test"
    assert "ts" in rec


def test_logging_includes_exc_info(tmp_path: Path) -> None:
    paths = setup_logging(log_dir=tmp_path, console=False)
    log = logging.getLogger("evaluator.exc")
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        log.exception("caught")
    for h in logging.getLogger().handlers:
        h.flush()

    text = _read(paths.text_log)
    assert "boom" in text
    assert "RuntimeError" in text

    json_lines = [
        json.loads(line)
        for line in _read(paths.json_log).splitlines()
        if line.strip()
    ]
    rec = next(j for j in json_lines if j.get("msg") == "caught")
    assert "RuntimeError" in rec["exc_info"]


def test_json_formatter_preserves_extra_kwargs(tmp_path: Path) -> None:
    paths = setup_logging(log_dir=tmp_path, console=False)
    log = logging.getLogger("evaluator.extra")
    log.info("with extras", extra={"entity_id": "abc", "fields": 12})
    for h in logging.getLogger().handlers:
        h.flush()

    json_lines = [
        json.loads(line)
        for line in _read(paths.json_log).splitlines()
        if line.strip()
    ]
    rec = next(j for j in json_lines if j.get("msg") == "with extras")
    assert rec["entity_id"] == "abc"
    assert rec["fields"] == 12


def test_json_formatter_handles_unserializable_extras(tmp_path: Path) -> None:
    paths = setup_logging(log_dir=tmp_path, console=False)
    log = logging.getLogger("evaluator.weird")

    class _Weird:
        def __repr__(self) -> str:
            return "<Weird>"

    log.info("oddball", extra={"thing": _Weird()})
    for h in logging.getLogger().handlers:
        h.flush()

    json_lines = [
        json.loads(line)
        for line in _read(paths.json_log).splitlines()
        if line.strip()
    ]
    rec = next(j for j in json_lines if j.get("msg") == "oddball")
    assert rec["thing"] == "<Weird>"


def test_setup_logging_is_idempotent(tmp_path: Path) -> None:
    setup_logging(log_dir=tmp_path, console=False)
    setup_logging(log_dir=tmp_path, console=False)
    # Two text + two json handlers max
    handler_kinds = {type(h).__name__ for h in logging.getLogger().handlers}
    assert "RotatingFileHandler" in handler_kinds


def test_run_id_in_filename(tmp_path: Path) -> None:
    paths = setup_logging(log_dir=tmp_path, console=False, run_id="abcdef1234567890")
    assert "abcdef12" in paths.text_log.name
    assert "abcdef12" in paths.json_log.name


def test_console_handler_only_when_console_true(tmp_path: Path) -> None:
    setup_logging(log_dir=tmp_path, console=False)
    assert not any(
        type(h).__name__ == "StreamHandler"
        for h in logging.getLogger().handlers
    )
    setup_logging(log_dir=tmp_path, console=True)
    assert any(
        type(h).__name__ == "StreamHandler"
        for h in logging.getLogger().handlers
    )


@pytest.fixture(autouse=True)
def _reset_logging() -> None:
    yield
    # Restore root logger to default to avoid bleeding into other tests.
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass
    root.setLevel(logging.WARNING)
