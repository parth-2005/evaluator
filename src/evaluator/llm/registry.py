from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeVar

from pydantic import BaseModel

from ..settings import Settings, get_settings
from .client import LLMCallResult, LLMClient, LLMTier
from .gemini_client import GeminiClient
from .ollama_client import OllamaClient

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class LLMRegistry:
    """Tier -> concrete client. Built once from Settings; passed into
    activities so tier->model stays pure config (SPEC §9.1).
    """

    small: LLMClient
    mid: LLMClient
    large: LLMClient

    def get(self, tier: LLMTier) -> LLMClient:
        if tier is LLMTier.SMALL:
            return self.small
        if tier is LLMTier.MID:
            return self.mid
        return self.large


def build_llm_registry(settings: Settings | None = None) -> LLMRegistry:
    """Construct the production registry from settings.

    Raises if the LARGE-tier (Gemini) credential is missing — tests that
    don't want Gemini should construct `LLMRegistry` directly with
    `FakeLLMClient` instances instead.
    """

    s = settings or get_settings()
    if s.gemini_api_key is None:
        raise RuntimeError(
            "EVAL_GEMINI_API_KEY is unset; LARGE tier requires Gemini. "
            "For tests, build LLMRegistry directly with FakeLLMClient."
        )

    return LLMRegistry(
        small=OllamaClient(
            tier=LLMTier.SMALL,
            model=s.ollama_small_model,
            base_url=s.ollama_base_url,
        ),
        mid=OllamaClient(
            tier=LLMTier.MID,
            model=s.ollama_mid_model,
            base_url=s.ollama_base_url,
        ),
        large=GeminiClient(
            model=s.gemini_model,
            api_key=s.gemini_api_key.get_secret_value(),
        ),
    )


@dataclass
class FakeLLMClient:
    """Test double satisfying `LLMClient`.

    Records every `label` call and returns a canned pydantic instance keyed
    by schema class. Lives next to the registry (not in `tests/`) so future
    integration scaffolding can reuse it without pulling pytest in.
    """

    tier: LLMTier = LLMTier.SMALL
    model: str = "fake"
    canned: dict[type[BaseModel], BaseModel] = field(default_factory=dict)
    calls: list[dict] = field(default_factory=list)

    def set_canned(self, schema: type[T], value: T) -> None:
        if not isinstance(value, schema):
            raise TypeError(f"canned value is {type(value).__name__}, expected {schema.__name__}")
        self.canned[schema] = value

    def label(
        self,
        *,
        schema: type[T],
        system: str,
        user: str,
        temperature: float = 0.0,
    ) -> LLMCallResult[T]:
        self.calls.append(
            {"schema": schema, "system": system, "user": user, "temperature": temperature}
        )
        if schema not in self.canned:
            raise KeyError(f"FakeLLMClient: no canned response set for {schema.__name__}")
        parsed = self.canned[schema]
        assert isinstance(parsed, schema)
        return LLMCallResult(
            parsed=parsed,  # type: ignore[arg-type]
            raw_text=parsed.model_dump_json(),
            model=self.model,
            tier=self.tier,
        )
