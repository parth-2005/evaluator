from __future__ import annotations

from typing import TypeVar

import httpx
from pydantic import BaseModel

from .client import LLMCallResult, LLMTier

T = TypeVar("T", bound=BaseModel)


class OllamaClient:
    """OpenAI-compatible client for an Ollama server (SMALL / MID tiers).

    Constrained decoding is wired via OpenAI's `response_format = json_schema`
    using the pydantic class's generated JSON schema (SPEC §9.1). The response
    text is then re-validated with `model_validate_json` — that re-validation
    is the real enforcement; the wire-level schema is a hint to the model.

    Implementation notes:
      - SPEC says "exposing its OpenAI-compatible endpoint", so we POST to
        `<base_url>/chat/completions`. We do NOT call the native `/api/chat`
        endpoint.
      - We do NOT set `strict=true` on the schema because Ollama's strict-mode
        compliance is uneven across versions and the pydantic re-validation
        already catches any divergence.
      - `client` may be injected for tests (e.g. `httpx.MockTransport`).
    """

    def __init__(
        self,
        *,
        tier: LLMTier,
        model: str,
        base_url: str = "http://localhost:11434/v1",
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        if tier is LLMTier.LARGE:
            raise ValueError("OllamaClient cannot serve the LARGE tier; use GeminiClient.")
        self.tier = tier
        self.model = model
        self._base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def label(
        self,
        *,
        schema: type[T],
        system: str,
        user: str,
        temperature: float = 0.0,
    ) -> LLMCallResult[T]:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "schema": schema.model_json_schema(),
                },
            },
            "stream": False,
        }
        resp = self._client.post(f"{self._base_url}/chat/completions", json=body)
        resp.raise_for_status()
        payload = resp.json()

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as e:
            raise RuntimeError(f"Unexpected Ollama response shape: {payload!r}") from e

        parsed = schema.model_validate_json(content)
        usage = payload.get("usage") or {}
        return LLMCallResult(
            parsed=parsed,
            raw_text=content,
            model=self.model,
            tier=self.tier,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )
