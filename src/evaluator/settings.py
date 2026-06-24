from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment / .env.

    All external-service credentials live here. Phase 1 reads none of these at
    runtime — they are wired into activities from Phase 6 onward.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="EVAL_",
        extra="ignore",
    )

    # Data / config paths
    data_dir: Path = Path("data")
    templates_dir: Path = Path("templates")
    configs_dir: Path = Path("configs")

    # LLM tiering (SPEC §9.1) — small/mid via Ollama, large via Gemini
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_small_model: str = "gpt-oss-20b"
    ollama_mid_model: str = "gpt-oss-120b"
    gemini_model: str = "gemini-2.5-pro"

    # Search provider
    search_provider: Literal["tavily", "exa", "both"] = "both"

    # Secrets (None = unconfigured; future activities should refuse to start)
    gemini_api_key: SecretStr | None = None
    tavily_api_key: SecretStr | None = None
    exa_api_key: SecretStr | None = None
    patentsview_api_key: SecretStr | None = None
    # SerpAPI — used as the canonical patent source (Google Patents engine)
    # because it covers USPTO + EPO + WIPO + JPO + CNIPA in one query. The
    # SPEC §7 names patents as "USPTO PatentsView ... EPO OPS or Lens.org for
    # non-US"; SerpAPI collapses both into one fetcher.
    serpapi_api_key: SecretStr | None = None

    # Contact email used by Crossref + OpenAlex polite-mode identification
    # (recommended; both APIs will throttle anonymous traffic).
    contact_email: str | None = None

    # Storage (stub until Phase 8)
    postgres_dsn: str | None = None

    # SMTP notifier — emails on failures, KeyboardInterrupt, and (opt-in) run
    # completion. None of these fields are required; if `smtp_host` or
    # `smtp_to` is unset the notifier is disabled and we just log.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None  # defaults to smtp_user
    smtp_to: str | None = None    # comma-separated for multiple recipients
    smtp_use_tls: bool = True
    notify_on_failure: bool = True
    notify_on_success: bool = False  # opt-in; failures still emailed

    # Logging
    log_dir: Path = Path("logs")
    log_level: str = "INFO"
    log_console: bool = True


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
