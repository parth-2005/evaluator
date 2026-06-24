from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .cache import FetchCache, InMemoryCache


@dataclass(frozen=True)
class FetchResult:
    """One fetched record. Carries the parsed payload plus enough provenance
    metadata to materialize an `Evidence` later (SPEC §12).
    """

    source_name: str
    source_url: str
    fetched_at: datetime
    payload: Any
    cache_hit: bool = False


class FetchError(Exception):
    """Non-retriable failure (404, parse error, missing api key, etc.)."""


class HttpBackoffError(FetchError):
    """Retriable HTTP failure: 429, 5xx, network glitch. The retry decorator
    catches these and backs off; if retries exhaust, the wrapping activity
    treats it as `UNVERIFIED`."""


# Tenacity policy for all HTTP calls — short, bounded, jittered.
_RETRY_KW = dict(
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=10.0),
    retry=retry_if_exception_type(HttpBackoffError),
    reraise=True,
)


@dataclass
class BaseFetcher:
    """Shared HTTP / cache / backoff scaffolding.

    Subclasses set `SOURCE_NAME` and implement source-specific methods that
    call `self._get_json(...)`. Tests inject a mocked `httpx.Client` via the
    `http` keyword.
    """

    SOURCE_NAME: ClassVar[str] = "<unset>"

    contact_email: str | None = None
    timeout: float = 30.0
    http: httpx.Client | None = None
    cache: FetchCache | None = None
    _owns_http: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.http is None:
            self.http = httpx.Client(
                timeout=self.timeout,
                headers=self._default_headers(),
            )
            self._owns_http = True
        if self.cache is None:
            self.cache = InMemoryCache()

    def _default_headers(self) -> dict[str, str]:
        ua = f"evaluator/0.1 ({self.contact_email or 'noreply@example.com'})"
        return {"User-Agent": ua, "Accept": "application/json"}

    def close(self) -> None:
        if self._owns_http and self.http is not None:
            self.http.close()

    def __enter__(self) -> "BaseFetcher":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @retry(**_RETRY_KW)
    def _get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        cache_key: str | None = None,
        cache_ttl: float | None = None,
    ) -> FetchResult:
        """GET `url`, return parsed JSON wrapped in `FetchResult`. Caches by
        `cache_key` if provided (defaults to the resolved URL with sorted
        params)."""

        assert self.http is not None
        assert self.cache is not None

        ck = cache_key or self._cache_key(url, params)
        cached = self.cache.get(ck)
        if cached is not None:
            return FetchResult(
                source_name=self.SOURCE_NAME,
                source_url=cached["url"],
                fetched_at=cached["fetched_at"],
                payload=cached["payload"],
                cache_hit=True,
            )

        try:
            resp = self.http.get(url, params=params, headers=headers)
        except httpx.HTTPError as e:
            raise HttpBackoffError(f"{self.SOURCE_NAME}: network error: {e}") from e

        if resp.status_code in (429, 500, 502, 503, 504):
            raise HttpBackoffError(
                f"{self.SOURCE_NAME}: HTTP {resp.status_code} from {resp.request.url}"
            )
        if resp.status_code >= 400:
            raise FetchError(
                f"{self.SOURCE_NAME}: HTTP {resp.status_code} from {resp.request.url}"
            )

        try:
            payload = resp.json()
        except ValueError as e:
            raise FetchError(f"{self.SOURCE_NAME}: invalid JSON: {e}") from e

        now = datetime.now(UTC)
        result = FetchResult(
            source_name=self.SOURCE_NAME,
            source_url=str(resp.request.url),
            fetched_at=now,
            payload=payload,
            cache_hit=False,
        )
        self.cache.set(
            ck,
            {
                "url": result.source_url,
                "fetched_at": result.fetched_at,
                "payload": result.payload,
            },
            ttl=cache_ttl,
        )
        return result

    @staticmethod
    def _cache_key(url: str, params: dict[str, Any] | None) -> str:
        if not params:
            return url
        items = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        return f"{url}?{items}"

    @retry(**_RETRY_KW)
    def _post_json(
        self,
        url: str,
        *,
        json: dict[str, Any],
        headers: dict[str, str] | None = None,
        cache_key: str | None = None,
        cache_ttl: float | None = None,
    ) -> FetchResult:
        """POST `json` to `url`, return parsed JSON wrapped in `FetchResult`."""

        assert self.http is not None
        assert self.cache is not None

        if cache_key:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return FetchResult(
                    source_name=self.SOURCE_NAME,
                    source_url=cached["url"],
                    fetched_at=cached["fetched_at"],
                    payload=cached["payload"],
                    cache_hit=True,
                )

        try:
            resp = self.http.post(url, json=json, headers=headers)
        except httpx.HTTPError as e:
            raise HttpBackoffError(f"{self.SOURCE_NAME}: network error: {e}") from e

        if resp.status_code in (429, 500, 502, 503, 504):
            raise HttpBackoffError(
                f"{self.SOURCE_NAME}: HTTP {resp.status_code} from {resp.request.url}"
            )
        if resp.status_code >= 400:
            raise FetchError(
                f"{self.SOURCE_NAME}: HTTP {resp.status_code} from {resp.request.url}"
            )

        try:
            payload = resp.json()
        except ValueError as e:
            raise FetchError(f"{self.SOURCE_NAME}: invalid JSON: {e}") from e

        now = datetime.now(UTC)
        result = FetchResult(
            source_name=self.SOURCE_NAME,
            source_url=str(resp.request.url),
            fetched_at=now,
            payload=payload,
            cache_hit=False,
        )
        if cache_key:
            self.cache.set(
                cache_key,
                {
                    "url": result.source_url,
                    "fetched_at": result.fetched_at,
                    "payload": result.payload,
                },
                ttl=cache_ttl,
            )
        return result
