from __future__ import annotations

from enum import StrEnum


class FormatLabel(StrEnum):
    VALID = "valid"
    INVALID = "invalid"


class AccuracyLabel(StrEnum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    PARTIAL = "partial"
    UNVERIFIED = "UNVERIFIED"


class MatchLabel(StrEnum):
    MATCH = "match"
    NO_MATCH = "no_match"
    AMBIGUOUS = "ambiguous"


class ConfidenceLabel(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ScoreLabel(StrEnum):
    LOW = "LOW"
    MEDIUM_LOW = "MEDIUM-LOW"
    MEDIUM = "MEDIUM"
    MEDIUM_HIGH = "MEDIUM-HIGH"
    HIGH = "HIGH"


class GroundednessLabel(StrEnum):
    WELL_GROUNDED = "well_grounded"
    PARTIALLY_GROUNDED = "partially_grounded"
    UNSUPPORTED = "unsupported"


class EscalationAction(StrEnum):
    AUTO_APPROVE = "auto_approve"
    ROUTE_TO_HUMAN = "route_to_human"


class EntityType(StrEnum):
    RESEARCHER = "researcher"
    STARTUP = "startup"


class Tolerance(StrEnum):
    EXACT = "exact"
    NUMERIC_PCT = "numeric_pct"
    ORDER_OF_MAGNITUDE = "order_of_magnitude"
    FUZZY_TEXT = "fuzzy_text"


class FieldApproach(StrEnum):
    """Researcher-template `approach` column. Drives objectivity derivation
    when the template lacks an explicit Obj/Subj column (SPEC §4.2).
    """

    LLM = "LLM"
    SCRAPE = "Scrape"
    SCRAPE_LLM = "Scrape+LLM"
