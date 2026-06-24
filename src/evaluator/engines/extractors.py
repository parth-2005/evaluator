"""Per-source payload -> value extractors.

One function per (source, value-of-interest). Each extractor returns the
typed value or `None` if the source's payload doesn't carry it. The
objective engine treats `None` as "source had nothing to compare with" and
emits `UNVERIFIED` (SPEC §2 — absence is never `FALSE`).
"""

from __future__ import annotations

from typing import Any


# --- OpenAlex (author records) ---------------------------------------------


def extract_openalex_h_index(payload: dict) -> int | None:
    """`author.summary_stats.h_index` from a single-author payload OR the
    top hit of a search-result payload.
    """
    src = _first_author_or_self(payload)
    if not src:
        return None
    stats = src.get("summary_stats") or {}
    v = stats.get("h_index")
    if isinstance(v, (int, float)):
        return int(v)
    return None


def extract_openalex_total_citations(payload: dict) -> int | None:
    src = _first_author_or_self(payload)
    if not src:
        return None
    v = src.get("cited_by_count")
    if isinstance(v, (int, float)):
        return int(v)
    return None


def extract_openalex_author_display_name(payload: dict) -> str | None:
    src = _first_author_or_self(payload)
    if not src:
        return None
    name = src.get("display_name")
    return name if isinstance(name, str) else None


def extract_openalex_author_affiliation(payload: dict) -> str | None:
    """Most-recent affiliation (the SPEC §10 disambiguation handle)."""
    src = _first_author_or_self(payload)
    if not src:
        return None
    affs = src.get("affiliations") or []
    if affs:
        inst = (affs[0].get("institution") or {}).get("display_name")
        if isinstance(inst, str):
            return inst
    # Fallback to `last_known_institutions[0].display_name`
    last = src.get("last_known_institutions") or []
    if last:
        v = last[0].get("display_name") if isinstance(last[0], dict) else None
        return v if isinstance(v, str) else None
    return None


def _first_author_or_self(payload: dict) -> dict | None:
    """OpenAlex returns either a single-author body OR a search wrapper
    `{"results": [...]}`. We accept either.
    """
    if not isinstance(payload, dict):
        return None
    if "results" in payload and isinstance(payload["results"], list):
        return payload["results"][0] if payload["results"] else None
    return payload


# --- Crossref (works) ------------------------------------------------------


def extract_crossref_paper_title(payload: dict) -> str | None:
    """Crossref single-work response: `message.title` is a list of strings.
    Search response: `message.items[0].title`."""
    work = _first_work_or_self(payload)
    if not work:
        return None
    titles = work.get("title")
    if isinstance(titles, list) and titles:
        return str(titles[0])
    if isinstance(titles, str):
        return titles
    return None


def extract_crossref_paper_year(payload: dict) -> int | None:
    work = _first_work_or_self(payload)
    if not work:
        return None
    for key in ("published-print", "published-online", "issued"):
        block = work.get(key) or {}
        parts = block.get("date-parts")
        if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
            v = parts[0][0]
            if isinstance(v, int):
                return v
    return None


def extract_crossref_paper_authors(payload: dict) -> list[str] | None:
    work = _first_work_or_self(payload)
    if not work:
        return None
    raw = work.get("author")
    if not isinstance(raw, list):
        return None
    out: list[str] = []
    for a in raw:
        if not isinstance(a, dict):
            continue
        given = (a.get("given") or "").strip()
        family = (a.get("family") or "").strip()
        if family and given:
            out.append(f"{given} {family}")
        elif family:
            out.append(family)
    return out or None


def _first_work_or_self(payload: dict) -> dict | None:
    if not isinstance(payload, dict):
        return None
    msg = payload.get("message")
    if not isinstance(msg, dict):
        return None
    if "items" in msg and isinstance(msg["items"], list):
        return msg["items"][0] if msg["items"] else None
    return msg


# --- PatentsView -----------------------------------------------------------


def extract_patentsview_patent_title(payload: dict) -> str | None:
    """Single-patent / search responses both put records under `patents`."""
    if not isinstance(payload, dict):
        return None
    patents = payload.get("patents")
    if not isinstance(patents, list) or not patents:
        return None
    t = patents[0].get("patent_title") if isinstance(patents[0], dict) else None
    return t if isinstance(t, str) else None


# --- SerpAPI Google Patents -----------------------------------------------


def _serpapi_first_result(payload: dict) -> dict | None:
    if not isinstance(payload, dict):
        return None
    results = payload.get("organic_results")
    if not isinstance(results, list) or not results:
        return None
    first = results[0]
    return first if isinstance(first, dict) else None


def extract_serpapi_patent_title(payload: dict) -> str | None:
    r = _serpapi_first_result(payload)
    if r is None:
        return None
    t = r.get("title")
    return t if isinstance(t, str) and t.strip() else None


def extract_serpapi_patent_number(payload: dict) -> str | None:
    """Google Patents returns the publication number (e.g. 'US11226374B2',
    'EP1234567A1', 'WO2020/123456'). Falls back to `patent_id` which has
    the form 'patent/US11226374B2/en'.
    """
    r = _serpapi_first_result(payload)
    if r is None:
        return None
    num = r.get("publication_number")
    if isinstance(num, str) and num.strip():
        return num.strip()
    pid = r.get("patent_id")
    if isinstance(pid, str) and pid.strip():
        # patent_id is "patent/<NUMBER>/<lang>"; strip the prefix and suffix.
        parts = pid.split("/")
        if len(parts) >= 2 and parts[0] == "patent":
            return parts[1]
        return pid
    return None


def extract_serpapi_patent_year(payload: dict) -> int | None:
    """Prefer `filing_date`; fall back to `priority_date`, then
    `publication_date`. Returns the year only."""
    r = _serpapi_first_result(payload)
    if r is None:
        return None
    for key in ("filing_date", "priority_date", "publication_date"):
        v = r.get(key)
        if isinstance(v, str) and len(v) >= 4 and v[:4].isdigit():
            return int(v[:4])
    return None


def extract_serpapi_patent_assignee(payload: dict) -> str | None:
    r = _serpapi_first_result(payload)
    if r is None:
        return None
    a = r.get("assignee")
    return a if isinstance(a, str) and a.strip() else None
