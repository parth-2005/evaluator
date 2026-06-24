from __future__ import annotations

from datetime import UTC, datetime

import pytest

from evaluator.contracts.labels import ConfidenceLabel, MatchLabel
from evaluator.contracts.llm_outputs import MatchLabelOutput
from evaluator.engines import (
    DisambiguationOutcome,
    resolve_researcher_identity,
    resolve_startup_identity,
)
from evaluator.fetchers.base import FetchError, FetchResult
from evaluator.fetchers.search import SearchHit
from evaluator.llm.registry import FakeLLMClient


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


# --- researcher ---


class _FakeOpenAlex:
    def __init__(self, results, *, raise_=None):
        self._payload = {"results": results}
        self._raise = raise_

    def author_search(self, **kwargs):
        if self._raise:
            raise self._raise
        return FetchResult(
            source_name="openalex",
            source_url="https://api.openalex.org/authors?search=Yang+Li",
            fetched_at=_now(),
            payload=self._payload,
        )


def _author(id_, name, inst=None):
    return {
        "id": id_,
        "display_name": name,
        "affiliations": [{"institution": {"display_name": inst}}] if inst else [],
        "works_count": 50,
        "cited_by_count": 1000,
    }


def test_researcher_single_candidate_with_affiliation_match_is_high() -> None:
    fox = _FakeOpenAlex([_author("A1", "Richard D. Braatz", "MIT")])
    out = resolve_researcher_identity(
        name="Richard D. Braatz",
        affiliation="MIT",
        topic_hint=None,
        openalex=fox,
    )
    assert out.match_label is MatchLabel.MATCH
    assert out.confidence is ConfidenceLabel.HIGH
    assert out.chosen and out.chosen.id == "A1"


def test_researcher_single_candidate_no_affiliation_is_medium() -> None:
    fox = _FakeOpenAlex([_author("A1", "X")])
    out = resolve_researcher_identity(
        name="X", affiliation=None, topic_hint=None, openalex=fox
    )
    assert out.match_label is MatchLabel.MATCH
    assert out.confidence is ConfidenceLabel.MEDIUM


def test_researcher_zero_candidates_is_no_match() -> None:
    fox = _FakeOpenAlex([])
    out = resolve_researcher_identity(
        name="Nobody", affiliation=None, topic_hint=None, openalex=fox
    )
    assert out.match_label is MatchLabel.NO_MATCH


def test_researcher_fetch_error_is_ambiguous_low() -> None:
    fox = _FakeOpenAlex([], raise_=FetchError("upstream 500"))
    out = resolve_researcher_identity(
        name="X", affiliation=None, topic_hint=None, openalex=fox
    )
    assert out.match_label is MatchLabel.AMBIGUOUS
    assert out.confidence is ConfidenceLabel.LOW


def test_researcher_multiple_winnowed_by_affiliation() -> None:
    fox = _FakeOpenAlex(
        [
            _author("A1", "Yang Li", "Stanford University"),
            _author("A2", "Yang Li", "Tsinghua University"),
        ]
    )
    out = resolve_researcher_identity(
        name="Yang Li",
        affiliation="Stanford University",
        topic_hint=None,
        openalex=fox,
    )
    assert out.match_label is MatchLabel.MATCH
    assert out.chosen and out.chosen.id == "A1"
    assert out.confidence is ConfidenceLabel.HIGH


def test_researcher_multiple_no_winnow_and_no_llm_is_ambiguous() -> None:
    fox = _FakeOpenAlex(
        [
            _author("A1", "Yang Li", "Stanford University"),
            _author("A2", "Yang Li", "Tsinghua University"),
        ]
    )
    out = resolve_researcher_identity(
        name="Yang Li", affiliation=None, topic_hint=None, openalex=fox
    )
    assert out.match_label is MatchLabel.AMBIGUOUS
    assert out.confidence is ConfidenceLabel.LOW


