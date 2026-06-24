"""Escalation, feedback store, and calibration (SPEC §11).

Every prediction + every human correction lands in this store; calibration
metrics (ECE + per-label agreement) read off it; thresholds gate
auto-approval per (entity_type, field_type).

SQLAlchemy ORM lets the same code drive a sqlite test DB or a production
Postgres DSN (set via `EVAL_POSTGRES_DSN`).
"""

from .calibration import (
    AgreementReport,
    CalibrationReport,
    compute_agreement,
    compute_ece,
)
from .escalation import decide_escalation
from .gold import seed_gold_set_from_xlsx
from .models import (
    Base,
    CalibrationSnapshot,
    FieldResultRow,
    HumanLabelRow,
    IntermediateLog,
    VerificationRunRow,
)
from .store import FeedbackStore
from .thresholds import (
    DEFAULT_THRESHOLDS,
    FieldKind,
    ThresholdTable,
)

__all__ = [
    "AgreementReport",
    "Base",
    "CalibrationReport",
    "CalibrationSnapshot",
    "DEFAULT_THRESHOLDS",
    "FeedbackStore",
    "FieldKind",
    "FieldResultRow",
    "HumanLabelRow",
    "IntermediateLog",
    "ThresholdTable",
    "VerificationRunRow",
    "compute_agreement",
    "compute_ece",
    "decide_escalation",
    "seed_gold_set_from_xlsx",
]
