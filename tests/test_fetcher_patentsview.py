from __future__ import annotations

import json

import httpx
import pytest

from evaluator.fetchers import PatentsViewFetcher
from evaluator.fetchers.base import FetchError


def _mock(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_requires_api_key() -> None:
    with pytest.raises(FetchError):
        PatentsViewFetcher(http=_mock(lambda r: httpx.Response(200, json={})))


def test_patent_by_number_posts_query_and_includes_auth_header() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"patents": [{"patent_number": "11226374", "patent_title": "X"}]},
        )

    f = PatentsViewFetcher(http=_mock(handler), api_key="secret")
    r = f.patent_by_number("11226374")
    assert captured["headers"]["x-api-key"] == "secret"
    assert captured["body"]["q"] == {"patent_number": "11226374"}
    assert captured["body"]["o"]["size"] == 1
    assert r.payload["patents"][0]["patent_number"] == "11226374"


def test_search_patent_title_uses_text_phrase() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"patents": []})

    f = PatentsViewFetcher(http=_mock(handler), api_key="k")
    f.search_patent_title("battery diagnostic method")
    assert captured["body"]["q"]["_text_phrase"]["patent_title"] == "battery diagnostic method"


def test_search_inventor_uses_text_any() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"patents": []})

    f = PatentsViewFetcher(http=_mock(handler), api_key="k")
    f.search_inventor("Braatz")
    assert "_text_any" in captured["body"]["q"]


def test_caching_by_number() -> None:
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"patents": []})

    f = PatentsViewFetcher(http=_mock(handler), api_key="k")
    f.patent_by_number("11226374")
    f.patent_by_number("11226374")
    assert calls["n"] == 1


def test_empty_inputs_raise() -> None:
    f = PatentsViewFetcher(http=_mock(lambda r: httpx.Response(200, json={})), api_key="k")
    with pytest.raises(FetchError):
        f.patent_by_number("")
    with pytest.raises(FetchError):
        f.search_patent_title("")
    with pytest.raises(FetchError):
        f.search_inventor("")
