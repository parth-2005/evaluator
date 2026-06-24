"""Runtime `reporting_context` — wrap an entry point's body to catch +
log + email on KeyboardInterrupt and uncaught exceptions, and optionally
email a run summary on normal completion."""

from __future__ import annotations

import logging
import traceback
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from .smtp_notifier import SmtpNotifier
from .templates import (
    format_exception_email,
    format_keyboard_interrupt_email,
    format_run_summary_email,
)

log = logging.getLogger(__name__)


@contextmanager
def reporting_context(
    notifier: SmtpNotifier | None,
    *,
    context_name: str = "evaluator",
    log_path: str | None = None,
    summary_provider: Callable[[], Any] | None = None,
    notify_on_success: bool = False,
    run_id: str | None = None,
) -> Iterator[None]:
    """Wrap an evaluator entry point.

    - Logs entry / exit at INFO.
    - On `KeyboardInterrupt`: log warning, email, re-raise (so the process
      still exits with the right status).
    - On any other uncaught exception: log via `log.exception`, email,
      re-raise.
    - On normal exit + `notify_on_success=True` + `summary_provider`:
      email the run summary.

    A `None` notifier disables all email behaviour; events are still
    logged. That's the right path for local dev runs without SMTP.
    """
    log.info("entered reporting_context: %s", context_name)
    try:
        yield
    except KeyboardInterrupt:
        tb = traceback.format_exc()
        log.warning("KeyboardInterrupt in %s", context_name)
        if notifier is not None:
            try:
                subject, text, html_body = format_keyboard_interrupt_email(
                    tb, context=context_name
                )
                notifier.send(subject, text, html_body)
            except Exception:
                log.exception("notifier failed while reporting KeyboardInterrupt")
        raise
    except BaseException as e:
        tb = traceback.format_exc()
        log.exception("uncaught exception in %s", context_name)
        if notifier is not None:
            try:
                subject, text, html_body = format_exception_email(
                    context=context_name, exc=e, traceback_str=tb
                )
                notifier.send(subject, text, html_body)
            except Exception:
                log.exception("notifier failed while reporting exception")
        raise
    else:
        log.info("exited reporting_context: %s", context_name)
        if notify_on_success and notifier is not None and summary_provider is not None:
            try:
                summary = summary_provider()
            except Exception:
                log.exception("summary_provider failed; not emailing success")
                return
            try:
                subject, text, html_body = format_run_summary_email(
                    summary, run_id=run_id, log_path=log_path
                )
                notifier.send(subject, text, html_body)
            except Exception:
                log.exception("notifier failed while emailing run summary")
