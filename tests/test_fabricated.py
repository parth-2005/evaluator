from __future__ import annotations

from evaluator.contracts.labels import MatchLabel
from evaluator.engines.fabricated import check_paper_identity, check_patent_identity


def _crossref(title: str, year: int | None = None) -> dict:
    msg = {"title": [title]}
    if year:
        msg["published-print"] = {"date-parts": [[year]]}
    return {"message": msg}


def test_paper_identity_match_title_and_year() -> None:
    label, reason = check_paper_identity(
        claimed_title="Data-driven prediction of battery cycle life",
        claimed_year=2019,
        crossref_payload=_crossref("Data-driven prediction of battery cycle life", 2019),
    )
    assert label is MatchLabel.MATCH


def test_paper_identity_title_matches_year_drift_is_ambiguous() -> None:
    label, reason = check_paper_identity(
        claimed_title="Battery cycle life prediction",
        claimed_year=2019,
        crossref_payload=_crossref("Battery cycle life prediction", 2024),
    )
    assert label is MatchLabel.AMBIGUOUS
    assert "year drift" in reason


def test_paper_identity_doi_resolves_to_different_paper() -> None:
    # SPEC §10 attack model: the DOI is real but the claim is fabricated.
    label, reason = check_paper_identity(
        claimed_title="Quantum thermodynamics of XYZ",
        claimed_year=2020,
        crossref_payload=_crossref(
            "Data-driven prediction of battery cycle life before degradation", 2019
        ),
    )
    assert label is MatchLabel.NO_MATCH


def test_paper_identity_missing_title_is_ambiguous() -> None:
    label, _ = check_paper_identity(
        claimed_title="", claimed_year=None, crossref_payload=_crossref("X")
    )
    assert label is MatchLabel.AMBIGUOUS


def test_paper_identity_no_year_in_payload_still_works_on_title() -> None:
    label, _ = check_paper_identity(
        claimed_title="Some Paper Title",
        claimed_year=2020,
        crossref_payload=_crossref("Some Paper Title"),
    )
    assert label is MatchLabel.MATCH


def test_patent_identity_title_matches() -> None:
    label, _ = check_patent_identity(
        claimed_title="Battery diagnostic method",
        patentsview_payload={"patents": [{"patent_title": "Battery diagnostic method"}]},
    )
    assert label is MatchLabel.MATCH


def test_patent_identity_number_belongs_to_different_invention() -> None:
    label, reason = check_patent_identity(
        claimed_title="Lithium battery health prediction",
        patentsview_payload={"patents": [{"patent_title": "Microfluidic chip housing"}]},
    )
    assert label is MatchLabel.NO_MATCH


def test_patent_identity_no_patents_returned_is_no_match() -> None:
    label, _ = check_patent_identity(
        claimed_title="x", patentsview_payload={"patents": []}
    )
    assert label is MatchLabel.NO_MATCH
