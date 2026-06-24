from __future__ import annotations

import json

from evaluator.contracts.labels import EntityType
from evaluator.contracts.results import CompletenessReport
from evaluator.output import render_entity_report, render_run_summary


def test_summary_aggregates_counts_and_completeness_mismatches() -> None:
    e1 = render_entity_report(
        entity_type=EntityType.RESEARCHER,
        name="A",
        completeness=CompletenessReport(
            required_total=50, required_filled=44, computed=0.88, claimed=1.0, mismatch=True
        ),
    )
    e2 = render_entity_report(
        entity_type=EntityType.RESEARCHER,
        name="B",
        completeness=CompletenessReport(
            required_total=50, required_filled=48, computed=0.96, claimed=0.94, mismatch=False
        ),
    )
    e3 = render_entity_report(
        entity_type=EntityType.STARTUP,
        name="C",
        completeness=None,
    )
    summary = render_run_summary([e1, e2, e3])
    assert summary.total_entities == 3
    assert summary.completeness_mismatches == ("A",)
    d = summary.to_dict()
    j = json.dumps(d)
    assert "A" in j
    assert "completeness_mismatches" in j
    # The per-entity summary preserves the claimed/computed pair
    per = {e["name"]: e for e in d["per_entity"]}
    assert per["A"]["computed_completeness"] == 0.88
    assert per["A"]["claimed_completeness"] == 1.0
    assert per["B"]["completeness_mismatch"] is False
    assert per["C"]["computed_completeness"] is None


def test_summary_empty_reports() -> None:
    s = render_run_summary([])
    assert s.total_entities == 0
    assert s.completeness_mismatches == ()
    assert s.per_entity == ()
