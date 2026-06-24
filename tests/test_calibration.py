from __future__ import annotations

from evaluator.feedback import compute_agreement, compute_ece


def test_agreement_perfect() -> None:
    pairs = [("TRUE", "high", "TRUE")] * 10
    a = compute_agreement(pairs)
    assert a.n == 10
    assert a.accuracy == 1.0
    assert len(a.per_label) == 1
    rec = a.per_label[0]
    assert rec.label == "TRUE"
    assert rec.precision == 1.0
    assert rec.recall == 1.0
    assert rec.f1 == 1.0
    assert rec.support == 10


def test_agreement_mixed_precision_recall() -> None:
    # 3 actual TRUE, 2 actual FALSE; model predicts 4 TRUE (1 false-positive).
    pairs = [
        ("TRUE", "high", "TRUE"),
        ("TRUE", "high", "TRUE"),
        ("TRUE", "high", "TRUE"),
        ("TRUE", "high", "FALSE"),
        ("FALSE", "low", "FALSE"),
    ]
    a = compute_agreement(pairs)
    assert a.n == 5
    assert a.accuracy == 4 / 5
    by_label = {x.label: x for x in a.per_label}
    # TRUE: tp=3, fp=1 -> precision 0.75; fn=0 -> recall 1.0
    assert abs(by_label["TRUE"].precision - 0.75) < 1e-9
    assert by_label["TRUE"].recall == 1.0
    # FALSE: tp=1, fp=0 -> precision 1.0; fn=1 -> recall 0.5
    assert by_label["FALSE"].precision == 1.0
    assert by_label["FALSE"].recall == 0.5


def test_agreement_empty() -> None:
    a = compute_agreement([])
    assert a.n == 0
    assert a.accuracy == 0.0
    assert a.per_label == ()


def test_ece_perfect_high_confidence() -> None:
    # All HIGH (0.9), all correct -> |0.9 - 1.0| * 1.0 = 0.1
    pairs = [("TRUE", "high", "TRUE")] * 10
    c = compute_ece(pairs)
    assert abs(c.ece - 0.1) < 1e-9
    assert len(c.bins) == 1
    assert c.bins[0].observed_accuracy == 1.0


def test_ece_well_calibrated_low_confidence_wrong() -> None:
    # LOW (0.3), all wrong -> |0.3 - 0.0| * 1.0 = 0.3
    pairs = [("TRUE", "low", "FALSE")] * 10
    c = compute_ece(pairs)
    assert abs(c.ece - 0.3) < 1e-9


def test_ece_weighted_across_bins() -> None:
    # 5 high correct (0.9 vs 1.0 = 0.1), 5 low wrong (0.3 vs 0.0 = 0.3)
    # weighted: 0.5*0.1 + 0.5*0.3 = 0.2
    pairs = [("TRUE", "high", "TRUE")] * 5 + [("TRUE", "low", "FALSE")] * 5
    c = compute_ece(pairs)
    assert abs(c.ece - 0.2) < 1e-9
    assert len(c.bins) == 2


def test_ece_empty() -> None:
    c = compute_ece([])
    assert c.ece == 0.0
    assert c.bins == ()
