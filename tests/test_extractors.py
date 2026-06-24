from __future__ import annotations

from evaluator.engines import (
    extract_crossref_paper_authors,
    extract_crossref_paper_title,
    extract_crossref_paper_year,
    extract_openalex_author_affiliation,
    extract_openalex_author_display_name,
    extract_openalex_h_index,
    extract_openalex_total_citations,
    extract_patentsview_patent_title,
)


# --- OpenAlex ---


def test_openalex_h_index_from_single_payload() -> None:
    p = {"summary_stats": {"h_index": 88}}
    assert extract_openalex_h_index(p) == 88


def test_openalex_h_index_from_search_first_result() -> None:
    p = {"results": [{"summary_stats": {"h_index": 12}}]}
    assert extract_openalex_h_index(p) == 12


def test_openalex_h_index_missing_returns_none() -> None:
    assert extract_openalex_h_index({}) is None
    assert extract_openalex_h_index({"results": []}) is None
    assert extract_openalex_h_index({"summary_stats": {}}) is None


def test_openalex_total_citations() -> None:
    assert extract_openalex_total_citations({"cited_by_count": 12345}) == 12345


def test_openalex_display_name() -> None:
    assert extract_openalex_author_display_name({"display_name": "Alice"}) == "Alice"


def test_openalex_affiliation_via_affiliations_array() -> None:
    p = {
        "results": [
            {"affiliations": [{"institution": {"display_name": "MIT"}}]}
        ]
    }
    assert extract_openalex_author_affiliation(p) == "MIT"


def test_openalex_affiliation_via_last_known_institutions_fallback() -> None:
    p = {
        "last_known_institutions": [{"display_name": "Stanford"}]
    }
    assert extract_openalex_author_affiliation(p) == "Stanford"


# --- Crossref ---


def _crossref_work(title: str, year: int) -> dict:
    return {
        "message": {
            "title": [title],
            "published-print": {"date-parts": [[year]]},
            "author": [
                {"given": "Alice", "family": "Smith"},
                {"family": "Bob"},
            ],
        }
    }


def test_crossref_title_year_authors_from_single_work() -> None:
    p = _crossref_work("Sample Title", 2024)
    assert extract_crossref_paper_title(p) == "Sample Title"
    assert extract_crossref_paper_year(p) == 2024
    assert extract_crossref_paper_authors(p) == ["Alice Smith", "Bob"]


def test_crossref_search_first_item() -> None:
    p = {
        "message": {
            "items": [
                {
                    "title": ["First hit"],
                    "issued": {"date-parts": [[2022]]},
                }
            ]
        }
    }
    assert extract_crossref_paper_title(p) == "First hit"
    assert extract_crossref_paper_year(p) == 2022


def test_crossref_missing_returns_none() -> None:
    assert extract_crossref_paper_title({}) is None
    assert extract_crossref_paper_year({"message": {"items": []}}) is None
    assert extract_crossref_paper_authors({"message": {}}) is None


# --- PatentsView ---


def test_patentsview_title() -> None:
    p = {"patents": [{"patent_title": "Battery diagnostic method"}]}
    assert extract_patentsview_patent_title(p) == "Battery diagnostic method"


def test_patentsview_empty_returns_none() -> None:
    assert extract_patentsview_patent_title({}) is None
    assert extract_patentsview_patent_title({"patents": []}) is None
