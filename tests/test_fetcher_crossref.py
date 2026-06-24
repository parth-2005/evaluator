from __future__ import annotations

import httpx
import pytest

from evaluator.fetchers import CrossrefFetcher
from evaluator.fetchers.base import FetchError


def _mock(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_by_doi_builds_correct_path() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(
            200,
            json={"message": {"DOI": "10.1038/s41560-019-0356-8", "title": ["Data-driven prediction"]}},
        )

    f = CrossrefFetcher(http=_mock(handler))
    r = f.by_doi("10.1038/s41560-019-0356-8")
    assert captured["url"] == "https://api.crossref.org/works/10.1038/s41560-019-0356-8"
    assert r.source_name == "crossref"
    assert r.payload["message"]["title"][0].startswith("Data-driven")


def test_by_doi_empty_raises() -> None:
    f = CrossrefFetcher(http=_mock(lambda req: httpx.Response(200, json={})))
    with pytest.raises(FetchError):
        f.by_doi("")


def test_search_includes_mailto_when_contact_email_set() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["params"] = dict(request.url.params)
        return httpx.Response(200, json={"message": {"items": []}})

    f = CrossrefFetcher(http=_mock(handler), contact_email="alice@example.com")
    f.search(title="some title", year=2024, rows=3)
    assert captured["params"]["query.title"] == "some title"
    assert captured["params"]["rows"] == "3"
    assert captured["params"]["mailto"] == "alice@example.com"
    assert captured["params"]["filter"] == "from-pub-date:2024,until-pub-date:2024"


def test_search_no_year_omits_filter() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["params"] = dict(request.url.params)
        return httpx.Response(200, json={"message": {"items": []}})

    f = CrossrefFetcher(http=_mock(handler))
    f.search(title="hello")
    assert "filter" not in captured["params"]


def test_search_caches() -> None:
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"message": {"items": [{"title": ["x"]}]}})

    f = CrossrefFetcher(http=_mock(handler))
    f.search(title="hello", year=2024)
    f.search(title="hello", year=2024)
    assert calls["n"] == 1
