from __future__ import annotations

import httpx
import pytest

from evaluator.fetchers import OpenAlexFetcher
from evaluator.fetchers.base import FetchError


def _mock(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_author_by_id() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"id": "A1234567890", "works_count": 100})

    f = OpenAlexFetcher(http=_mock(handler), contact_email="x@y.z")
    r = f.author_by_id("A1234567890")
    assert "https://api.openalex.org/authors/A1234567890" in captured["url"]
    assert "mailto=x%40y.z" in captured["url"] or "mailto=x@y.z" in captured["url"]
    assert r.payload["id"] == "A1234567890"


def test_author_by_orcid_normalizes_bare_id() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"id": "A1"})

    f = OpenAlexFetcher(http=_mock(handler))
    f.author_by_orcid("0000-0002-1825-0097")
    assert "orcid.org" in captured["url"]


def test_author_search_with_affiliation_includes_filter() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["params"] = dict(request.url.params)
        return httpx.Response(200, json={"results": []})

    f = OpenAlexFetcher(http=_mock(handler), contact_email="a@b.c")
    f.author_search(name="Richard Braatz", affiliation="MIT", per_page=5)
    assert captured["params"]["search"] == "Richard Braatz"
    assert "filter" in captured["params"]
    assert "MIT" in captured["params"]["filter"]
    assert captured["params"]["per_page"] == "5"
    assert captured["params"]["mailto"] == "a@b.c"


def test_work_by_doi_normalizes_bare_doi() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"id": "W123"})

    f = OpenAlexFetcher(http=_mock(handler))
    f.work_by_doi("10.1038/abc")
    assert "doi.org" in captured["url"] or "doi.org" in captured["url"].replace("%2F", "/")


def test_empty_inputs_raise() -> None:
    f = OpenAlexFetcher(http=_mock(lambda r: httpx.Response(200, json={})))
    with pytest.raises(FetchError):
        f.author_by_id("")
    with pytest.raises(FetchError):
        f.author_search(name="")
