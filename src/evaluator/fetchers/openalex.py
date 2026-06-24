from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar
from urllib.parse import quote

from .base import BaseFetcher, FetchError, FetchResult


@dataclass
class OpenAlexFetcher(BaseFetcher):
    """OpenAlex client (SPEC §7.1).

    Canonical source for `h_index`, `total_citations`, per-paper citations,
    and author identity / affiliation (which is core of disambiguation).
    """

    SOURCE_NAME: ClassVar[str] = "openalex"
    BASE_URL: ClassVar[str] = "https://api.openalex.org"

    def _params_polite(self, extra: dict | None = None) -> dict:
        # OpenAlex's "polite pool" requires a `mailto` query param.
        p: dict = dict(extra or {})
        if self.contact_email:
            p["mailto"] = self.contact_email
        return p

    def author_by_id(self, author_id: str) -> FetchResult:
        """Fetch by OpenAlex author id (e.g. 'A1234567890')."""
        if not author_id.strip():
            raise FetchError("openalex: empty author_id")
        url = f"{self.BASE_URL}/authors/{quote(author_id.strip())}"
        return self._get_json(
            url,
            params=self._params_polite(),
            cache_key=f"openalex:author:{author_id.strip().lower()}",
        )

    def author_by_orcid(self, orcid: str) -> FetchResult:
        """Fetch author record by ORCID. OpenAlex accepts the full ORCID
        URL as the id; we normalize."""
        if not orcid.strip():
            raise FetchError("openalex: empty orcid")
        orcid_norm = orcid.strip()
        if not orcid_norm.startswith("http"):
            orcid_norm = f"https://orcid.org/{orcid_norm}"
        url = f"{self.BASE_URL}/authors/{quote(orcid_norm, safe=':/')}"
        return self._get_json(
            url,
            params=self._params_polite(),
            cache_key=f"openalex:orcid:{orcid.strip().lower()}",
        )

    def author_search(
        self,
        *,
        name: str,
        affiliation: str | None = None,
        per_page: int = 10,
    ) -> FetchResult:
        """Free-text author search. The objective engine pairs this with
        affiliation + topic overlap to disambiguate (SPEC §10)."""
        if not name.strip():
            raise FetchError("openalex: empty name")
        params: dict = {"search": name.strip(), "per_page": int(per_page)}
        if affiliation:
            # OpenAlex supports filter expressions; we apply affiliation as a
            # raw search-term hint via `filter` rather than `search` so
            # multiple terms can stack.
            params["filter"] = f"affiliations.institution.display_name.search:{affiliation.strip()}"
        params = self._params_polite(params)
        url = f"{self.BASE_URL}/authors"
        cache_key = (
            f"openalex:authsearch:{name.strip().lower()}:{(affiliation or '').lower()}:{per_page}"
        )
        return self._get_json(url, params=params, cache_key=cache_key)

    def work_by_doi(self, doi: str) -> FetchResult:
        """OpenAlex resolves DOIs as `/works/https://doi.org/<doi>`."""
        if not doi.strip():
            raise FetchError("openalex: empty doi")
        d = doi.strip()
        if not d.startswith("http"):
            d = f"https://doi.org/{d}"
        url = f"{self.BASE_URL}/works/{quote(d, safe=':/')}"
        return self._get_json(
            url,
            params=self._params_polite(),
            cache_key=f"openalex:work_doi:{doi.strip().lower()}",
        )
