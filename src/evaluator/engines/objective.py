"""Objective engine — `verify_objective_field`.

Glues fetch + extract + tolerance-band compare into one `ObjectiveFieldResult`.
Implements SPEC §2's non-negotiables:

  - Fetch failure / unparseable payload / source-returns-nothing -> `UNVERIFIED`
    with `low` confidence and no `FALSE` verdict.
  - Provenance (`Evidence`) is attached on every objective verification (SPEC §12).
  - Tolerance comes from the `ObjectiveProbe`, not callers.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Callable

from ..contracts.evidence import Evidence
from ..contracts.labels import AccuracyLabel, ConfidenceLabel
from ..contracts.results import ObjectiveFieldResult
from ..fetchers.base import FetchError
from .routing import FetcherSet, ObjectiveProbe
from .tolerance import ToleranceResult, compare


def _now() -> datetime:
    return datetime.now(UTC)


def _resolve_op(fetchers: FetcherSet, probe: ObjectiveProbe) -> Callable | None:
    target = getattr(fetchers, probe.fetcher_key, None)
    if target is None:
        return None
    if probe.operation == "__call__":
        return target if callable(target) else None
    op = getattr(target, probe.operation, None)
    return op if callable(op) else None


def verify_objective_field(
    *,
    probe: ObjectiveProbe,
    claim_value: Any,
    arg_context: dict,
    fetchers: FetcherSet,
    now: Callable[[], datetime] = _now,
) -> ObjectiveFieldResult:
    """Fetch + extract + compare for one objective field.

    `arg_context` is the dict passed to `probe.args_builder` — typically
    contains the claim value, entity name, affiliation, DOI, etc. Activities
    are responsible for assembling it from the dossier.
    """

    timestamp = now()
    op = _resolve_op(fetchers, probe)
    if op is None:
        return ObjectiveFieldResult(
            field_name=probe.field_name,
            claimed_value=claim_value,
            label=AccuracyLabel.UNVERIFIED,
            confidence=ConfidenceLabel.LOW,
            tolerance_used=probe.tolerance,
            reason=f"no fetcher configured for {probe.fetcher_key!r}",
            computed_at=timestamp,
        )

    # --- 1. Build args
    try:
        op_kwargs = probe.args_builder(arg_context)
    except (KeyError, TypeError) as e:
        return ObjectiveFieldResult(
            field_name=probe.field_name,
            claimed_value=claim_value,
            label=AccuracyLabel.UNVERIFIED,
            confidence=ConfidenceLabel.LOW,
            tolerance_used=probe.tolerance,
            reason=f"args_builder failed: {e}",
            computed_at=timestamp,
        )

    # --- 2. Fetch
    try:
        fetch_result = op(**op_kwargs)
    except FetchError as e:
        return ObjectiveFieldResult(
            field_name=probe.field_name,
            claimed_value=claim_value,
            label=AccuracyLabel.UNVERIFIED,
            confidence=ConfidenceLabel.LOW,
            tolerance_used=probe.tolerance,
            reason=f"fetch failed: {e}",
            computed_at=timestamp,
        )

    # The liveness probe returns a plain tuple; everything else returns a
    # FetchResult. Normalize so the rest of the path is uniform.
    payload, source_url, fetched_at = _normalize_fetch_payload(fetch_result, probe, timestamp)

    # --- 3. Extract
    try:
        extracted = probe.extractor(payload)
    except Exception as e:  # extractors are defensive but never trust them
        return ObjectiveFieldResult(
            field_name=probe.field_name,
            claimed_value=claim_value,
            label=AccuracyLabel.UNVERIFIED,
            confidence=ConfidenceLabel.LOW,
            tolerance_used=probe.tolerance,
            reason=f"extractor failed: {e}",
            computed_at=timestamp,
            evidence=[
                Evidence(
                    source_name=probe.source_name,
                    source_url=source_url,
                    fetched_at=fetched_at,
                )
            ],
        )

    if extracted is None:
        return ObjectiveFieldResult(
            field_name=probe.field_name,
            claimed_value=claim_value,
            label=AccuracyLabel.UNVERIFIED,
            confidence=ConfidenceLabel.LOW,
            tolerance_used=probe.tolerance,
            reason=f"{probe.source_name} returned no value to compare",
            computed_at=timestamp,
            evidence=[
                Evidence(
                    source_name=probe.source_name,
                    source_url=source_url,
                    fetched_at=fetched_at,
                )
            ],
        )

    # --- 4. Compare
    tol: ToleranceResult = compare(claim_value, extracted, probe.tolerance)

    return ObjectiveFieldResult(
        field_name=probe.field_name,
        claimed_value=claim_value,
        verified_value=extracted,
        label=tol.label,
        confidence=tol.confidence,
        tolerance_used=probe.tolerance,
        reason=tol.reason,
        computed_at=timestamp,
        evidence=[
            Evidence(
                source_name=probe.source_name,
                source_url=source_url,
                fetched_at=fetched_at,
                supporting_value=extracted,
                tolerance_band=probe.tolerance.value,
            )
        ],
    )


def _normalize_fetch_payload(
    fetch_result: Any, probe: ObjectiveProbe, fallback_ts: datetime
) -> tuple[Any, str, datetime]:
    """Most fetchers return `FetchResult`; the liveness fetcher returns a
    plain `(alive, reason)` tuple. Either way, give the extractor a payload
    to work with and record source URL + fetched_at for `Evidence`.
    """
    # FetchResult-like (has .payload / .source_url / .fetched_at)
    payload = getattr(fetch_result, "payload", None)
    if payload is not None and hasattr(fetch_result, "source_url"):
        return (
            payload,
            getattr(fetch_result, "source_url", probe.source_name),
            getattr(fetch_result, "fetched_at", fallback_ts),
        )
    # Tuple/bool from the liveness fetcher
    return fetch_result, probe.source_name, fallback_ts
