"""Entity disambiguation (SPEC §10 — the first of two hardest cases).

Researchers: name + affiliation + topic + co-authors via OpenAlex author
search. Multiple plausible candidates -> `ambiguous` -> human.

Startups: name + domain + geography + sector via a search provider; domain
is the strongest key.

Both paths support an optional mid+large LLM ensemble (SPEC §9.1) to break
ties: if both tiers agree on a `MatchLabel`, confidence is `high` and we may
auto-approve; disagreement -> `ambiguous` -> human. The ensemble is
deliberately scoped to this and to fabricated-evidence — the SPEC says
"ensemble nowhere else (tripling cost on easy calls buys nothing)."
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from rapidfuzz import fuzz

from ..contracts.labels import ConfidenceLabel, MatchLabel
from ..contracts.llm_outputs import MatchLabelOutput
from ..fetchers.base import FetchError
from . import extractors as _x


@dataclass(frozen=True)
class IdentityCandidate:
    """One candidate identity returned by a disambiguator."""

    id: str
    display_name: str
    affiliation: str | None = None
    domain: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class DisambiguationOutcome:
    match_label: MatchLabel
    confidence: ConfidenceLabel
    candidates: tuple[IdentityCandidate, ...]
    chosen: IdentityCandidate | None
    reason: str


_AFFILIATION_FUZZY_THRESHOLD = 80
_NAME_FUZZY_THRESHOLD = 90


def _fuzzy_match(a: str, b: str, *, threshold: int = _AFFILIATION_FUZZY_THRESHOLD) -> bool:
    if not a or not b:
        return False
    return fuzz.token_set_ratio(a, b) >= threshold


def _domain_of(url: str) -> str | None:
    if not url:
        return None
    parsed = urlparse(url if "://" in url else f"http://{url}")
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host or None


# --------------------------------------------------------------------------- #
# Researcher
# --------------------------------------------------------------------------- #


def resolve_researcher_identity(
    *,
    name: str,
    affiliation: str | None,
    topic_hint: str | None,
    openalex: Any,
    llm_primary: Any | None = None,
    llm_ensemble: Any | None = None,
) -> DisambiguationOutcome:
    """Resolve a researcher to an OpenAlex author record.

    Strategy:
      1. Search OpenAlex by name (and affiliation when available).
      2. If zero candidates -> NO_MATCH.
      3. If a single candidate AND affiliation matches -> MATCH, high confidence.
      4. If multiple, attempt to winnow by affiliation fuzzy-match.
      5. Still multiple? Optionally call an LLM (with ensemble) to pick.
      6. Still no clear pick -> AMBIGUOUS, low confidence (-> human).
    """
    try:
        res = openalex.author_search(
            name=name, affiliation=affiliation, per_page=5
        )
    except FetchError as e:
        return DisambiguationOutcome(
            match_label=MatchLabel.AMBIGUOUS,
            confidence=ConfidenceLabel.LOW,
            candidates=(),
            chosen=None,
            reason=f"openalex fetch failed: {e}",
        )

    raw_results = (res.payload.get("results") or []) if isinstance(res.payload, dict) else []
    candidates: list[IdentityCandidate] = []
    for r in raw_results:
        if not isinstance(r, dict):
            continue
        candidates.append(
            IdentityCandidate(
                id=str(r.get("id", "")),
                display_name=str(r.get("display_name", "")),
                affiliation=_x.extract_openalex_author_affiliation({"results": [r]}),
                extra={
                    "works_count": r.get("works_count"),
                    "cited_by_count": r.get("cited_by_count"),
                },
            )
        )
    candidates_t = tuple(candidates)

    if not candidates_t:
        return DisambiguationOutcome(
            match_label=MatchLabel.NO_MATCH,
            confidence=ConfidenceLabel.MEDIUM,
            candidates=(),
            chosen=None,
            reason="openalex returned zero candidates",
        )

    if len(candidates_t) == 1:
        c = candidates_t[0]
        if affiliation and c.affiliation and _fuzzy_match(affiliation, c.affiliation):
            return DisambiguationOutcome(
                match_label=MatchLabel.MATCH,
                confidence=ConfidenceLabel.HIGH,
                candidates=candidates_t,
                chosen=c,
                reason="single candidate with affiliation match",
            )
        return DisambiguationOutcome(
            match_label=MatchLabel.MATCH,
            confidence=ConfidenceLabel.MEDIUM,
            candidates=candidates_t,
            chosen=c,
            reason="single candidate, weak affiliation evidence",
        )

    # Multiple — winnow by affiliation.
    if affiliation:
        affiliated = [
            c for c in candidates_t if c.affiliation and _fuzzy_match(affiliation, c.affiliation)
        ]
        if len(affiliated) == 1:
            return DisambiguationOutcome(
                match_label=MatchLabel.MATCH,
                confidence=ConfidenceLabel.HIGH,
                candidates=candidates_t,
                chosen=affiliated[0],
                reason="affiliation winnowed to one candidate",
            )

    if llm_primary is not None:
        return _ensemble_pick(
            kind="researcher",
            name=name,
            extra_context={"affiliation": affiliation, "topic_hint": topic_hint},
            candidates=candidates_t,
            llm_primary=llm_primary,
            llm_ensemble=llm_ensemble,
        )

    return DisambiguationOutcome(
        match_label=MatchLabel.AMBIGUOUS,
        confidence=ConfidenceLabel.LOW,
        candidates=candidates_t,
        chosen=None,
        reason="multiple candidates, no LLM available to break the tie",
    )


# --------------------------------------------------------------------------- #
# Startup
# --------------------------------------------------------------------------- #


def resolve_startup_identity(
    *,
    name: str,
    domain: str | None,
    geography: str | None,
    search: Any,
    llm_primary: Any | None = None,
    llm_ensemble: Any | None = None,
) -> DisambiguationOutcome:
    """Resolve a startup using a SearchProvider.

    Strategy:
      1. If `domain` is given, query for `"<name>" site:<domain>` first. A
         hit whose URL's host matches the domain is a strong MATCH.
      2. Otherwise search for `"<name>" startup [geography]`.
      3. Multiple plausible candidates and no domain pin -> AMBIGUOUS unless
         the LLM (optionally ensemble) breaks the tie.
    """
    query = f'"{name}"'
    if domain:
        query += f" site:{domain}"
    elif geography:
        query += f" {geography}"

    try:
        hits = search.search(query, max_results=8)
    except FetchError as e:
        return DisambiguationOutcome(
            match_label=MatchLabel.AMBIGUOUS,
            confidence=ConfidenceLabel.LOW,
            candidates=(),
            chosen=None,
            reason=f"search failed: {e}",
        )

    target_domain = _domain_of(domain) if domain else None
    candidates: list[IdentityCandidate] = []
    for h in hits:
        host = _domain_of(h.url)
        candidates.append(
            IdentityCandidate(
                id=h.url,
                display_name=h.title or h.url,
                domain=host,
                extra={"snippet": h.snippet[:300], "source": h.source_name},
            )
        )
    candidates_t = tuple(candidates)

    if not candidates_t:
        return DisambiguationOutcome(
            match_label=MatchLabel.NO_MATCH,
            confidence=ConfidenceLabel.MEDIUM,
            candidates=(),
            chosen=None,
            reason="search returned zero hits",
        )

    # Strongest signal: a hit on the claimed domain (SPEC §10).
    if target_domain:
        on_domain = [c for c in candidates_t if c.domain == target_domain]
        if on_domain:
            return DisambiguationOutcome(
                match_label=MatchLabel.MATCH,
                confidence=ConfidenceLabel.HIGH,
                candidates=candidates_t,
                chosen=on_domain[0],
                reason=f"hit on claimed domain {target_domain}",
            )
        # Claimed domain didn't appear in results; that's suspicious — drop
        # to LLM if available, else AMBIGUOUS.
        if llm_primary is None:
            return DisambiguationOutcome(
                match_label=MatchLabel.AMBIGUOUS,
                confidence=ConfidenceLabel.LOW,
                candidates=candidates_t,
                chosen=None,
                reason=f"no hit on claimed domain {target_domain}",
            )

    if llm_primary is not None:
        return _ensemble_pick(
            kind="startup",
            name=name,
            extra_context={"domain": domain, "geography": geography},
            candidates=candidates_t,
            llm_primary=llm_primary,
            llm_ensemble=llm_ensemble,
        )

    # No domain, no LLM, single result that's roughly the right name.
    if len(candidates_t) == 1 and _fuzzy_match(
        name, candidates_t[0].display_name, threshold=_NAME_FUZZY_THRESHOLD
    ):
        return DisambiguationOutcome(
            match_label=MatchLabel.MATCH,
            confidence=ConfidenceLabel.MEDIUM,
            candidates=candidates_t,
            chosen=candidates_t[0],
            reason="single search hit with strong name match",
        )

    return DisambiguationOutcome(
        match_label=MatchLabel.AMBIGUOUS,
        confidence=ConfidenceLabel.LOW,
        candidates=candidates_t,
        chosen=None,
        reason="multiple search hits, no domain pin",
    )


# --------------------------------------------------------------------------- #
# Optional LLM ensemble
# --------------------------------------------------------------------------- #


def _format_candidates(candidates: tuple[IdentityCandidate, ...]) -> str:
    lines = []
    for i, c in enumerate(candidates, start=1):
        bits = [c.display_name]
        if c.affiliation:
            bits.append(f"affiliation: {c.affiliation}")
        if c.domain:
            bits.append(f"domain: {c.domain}")
        if c.extra:
            bits.append(f"extra: {c.extra}")
        lines.append(f"  [{i}] " + " | ".join(bits))
    return "\n".join(lines)


def _ensemble_pick(
    *,
    kind: str,
    name: str,
    extra_context: dict,
    candidates: tuple[IdentityCandidate, ...],
    llm_primary: Any,
    llm_ensemble: Any | None,
) -> DisambiguationOutcome:
    system = (
        f"You are a strict identity-resolution assistant for {kind} dossiers. "
        "Given a claimed identity and a list of candidate records, output a "
        "MatchLabel. Use `ambiguous` when two or more candidates are equally "
        "plausible and any choice would be a guess."
    )
    ctx_lines = [f"name: {name}"]
    for k, v in extra_context.items():
        if v:
            ctx_lines.append(f"{k}: {v}")
    user = (
        "Claim:\n" + "\n".join(ctx_lines) + "\n\nCandidates:\n" + _format_candidates(candidates)
    )

    def _call(llm: Any) -> MatchLabelOutput | None:
        try:
            return llm.label(
                schema=MatchLabelOutput, system=system, user=user, temperature=0.0
            ).parsed
        except Exception:
            return None

    primary = _call(llm_primary)
    if primary is None:
        return DisambiguationOutcome(
            match_label=MatchLabel.AMBIGUOUS,
            confidence=ConfidenceLabel.LOW,
            candidates=candidates,
            chosen=None,
            reason="primary LLM call failed",
        )

    chosen = _pick_for_label(primary.match, candidates)
    if llm_ensemble is not None:
        secondary = _call(llm_ensemble)
        if secondary is not None and primary.match == secondary.match:
            return DisambiguationOutcome(
                match_label=primary.match,
                confidence=ConfidenceLabel.HIGH,
                candidates=candidates,
                chosen=chosen,
                reason=f"ensemble agreement on {primary.match.value}: {primary.reason}",
            )
        if secondary is not None and primary.match != secondary.match:
            return DisambiguationOutcome(
                match_label=MatchLabel.AMBIGUOUS,
                confidence=ConfidenceLabel.LOW,
                candidates=candidates,
                chosen=None,
                reason=(
                    f"ensemble disagreement: primary={primary.match.value} "
                    f"secondary={secondary.match.value}"
                ),
            )
        # Secondary failed — fall back to primary's confidence
    return DisambiguationOutcome(
        match_label=primary.match,
        confidence=primary.confidence,
        candidates=candidates,
        chosen=chosen,
        reason=f"primary LLM only: {primary.reason}",
    )


def _pick_for_label(
    label: MatchLabel, candidates: tuple[IdentityCandidate, ...]
) -> IdentityCandidate | None:
    if label is MatchLabel.MATCH and candidates:
        return candidates[0]
    return None
