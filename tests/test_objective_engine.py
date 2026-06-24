from __future__ import annotations

from datetime import UTC, datetime

import pytest

from evaluator.contracts.labels import (
    AccuracyLabel,
    ConfidenceLabel,
    EntityType,
    Tolerance,
)
from evaluator.engines import FetcherSet, ObjectiveProbe, verify_objective_field
from evaluator.engines.extractors import extract_openalex_h_index
from evaluator.fetchers.base import FetchError, FetchResult


def _now():
    return datetime(2026, 6, 24, tzinfo=UTC)


class _FakeOpenAlex:
    def __init__(self, payload, *, raise_=None):
        self._payload = payload
        self._raise = raise_

    def author_search(self, **kwargs):
        if self._raise is not None:
            raise self._raise
        return FetchResult(
            source_name="openalex",
            source_url="https://api.openalex.org/authors?search=X",
            fetched_at=_now(),
            payload=self._payload,
        )


_PROBE_H_INDEX = ObjectiveProbe(
    field_name="h_index",
    entity_type=EntityType.RESEARCHER,
    fetcher_key="openalex",
    operation="author_search",
    args_builder=lambda ctx: {"name": ctx["name"]},
    extractor=extract_openalex_h_index,
    tolerance=Tolerance.NUMERIC_PCT,
    source_name="openalex",
)


def test_objective_happy_path_true_with_evidence() -> None:
    f = FetcherSet(openalex=_FakeOpenAlex({"results": [{"summary_stats": {"h_index": 120}}]}))
    r = verify_objective_field(
        probe=_PROBE_H_INDEX,
        claim_value=120,
        arg_context={"name": "Alice"},
        fetchers=f,
        now=_now,
    )
    assert r.label is AccuracyLabel.TRUE
    assert r.verified_value == 120
    assert len(r.evidence) == 1
    assert r.evidence[0].source_name == "openalex"
    assert r.evidence[0].supporting_value == 120
    assert r.evidence[0].tolerance_band == Tolerance.NUMERIC_PCT.value


def test_objective_fetch_error_yields_unverified_low_not_false() -> None:
    # SPEC §2 non-negotiable.
    f = FetcherSet(openalex=_FakeOpenAlex({}, raise_=FetchError("openalex 500")))
    r = verify_objective_field(
        probe=_PROBE_H_INDEX,
        claim_value=120,
        arg_context={"name": "X"},
        fetchers=f,
        now=_now,
    )
    assert r.label is AccuracyLabel.UNVERIFIED
    assert r.confidence is ConfidenceLabel.LOW
    assert "fetch failed" in (r.reason or "")
    assert r.label is not AccuracyLabel.FALSE


def test_objective_missing_fetcher_yields_unverified() -> None:
    f = FetcherSet()  # nothing configured
    r = verify_objective_field(
        probe=_PROBE_H_INDEX,
        claim_value=120,
        arg_context={"name": "X"},
        fetchers=f,
        now=_now,
    )
    assert r.label is AccuracyLabel.UNVERIFIED
    assert "no fetcher" in (r.reason or "").lower()


def test_objective_extractor_none_yields_unverified_with_evidence() -> None:
    # Source returned something but our extractor couldn't pull a value.
    f = FetcherSet(openalex=_FakeOpenAlex({"results": [{}]}))
    r = verify_objective_field(
        probe=_PROBE_H_INDEX,
        claim_value=120,
        arg_context={"name": "X"},
        fetchers=f,
        now=_now,
    )
    assert r.label is AccuracyLabel.UNVERIFIED
    assert len(r.evidence) == 1  # we still got something — evidence URL recorded


def test_objective_args_builder_failure_yields_unverified() -> None:
    f = FetcherSet(openalex=_FakeOpenAlex({}))
    r = verify_objective_field(
        probe=_PROBE_H_INDEX,
        claim_value=120,
        arg_context={},  # missing "name" -> KeyError in args_builder
        fetchers=f,
        now=_now,
    )
    assert r.label is AccuracyLabel.UNVERIFIED
    assert "args_builder" in (r.reason or "")


def test_objective_false_when_value_drifts_far() -> None:
    # claim 100 vs evidence 10000 -> drift >> 2x tolerance -> FALSE
    f = FetcherSet(openalex=_FakeOpenAlex({"results": [{"summary_stats": {"h_index": 10000}}]}))
    r = verify_objective_field(
        probe=_PROBE_H_INDEX,
        claim_value=100,
        arg_context={"name": "X"},
        fetchers=f,
        now=_now,
    )
    assert r.label is AccuracyLabel.FALSE
