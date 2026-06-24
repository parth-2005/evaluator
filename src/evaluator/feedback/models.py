"""SQLAlchemy ORM models for the feedback store (SPEC §11).

Schema mirrors the SPEC's suggested tables verbatim — kept compact so the
same code targets sqlite (tests) and Postgres (production) without
database-specific flourishes.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class VerificationRunRow(Base):
    __tablename__ = "verification_runs"

    run_id: Mapped[str] = mapped_column(String, primary_key=True)
    entity_id: Mapped[str | None] = mapped_column(String)
    entity_type: Mapped[str] = mapped_column(String, nullable=False)
    query_id: Mapped[str | None] = mapped_column(String)
    topic_area: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    field_results: Mapped[list["FieldResultRow"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class FieldResultRow(Base):
    __tablename__ = "field_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String, ForeignKey("verification_runs.run_id"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String, nullable=False)
    field_name: Mapped[str] = mapped_column(String, nullable=False)
    field_kind: Mapped[str] = mapped_column(String, nullable=False)  # "objective"/"subjective"
    model_value: Mapped[Any | None] = mapped_column(JSON)
    predicted_label: Mapped[str] = mapped_column(String, nullable=False)
    predicted_confidence: Mapped[str] = mapped_column(String, nullable=False)
    verified_value: Mapped[Any | None] = mapped_column(JSON)
    evidence_json: Mapped[Any | None] = mapped_column(JSON)
    tolerance_used: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    run: Mapped[VerificationRunRow] = relationship(back_populates="field_results")
    human_labels: Mapped[list["HumanLabelRow"]] = relationship(
        back_populates="field_result", cascade="all, delete-orphan"
    )


class HumanLabelRow(Base):
    __tablename__ = "human_labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    field_result_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("field_results.id"), nullable=False
    )
    human_label: Mapped[str] = mapped_column(String, nullable=False)
    human_verified_value: Mapped[Any | None] = mapped_column(JSON)
    human_confidence: Mapped[str | None] = mapped_column(String)
    reviewer_id: Mapped[str | None] = mapped_column(String)
    sources_json: Mapped[Any | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    field_result: Mapped[FieldResultRow] = relationship(back_populates="human_labels")


class CalibrationSnapshot(Base):
    __tablename__ = "calibration_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String, nullable=False)
    field_kind: Mapped[str] = mapped_column(String, nullable=False)
    ece: Mapped[float | None] = mapped_column(Float)
    accuracy: Mapped[float | None] = mapped_column(Float)
    n: Mapped[int] = mapped_column(Integer, nullable=False)
    threshold: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class IntermediateLog(Base):
    """Catch-all for intermediate stages we want to inspect later (format
    checks, completeness reports, escalation decisions, per-entity errors,
    run-summary snapshots).

    Schema is intentionally generic: every row carries `kind` so analytics
    queries can filter (e.g. `kind="format_check"`) without bespoke tables.
    """

    __tablename__ = "intermediate_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String, ForeignKey("verification_runs.run_id"), nullable=False
    )
    entity_id: Mapped[str | None] = mapped_column(String)
    entity_name: Mapped[str | None] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String, nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String)
    payload: Mapped[Any | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
