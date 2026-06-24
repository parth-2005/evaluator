from __future__ import annotations

import json

import httpx
import pytest

from evaluator.fetchers import (
    ExaProvider,
    MergedSearchProvider,
    SearchHit,
    SearchProvider,
    TavilyProvider,
)
from evaluator.fetchers.base import FetchError


def _mock(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# --- Tavily ---


def test_tavily_requires_api_key() -> None:
    with pytest.raises(FetchError):
        TavilyProvider()


def test_tavily_search_round_trip() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "T1",
                        "url": "https://a/1",
                        "content": "snippet1",
                        "score": 0.9,
                        "published_date": "2024-01-01",
                    },
                    {"title": "T2", "url": "https://a/2", "content": "snippet2"},
                ]
            },
        )

    p = TavilyProvider(api_key="secret", http=_mock(handler))
    hits = p.search("hello", max_results=3)
    assert captured["url"] == "https://api.tavily.com/search"
    assert captured["body"]["api_key"] == "secret"
    assert captured["body"]["query"] == "hello"
    assert captured["body"]["max_results"] == 3
    assert len(hits) == 2
    assert isinstance(hits[0], SearchHit)
    assert hits[0].url == "https://a/1"
    assert hits[0].score == 0.9
    assert hits[0].source_name == "tavily"
    assert isinstance(p, SearchProvider)


def test_tavily_drops_results_without_urls() -> None:
    def handler(request):
        return httpx.Response(
            200,
            json={"results": [{"title": "no-url"}, {"title": "ok", "url": "https://x"}]},
        )

    p = TavilyProvider(api_key="k", http=_mock(handler))
    hits = p.search("q")
    assert len(hits) == 1


def test_tavily_500_treated_as_retriable_then_exhausts() -> None:
    def handler(request):
        return httpx.Response(503, text="busy")

    from evaluator.fetchers.base import HttpBackoffError

    p = TavilyProvider(api_key="k", http=_mock(handler))
    with pytest.raises(HttpBackoffError):
        p.search("q")


def test_tavily_4xx_raises_fetcherror_non_retriable() -> None:
    def handler(request):
        return httpx.Response(400, text="bad")

    p = TavilyProvider(api_key="k", http=_mock(handler))
    with pytest.raises(FetchError):
        p.search("q")


# --- Exa ---


def test_exa_requires_api_key() -> None:
    with pytest.raises(FetchError):
        ExaProvider()


def test_exa_search_round_trip_uses_header_auth() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "E1",
                        "url": "https://b/1",
                        "text": "long text " * 100,
                        "score": 0.75,
                        "publishedDate": "2024-05-01",
                    }
                ]
            },
        )

    p = ExaProvider(api_key="exa_secret", http=_mock(handler))
    hits = p.search("foo", max_results=5)
    assert captured["headers"]["x-api-key"] == "exa_secret"
    assert captured["body"]["query"] == "foo"
    assert captured["body"]["numResults"] == 5
    assert len(hits) == 1
    assert hits[0].url == "https://b/1"
    # Snippet truncated to <= 600 chars
    assert len(hits[0].snippet) <= 600


# --- MergedSearchProvider ---


class _Fake:
    def __init__(self, name, hits):
        self.name = name
        self._hits = hits
        self.calls = 0

    def search(self, query, *, max_results=10):
        self.calls += 1
        return list(self._hits)


def test_merged_requires_at_least_one_provider() -> None:
    with pytest.raises(FetchError):
        MergedSearchProvider(providers=[])


def test_merged_dedupes_by_url_keeping_higher_score() -> None:
    a = _Fake(
        "a",
        [
            SearchHit(title="t1", url="https://x/1", source_name="a", score=0.5),
            SearchHit(title="t2", url="https://x/2", source_name="a", score=0.9),
        ],
    )
    b = _Fake(
        "b",
        [
            # Same URL as a/1 but higher score -> b/1 wins.
            SearchHit(title="t1-better", url="https://x/1/", source_name="b", score=0.8),
            SearchHit(title="t3", url="https://x/3", source_name="b", score=0.4),
        ],
    )
    m = MergedSearchProvider(providers=[a, b])
    hits = m.search("q", max_results=10)
    urls = [h.url.rstrip("/").lower() for h in hits]
    assert urls == ["https://x/1", "https://x/2", "https://x/3"]
    # The kept hit for /1 should be the higher-score one (from b)
    one = next(h for h in hits if h.url.rstrip("/").lower() == "https://x/1")
    assert one.title == "t1-better"
    assert one.source_name == "b"


def test_merged_skips_failing_backend() -> None:
    class _Broken:
        name = "broken"

        def search(self, q, *, max_results=10):
            raise FetchError("nope")

    a = _Fake("a", [SearchHit(title="t", url="https://x/1", source_name="a")])
    m = MergedSearchProvider(providers=[_Broken(), a])
    hits = m.search("q")
    assert len(hits) == 1


def test_merged_respects_max_results() -> None:
    a = _Fake(
        "a",
        [SearchHit(title=f"t{i}", url=f"https://x/{i}", source_name="a") for i in range(20)],
    )
    m = MergedSearchProvider(providers=[a])
    hits = m.search("q", max_results=3)
    assert len(hits) == 3
