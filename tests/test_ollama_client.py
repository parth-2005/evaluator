from __future__ import annotations

import json

import httpx
import pytest

from evaluator.contracts.labels import AccuracyLabel, ConfidenceLabel
from evaluator.contracts.llm_outputs import AccuracyLabelOutput
from evaluator.llm import LLMTier, OllamaClient


def _mock_transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def test_ollama_rejects_large_tier() -> None:
    with pytest.raises(ValueError):
        OllamaClient(tier=LLMTier.LARGE, model="x")


def test_ollama_posts_schema_and_parses_response() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        # Build a model-like reply: a JSON string in choices[0].message.content
        content = AccuracyLabelOutput(
            label=AccuracyLabel.TRUE,
            confidence=ConfidenceLabel.HIGH,
            reason="DOI resolves and title fuzzy-matches",
        ).model_dump_json()
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 42, "completion_tokens": 13},
            },
        )

    client = httpx.Client(transport=_mock_transport(handler))
    ollama = OllamaClient(
        tier=LLMTier.SMALL,
        model="gpt-oss-20b",
        base_url="http://localhost:11434/v1",
        client=client,
    )

    result = ollama.label(
        schema=AccuracyLabelOutput,
        system="You label objective field matches.",
        user="claim: 'Foo'; evidence: title='Foo'",
    )

    # 1. Hits the OpenAI-compatible endpoint
    assert captured["url"] == "http://localhost:11434/v1/chat/completions"

    # 2. Wires constrained-decoding schema into response_format
    body = captured["body"]
    assert body["model"] == "gpt-oss-20b"
    assert body["temperature"] == 0.0
    rf = body["response_format"]
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["name"] == "AccuracyLabelOutput"
    schema = rf["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {"label", "confidence", "reason"}

    # 3. System+user messages were forwarded
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][1]["role"] == "user"

    # 4. Response was parsed into the typed model
    assert result.parsed.label is AccuracyLabel.TRUE
    assert result.parsed.confidence is ConfidenceLabel.HIGH
    assert result.tier is LLMTier.SMALL
    assert result.model == "gpt-oss-20b"
    assert result.prompt_tokens == 42
    assert result.completion_tokens == 13


def test_ollama_raises_on_unparseable_content() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{not valid json at all"}}]},
        )

    client = httpx.Client(transport=_mock_transport(handler))
    ollama = OllamaClient(
        tier=LLMTier.SMALL, model="gpt-oss-20b", client=client
    )
    with pytest.raises(Exception):
        ollama.label(
            schema=AccuracyLabelOutput, system="s", user="u"
        )


def test_ollama_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "server died"})

    client = httpx.Client(transport=_mock_transport(handler))
    ollama = OllamaClient(tier=LLMTier.MID, model="gpt-oss-120b", client=client)
    with pytest.raises(httpx.HTTPStatusError):
        ollama.label(schema=AccuracyLabelOutput, system="s", user="u")


def test_ollama_strips_unknown_label_via_pydantic_revalidation() -> None:
    # If the model returns a JSON object with a label outside our vocabulary,
    # pydantic re-validation catches it — that's the real enforcement.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"label": "maybe", "confidence": "high", "reason": "x"}
                            )
                        }
                    }
                ]
            },
        )

    client = httpx.Client(transport=_mock_transport(handler))
    ollama = OllamaClient(tier=LLMTier.SMALL, model="gpt-oss-20b", client=client)
    with pytest.raises(Exception):
        ollama.label(schema=AccuracyLabelOutput, system="s", user="u")
