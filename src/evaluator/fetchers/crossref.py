from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar
from urllib.parse import quote

from .base import BaseFetcher, FetchError, FetchResult


@dataclass
class CrossrefFetcher(BaseFetcher):
    """Crossref REST API client (SPEC §7.1).

    Used for paper identity verification: resolving DOIs and searching by
    title + year. We never trust a DOI to be 'the paper claimed' just
    because it resolves — fabricated-evidence check requires comparing the
    fetched title against the claim (Phase 6c).
    """

    SOURCE_NAME: ClassVar[str] = "crossref"
    BASE_URL: ClassVar[str] = "https://api.crossref.org"

    def by_doi(self, doi: str) -> FetchResult:
        if not doi or not isinstance(doi, str):
            raise FetchError("crossref: empty DOI")
        # Crossref expects the DOI as a path segment; percent-encode forward
        # slashes etc. but leave the leading "10.xxx/" prefix intact.
        url = f"{self.BASE_URL}/works/{quote(doi.strip(), safe='/')}"
        return self._get_json(url, cache_key=f"crossref:doi:{doi.strip().lower()}")

    def search(
        self,
        *,
        title: str,
        year: int | None = None,
        rows: int = 5,
    ) -> FetchResult:
        if not title.strip():
            raise FetchError("crossref: empty title")
        params: dict[str, str | int] = {
            "query.title": title.strip(),
            "rows": int(rows),
        }
        if year is not None:
            # Filter on a single calendar year — Crossref accepts ISO YYYY-MM-DD.
            params["filter"] = f"from-pub-date:{year},until-pub-date:{year}"
        url = f"{self.BASE_URL}/works"
        cache_key = (
            f"crossref:search:{title.strip().lower()}:{year}:{rows}"
        )
        # Polite mode: identify ourselves via mailto query param when we have
        # a contact email.
        headers: dict[str, str] | None = None
        if self.contact_email:
            params["mailto"] = self.contact_email
        return self._get_json(url, params=params, headers=headers, cache_key=cache_key)
