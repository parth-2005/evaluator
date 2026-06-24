from __future__ import annotations

from evaluator.contracts.labels import EntityType, Tolerance
from evaluator.engines import list_probes, probe_for


def test_list_researcher_probes_includes_canonical_fields() -> None:
    probes = list_probes(EntityType.RESEARCHER)
    names = {p.field_name for p in probes}
    assert {"h_index", "total_citations", "recent_relevant_paper_1", "paper_year_1", "recent_ip__title_1"} <= names


def test_list_startup_probes_includes_canonical_fields() -> None:
    names = {p.field_name for p in list_probes(EntityType.STARTUP)}
    assert {"website", "patent_1_title", "patent_1_number"} <= names


def test_probe_for_returns_correct_tolerance() -> None:
    p = probe_for(EntityType.RESEARCHER, "h_index")
    assert p is not None
    assert p.tolerance is Tolerance.NUMERIC_PCT
    assert p.fetcher_key == "openalex"
    assert p.operation == "author_search"


def test_probe_for_unknown_field_returns_none() -> None:
    assert probe_for(EntityType.RESEARCHER, "no_such_field") is None


def test_total_citations_uses_order_of_magnitude() -> None:
    p = probe_for(EntityType.RESEARCHER, "total_citations")
    assert p and p.tolerance is Tolerance.ORDER_OF_MAGNITUDE


def test_paper_title_uses_fuzzy_text() -> None:
    p = probe_for(EntityType.RESEARCHER, "recent_relevant_paper_1")
    assert p and p.tolerance is Tolerance.FUZZY_TEXT


def test_patent_probes_route_through_serpapi_for_global_coverage() -> None:
    # SPEC §7 wants international patent coverage; SerpAPI Google Patents is
    # the default. PatentsView (US-only) is kept on FetcherSet as an optional
    # fallback but the canonical probes point at SerpAPI.
    for et, field in [
        (EntityType.RESEARCHER, "recent_ip__title_1"),
        (EntityType.STARTUP, "patent_1_title"),
        (EntityType.STARTUP, "patent_1_number"),
    ]:
        p = probe_for(et, field)
        assert p is not None
        assert p.fetcher_key == "serpapi_patents", (
            f"{et.value}.{field} should route to serpapi_patents, not {p.fetcher_key}"
        )
        assert p.source_name == "serpapi_patents"


def test_args_builder_h_index() -> None:
    p = probe_for(EntityType.RESEARCHER, "h_index")
    assert p
    args = p.args_builder({"name": "X", "affiliation": "MIT"})
    assert args["name"] == "X"
    assert args["affiliation"] == "MIT"
    assert "per_page" in args
