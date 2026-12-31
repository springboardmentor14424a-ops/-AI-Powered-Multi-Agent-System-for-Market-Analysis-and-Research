"""Initial StockPilot relational schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-09
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

JSONVariant = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("user_id", sa.String(length=48), primary_key=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("normalized_email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("auth_provider", sa.String(length=24), nullable=False, server_default="local"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("normalized_email", name="uq_users_normalized_email"),
    )
    op.create_index("ix_users_normalized_email", "users", ["normalized_email"])

    op.create_table(
        "user_sessions",
        sa.Column("session_id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=48), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.String(length=48), sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("preferred_market", sa.String(length=16), nullable=False, server_default="NSE"),
        sa.Column("default_analysis_period", sa.String(length=8), nullable=False, server_default="1Y"),
        sa.Column("theme", sa.String(length=16), nullable=False, server_default="light"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "instruments",
        sa.Column("instrument_id", sa.String(length=48), primary_key=True),
        sa.Column("canonical_name", sa.String(length=160), nullable=False),
        sa.Column("exchange_code", sa.String(length=16), nullable=False),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("provider_symbol", sa.String(length=40), nullable=False),
        sa.Column("currency", sa.String(length=12), nullable=False),
        sa.Column("sector", sa.String(length=120), nullable=True),
        sa.Column("industry", sa.String(length=120), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("exchange_code", "ticker", "provider", name="uq_instrument_exchange_ticker_provider"),
    )
    op.create_index("idx_instruments_exchange_ticker", "instruments", ["exchange_code", "ticker"])

    op.create_table(
        "saved_stocks",
        sa.Column("saved_stock_id", sa.String(length=48), primary_key=True),
        sa.Column("user_id", sa.String(length=48), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("instrument_id", sa.String(length=48), sa.ForeignKey("instruments.instrument_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "instrument_id", name="uq_saved_stocks_user_instrument"),
    )
    op.create_index("idx_saved_stocks_user", "saved_stocks", ["user_id"])

    op.create_table(
        "research_tasks",
        sa.Column("task_id", sa.String(length=48), primary_key=True),
        sa.Column("user_id", sa.String(length=48), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("instrument_id", sa.String(length=48), sa.ForeignKey("instruments.instrument_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_period", sa.String(length=8), nullable=False),
        sa.Column("data_source_mode", sa.String(length=24), nullable=False, server_default="live"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("agent_statuses_json", JSONVariant, nullable=False),
        sa.Column("custom_bars_json", JSONVariant, nullable=True),
        sa.Column("force_refresh", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("lease_owner", sa.String(length=64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_category", sa.String(length=64), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_research_tasks_user_idempotency"),
    )
    op.create_index("idx_research_tasks_user", "research_tasks", ["user_id"])
    op.create_index("idx_research_tasks_status_created", "research_tasks", ["status", "created_at"])

    op.create_table(
        "task_events",
        sa.Column("event_id", sa.String(length=48), primary_key=True),
        sa.Column("task_id", sa.String(length=48), sa.ForeignKey("research_tasks.task_id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("status_from", sa.String(length=24), nullable=True),
        sa.Column("status_to", sa.String(length=24), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata_json", JSONVariant, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_task_events_task_created", "task_events", ["task_id", "created_at"])

    op.create_table(
        "agent_results",
        sa.Column("result_id", sa.String(length=48), primary_key=True),
        sa.Column("task_id", sa.String(length=48), sa.ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agent_name", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("schema_version", sa.String(length=16), nullable=False, server_default="v1"),
        sa.Column("output_json", JSONVariant, nullable=False),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("task_id", "agent_name", name="uq_agent_results_task_agent"),
    )
    op.create_index("idx_agent_results_task", "agent_results", ["task_id"])

    op.create_table(
        "source_documents",
        sa.Column("source_id", sa.String(length=48), primary_key=True),
        sa.Column("task_id", sa.String(length=48), sa.ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=260), nullable=False),
        sa.Column("publisher", sa.String(length=120), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("metadata_json", JSONVariant, nullable=False),
    )
    op.create_index("idx_source_documents_task", "source_documents", ["task_id"])
    op.create_index("idx_source_documents_published", "source_documents", ["published_at"])

    op.create_table(
        "data_snapshots",
        sa.Column("snapshot_id", sa.String(length=48), primary_key=True),
        sa.Column("task_id", sa.String(length=48), sa.ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("instrument_id", sa.String(length=48), sa.ForeignKey("instruments.instrument_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_type", sa.String(length=32), nullable=False),
        sa.Column("currency", sa.String(length=12), nullable=False),
        sa.Column("interval", sa.String(length=16), nullable=False),
        sa.Column("date_range", sa.String(length=64), nullable=False),
        sa.Column("adjusted_basis", sa.String(length=24), nullable=False),
        sa.Column("storage_hash", sa.String(length=64), nullable=False),
        sa.Column("validation_summary_json", JSONVariant, nullable=False),
    )
    op.create_index("idx_data_snapshots_task", "data_snapshots", ["task_id"])

    op.create_table(
        "research_reports",
        sa.Column("report_id", sa.String(length=48), primary_key=True),
        sa.Column("task_id", sa.String(length=48), sa.ForeignKey("research_tasks.task_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("limitations_json", JSONVariant, nullable=False),
        sa.Column("report_content_json", JSONVariant, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("task_id", "version", name="uq_research_reports_task_version"),
    )
    op.create_index("idx_research_reports_task", "research_reports", ["task_id"])

    op.create_table(
        "imported_datasets",
        sa.Column("dataset_id", sa.String(length=48), primary_key=True),
        sa.Column("user_id", sa.String(length=48), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_name", sa.String(length=180), nullable=False),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("company_name", sa.String(length=160), nullable=False),
        sa.Column("exchange", sa.String(length=16), nullable=False),
        sa.Column("currency", sa.String(length=12), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("date_from", sa.String(length=32), nullable=False),
        sa.Column("date_to", sa.String(length=32), nullable=False),
        sa.Column("validation_summary_json", JSONVariant, nullable=False),
        sa.Column("rows_json", JSONVariant, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_imported_datasets_user", "imported_datasets", ["user_id"])


def downgrade() -> None:
    op.drop_table("imported_datasets")
    op.drop_table("research_reports")
    op.drop_table("data_snapshots")
    op.drop_table("source_documents")
    op.drop_table("agent_results")
    op.drop_table("task_events")
    op.drop_table("research_tasks")
    op.drop_table("saved_stocks")
    op.drop_table("instruments")
    op.drop_table("user_preferences")
    op.drop_table("user_sessions")
    op.drop_table("users")
