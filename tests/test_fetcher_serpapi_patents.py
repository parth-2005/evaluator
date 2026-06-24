from __future__ import annotations

import httpx
import pytest

from evaluator.fetchers import SerpApiPatentsFetcher
from evaluator.fetchers.base import FetchError


def _mock(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_requires_api_key() -> None:
    with pytest.raises(FetchError):
        SerpApiPatentsFetcher(http=_mock(lambda r: httpx.Response(200, json={})))


def test_patent_by_number_hits_google_patents_engine() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["params"] = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "organic_results": [
                    {
                        "patent_id": "patent/US11226374B2/en",
                        "publication_number": "US11226374B2",
                        "title": "Data-Driven Model for Lithium-Ion Battery",
                    }
                ]
            },
        )

    f = SerpApiPatentsFetcher(http=_mock(handler), api_key="secret")
    r = f.patent_by_number("US11226374B2")
    assert "serpapi.com/search" in captured["url"]
    assert captured["params"]["engine"] == "google_patents"
    assert captured["params"]["q"] == "US11226374B2"
    assert captured["params"]["api_key"] == "secret"
    assert r.payload["organic_results"][0]["publication_number"] == "US11226374B2"


def test_search_patent_title_quotes_query() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["params"] = dict(request.url.params)
        return httpx.Response(200, json={"organic_results": []})

    f = SerpApiPatentsFetcher(http=_mock(handler), api_key="k")
    f.search_patent_title("Battery diagnostic method")
    # Google Patents matches phrases when quoted.
    assert captured["params"]["q"] == '"Battery diagnostic method"'


def test_search_inventor_uses_inventor_operator() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["params"] = dict(request.url.params)
        return httpx.Response(200, json={"organic_results": []})

    f = SerpApiPatentsFetcher(http=_mock(handler), api_key="k")
    f.search_inventor("Richard Braatz")
    assert captured["params"]["q"] == 'inventor:"Richard Braatz"'


def test_caching_30_day_ttl_caches_repeated_calls() -> None:
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(
            200, json={"organic_results": [{"publication_number": "x"}]}
        )

    f = SerpApiPatentsFetcher(http=_mock(handler), api_key="k")
    f.patent_by_number("US11226374B2")
    f.patent_by_number("US11226374B2")
    f.patent_by_number("us11226374b2")  # cache key lowercases
    assert calls["n"] == 1


def test_empty_inputs_raise() -> None:
    f = SerpApiPatentsFetcher(http=_mock(lambda r: httpx.Response(200, json={})), api_key="k")
    with pytest.raises(FetchError):
        f.patent_by_number("")
    with pytest.raises(FetchError):
        f.search_patent_title("")
    with pytest.raises(FetchError):
        f.search_inventor("")


def test_global_coverage_non_us_patent_number_works() -> None:
    # User constraint: "we have to cover all patents". Pin that EP/WO/CN
    # numbers pass through cleanly and aren't quietly rejected.
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["params"] = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "organic_results": [
                    {"publication_number": request.url.params.get("q", "?")}
                ]
            },
        )

    f = SerpApiPatentsFetcher(http=_mock(handler), api_key="k")
    for n in ("EP1234567A1", "WO2020/123456", "CN108762345A", "JP2018123456A"):
        r = f.patent_by_number(n)
        assert r.payload["organic_results"][0]["publication_number"] == n
