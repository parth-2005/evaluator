"""External-source fetchers (SPEC §7 / §14 phase 6).

Each fetcher wraps one canonical evidence source with caching + tenacity
backoff. Network failure / 404 / parse failure becomes `FetchError` so that
the objective engine maps absence to `UNVERIFIED + low confidence`, never
to `FALSE` (SPEC §2).
"""

from .base import BaseFetcher, FetchError, FetchResult, HttpBackoffError
from .cache import FetchCache, InMemoryCache
from .crossref import CrossrefFetcher
from .liveness import LivenessChecker
from .openalex import OpenAlexFetcher
from .patentsview import PatentsViewFetcher
from .serpapi_patents import SerpApiPatentsFetcher
from .search import (
    ExaProvider,
    MergedSearchProvider,
    SearchHit,
    SearchProvider,
    TavilyProvider,
    build_search_provider,
)

__all__ = [
    "BaseFetcher",
    "CrossrefFetcher",
    "ExaProvider",
    "FetchCache",
    "FetchError",
    "FetchResult",
    "HttpBackoffError",
    "InMemoryCache",
    "LivenessChecker",
    "MergedSearchProvider",
    "OpenAlexFetcher",
    "PatentsViewFetcher",
    "SearchHit",
    "SearchProvider",
    "SerpApiPatentsFetcher",
    "TavilyProvider",
    "build_search_provider",
]
