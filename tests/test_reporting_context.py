from __future__ import annotations

import pytest

from evaluator.notify import SmtpConfig, SmtpNotifier, reporting_context


def _notifier() -> SmtpNotifier:
    return SmtpNotifier(
        config=SmtpConfig(
            host="h",
            port=587,
            user=None,
            password=None,
            from_addr="e@v",
            to_addrs=("a@b",),
            use_tls=False,
        ),
        dry_run=True,
    )


def test_normal_exit_no_email_unless_opted_in() -> None:
    n = _notifier()
    with reporting_context(n, context_name="job"):
        pass
    assert n.sent == []  # success path is opt-in


def test_normal_exit_emails_summary_when_opted_in() -> None:
    n = _notifier()

    class _Summary:
        total_entities = 1
        auto_approved_total = 0
        routed_to_human_total = 1
        completeness_mismatches = ()
        per_entity = ()

    with reporting_context(
        n,
        context_name="job",
        notify_on_success=True,
        summary_provider=lambda: _Summary(),
        run_id="r1",
        log_path="logs/x.log",
    ):
        pass
    assert len(n.sent) == 1
    assert "Run complete" in n.sent[0]["subject"]
    assert "r1" in n.sent[0]["text"]


def test_uncaught_exception_emails_and_reraises() -> None:
    n = _notifier()
    with pytest.raises(RuntimeError):
        with reporting_context(n, context_name="engine"):
            raise RuntimeError("disk on fire")
    assert len(n.sent) == 1
    assert "RuntimeError" in n.sent[0]["subject"]
    assert "disk on fire" in n.sent[0]["subject"]
    assert "engine" in n.sent[0]["text"]


def test_keyboard_interrupt_emails_and_reraises() -> None:
    n = _notifier()
    with pytest.raises(KeyboardInterrupt):
        with reporting_context(n, context_name="cli"):
            raise KeyboardInterrupt()
    assert len(n.sent) == 1
    assert "KeyboardInterrupt" in n.sent[0]["subject"]
    assert "cli" in n.sent[0]["subject"]


def test_no_notifier_still_runs_block_and_propagates_exceptions() -> None:
    with pytest.raises(ValueError):
        with reporting_context(None, context_name="x"):
            raise ValueError("nope")
    # success path with no notifier: no error
    with reporting_context(None, context_name="x"):
        pass


def test_notifier_failure_during_reporting_does_not_mask_original() -> None:
    class _Broken(SmtpNotifier):
        def send(self, *args, **kwargs):
            raise RuntimeError("smtp explosion")

    bn = _Broken(config=SmtpConfig("h", 25, None, None, "f@v", ("a@b",), False))
    with pytest.raises(ValueError):
        with reporting_context(bn, context_name="x"):
            raise ValueError("original error")


def test_summary_provider_failure_swallowed_on_success() -> None:
    n = _notifier()

    def boom():
        raise RuntimeError("summary build broken")

    # Block runs successfully; summary provider blows up; we don't propagate.
    with reporting_context(
        n, notify_on_success=True, summary_provider=boom
    ):
        pass
    # No email sent since summary build failed.
    assert n.sent == []
