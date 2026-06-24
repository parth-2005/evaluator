"""Calibration metrics for the feedback loop (SPEC §11).

The calibration job (run as a Temporal Schedule in production — SPEC §9.2)
reads pairs of `(predicted_label, predicted_confidence, human_label)` per
(entity_type, field_kind) cell and computes:

  - per-label precision / recall / f1 (`AgreementReport`)
  - Expected Calibration Error: |confidence - accuracy| weighted by bin
    occupancy (`CalibrationReport`)
  - a reliability curve (per confidence bin: predicted vs observed accuracy)

ECE — not raw accuracy — gates whether a cell's threshold may be lowered
(SPEC §11 — "Calibration (ECE), not just accuracy, gates any threshold drop").
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .thresholds import CONFIDENCE_NUMERIC


# --------------------------------------------------------------------------- #
# Agreement (precision / recall / F1 per label)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class LabelAgreement:
    label: str
    precision: float
    recall: float
    f1: float
    support: int  # number of human-labeled examples with this human label


@dataclass(frozen=True)
class AgreementReport:
    n: int
    accuracy: float
    per_label: tuple[LabelAgreement, ...]


def compute_agreement(
    pairs: list[tuple[str, str, str]],
) -> AgreementReport:
    """Pairs are `(predicted_label, predicted_confidence, human_label)`.

    Empty input -> all-zero report. Per-label `support` is the number of
    *human-labeled* examples with that label, so precision/recall mean the
    usual thing.
    """
    n = len(pairs)
    if n == 0:
        return AgreementReport(n=0, accuracy=0.0, per_label=())

    correct = sum(1 for p, _c, h in pairs if p == h)
    accuracy = correct / n

    tp: Counter[str] = Counter()
    fp: Counter[str] = Counter()
    fn: Counter[str] = Counter()
    support: Counter[str] = Counter()
    for p, _c, h in pairs:
        support[h] += 1
        if p == h:
            tp[h] += 1
        else:
            fp[p] += 1
            fn[h] += 1

    labels = sorted(set(support) | set(tp) | set(fp))
    per_label: list[LabelAgreement] = []
    for lab in labels:
        denom_p = tp[lab] + fp[lab]
        denom_r = tp[lab] + fn[lab]
        precision = (tp[lab] / denom_p) if denom_p else 0.0
        recall = (tp[lab] / denom_r) if denom_r else 0.0
        f1 = (
            (2 * precision * recall / (precision + recall))
            if (precision + recall) > 0
            else 0.0
        )
        per_label.append(
            LabelAgreement(
                label=lab,
                precision=precision,
                recall=recall,
                f1=f1,
                support=support[lab],
            )
        )
    return AgreementReport(n=n, accuracy=accuracy, per_label=tuple(per_label))


# --------------------------------------------------------------------------- #
# Expected Calibration Error
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class CalibrationBin:
    confidence_label: str
    confidence_numeric: float
    n: int
    observed_accuracy: float


@dataclass(frozen=True)
class CalibrationReport:
    n: int
    ece: float
    bins: tuple[CalibrationBin, ...]


def compute_ece(
    pairs: list[tuple[str, str, str]],
) -> CalibrationReport:
    """Expected Calibration Error using the model's confidence label as the bin.

    For each confidence band (`low` / `medium` / `high`), we compute the
    average predicted confidence (a fixed scalar — 0.3 / 0.6 / 0.9) and the
    observed agreement rate. ECE = sum_b (|conf - acc| * n_b / n_total).
    """
    n_total = len(pairs)
    if n_total == 0:
        return CalibrationReport(n=0, ece=0.0, bins=())

    grouped: dict[str, list[bool]] = defaultdict(list)
    for predicted, conf, human in pairs:
        grouped[conf].append(predicted == human)

    bins: list[CalibrationBin] = []
    ece = 0.0
    for conf_label, hits in grouped.items():
        n_b = len(hits)
        acc_b = sum(hits) / n_b
        conf_b = CONFIDENCE_NUMERIC.get(conf_label, 0.0)
        ece += (n_b / n_total) * abs(conf_b - acc_b)
        bins.append(
            CalibrationBin(
                confidence_label=conf_label,
                confidence_numeric=conf_b,
                n=n_b,
                observed_accuracy=acc_b,
            )
        )
    bins.sort(key=lambda b: b.confidence_numeric)
    return CalibrationReport(n=n_total, ece=ece, bins=tuple(bins))
