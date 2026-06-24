from __future__ import annotations

from evaluator.engines import (
    extract_serpapi_patent_assignee,
    extract_serpapi_patent_number,
    extract_serpapi_patent_title,
    extract_serpapi_patent_year,
)


def _payload(**fields) -> dict:
    return {"organic_results": [fields]}


def test_title_from_first_result() -> None:
    assert extract_serpapi_patent_title(_payload(title="X")) == "X"


def test_empty_results_returns_none() -> None:
    assert extract_serpapi_patent_title({"organic_results": []}) is None
    assert extract_serpapi_patent_title({}) is None


def test_publication_number_preferred_over_patent_id() -> None:
    p = _payload(publication_number="US11226374B2", patent_id="patent/US11226374B2/en")
    assert extract_serpapi_patent_number(p) == "US11226374B2"


def test_patent_id_fallback_strips_prefix() -> None:
    p = _payload(patent_id="patent/EP1234567A1/en")
    assert extract_serpapi_patent_number(p) == "EP1234567A1"


def test_patent_year_prefers_filing_date() -> None:
    p = _payload(
        filing_date="2019-05-20",
        priority_date="2018-05-21",
        publication_date="2022-01-18",
    )
    assert extract_serpapi_patent_year(p) == 2019


def test_patent_year_falls_back_to_priority_then_publication() -> None:
    assert extract_serpapi_patent_year(_payload(priority_date="2018-05-21")) == 2018
    assert extract_serpapi_patent_year(_payload(publication_date="2022-01-18")) == 2022


def test_patent_year_handles_missing_dates() -> None:
    assert extract_serpapi_patent_year(_payload(title="X")) is None


def test_assignee_extracted() -> None:
    p = _payload(assignee="Massachusetts Institute of Technology")
    assert (
        extract_serpapi_patent_assignee(p)
        == "Massachusetts Institute of Technology"
    )


def test_assignee_missing_returns_none() -> None:
    assert extract_serpapi_patent_assignee(_payload(title="X")) is None


def test_extractors_tolerate_non_dict_payloads() -> None:
    for p in (None, "string", 42, [], {"organic_results": "not a list"}):
        assert extract_serpapi_patent_title(p) is None  # type: ignore[arg-type]
        assert extract_serpapi_patent_number(p) is None  # type: ignore[arg-type]
        assert extract_serpapi_patent_year(p) is None  # type: ignore[arg-type]
        assert extract_serpapi_patent_assignee(p) is None  # type: ignore[arg-type]
