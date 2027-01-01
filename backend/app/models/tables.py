from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("normalized_email", name="uq_users_normalized_email"),
        Index("ix_users_normalized_email", "normalized_email"),
    )

    user_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("usr"))
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    auth_provider: Mapped[str] = mapped_column(String(24), nullable=False, default="local")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    preferences: Mapped[UserPreference | None] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    sessions: Mapped[list[UserSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    saved_stocks: Mapped[list[SavedStock]] = relationship(back_populates="user", cascade="all, delete-orphan")
    research_tasks: Mapped[list[ResearchTask]] = relationship(back_populates="user")


class UserSession(Base):
    __tablename__ = "user_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    user: Mapped[User] = relationship(back_populates="sessions")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    preferred_market: Mapped[str] = mapped_column(String(16), nullable=False, default="NSE")
    default_analysis_period: Mapped[str] = mapped_column(String(8), nullable=False, default="1Y")
    theme: Mapped[str] = mapped_column(String(16), nullable=False, default="light")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    user: Mapped[User] = relationship(back_populates="preferences")


class InstrumentRecord(Base):
    __tablename__ = "instruments"
    __table_args__ = (
        UniqueConstraint("exchange_code", "ticker", "provider", name="uq_instrument_exchange_ticker_provider"),
        Index("idx_instruments_exchange_ticker", "exchange_code", "ticker"),
    )

    instrument_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("inst"))
    canonical_name: Mapped[str] = mapped_column(String(160), nullable=False)
    exchange_code: Mapped[str] = mapped_column(String(16), nullable=False)
    ticker: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    currency: Mapped[str] = mapped_column(String(12), nullable=False)
    sector: Mapped[str | None] = mapped_column(String(120), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (
        UniqueConstraint("user_id", "instrument_id", name="uq_saved_stocks_user_instrument"),
        Index("idx_saved_stocks_user", "user_id"),
    )

    saved_stock_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("stk"))
    user_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("instruments.instrument_id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    user: Mapped[User] = relationship(back_populates="saved_stocks")
    instrument: Mapped[InstrumentRecord] = relationship()


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_research_tasks_user_idempotency"),
        Index("idx_research_tasks_user", "user_id"),
        Index("idx_research_tasks_status_created", "status", "created_at"),
    )

    task_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("task"))
    user_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    instrument_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("instruments.instrument_id", ondelete="RESTRICT"), nullable=False
    )
    requested_period: Mapped[str] = mapped_column(String(8), nullable=False)
    data_source_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="live")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_statuses_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False)
    custom_bars_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONVariant, nullable=True)
    force_refresh: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="research_tasks")
    instrument: Mapped[InstrumentRecord] = relationship()
    events: Mapped[list[TaskEvent]] = relationship(back_populates="task", cascade="all, delete-orphan")
    agent_results: Mapped[list[AgentResult]] = relationship(back_populates="task")
    source_documents: Mapped[list[SourceDocument]] = relationship(back_populates="task")
    data_snapshots: Mapped[list[DataSnapshot]] = relationship(back_populates="task")
    reports: Mapped[list[ResearchReport]] = relationship(back_populates="task")


class TaskEvent(Base):
    __tablename__ = "task_events"
    __table_args__ = (Index("idx_task_events_task_created", "task_id", "created_at"),)

    event_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("evt"))
    task_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("research_tasks.task_id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    status_from: Mapped[str | None] = mapped_column(String(24), nullable=True)
    status_to: Mapped[str | None] = mapped_column(String(24), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    task: Mapped[ResearchTask] = relationship(back_populates="events")


class AgentResult(Base):
    __tablename__ = "agent_results"
    __table_args__ = (
        UniqueConstraint("task_id", "agent_name", name="uq_agent_results_task_agent"),
        Index("idx_agent_results_task", "task_id"),
    )

    result_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("res"))
    task_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False
    )
    agent_name: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v1")
    output_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    task: Mapped[ResearchTask] = relationship(back_populates="agent_results")


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (
        Index("idx_source_documents_task", "task_id"),
        Index("idx_source_documents_published", "published_at"),
    )

    source_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("src"))
    task_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(260), nullable=False)
    publisher: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)

    task: Mapped[ResearchTask] = relationship(back_populates="source_documents")


class DataSnapshot(Base):
    __tablename__ = "data_snapshots"
    __table_args__ = (Index("idx_data_snapshots_task", "task_id"),)

    snapshot_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("snap"))
    task_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    instrument_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("instruments.instrument_id", ondelete="RESTRICT"), nullable=False
    )
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    data_type: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(12), nullable=False)
    interval: Mapped[str] = mapped_column(String(16), nullable=False)
    date_range: Mapped[str] = mapped_column(String(64), nullable=False)
    adjusted_basis: Mapped[str] = mapped_column(String(24), nullable=False)
    storage_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    validation_summary_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False)

    task: Mapped[ResearchTask] = relationship(back_populates="data_snapshots")


class ResearchReport(Base):
    __tablename__ = "research_reports"
    __table_args__ = (
        UniqueConstraint("task_id", "version", name="uq_research_reports_task_version"),
        Index("idx_research_reports_task", "task_id"),
    )

    report_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("rpt"))
    task_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    limitations_json: Mapped[list[str]] = mapped_column(JSONVariant, nullable=False, default=list)
    report_content_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    task: Mapped[ResearchTask] = relationship(back_populates="reports")


class ImportedDataset(Base):
    __tablename__ = "imported_datasets"
    __table_args__ = (Index("idx_imported_datasets_user", "user_id"),)

    dataset_id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: _uuid("ds"))
    user_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    file_name: Mapped[str] = mapped_column(String(180), nullable=False)
    ticker: Mapped[str] = mapped_column(String(32), nullable=False)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False)
    currency: Mapped[str] = mapped_column(String(12), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    date_from: Mapped[str] = mapped_column(String(32), nullable=False)
    date_to: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_summary_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False)
    rows_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONVariant, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
