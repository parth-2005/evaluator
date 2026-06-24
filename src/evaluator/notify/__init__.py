"""SMTP notifier + email templates + a runtime `reporting_context`.

Three usage patterns:

  1. **Runtime entry points** wrap their body in `reporting_context(...)`.
     Uncaught exceptions and `KeyboardInterrupt` get logged + emailed,
     normal completion optionally emails the run summary.
  2. **Pytest** picks up failures via `tests/conftest.py`'s hooks (no
     decoration needed; hooks fire automatically).
  3. **Ad-hoc**: build an `SmtpNotifier` and call `email_*` helpers
     directly when you want to send a one-off message.

The notifier is disabled when `EVAL_SMTP_HOST` or `EVAL_SMTP_TO` is unset —
events are still logged, just not emailed. Tests use `dry_run=True` so they
never touch the network.
"""

from .runtime import reporting_context
from .smtp_notifier import SmtpConfig, SmtpNotifier
from .templates import (
    format_exception_email,
    format_keyboard_interrupt_email,
    format_pytest_failure_email,
    format_run_summary_email,
)

__all__ = [
    "SmtpConfig",
    "SmtpNotifier",
    "format_exception_email",
    "format_keyboard_interrupt_email",
    "format_pytest_failure_email",
    "format_run_summary_email",
    "reporting_context",
]
