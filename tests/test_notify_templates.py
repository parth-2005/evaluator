from __future__ import annotations

from dataclasses import dataclass

from evaluator.notify import (
    format_exception_email,
    format_keyboard_interrupt_email,
    format_pytest_failure_email,
    format_run_summary_email,
)


def test_pytest_failure_subject_singular_and_plural() -> None:
    subj1, _, _ = format_pytest_failure_email(
        [{"nodeid": "t::a", "when": "call", "duration": 0.1, "longrepr": "x"}], 1
    )
    assert "1 failure" in subj1
    subj2, _, _ = format_pytest_failure_email(
        [
            {"nodeid": "t::a", "when": "call", "duration": 0.1, "longrepr": "x"},
            {"nodeid": "t::b", "when": "call", "duration": 0.2, "longrepr": "y"},
        ],
        1,
    )
    assert "2 failures" in subj2


def test_pytest_failure_body_includes_each_nodeid_and_traceback() -> None:
    failures = [
        {
            "nodeid": "tests/test_foo.py::test_a",
            "when": "call",
            "duration": 0.05,
            "longrepr": "AssertionError: alpha != beta",
        },
        {
            "nodeid": "tests/test_foo.py::test_b",
            "when": "setup",
            "duration": 0.0,
            "longrepr": "ImportError: nope",
        },
    ]
    subj, text, html_ = format_pytest_failure_email(failures, 1)
    assert "[Evaluator]" in subj
    for nid in ("test_a", "test_b"):
        assert nid in text
        assert nid in html_
    assert "AssertionError" in text
    assert "ImportError" in text
    # HTML escaping at work
    assert "&lt;" not in html_  # no spurious encoding; we only escape what we should


def test_pytest_failure_traceback_clipped_at_max() -> None:
    huge = "x" * 20000
    _, text, _ = format_pytest_failure_email(
        [{"nodeid": "n", "when": "call", "duration": 0.0, "longrepr": huge}], 1
    )
    assert "(clipped" in text


def test_keyboard_interrupt_subject_and_body() -> None:
    subj, text, html_ = format_keyboard_interrupt_email(
        "Traceback (most recent call last):\n  ...\nKeyboardInterrupt",
        context="pytest session",
    )
    assert "KeyboardInterrupt" in subj
    assert "pytest session" in subj
    assert "pytest session" in text
    assert "KeyboardInterrupt" in html_


def test_exception_email_includes_type_and_message() -> None:
    exc = RuntimeError("network blew up")
    subj, text, html_ = format_exception_email(
        context="objective engine", exc=exc, traceback_str="Traceback:\n  RuntimeError"
    )
    assert "RuntimeError" in subj
    assert "network blew up" in subj
    assert "objective engine" in text
    assert "RuntimeError" in html_


def test_exception_email_handles_empty_message() -> None:
    exc = RuntimeError("")
    subj, _, _ = format_exception_email(context="x", exc=exc, traceback_str="t")
    # No trailing ": " when message is empty
    assert subj.rstrip(":").strip() == subj.strip()


@dataclass
class _EntitySummary:
    name: str
    entity_type: str = "researcher"
    auto_approved: int = 0
    routed_to_human: int = 0
    objective_total: int = 0
    subjective_total: int = 0
    computed_completeness: float | None = None
    claimed_completeness: float | None = None
    completeness_mismatch: bool = False


@dataclass
class _RunSummary:
    total_entities: int
    auto_approved_total: int
    routed_to_human_total: int
    completeness_mismatches: tuple
    per_entity: tuple


def test_run_summary_email_renders_table_and_flags() -> None:
    rs = _RunSummary(
        total_entities=2,
        auto_approved_total=10,
        routed_to_human_total=15,
        completeness_mismatches=("Yang Li",),
        per_entity=(
            _EntitySummary(
                name="Yang Li",
                completeness_mismatch=True,
                computed_completeness=0.74,
                claimed_completeness=0.89,
                auto_approved=5,
                routed_to_human=10,
            ),
            _EntitySummary(
                name="Braatz",
                computed_completeness=0.94,
                claimed_completeness=0.92,
                auto_approved=5,
                routed_to_human=5,
            ),
        ),
    )
    subj, text, html_ = format_run_summary_email(rs, run_id="abc12345", log_path="logs/x.log")
    assert "Run complete" in subj
    assert "2 entities" in subj
    assert "15 routed" in subj
    # Every entity must appear in the plaintext body, with the flagged one
    # clearly marked. (Flagged-only is too easy to miss in a quick scan,
    # and the email exists to give a useful debrief.)
    assert "Yang Li" in text
    assert "Braatz" in text
    assert "logs/x.log" in text
    # HTML rendered table — every entity shows up.
    assert "<table" in html_
    assert "Yang Li" in html_
    assert "Braatz" in html_
    assert "⚠" in html_  # mismatch flag


def test_run_summary_email_works_with_minimal_object() -> None:
    """The formatter is duck-typed so partial summaries don't blow up."""

    class _Minimal:
        total_entities = 0
        auto_approved_total = 0
        routed_to_human_total = 0
        completeness_mismatches = ()
        per_entity = ()

    subj, text, html_ = format_run_summary_email(_Minimal())
    assert "Run complete" in subj
    assert "no per-entity rows" in html_
