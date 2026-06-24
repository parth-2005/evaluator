from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel

from .client import LLMCallResult, LLMTier

T = TypeVar("T", bound=BaseModel)


def _gemini_schema_from_pydantic(model_cls: type[BaseModel]) -> dict:
    """Convert a pydantic JSON schema into a Gemini-acceptable dict.

    Gemini's `response_schema` is a strict OpenAPI 3.0 subset and chokes on
    several fields pydantic emits:
      - `additionalProperties` / `additional_properties` (camel + snake forms)
      - `title`, `$schema`
      - `$ref` / `$defs` (Gemini does not resolve JSON-pointer refs).

    We inline every `$ref` into its containing property and strip the rest.
    """
    raw = model_cls.model_json_schema()
    defs = raw.pop("$defs", None) or raw.pop("definitions", None) or {}

    _STRIP_KEYS = {
        "additionalProperties",
        "additional_properties",
        "title",
        "$schema",
        "$id",
        "definitions",
    }

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                ref = node["$ref"]
                if isinstance(ref, str):
                    name = ref.rsplit("/", 1)[-1]
                    target = defs.get(name)
                    if target is not None:
                        return resolve(target)
                # Unknown ref — leave a permissive shape so we don't crash.
                return {"type": "string"}
            cleaned: dict = {}
            for k, v in node.items():
                if k in _STRIP_KEYS:
                    continue
                cleaned[k] = resolve(v)
            return cleaned
        if isinstance(node, list):
            return [resolve(x) for x in node]
        return node

    return resolve(raw)


class GeminiClient:
    """Google GenAI client for the LARGE tier (SPEC §9.1).

    Uses `response_schema=<pydantic class>` so the SDK both constrains
    decoding AND parses the response into the typed instance (`.parsed`).
    We still defensively re-validate from `.text` if `.parsed` is missing.

    `client` may be injected for tests so they don't have to construct a real
    `google.genai.Client` or hit the network.
    """

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        client: Any | None = None,
    ) -> None:
        self.tier = LLMTier.LARGE
        self.model = model

        if client is not None:
            self._client = client
        else:
            if not api_key:
                raise ValueError("GeminiClient: api_key required when client not injected.")
            # Import lazily so tests using an injected client don't pay the
            # google-genai import cost (and so import failures surface only
            # when a real client is actually requested).
            from google import genai

            self._client = genai.Client(api_key=api_key)

    def label(
        self,
        *,
        schema: type[T],
        system: str,
        user: str,
        temperature: float = 0.0,
    ) -> LLMCallResult[T]:
        from google.genai import types  # local import — see __init__ note

        # Convert the pydantic schema -> Gemini-acceptable dict. Passing the
        # pydantic class directly fails on real Gemini because the SDK
        # forwards `additionalProperties` and `$ref`/`$defs` that Gemini's
        # response_schema rejects (`Unknown name "additional_properties"`).
        response_schema = _gemini_schema_from_pydantic(schema)

        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=temperature,
        )
        response = self._client.models.generate_content(
            model=self.model,
            contents=user,
            config=config,
        )

        parsed: T | None = getattr(response, "parsed", None)
        text: str = getattr(response, "text", "") or ""
        if parsed is None:
            # Fallback: SDK didn't materialize `.parsed` for some reason.
            parsed = schema.model_validate_json(text)
        elif not isinstance(parsed, schema):
            # Defensive: SDK returned something unexpected — re-parse the text.
            parsed = schema.model_validate_json(text)

        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
        completion_tokens = getattr(usage, "candidates_token_count", None) if usage else None

        return LLMCallResult(
            parsed=parsed,
            raw_text=text,
            model=self.model,
            tier=self.tier,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