def test_researcher_llm_ensemble_agreement_is_high() -> None:
    fox = _FakeOpenAlex(
        [_author("A1", "Yang Li", "Stanford"), _author("A2", "Yang Li", "Tsinghua")]
    )
    primary = FakeLLMClient(model="m1")
    primary.set_canned(
        MatchLabelOutput,
        MatchLabelOutput(
            match=MatchLabel.MATCH, confidence=ConfidenceLabel.MEDIUM, reason="best fit"
        ),
    )
    ensemble = FakeLLMClient(model="m2")
    ensemble.set_canned(
        MatchLabelOutput,
        MatchLabelOutput(
            match=MatchLabel.MATCH, confidence=ConfidenceLabel.MEDIUM, reason="agreed"
        ),
    )
    out = resolve_researcher_identity(
        name="Yang Li",
        affiliation=None,
        topic_hint=None,
        openalex=fox,
        llm_primary=primary,
        llm_ensemble=ensemble,
    )
    assert out.match_label is MatchLabel.MATCH
    assert out.confidence is ConfidenceLabel.HIGH
    assert "ensemble agreement" in out.reason


def test_researcher_llm_ensemble_disagreement_is_ambiguous() -> None:
    fox = _FakeOpenAlex(
        [_author("A1", "Yang Li", "Stanford"), _author("A2", "Yang Li", "Tsinghua")]
    )
    primary = FakeLLMClient()
    primary.set_canned(
        MatchLabelOutput,
        MatchLabelOutput(
            match=MatchLabel.MATCH, confidence=ConfidenceLabel.MEDIUM, reason="A1"
        ),
    )
    ensemble = FakeLLMClient()
    ensemble.set_canned(
        MatchLabelOutput,
        MatchLabelOutput(
            match=MatchLabel.NO_MATCH, confidence=ConfidenceLabel.MEDIUM, reason="A2"
        ),
    )
    out = resolve_researcher_identity(
        name="Yang Li",
        affiliation=None,
        topic_hint=None,
        openalex=fox,
        llm_primary=primary,
        llm_ensemble=ensemble,
    )
    assert out.match_label is MatchLabel.AMBIGUOUS
    assert out.confidence is ConfidenceLabel.LOW


# --- startup ---


class _FakeSearch:
    def __init__(self, hits, *, raise_=None):
        self.hits = hits
        self.raise_ = raise_

    def search(self, query, *, max_results=10):
        if self.raise_:
            raise self.raise_
        return list(self.hits)


def test_startup_hit_on_claimed_domain_is_high() -> None:
    s = _FakeSearch(
        [
            SearchHit(title="Recurrent", url="https://recurrentauto.com/about", source_name="tavily"),
            SearchHit(title="Other Recurrent", url="https://other.com/x", source_name="tavily"),
        ]
    )
    out = resolve_startup_identity(
        name="Recurrent",
        domain="recurrentauto.com",
        geography="US",
        search=s,
    )
    assert out.match_label is MatchLabel.MATCH
    assert out.confidence is ConfidenceLabel.HIGH
    assert out.chosen and "recurrentauto.com" in out.chosen.id


def test_startup_no_hit_on_claimed_domain_is_ambiguous_without_llm() -> None:
    s = _FakeSearch(
        [SearchHit(title="Other", url="https://imposter.com", source_name="tavily")]
    )
    out = resolve_startup_identity(
        name="Recurrent",
        domain="recurrentauto.com",
        geography=None,
        search=s,
    )
    assert out.match_label is MatchLabel.AMBIGUOUS
    assert out.confidence is ConfidenceLabel.LOW


def test_startup_search_failure_is_ambiguous() -> None:
    s = _FakeSearch([], raise_=FetchError("upstream"))
    out = resolve_startup_identity(
        name="X", domain=None, geography=None, search=s
    )
    assert out.match_label is MatchLabel.AMBIGUOUS


def test_startup_zero_hits_is_no_match() -> None:
    s = _FakeSearch([])
    out = resolve_startup_identity(name="X", domain=None, geography=None, search=s)
    assert out.match_label is MatchLabel.NO_MATCH


def test_startup_single_strong_name_match_no_domain_no_llm_is_medium() -> None:
    s = _FakeSearch(
        [SearchHit(title="Recurrent", url="https://recurrentauto.com", source_name="tavily")]
    )
    out = resolve_startup_identity(name="Recurrent", domain=None, geography=None, search=s)
    assert out.match_label is MatchLabel.MATCH
    assert out.confidence is ConfidenceLabel.MEDIUM
