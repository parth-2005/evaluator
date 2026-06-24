"""Objective + disambiguation + fabricated-evidence engines (SPEC §§3, 7, 10).

Everything here is pure computation against already-fetched evidence (no
direct network). The Temporal activities in `workflows/activities.py` are
thin adapters that fetch then call these engines.
"""

from .disambiguation import (
    DisambiguationOutcome,
    IdentityCandidate,
    resolve_researcher_identity,
    resolve_startup_identity,
)
from .grounding import (
    build_subjective_prompt,
    subjective_system_prompt,
    summarize_objective_evidence,
)
from .subjective import verify_subjective_field
from .extractors import (
    extract_crossref_paper_authors,
    extract_crossref_paper_title,
    extract_crossref_paper_year,
    extract_openalex_author_affiliation,
    extract_openalex_author_display_name,
    extract_openalex_h_index,
    extract_openalex_total_citations,
    extract_patentsview_patent_title,
    extract_serpapi_patent_assignee,
    extract_serpapi_patent_number,
    extract_serpapi_patent_title,
    extract_serpapi_patent_year,
)
from .fabricated import check_patent_identity, check_paper_identity
from .objective import verify_objective_field
from .routing import (
    FetcherSet,
    ObjectiveProbe,
    list_probes,
    probe_for,
)
from .tolerance import (
    ToleranceResult,
    compare,
    compare_exact,
    compare_fuzzy_text,
    compare_numeric_pct,
    compare_order_of_magnitude,
)

__all__ = [
    "DisambiguationOutcome",
    "FetcherSet",
    "IdentityCandidate",
    "ObjectiveProbe",
    "ToleranceResult",
    "check_patent_identity",
    "check_paper_identity",
    "compare",
    "compare_exact",
    "compare_fuzzy_text",
    "compare_numeric_pct",
    "compare_order_of_magnitude",
    "extract_crossref_paper_authors",
    "extract_crossref_paper_title",
    "extract_crossref_paper_year",
    "extract_openalex_author_affiliation",
    "extract_openalex_author_display_name",
    "extract_openalex_h_index",
    "extract_openalex_total_citations",
    "extract_patentsview_patent_title",
    "extract_serpapi_patent_assignee",
    "extract_serpapi_patent_number",
    "extract_serpapi_patent_title",
    "extract_serpapi_patent_year",
    "build_subjective_prompt",
    "list_probes",
    "probe_for",
    "resolve_researcher_identity",
    "resolve_startup_identity",
    "subjective_system_prompt",
    "summarize_objective_evidence",
    "verify_objective_field",
    "verify_subjective_field",
]
