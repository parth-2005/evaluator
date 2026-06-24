from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel


class LLMTier(StrEnum):
    """Three tiers, mapped per SPEC §9.1.

    - SMALL — format / match / accuracy labelling, extraction (gpt-oss-20b)
    - MID   — subjective groundedness judge (gpt-oss-120b or nemotron)
    - LARGE — disambiguation, fabricated-evidence checks, long-context (Gemini)
    """

    SMALL = "small"
    MID = "mid"
    LARGE = "large"


T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class LLMCallResult(Generic[T]):
    """One constrained-decoding call's result + bookkeeping.

    The feedback store (Phase 8) records `raw_text`, `model`, and token usage
    alongside the parsed label; carrying them on the result keeps callers
    from re-fetching that metadata.
    """

    parsed: T
    raw_text: str
    model: str
    tier: LLMTier
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


@runtime_checkable
class LLMClient(Protocol):
    """All label-producing calls go through this Protocol.

    `schema` is required — constrained decoding is mandatory (SPEC §9.1). No
    free-form completion API is exposed by design; sneaking in a "raw" call
    would re-open the door to hallucinated labels.
    """

    tier: LLMTier
    model: str

    def label(
        self,
        *,
        schema: type[T],
        system: str,
        user: str,
        temperature: float = 0.0,
    ) -> LLMCallResult[T]: ...
