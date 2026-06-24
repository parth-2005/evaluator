"""Configure logging for a single run.

Writes both:
  - `evaluator-YYYYMMDD-HHMMSS[-runid].log` — human-readable, rotating
  - `evaluator-YYYYMMDD-HHMMSS[-runid].jsonl` — one JSON object per record,
    for grep / jq / future analytics

Both rotate at 10 MB with 5 backups so a runaway run can't fill the disk.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

# Standard `LogRecord` attributes we always strip from the JSON payload —
# anything else ends up under its own key.
_STD_RECORD_ATTRS = frozenset(
    [
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "getMessage",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    ]
)


class JsonLineFormatter(logging.Formatter):
    """Emits one JSON object per log record. Custom keyword args passed
    via `logger.info(..., extra={"k": v})` are preserved at the top level."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: D401
        payload: dict = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        for key, value in record.__dict__.items():
            if key in _STD_RECORD_ATTRS or key in payload:
                continue
            try:
                json.dumps(value)
                payload[key] = value
            except (TypeError, ValueError):
                payload[key] = repr(value)
        return json.dumps(payload, ensure_ascii=False)


@dataclass(frozen=True)
class LogPaths:
    text_log: Path
    json_log: Path


def setup_logging(
    *,
    log_dir: str | Path = "logs",
    level: str | int = "INFO",
    run_id: str | None = None,
    console: bool = True,
) -> LogPaths:
    """Wipe the root handlers and install ours. Returns the paths so
    callers (and `reporting_context`) can reference them.

    Safe to call multiple times — handlers are replaced, not appended.
    """
    log_dir_p = Path(log_dir)
    log_dir_p.mkdir(parents=True, exist_ok=True)

    stem = "evaluator-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    if run_id:
        stem += "-" + run_id[:8]
    text_path = log_dir_p / f"{stem}.log"
    json_path = log_dir_p / f"{stem}.jsonl"

    root = logging.getLogger()
    root.setLevel(level)
    # Idempotent: drop any previous handlers we (or some other caller) added.
    for h in list(root.handlers):
        root.removeHandler(h)
        try:
            h.close()
        except Exception:  # pragma: no cover — defensive close
            pass

    text_h = logging.handlers.RotatingFileHandler(
        text_path, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    text_h.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    root.addHandler(text_h)

    json_h = logging.handlers.RotatingFileHandler(
        json_path, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    json_h.setFormatter(JsonLineFormatter())
    root.addHandler(json_h)

    if console:
        c_h = logging.StreamHandler()
        c_h.setFormatter(logging.Formatter("%(levelname)-8s %(message)s"))
        root.addHandler(c_h)

    return LogPaths(text_log=text_path, json_log=json_path)
