"""Pytest collection-time setup.

Loads `.env` into `os.environ` so tests can pick up:
  - real API keys (`EVAL_GEMINI_API_KEY`, etc.) — same `.env` the app reads,
    no duplication.
  - test-runtime flags (`EVAL_RUN_LIVE_OLLAMA`, `EVAL_RUN_LIVE_GEMINI`) that
    gate the opt-in live LLM tests.

`override=False` means anything you set on the shell (e.g. `$env:EVAL_X=1`)
wins over the `.env` value — useful for ad-hoc one-off runs.
"""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(_REPO_ROOT / ".env", override=False)
