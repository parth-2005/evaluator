"""URL liveness check (SPEC §7.2 — "HTTP liveness + WHOIS (domain age)").

This phase ships just the HTTP-liveness part: HEAD then GET, follow
redirects, treat 4xx as dead. WHOIS / domain-age verification is deferred
to a follow-up: it needs a non-trivial dep (`python-whois`) and only
affects a small number of startup fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx


@dataclass
class LivenessChecker:
    """Callable façade so it slots into `FetcherSet.liveness`. Tests inject
    a mocked `httpx.Client` via the `http` kwarg.
    """

    timeout: float = 10.0
    http: httpx.Client | None = None
    _owns_http: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.http is None:
            self.http = httpx.Client(
                timeout=self.timeout,
                follow_redirects=True,
                headers={"User-Agent": "evaluator/0.1 (+liveness)"},
            )
            self._owns_http = True

    def close(self) -> None:
        if self._owns_http and self.http is not None:
            self.http.close()

    def __call__(self, url: str) -> tuple[bool, str]:
        """Return `(alive, reason)`.

        `alive=False` covers both "site dead" (4xx, network error) and
        "URL malformed" — every caller treats the False path identically
        when constructing `ObjectiveFieldResult`.
        """
        if not url or not isinstance(url, str):
            return False, "empty or non-string URL"
        s = url.strip()
        if not s.startswith(("http://", "https://")):
            s = "https://" + s
        assert self.http is not None

        # HEAD first (cheap). Some hosts disallow HEAD or 405 it — fall back
        # to GET for those.
        try:
            head = self.http.head(s)
            if 200 <= head.status_code < 400:
                return True, f"HEAD {head.status_code}"
            if head.status_code not in (405, 501):
                # 4xx other than method-not-allowed is a dead URL.
                return False, f"HEAD HTTP {head.status_code}"
        except httpx.HTTPError as e:
            return False, f"HEAD network error: {e}"

        # GET fallback
        try:
            r = self.http.get(s)
        except httpx.HTTPError as e:
            return False, f"GET network error: {e}"
        if 200 <= r.status_code < 400:
            return True, f"GET {r.status_code}"
        return False, f"GET HTTP {r.status_code}"
