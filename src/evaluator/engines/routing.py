"""Field -> source routing (SPEC §7).

A small `ObjectiveProbe` table demonstrates the wiring for canonical fields.
This phase ships a representative subset (h_index, total_citations, paper
DOI/title/year, patent number/title, website liveness). Adding new entries
is mechanical: pick a fetcher key, name the operation, point at an
extractor, choose a tolerance.

The full ~200-field rubric wiring is a Phase-7 data-entry job; SPEC §15
explicitly forbids hard-coding the field list, so this table is
deliberately lean and easy to grow.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from ..contracts.labels import EntityType, Tolerance
from . import extractors as _x


@dataclass(frozen=True)
class FetcherSet:
    """Registry of fetcher instances. Activities receive one of these so the
    workflow code stays deterministic.

    Patent verification routes through `serpapi_patents` by default (global
    coverage via Google Patents). `patentsview` is kept as an optional
    US-only fallback for callers that want the structured USPTO record.
    """

    openalex: Any | None = None
    crossref: Any | None = None
    serpapi_patents: Any | None = None
    patentsview: Any | None = None  # optional US-only fallback
    search: Any | None = None
    liveness: Callable[[str], tuple[bool, str]] | None = None


@dataclass(frozen=True)
class ObjectiveProbe:
    """One recipe for verifying a single rubric field.

    - `fetcher_key`  selects which entry of `FetcherSet` to use.
    - `operation`    is the method name to call on that fetcher.
    - `args_builder` takes the caller's `arg_context` dict and returns the
      kwargs to pass to `operation`. Kept as a function so callers can
      inject claim values, entity names, affiliations, etc.
    - `extractor`    takes the fetched payload and returns the value to
      compare against the claim.
    - `tolerance`    drives `compare(...)` in `tolerance.py`.
    - `source_name`  identifies the source on the `Evidence` record.
    """

    field_name: str
    entity_type: EntityType
    fetcher_key: str
    operation: str
    args_builder: Callable[[dict], dict]
    extractor: Callable[[Any], Any]
    tolerance: Tolerance
    source_name: str


def _opx_h_index_args(ctx: dict) -> dict:
    return {"name": ctx["name"], "affiliation": ctx.get("affiliation"), "per_page": 5}


def _crossref_doi_args(ctx: dict) -> dict:
    return {"doi": ctx["doi"]}


def _crossref_title_search_args(ctx: dict) -> dict:
    return {
        "title": ctx["title"],
        "year": ctx.get("year"),
        "rows": 5,
    }


def _patentsview_title_args(ctx: dict) -> dict:
    return {"title": ctx["title"]}


def _patentsview_number_args(ctx: dict) -> dict:
    return {"patent_number": ctx["patent_number"]}


_RESEARCHER_PROBES: tuple[ObjectiveProbe, ...] = (
    ObjectiveProbe(
        field_name="h_index",
        entity_type=EntityType.RESEARCHER,
        fetcher_key="openalex",
        operation="author_search",
        args_builder=_opx_h_index_args,
        extractor=_x.extract_openalex_h_index,
        tolerance=Tolerance.NUMERIC_PCT,
        source_name="openalex",
    ),
    ObjectiveProbe(
        field_name="total_citations",
        entity_type=EntityType.RESEARCHER,
        fetcher_key="openalex",
        operation="author_search",
        args_builder=_opx_h_index_args,
        extractor=_x.extract_openalex_total_citations,
        tolerance=Tolerance.ORDER_OF_MAGNITUDE,
        source_name="openalex",
    ),
    ObjectiveProbe(
        field_name="recent_relevant_paper_1",
        entity_type=EntityType.RESEARCHER,
        fetcher_key="crossref",
        operation="search",
        args_builder=_crossref_title_search_args,
        extractor=_x.extract_crossref_paper_title,
        tolerance=Tolerance.FUZZY_TEXT,
        source_name="crossref",
    ),
    ObjectiveProbe(
        field_name="paper_year_1",
        entity_type=EntityType.RESEARCHER,
        fetcher_key="crossref",
        operation="search",
        args_builder=_crossref_title_search_args,
        extractor=_x.extract_crossref_paper_year,
        tolerance=Tolerance.EXACT,
        source_name="crossref",
    ),
    ObjectiveProbe(
        field_name="recent_ip__title_1",
        entity_type=EntityType.RESEARCHER,
        fetcher_key="serpapi_patents",
        operation="search_patent_title",
        args_builder=_patentsview_title_args,
        extractor=_x.extract_serpapi_patent_title,
        tolerance=Tolerance.FUZZY_TEXT,
        source_name="serpapi_patents",
    ),
)


def _startup_website_args(ctx: dict) -> dict:
    return {"url": ctx["website"]}


def _liveness_extractor(payload: Any) -> bool | None:
    """The liveness fetcher returns `(alive, reason)`; we hand the bool to
    `compare_exact` against the claim `True`."""
    if isinstance(payload, tuple) and len(payload) == 2:
        return bool(payload[0])
    return None


_STARTUP_PROBES: tuple[ObjectiveProbe, ...] = (
    ObjectiveProbe(
        field_name="website",
        entity_type=EntityType.STARTUP,
        fetcher_key="liveness",
        operation="__call__",
        args_builder=_startup_website_args,
        extractor=_liveness_extractor,
        tolerance=Tolerance.EXACT,
        source_name="liveness",
    ),
    ObjectiveProbe(
        # Title-based patent lookup, global coverage via Google Patents.
        field_name="patent_1_title",
        entity_type=EntityType.STARTUP,
        fetcher_key="serpapi_patents",
        operation="search_patent_title",
        args_builder=_patentsview_title_args,
        extractor=_x.extract_serpapi_patent_title,
        tolerance=Tolerance.FUZZY_TEXT,
        source_name="serpapi_patents",
    ),
    ObjectiveProbe(
        # Number-based patent lookup. Google Patents accepts US/EP/WO/CN/...
        # numbers directly, so this works for non-US filings too.
        field_name="patent_1_number",
        entity_type=EntityType.STARTUP,
        fetcher_key="serpapi_patents",
        operation="patent_by_number",
        args_builder=_patentsview_number_args,
        extractor=_x.extract_serpapi_patent_number,
        tolerance=Tolerance.EXACT,
        source_name="serpapi_patents",
    ),
)


_BY_TYPE = {
    EntityType.RESEARCHER: _RESEARCHER_PROBES,
    EntityType.STARTUP: _STARTUP_PROBES,
}


def list_probes(entity_type: EntityType) -> tuple[ObjectiveProbe, ...]:
    return _BY_TYPE.get(entity_type, ())


def probe_for(entity_type: EntityType, field_name: str) -> ObjectiveProbe | None:
    for p in _BY_TYPE.get(entity_type, ()):
        if p.field_name == field_name:
            return p
    return None
