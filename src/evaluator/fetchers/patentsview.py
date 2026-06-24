from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from .base import BaseFetcher, FetchError, FetchResult


@dataclass
class PatentsViewFetcher(BaseFetcher):
    """USPTO PatentsView client — new search.patentsview.org/api/v1 endpoint
    (SPEC §7.1).

    The new endpoint requires an API key; we send it as the
    `X-API-Key` header on every request. Without a key the client raises
    on construction so misconfigured callers fail loud.
    """

    SOURCE_NAME: ClassVar[str] = "patentsview"
    BASE_URL: ClassVar[str] = "https://search.patentsview.org/api/v1"

    api_key: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.api_key:
            raise FetchError(
                "patentsview: api_key required (EVAL_PATENTSVIEW_API_KEY)"
            )

    def _auth_headers(self) -> dict[str, str]:
        return {"X-API-Key": str(self.api_key)}

    def patent_by_number(self, patent_number: str) -> FetchResult:
        """Look up a single patent by its USPTO patent number. The endpoint
        accepts a POST with a query DSL."""
        num = str(patent_number).strip()
        if not num:
            raise FetchError("patentsview: empty patent_number")
        body = {
            "q": {"patent_number": num},
            "f": ["patent_number", "patent_title", "patent_date", "assignees", "inventors"],
            "o": {"size": 1},
        }
        return self._post_json(
            f"{self.BASE_URL}/patent/",
            json=body,
            headers=self._auth_headers(),
            cache_key=f"patentsview:num:{num.lower()}",
        )

    def search_patent_title(self, title: str, *, size: int = 10) -> FetchResult:
        """Title-substring search. Used by the objective engine to verify a
        claimed patent's title resolves to a real record."""
        t = title.strip()
        if not t:
            raise FetchError("patentsview: empty title")
        body = {
            "q": {"_text_phrase": {"patent_title": t}},
            "f": ["patent_number", "patent_title", "patent_date", "assignees", "inventors"],
            "o": {"size": int(size)},
        }
        return self._post_json(
            f"{self.BASE_URL}/patent/",
            json=body,
            headers=self._auth_headers(),
            cache_key=f"patentsview:title:{t.lower()}:{size}",
        )

    def search_inventor(self, name: str, *, size: int = 25) -> FetchResult:
        """Inventor-name search for researcher-side patent enumeration."""
        n = name.strip()
        if not n:
            raise FetchError("patentsview: empty inventor name")
        body = {
            "q": {"_text_any": {"inventors.inventor_name_first": n, "inventors.inventor_name_last": n}},
            "f": [
                "patent_number",
                "patent_title",
                "patent_date",
                "inventors",
                "assignees",
            ],
            "o": {"size": int(size)},
        }
        return self._post_json(
            f"{self.BASE_URL}/patent/",
            json=body,
            headers=self._auth_headers(),
            cache_key=f"patentsview:inventor:{n.lower()}:{size}",
        )
