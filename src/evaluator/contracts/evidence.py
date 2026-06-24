from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class Evidence(BaseModel):
    """Provenance attached to an objective verification (SPEC §12).

    Required on every objective verification. Fields:
      - source_name        e.g. "openalex", "crossref", "patentsview"
      - source_url         the canonical URL we fetched
      - fetched_at         when the fetch happened (timestamps are mandatory
                           on numeric values — sources drift)
      - supporting_value   the value we read out of the source
      - supporting_snippet short quote that justifies the value
      - tolerance_band     e.g. "±20%" or "order_of_magnitude"
    """

    model_config = ConfigDict(extra="forbid")

    source_name: str
    source_url: str | None = None
    fetched_at: datetime
    supporting_value: Any | None = None
    supporting_snippet: str | None = None
    tolerance_band: str | None = None
