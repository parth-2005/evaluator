"""Output writers (SPEC §13).

Three writers:
  - `render_entity_report`  — per-entity JSON, every field's labels,
    confidence, verified value, tolerance, provenance.
  - `fill_template_xlsx`    — writes labelled results into a copy of the
    matching Expert/Startup template's review columns
    (`model value`, `accuracy determination`, `confidence`, `source*`).
  - `render_run_summary`    — aggregate stats: computed vs claimed
    completeness, auto vs routed counts, flagged mismatches.
"""

from .json_report import EntityReport, render_entity_report
from .summary import RunSummary, render_run_summary
from .xlsx_writer import fill_template_xlsx

__all__ = [
    "EntityReport",
    "RunSummary",
    "fill_template_xlsx",
    "render_entity_report",
    "render_run_summary",
]
