"""`FeedbackStore` — thin SQLAlchemy facade over the SPEC §11 tables.

Used by:
  - The Temporal workflow, to persist every objective/subjective result.
  - The human-review tooling, to attach `human_labels` to specific
    `field_results`.
  - The calibration job, to read prediction/label pairs grouped by
    (entity_type, field_kind).
  - Tests, with `dsn="sqlite:///:memory:"`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Iterable

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from ..contracts.results import ObjectiveFieldResult, SubjectiveFieldResult
from .models import (
    Base,
    CalibrationSnapshot,
    FieldResultRow,
    HumanLabelRow,
    IntermediateLog,
    VerificationRunRow,
)


class FeedbackStore:
    """Thin SQLAlchemy wrapper around the feedback tables.

    `dsn` defaults to in-memory sqlite (handy for tests). Pass a Postgres
    DSN (`postgresql+psycopg://...`) in production. The schema is plain
    SQL — no Postgres-only types are used.
    """

    def __init__(self, dsn: str = "sqlite:///:memory:") -> None:
        self.engine = create_engine(dsn, future=True)
        Base.metadata.create_all(self.engine)
        self._SessionLocal = sessionmaker(self.engine, expire_on_commit=False, future=True)

    def session(self) -> Session:
        return self._SessionLocal()

    # --- writes -------------------------------------------------------------

    def record_run(
        self,
        *,
        entity_type: str,
        entity_id: str | None = None,
        query_id: str | None = None,
        topic_area: str | None = None,
        run_id: str | None = None,
        created_at: datetime | None = None,
    ) -> str:
        rid = run_id or str(uuid.uuid4())
        with self.session() as s:
            s.add(
                VerificationRunRow(
                    run_id=rid,
                    entity_id=entity_id,
                    entity_type=entity_type,
                    query_id=query_id,
                    topic_area=topic_area,
                    created_at=created_at or datetime.now(UTC),
                )
            )
            s.commit()
        return rid

    def record_objective_result(
        self,
        *,
        run_id: str,
        entity_type: str,
        result: ObjectiveFieldResult,
    ) -> int:
        with self.session() as s:
            row = FieldResultRow(
                run_id=run_id,
                entity_type=entity_type,
                field_name=result.field_name,
                field_kind="objective",
                model_value=result.claimed_value,
                predicted_label=result.label.value,
                predicted_confidence=result.confidence.value,
                verified_value=result.verified_value,
                evidence_json=[e.model_dump(mode="json") for e in result.evidence],
                tolerance_used=result.tolerance_used.value,
                created_at=result.computed_at or datetime.now(UTC),
            )
            s.add(row)
            s.commit()
            return row.id

    def record_subjective_result(
        self,
        *,
        run_id: str,
        entity_type: str,
        result: SubjectiveFieldResult,
    ) -> int:
        with self.session() as s:
            row = FieldResultRow(
                run_id=run_id,
                entity_type=entity_type,
                field_name=result.field_name,
                field_kind="subjective",
                model_value=result.claimed_score,
                predicted_label=result.groundedness.value,
                predicted_confidence=result.confidence.value,
                verified_value=(
                    result.assessed_score.value if result.assessed_score else None
                ),
                evidence_json=[e.model_dump(mode="json") for e in result.evidence],
                tolerance_used=None,
                created_at=result.computed_at or datetime.now(UTC),
            )
            s.add(row)
            s.commit()
            return row.id

    def record_human_label(
        self,
        *,
        field_result_id: int,
        human_label: str,
        human_verified_value: Any | None = None,
        human_confidence: str | None = None,
        reviewer_id: str | None = None,
        sources: list[dict] | None = None,
        created_at: datetime | None = None,
    ) -> int:
        with self.session() as s:
            row = HumanLabelRow(
                field_result_id=field_result_id,
                human_label=human_label,
                human_verified_value=human_verified_value,
                human_confidence=human_confidence,
                reviewer_id=reviewer_id,
                sources_json=sources,
                created_at=created_at or datetime.now(UTC),
            )
            s.add(row)
            s.commit()
            return row.id

    def record_calibration_snapshot(
        self,
        *,
        entity_type: str,
        field_kind: str,
        ece: float | None,
        accuracy: float | None,
        n: int,
        threshold: float | None,
        created_at: datetime | None = None,
    ) -> int:
        with self.session() as s:
            row = CalibrationSnapshot(
                entity_type=entity_type,
                field_kind=field_kind,
                ece=ece,
                accuracy=accuracy,
                n=n,
                threshold=threshold,
                created_at=created_at or datetime.now(UTC),
            )
            s.add(row)
            s.commit()
            return row.id

    # --- reads --------------------------------------------------------------

    def pairs_for_calibration(
        self, *, entity_type: str, field_kind: str
    ) -> list[tuple[str, str, str]]:
        """Return `(predicted_label, predicted_confidence, human_label)` tuples
        for every field result that has at least one human label attached.
        Used by the calibration job (SPEC §11).
        """
        with self.session() as s:
            stmt = (
                select(
                    FieldResultRow.predicted_label,
                    FieldResultRow.predicted_confidence,
                    HumanLabelRow.human_label,
                )
                .join(HumanLabelRow, HumanLabelRow.field_result_id == FieldResultRow.id)
                .where(FieldResultRow.entity_type == entity_type)
                .where(FieldResultRow.field_kind == field_kind)
            )
            return [(p, c, h) for (p, c, h) in s.execute(stmt).all()]

    def list_field_results(
        self, run_id: str
    ) -> list[FieldResultRow]:
        with self.session() as s:
            stmt = select(FieldResultRow).where(FieldResultRow.run_id == run_id)
            return list(s.execute(stmt).scalars().all())

    # --- intermediate logs ---------------------------------------------------

    def record_intermediate(
        self,
        *,
        run_id: str,
        kind: str,
        payload: Any | None = None,
        entity_id: str | None = None,
        entity_name: str | None = None,
        name: str | None = None,
        created_at: datetime | None = None,
    ) -> int:
        """Persist an arbitrary intermediate-stage record.

        `kind` is the discriminator (`format_check`, `completeness`,
        `escalation`, `entity_error`, `run_summary`, ...). `name` is an
        optional sub-key — typically the rubric field name.

        Payload must be JSON-serializable; pydantic instances should be
        passed via `model_dump(mode="json")` by the caller.
        """
        with self.session() as s:
            row = IntermediateLog(
                run_id=run_id,
                entity_id=entity_id,
                entity_name=entity_name,
                kind=kind,
                name=name,
                payload=payload,
                created_at=created_at or datetime.now(UTC),
            )
            s.add(row)
            s.commit()
            return row.id

    def record_format_check(
        self,
        *,
        run_id: str,
        entity_id: str | None,
        entity_name: str | None,
        result,  # FormatCheckResult — duck-typed to avoid the import
    ) -> int:
        return self.record_intermediate(
            run_id=run_id,
            entity_id=entity_id,
            entity_name=entity_name,
            kind="format_check",
            name=result.field_name,
            payload=result.model_dump(mode="json"),
        )

    def record_completeness(
        self,
        *,
        run_id: str,
        entity_id: str | None,
        entity_name: str | None,
        report,  # CompletenessReport
    ) -> int:
        return self.record_intermediate(
            run_id=run_id,
            entity_id=entity_id,
            entity_name=entity_name,
            kind="completeness",
            payload=report.model_dump(mode="json"),
        )

    def record_escalation(
        self,
        *,
        run_id: str,
        entity_id: str | None,
        entity_name: str | None,
        decision,  # EscalationDecision
    ) -> int:
        return self.record_intermediate(
            run_id=run_id,
            entity_id=entity_id,
            entity_name=entity_name,
            kind="escalation",
            name=decision.field_name,
            payload=decision.model_dump(mode="json"),
        )

    def record_entity_error(
        self,
        *,
        run_id: str,
        entity_id: str | None,
        entity_name: str,
        error: BaseException,
        traceback_str: str | None = None,
    ) -> int:
        return self.record_intermediate(
            run_id=run_id,
            entity_id=entity_id,
            entity_name=entity_name,
            kind="entity_error",
            name=type(error).__name__,
            payload={
                "type": type(error).__name__,
                "message": str(error),
                "traceback": traceback_str,
            },
        )

    def record_run_summary(
        self,
        *,
        run_id: str,
        summary_dict: dict,
    ) -> int:
        return self.record_intermediate(
            run_id=run_id,
            kind="run_summary",
            payload=summary_dict,
        )

    def list_intermediate(
        self, *, run_id: str, kind: str | None = None
    ) -> list[IntermediateLog]:
        with self.session() as s:
            stmt = select(IntermediateLog).where(IntermediateLog.run_id == run_id)
            if kind is not None:
                stmt = stmt.where(IntermediateLog.kind == kind)
            return list(s.execute(stmt).scalars().all())

    def latest_calibration(
        self, *, entity_type: str, field_kind: str
    ) -> CalibrationSnapshot | None:
        with self.session() as s:
            stmt = (
                select(CalibrationSnapshot)
                .where(CalibrationSnapshot.entity_type == entity_type)
                .where(CalibrationSnapshot.field_kind == field_kind)
                .order_by(CalibrationSnapshot.created_at.desc())
                .limit(1)
            )
            return s.execute(stmt).scalar_one_or_none()
