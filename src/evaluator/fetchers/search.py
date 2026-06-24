from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import ClassVar, Literal, Protocol, runtime_checkable

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..settings import Settings, get_settings
from .base import FetchError, HttpBackoffError


@dataclass(frozen=True)
class SearchHit:
    """One result from a search provider. Normalized across Tavily / Exa."""

    title: str
    url: str
    snippet: str = ""
    score: float | None = None
    published_at: str | None = None
    source_name: str = ""


@runtime_checkable
class SearchProvider(Protocol):
    """Web-search backend. Used for startup awards/media/customers and
    researcher startup-affiliation / news (SPEC §7).
    """

    name: str

    def search(self, query: str, *, max_results: int = 10) -> list[SearchHit]: ...


_RETRY_KW = dict(
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=10.0),
    retry=retry_if_exception_type(HttpBackoffError),
    reraise=True,
)


def _raise_on_status(resp: httpx.Response, source: str) -> None:
    if resp.status_code in (429, 500, 502, 503, 504):
        raise HttpBackoffError(f"{source}: HTTP {resp.status_code}")
    if resp.status_code >= 400:
        raise FetchError(f"{source}: HTTP {resp.status_code}: {resp.text[:200]}")


# --------------------------------------------------------------------------- #
# Tavily
# --------------------------------------------------------------------------- #


@dataclass
class TavilyProvider:
    """Tavily search API (https://api.tavily.com)."""

    name: ClassVar[str] = "tavily"
    BASE_URL: ClassVar[str] = "https://api.tavily.com/search"

    api_key: str = ""
    http: httpx.Client | None = None
    timeout: float = 30.0
    _owns_http: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.api_key:
            raise FetchError("tavily: api_key required")
        if self.http is None:
            self.http = httpx.Client(timeout=self.timeout)
            self._owns_http = True

    def close(self) -> None:
        if self._owns_http and self.http is not None:
            self.http.close()

    @retry(**_RETRY_KW)
    def search(self, query: str, *, max_results: int = 10) -> list[SearchHit]:
        if not query.strip():
            raise FetchError("tavily: empty query")
        assert self.http is not None
        body = {
            "api_key": self.api_key,
            "query": query.strip(),
            "max_results": int(max_results),
            "search_depth": "basic",
        }
        try:
            resp = self.http.post(self.BASE_URL, json=body)
        except httpx.HTTPError as e:
            raise HttpBackoffError(f"tavily: network error: {e}") from e
        _raise_on_status(resp, "tavily")
        try:
            payload = resp.json()
        except ValueError as e:
            raise FetchError(f"tavily: invalid JSON: {e}") from e

        hits: list[SearchHit] = []
        for r in payload.get("results", []) or []:
            url = r.get("url")
            if not url:
                continue
            hits.append(
                SearchHit(
                    title=str(r.get("title") or ""),
                    url=str(url),
                    snippet=str(r.get("content") or r.get("snippet") or ""),
                    score=float(r["score"]) if isinstance(r.get("score"), (int, float)) else None,
                    published_at=r.get("published_date"),
                    source_name="tavily",
                )
            )
        return hits


# --------------------------------------------------------------------------- #
# Exa
# --------------------------------------------------------------------------- #


@dataclass
class ExaProvider:
    """Exa search API (https://api.exa.ai)."""

    name: ClassVar[str] = "exa"
    BASE_URL: ClassVar[str] = "https://api.exa.ai/search"

    api_key: str = ""
    http: httpx.Client | None = None
    timeout: float = 30.0
    _owns_http: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.api_key:
            raise FetchError("exa: api_key required")
        if self.http is None:
            self.http = httpx.Client(timeout=self.timeout)
            self._owns_http = True

    def close(self) -> None:
        if self._owns_http and self.http is not None:
            self.http.close()

    @retry(**_RETRY_KW)
    def search(self, query: str, *, max_results: int = 10) -> list[SearchHit]:
        if not query.strip():
            raise FetchError("exa: empty query")
        assert self.http is not None
        body = {
            "query": query.strip(),
            "numResults": int(max_results),
            "contents": {"text": True},
        }
        headers = {"x-api-key": self.api_key, "content-type": "application/json"}
        try:
            resp = self.http.post(self.BASE_URL, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise HttpBackoffError(f"exa: network error: {e}") from e
        _raise_on_status(resp, "exa")
        try:
            payload = resp.json()
        except ValueError as e:
            raise FetchError(f"exa: invalid JSON: {e}") from e

        hits: list[SearchHit] = []
        for r in payload.get("results", []) or []:
            url = r.get("url")
            if not url:
                continue
            text = r.get("text") or ""
            hits.append(
                SearchHit(
                    title=str(r.get("title") or ""),
                    url=str(url),
                    snippet=str(text)[:600],
                    score=float(r["score"]) if isinstance(r.get("score"), (int, float)) else None,
                    published_at=r.get("publishedDate"),
                    source_name="exa",
                )
            )
        return hits


# --------------------------------------------------------------------------- #
# Merged provider (queries N backends, dedupes by URL)
# --------------------------------------------------------------------------- #


@dataclass
class MergedSearchProvider:
    """Queries multiple providers and merges results by URL.

    When the same URL appears in more than one backend's results, the hit
    with the higher `score` wins (with deterministic fallback on the first
    backend's order if scores are equal/None).
    """

    name: ClassVar[str] = "merged"
    providers: list[SearchProvider] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.providers:
            raise FetchError("merged: at least one provider required")

    def close(self) -> None:
        for p in self.providers:
            close = getattr(p, "close", None)
            if callable(close):
                close()

    def search(self, query: str, *, max_results: int = 10) -> list[SearchHit]:
        merged: dict[str, SearchHit] = {}
        order: list[str] = []
        # We over-fetch from each backend so the merge has options.
        per_backend = max(max_results, 5)
        for p in self.providers:
            try:
                hits = p.search(query, max_results=per_backend)
            except FetchError:
                continue  # one bad backend shouldn't kill the merged call
            for h in hits:
                key = h.url.strip().rstrip("/").lower()
                if key not in merged:
                    merged[key] = h
                    order.append(key)
                else:
                    existing = merged[key]
                    if (h.score or -1.0) > (existing.score or -1.0):
                        merged[key] = h
        return [merged[k] for k in order][:max_results]


# --------------------------------------------------------------------------- #
# Builder from Settings
# --------------------------------------------------------------------------- #


def build_search_provider(
    settings: Settings | None = None,
    *,
    http: httpx.Client | None = None,
) -> SearchProvider:
    """Construct the provider chosen by `EVAL_SEARCH_PROVIDER`.

    `http` is optional — useful for tests sharing a `MockTransport` across
    multiple providers. When omitted each provider opens its own client.
    """
    s = settings or get_settings()
    choice: Literal["tavily", "exa", "both"] = s.search_provider

    def _tavily() -> TavilyProvider:
        if s.tavily_api_key is None:
            raise FetchError("EVAL_TAVILY_API_KEY is unset")
        return TavilyProvider(api_key=s.tavily_api_key.get_secret_value(), http=http)

    def _exa() -> ExaProvider:
        if s.exa_api_key is None:
            raise FetchError("EVAL_EXA_API_KEY is unset")
        return ExaProvider(api_key=s.exa_api_key.get_secret_value(), http=http)

    if choice == "tavily":
        return _tavily()
    if choice == "exa":
        return _exa()
    return MergedSearchProvider(providers=[_tavily(), _exa()])
