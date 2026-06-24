"""Fabricated-evidence cross-checks (SPEC §10 — the second hardest case).

> A DOI that resolves to a *different* paper than the claimed title; a
> patent number that belongs to someone else; a funding figure that looks
> real but isn't. Always confirm the fetched record's identity matches the
> *claim* (DOI resolves AND its title fuzzy-matches the claimed title), not
> merely that the identifier resolves to something.

The functions here take a *claim* (title, year) and a *fetched payload* and
return a `MatchLabel`. They don't trust the fetched record just because it
resolved.
"""

from __future__ import annotations

from rapidfuzz import fuzz

from ..contracts.labels import MatchLabel
from .extractors import (
    extract_crossref_paper_title,
    extract_crossref_paper_year,
    extract_patentsview_patent_title,
)

_TITLE_THRESHOLD = 85
_TITLE_NEAR_THRESHOLD = 70  # below this is NO_MATCH; between is AMBIGUOUS


def check_paper_identity(
    *,
    claimed_title: str,
    claimed_year: int | None,
    crossref_payload: dict,
) -> tuple[MatchLabel, str]:
    """Does the Crossref record at this DOI actually match the claim?

    Returns `(MatchLabel, reason)`. Designed for the "DOI resolves to a
    different paper" attack — even when the DOI is real, the title (and
    year, if given) must align.
    """
    fetched_title = extract_crossref_paper_title(crossref_payload) or ""
    if not claimed_title.strip() or not fetched_title.strip():
        return MatchLabel.AMBIGUOUS, "missing title (claim or evidence)"

    score = fuzz.token_set_ratio(claimed_title, fetched_title)
    fetched_year = extract_crossref_paper_year(crossref_payload)
    year_drift = (
        abs(int(claimed_year) - int(fetched_year))
        if claimed_year is not None and fetched_year is not None
        else None
    )

    if score < _TITLE_NEAR_THRESHOLD:
        return MatchLabel.NO_MATCH, (
            f"title fuzz {score} < {_TITLE_NEAR_THRESHOLD} (claim={claimed_title!r} "
            f"fetched={fetched_title!r})"
        )

    if score >= _TITLE_THRESHOLD:
        if year_drift is not None and year_drift > 1:
            return MatchLabel.AMBIGUOUS, (
                f"title matches (fuzz {score}) but year drift {year_drift} > 1 "
                f"(claim={claimed_year} fetched={fetched_year})"
            )
        return MatchLabel.MATCH, f"title fuzz {score} + year aligned"

    # Score is between near and full threshold — AMBIGUOUS.
    return MatchLabel.AMBIGUOUS, (
        f"title fuzz {score} between {_TITLE_NEAR_THRESHOLD} and {_TITLE_THRESHOLD}"
    )


def check_patent_identity(
    *,
    claimed_title: str,
    patentsview_payload: dict,
) -> tuple[MatchLabel, str]:
    """Does the PatentsView record's title match the claim?

    The objective engine should call this after `patent_by_number` (when the
    patent number is what we trusted) — a `NO_MATCH` here means the patent
    number belongs to a different invention than was claimed (fabricated
    evidence).
    """
    fetched_title = extract_patentsview_patent_title(patentsview_payload) or ""
    if not claimed_title.strip():
        return MatchLabel.AMBIGUOUS, "claim missing title"
    if not fetched_title.strip():
        return MatchLabel.NO_MATCH, "patentsview returned no patent matching the number"

    score = fuzz.token_set_ratio(claimed_title, fetched_title)
    if score >= _TITLE_THRESHOLD:
        return MatchLabel.MATCH, f"title fuzz {score}"
    if score >= _TITLE_NEAR_THRESHOLD:
        return MatchLabel.AMBIGUOUS, (
            f"title fuzz {score} between {_TITLE_NEAR_THRESHOLD} and {_TITLE_THRESHOLD}"
        )
    return MatchLabel.NO_MATCH, (
        f"title fuzz {score} < {_TITLE_NEAR_THRESHOLD} (claim={claimed_title!r} "
        f"fetched={fetched_title!r})"
    )
