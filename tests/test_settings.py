from __future__ import annotations

from pathlib import Path

from evaluator.settings import Settings


def _clear_eval_env(monkeypatch) -> None:
    import os

    for k in list(os.environ):
        if k.startswith("EVAL_"):
            monkeypatch.delenv(k, raising=False)


def test_settings_defaults(monkeypatch, tmp_path) -> None:
    _clear_eval_env(monkeypatch)
    monkeypatch.chdir(tmp_path)  # no .env in this dir
    s = Settings()
    assert s.data_dir == Path("data")
    assert s.templates_dir == Path("templates")
    assert s.search_provider == "both"
    assert s.gemini_api_key is None
    assert s.ollama_small_model == "gpt-oss-20b"


def test_settings_reads_env_prefix(monkeypatch, tmp_path) -> None:
    _clear_eval_env(monkeypatch)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EVAL_OLLAMA_SMALL_MODEL", "tinyllama")
    monkeypatch.setenv("EVAL_GEMINI_API_KEY", "secret123")
    monkeypatch.setenv("EVAL_SEARCH_PROVIDER", "tavily")
    s = Settings()
    assert s.ollama_small_model == "tinyllama"
    assert s.search_provider == "tavily"
    assert s.gemini_api_key is not None
    assert s.gemini_api_key.get_secret_value() == "secret123"
