"""Email body templates.

Every formatter returns `(subject, text_body, html_body)`. Plain text is
the source of truth; HTML mirrors it for clients that render it. Long
strings are clipped so we don't email a 30 MB traceback.
"""

from __future__ import annotations

import html
from datetime import UTC, datetime
from typing import Any, Iterable, Mapping

_MAX_TRACEBACK_CHARS = 8000
_SUBJECT_PREFIX = "[Evaluator]"


def _esc(s: Any) -> str:
    return html.escape(str(s)) if s is not None else ""


def _clip(s: str, max_chars: int = _MAX_TRACEBACK_CHARS) -> str:
    if s is None:
        return ""
    s = str(s)
    if len(s) <= max_chars:
        return s
    return s[:max_chars] + f"\n... (clipped, {len(s) - max_chars} more chars)"


def _ts() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


# --- pytest failures ------------------------------------------------------


def format_pytest_failure_email(
    failures: list[Mapping[str, Any]],
    exitstatus: int,
) -> tuple[str, str, str]:
    n = len(failures)
    word = "failure" if n == 1 else "failures"
    subject = f"{_SUBJECT_PREFIX} pytest FAIL — {n} {word} (exit {exitstatus})"

    text_lines = [
        f"pytest session ended with {n} {word}.",
        f"Exit status: {exitstatus}",
        f"Reported at: {_ts()}",
        "",
    ]
    for f in failures:
        text_lines.append("=" * 72)
        text_lines.append(f"FAIL: {f.get('nodeid', '<?>')}")
        text_lines.append(
            f"  phase={f.get('when', '?')}  duration={f.get('duration', 0.0):.2f}s"
        )
        text_lines.append("")
        text_lines.append(_clip(f.get("longrepr", "")))
        text_lines.append("")

    rows: list[str] = []
    for f in failures:
        rows.append(
            "<details style='margin-bottom:12px'>"
            f"<summary><b>{_esc(f.get('nodeid', '<?>'))}</b> "
            f"<span style='color:#888'>"
            f"({_esc(f.get('when', '?'))}, {float(f.get('duration', 0.0)):.2f}s)"
            f"</span></summary>"
            f"<pre style='background:#f5f5f5;padding:8px;overflow:auto;"
            f"font-size:12px'>{_esc(_clip(f.get('longrepr', '')))}</pre>"
            "</details>"
        )
    html_body = (
        f"<h2 style='color:#c00'>pytest: {n} {word}</h2>"
        f"<p>Exit status: <code>{exitstatus}</code> &middot; {_esc(_ts())}</p>"
        f"<hr>"
        + "".join(rows)
    )
    return subject, "\n".join(text_lines), html_body


# --- KeyboardInterrupt ----------------------------------------------------


def format_keyboard_interrupt_email(
    traceback_str: str,
    *,
    context: str | None = None,
) -> tuple[str, str, str]:
    subject = f"{_SUBJECT_PREFIX} KeyboardInterrupt"
    if context:
        subject += f" in {context}"

    text = (
        f"Execution was interrupted by the user.\n"
        f"Reported at: {_ts()}\n"
        f"Context: {context or '<unspecified>'}\n\n"
        f"Traceback:\n{_clip(traceback_str)}\n"
    )
    html_body = (
        f"<h2 style='color:#a60'>KeyboardInterrupt</h2>"
        f"<p>Context: <code>{_esc(context or '<unspecified>')}</code> "
        f"&middot; {_esc(_ts())}</p>"
        f"<pre style='background:#f5f5f5;padding:8px;overflow:auto;"
        f"font-size:12px'>{_esc(_clip(traceback_str))}</pre>"
    )
    return subject, text, html_body


# --- generic uncaught exception ------------------------------------------


def format_exception_email(
    *,
    context: str,
    exc: BaseException,
    traceback_str: str,
) -> tuple[str, str, str]:
    name = type(exc).__name__
    short_msg = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
    subject = f"{_SUBJECT_PREFIX} {name}"
    if short_msg:
        subject += f": {short_msg[:80]}"

    text = (
        f"Uncaught exception in evaluator.\n"
        f"Reported at: {_ts()}\n"
        f"Context: {context}\n"
        f"Type: {name}\n"
        f"Message: {exc}\n\n"
        f"Traceback:\n{_clip(traceback_str)}\n"
    )
    html_body = (
        f"<h2 style='color:#c00'>{_esc(name)}</h2>"
        f"<p>Context: <code>{_esc(context)}</code> &middot; {_esc(_ts())}</p>"
        f"<p><b>Message:</b> {_esc(short_msg)}</p>"
        f"<pre style='background:#f5f5f5;padding:8px;overflow:auto;"
        f"font-size:12px'>{_esc(_clip(traceback_str))}</pre>"
    )
    return subject, text, html_body


