from __future__ import annotations

from datetime import datetime

import httpx
import pytest

from evaluator.fetchers.base import BaseFetcher, FetchError, HttpBackoffError
from evaluator.fetchers.cache import InMemoryCache


class _MiniFetcher(BaseFetcher):
    SOURCE_NAME = "mini"

    def fetch(self, url: str, *, cache_key: str | None = None):
        return self._get_json(url, cache_key=cache_key)

    def post(self, url: str, body: dict, *, cache_key: str | None = None):
        return self._post_json(url, json=body, cache_key=cache_key)


def _mock(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_get_json_happy_path_caches_result() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"hello": "world"})

    cache = InMemoryCache()
    f = _MiniFetcher(http=_mock(handler), cache=cache)
    r1 = f.fetch("https://x/y", cache_key="k")
    r2 = f.fetch("https://x/y", cache_key="k")
    assert r1.payload == {"hello": "world"}
    assert r1.cache_hit is False
    assert r2.cache_hit is True
    assert calls["n"] == 1  # second call served from cache
    assert isinstance(r1.fetched_at, datetime)


def test_get_json_404_raises_fetcherror() -> None:
    def handler(request):
        return httpx.Response(404, json={"err": "missing"})

    f = _MiniFetcher(http=_mock(handler))
    with pytest.raises(FetchError) as ei:
        f.fetch("https://x/y")
    # 404 must NOT be HttpBackoffError (don't retry); pure FetchError.
    assert not isinstance(ei.value, HttpBackoffError)


def test_get_json_429_retries_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, json={"err": "slow down"})
        return httpx.Response(200, json={"ok": True})

    f = _MiniFetcher(http=_mock(handler))
    r = f.fetch("https://x/y")
    assert r.payload == {"ok": True}
    assert calls["n"] == 3


def test_get_json_500_retries_until_exhaust() -> None:
    def handler(request):
        return httpx.Response(503, text="busy")

    f = _MiniFetcher(http=_mock(handler))
    with pytest.raises(HttpBackoffError):
        f.fetch("https://x/y")


def test_get_json_invalid_json_raises_fetcherror() -> None:
    def handler(request):
        return httpx.Response(200, text="not-json")

    f = _MiniFetcher(http=_mock(handler))
    with pytest.raises(FetchError):
        f.fetch("https://x/y")


def test_post_json_happy_path_caches_result() -> None:
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        # Assert we got the JSON body
        import json

        assert json.loads(request.content) == {"q": 1}
        return httpx.Response(200, json={"r": 1})

    f = _MiniFetcher(http=_mock(handler))
    a = f.post("https://x/y", {"q": 1}, cache_key="k")
    b = f.post("https://x/y", {"q": 1}, cache_key="k")
    assert a.payload == {"r": 1}
    assert b.cache_hit is True
    assert calls["n"] == 1


def test_post_json_without_cache_key_does_not_cache() -> None:
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"r": 1})

    f = _MiniFetcher(http=_mock(handler))
    f.post("https://x/y", {"q": 1})
    f.post("https://x/y", {"q": 1})
    assert calls["n"] == 2


def test_user_agent_includes_contact_email() -> None:
    captured = {}

    def handler(request):
        captured["ua"] = request.headers.get("User-Agent", "")
        return httpx.Response(200, json={})

    # We need the default User-Agent header attached; if the test passes its
    # own MockTransport with a Client, the BaseFetcher's default headers
    # aren't applied (Client constructed in __post_init__ when http is None).
    # So instantiate without an http kwarg and intercept via the underlying
    # client's transport.
    f = _MiniFetcher(contact_email="alice@example.com")
    f.http._transport = httpx.MockTransport(handler)  # type: ignore[union-attr]
    f.fetch("https://x/y")
    assert "alice@example.com" in captured["ua"]
    f.close()
