"""SerpAPI Google Patents client (SPEC §7 — patent verification, global).

Replaces PatentsView as the canonical patent source because Google Patents
(via SerpAPI) covers USPTO + EPO + WIPO + JPO + CNIPA + KIPO in one query,
where PatentsView is US-only.

Patent records are effectively immutable once granted, so we cache them
aggressively (30 days by default) — important because SerpAPI's free tier
is only 250 searches/month.

Endpoint contract (https://serpapi.com/google-patents-api):
    GET https://serpapi.com/search?engine=google_patents&q=<query>&api_key=...

Response shape (relevant subset):
    {
      "organic_results": [
        {
          "patent_id": "patent/US11226374B2/en",
          "publication_number": "US11226374B2",
          "title": "Data-Driven Model for Lithium-Ion Battery ...",
          "priority_date": "2018-05-21",
          "filing_date":   "2019-05-20",
          "publication_date": "2022-01-18",
          "inventor": "Stefan Albrechtsteiner, Kristen Severson",
          "assignee": "Massachusetts Institute of Technology",
          "country_status": {"US": "ACTIVE"},
          "language": "en",
          ...
        }, ...
      ]
    }
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from .base import BaseFetcher, FetchError, FetchResult


# Patent records don't change after grant — cache aggressively to stretch
# SerpAPI's free-tier 250-searches/month budget.
_PATENT_CACHE_TTL = 30 * 24 * 3600.0  # 30 days


@dataclass
class SerpApiPatentsFetcher(BaseFetcher):
    """SerpAPI client scoped to the Google Patents engine.

    `api_key` is mandatory at construction — misconfigured workers should
    fail loud rather than burn quota on the first call.
    """

    SOURCE_NAME: ClassVar[str] = "serpapi_patents"
    BASE_URL: ClassVar[str] = "https://serpapi.com/search"

    api_key: str = ""

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.api_key:
            raise FetchError(
                "serpapi_patents: api_key required (EVAL_SERPAPI_API_KEY)"
            )

    def _patent_query(self, q: str, *, cache_key: str) -> FetchResult:
        params = {
            "engine": "google_patents",
            "q": q,
            "api_key": self.api_key,
        }
        return self._get_json(
            self.BASE_URL,
            params=params,
            cache_key=cache_key,
            cache_ttl=_PATENT_CACHE_TTL,
        )

    def patent_by_number(self, patent_number: str) -> FetchResult:
        """Look up a single patent by its publication number.

        Google Patents accepts US/EP/WO/CN/JP/KR/... numbers directly as a
        query, so we just pass the bare number and let the first result
        carry the structured fields.
        """
        num = str(patent_number).strip()
        if not num:
            raise FetchError("serpapi_patents: empty patent_number")
        return self._patent_query(
            num, cache_key=f"serpapi:patent_num:{num.lower()}"
        )

    def search_patent_title(self, title: str, *, size: int = 10) -> FetchResult:
        """Title search. Used by the fabricated-evidence check: does a
        patent with this title exist anywhere in the world?
        """
        t = title.strip()
        if not t:
            raise FetchError("serpapi_patents: empty title")
        return self._patent_query(
            f'"{t}"',
            cache_key=f"serpapi:patent_title:{t.lower()}:{size}",
        )

    def search_inventor(self, name: str, *, size: int = 25) -> FetchResult:
        """Inventor-name search. Uses Google Patents' `inventor:` operator
        so we only get patents listing this person as an inventor.
        """
        n = name.strip()
        if not n:
            raise FetchError("serpapi_patents: empty inventor name")
        return self._patent_query(
            f'inventor:"{n}"',
            cache_key=f"serpapi:patent_inv:{n.lower()}:{size}",
        )