# --- run-summary on successful completion --------------------------------


def format_run_summary_email(
    summary: Any,
    *,
    run_id: str | None = None,
    log_path: str | None = None,
) -> tuple[str, str, str]:
    """`summary` is a `RunSummary` (or any object with the same attribute
    shape — duck-typed so this stays importable in places that can't pull
    the full output module)."""
    total = getattr(summary, "total_entities", 0)
    auto = getattr(summary, "auto_approved_total", 0)
    routed = getattr(summary, "routed_to_human_total", 0)
    mismatches = list(getattr(summary, "completeness_mismatches", ()) or ())
    per_entity = list(getattr(summary, "per_entity", ()) or ())

    subject = (
        f"{_SUBJECT_PREFIX} Run complete — {total} entities, "
        f"{routed} routed, {len(mismatches)} flagged"
    )

    text_lines = [
        f"Run summary  ({_ts()})",
        "-" * 32,
        f"Run id:                  {run_id or '<none>'}",
        f"Entities total:          {total}",
        f"Auto-approved (fields):  {auto}",
        f"Routed to human:         {routed}",
        f"Completeness mismatches: {len(mismatches)}",
    ]
    if per_entity:
        text_lines.append("")
        text_lines.append("Per entity (⚠ = completeness mismatch):")
        for e in per_entity:
            flag = "⚠" if getattr(e, "completeness_mismatch", False) else " "
            comp = getattr(e, "computed_completeness", None)
            claim = getattr(e, "claimed_completeness", None)
            comp_s = f"{comp:.2f}" if isinstance(comp, (int, float)) else "—"
            claim_s = f"{claim:.2f}" if isinstance(claim, (int, float)) else "—"
            text_lines.append(
                f"  {flag} {getattr(e, 'name', '?'):<32s} "
                f"{getattr(e, 'entity_type', '?'):<10s} "
                f"auto={getattr(e, 'auto_approved', 0):<3d} "
                f"routed={getattr(e, 'routed_to_human', 0):<3d} "
                f"computed={comp_s} claimed={claim_s}"
            )
    if log_path:
        text_lines.append("")
        text_lines.append(f"Log: {log_path}")

    rows_html: list[str] = []
    for e in per_entity:
        flag = "⚠" if getattr(e, "completeness_mismatch", False) else ""
        rows_html.append(
            "<tr>"
            f"<td>{_esc(getattr(e, 'name', ''))}</td>"
            f"<td>{_esc(getattr(e, 'entity_type', ''))}</td>"
            f"<td style='text-align:right'>{getattr(e, 'auto_approved', 0)}</td>"
            f"<td style='text-align:right'>{getattr(e, 'routed_to_human', 0)}</td>"
            f"<td style='text-align:right'>{getattr(e, 'computed_completeness', None)}</td>"
            f"<td style='text-align:right'>{getattr(e, 'claimed_completeness', None)}</td>"
            f"<td style='text-align:center'>{flag}</td>"
            "</tr>"
        )
    table_html = (
        "<table border='1' cellpadding='4' cellspacing='0' "
        "style='border-collapse:collapse;font-size:13px'>"
        "<tr style='background:#eee'>"
        "<th>Entity</th><th>Type</th><th>Auto</th><th>Routed</th>"
        "<th>Computed</th><th>Claimed</th><th>⚠</th>"
        "</tr>" + "".join(rows_html) + "</table>"
    ) if per_entity else "<p><i>(no per-entity rows)</i></p>"

    html_body = (
        f"<h2>Run summary</h2>"
        f"<p>{_esc(_ts())} &middot; run_id <code>{_esc(run_id or '<none>')}</code></p>"
        f"<ul>"
        f"<li>Entities: <b>{total}</b></li>"
        f"<li>Auto-approved: <b>{auto}</b></li>"
        f"<li>Routed to human: <b>{routed}</b></li>"
        f"<li>Completeness mismatches: <b>{len(mismatches)}</b></li>"
        f"</ul>"
        f"{table_html}"
    )
    if log_path:
        html_body += f"<p>Log file: <code>{_esc(log_path)}</code></p>"

    return subject, "\n".join(text_lines), html_body
