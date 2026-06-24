"""Structured logging setup. Writes a human-readable rotating log AND a
machine-readable JSON-line log per run so they're both available without
re-running."""

from .logging_setup import (
    JsonLineFormatter,
    LogPaths,
    setup_logging,
)

__all__ = ["JsonLineFormatter", "LogPaths", "setup_logging"]
