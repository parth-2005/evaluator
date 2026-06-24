"""Evidence summarization + prompt construction for the subjective engine
(SPEC §3 / §7).

The grounded LLM judge labels whether the *upstream's claimed* score is
supported by the *verified evidence we collected* — it never makes up
facts. The functions here turn a list of `ObjectiveFieldResult`s plus
some claim-side metadata into one user-prompt string suitable for the
constrained-decoding call.
"""

from __future__ import annotations

from typing import Iterable

from ..contracts.labels import AccuracyLabel, EntityType
from ..contracts.results import ObjectiveFieldResult


def summarize_objective_evidence(
    results: Iterable[ObjectiveFieldResult],
    *,
    include_unverified: bool = False,
    max_items: int = 50,
) -> str:
    """Render a list of `ObjectiveFieldResult`s as a markdown bullet list.

    By default `UNVERIFIED` rows are excluded — they carry no positive
    evidence and would dilute the prompt. Set `include_unverified=True`
    when the absence is itself a signal (e.g. "no patents found").
    """
    lines: list[str] = []
    for r in results:
        if r.label is AccuracyLabel.UNVERIFIED and not include_unverified:
            continue
        bits: list[str] = [f"{r.field_name}:"]
        if r.claimed_value is not None:
            bits.append(f"claim={r.claimed_value!r}")
        if r.verified_value is not None:
            bits.append(f"verified={r.verified_value!r}")
        bits.append(f"[{r.label.value}/{r.confidence.value}]")
        if r.evidence:
            src = r.evidence[0].source_name
            bits.append(f"src={src}")
        if r.reason:
            bits.append(f"({r.reason})")
        lines.append("- " + " ".join(bits))
        if len(lines) >= max_items:
            lines.append(f"... ({max_items} cap)")
            break
    return "\n".join(lines) if lines else "(no verified evidence)"


_SUBJECTIVE_SYSTEM_PROMPT = (
    "You judge whether the claimed score is grounded in the verified "
    "evidence supplied. Output:\n"
    "- groundedness: well_grounded | partially_grounded | unsupported\n"
    "- assessed_score: your own LOW/MEDIUM-LOW/MEDIUM/MEDIUM-HIGH/HIGH based "
    "ONLY on the verified evidence\n"
    "- confidence: high | medium | low\n"
    "- rationale: brief explanation citing specific verified facts\n\n"
    "Hard rules:\n"
    "1. Never invent facts. If the evidence is sparse, return "
    "`unsupported` + low confidence.\n"
    "2. The upstream pipeline's claimed score is NOT evidence — only the "
    "verified-evidence list below is.\n"
    "3. A field's label is `partially_grounded` when SOME verified facts "
    "support the score but key supporting facts are missing or weak."
)


def subjective_system_prompt() -> str:
    """The system prompt used by every subjective LLM call. Exposed so
    tests can assert its content and so calibration runs can re-render
    historical prompts deterministically.
    """
    return _SUBJECTIVE_SYSTEM_PROMPT


def build_subjective_prompt(
    *,
    field_name: str,
    entity_type: EntityType,
    entity_name: str,
    claimed_score: str | None,
    claimed_rationale: str | None,
    topic_area: str | None,
    objective_results: Iterable[ObjectiveFieldResult],
    include_unverified: bool = False,
) -> str:
    """Render the user prompt for `verify_subjective_field`.

    Structure (each section optional):
        Entity: <type> <name>
        Field: <field_name>
        Topic area: <topic_area>
        Claimed score: <claimed_score>
        Claimed rationale: <claimed_rationale>
        Verified evidence:
        - field_name: claim=X verified=Y [LABEL/confidence] src=...
        ...
    """
    parts: list[str] = [
        f"Entity: {entity_type.value} '{entity_name}'",
        f"Field: {field_name}",
    ]
    if topic_area:
        parts.append(f"Topic area (relevance target): {topic_area}")
    if claimed_score is not None:
        parts.append(f"Claimed score: {claimed_score}")
    if claimed_rationale:
        # Keep it compact — long rationales bloat token usage and the judge
        # only needs the gist.
        snippet = claimed_rationale.strip().replace("\n", " ")
        if len(snippet) > 500:
            snippet = snippet[:500] + "..."
        parts.append(f"Claimed rationale: {snippet}")
    parts.append("\nVerified evidence:")
    parts.append(
        summarize_objective_evidence(
            objective_results, include_unverified=include_unverified
        )
    )
    parts.append(
        "\nAssess groundedness using only the verified evidence above. "
        "Do not invent or extrapolate."
    )
    return "\n".join(parts)
