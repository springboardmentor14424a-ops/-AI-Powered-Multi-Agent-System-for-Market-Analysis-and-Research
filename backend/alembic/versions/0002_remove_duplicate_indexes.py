"""Remove redundant duplicate indexes.

Revision ID: 0002_remove_duplicate_indexes
Revises: 0001_initial_schema
"""
from alembic import op

revision = "0002_remove_duplicate_indexes"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("idx_agent_results_task_id", table_name="agent_results")
    op.drop_index("idx_data_snapshots_task_id", table_name="data_snapshots")
    op.drop_index("idx_imported_datasets_user_id", table_name="imported_datasets")
    op.drop_index("idx_instruments_exch_ticker", table_name="instruments")
    op.drop_index("idx_research_reports_task_id", table_name="research_reports")
    op.drop_index("idx_research_tasks_user_id", table_name="research_tasks")
    op.drop_index("idx_saved_stocks_user_id", table_name="saved_stocks")
    op.drop_index("idx_source_documents_published_at", table_name="source_documents")
    op.drop_index("idx_source_documents_task_id", table_name="source_documents")
    op.drop_index("idx_task_events_task_id", table_name="task_events")
    op.drop_index("idx_user_sessions_user_id", table_name="user_sessions")


def downgrade() -> None:
    op.create_index("idx_agent_results_task_id", "agent_results", ["task_id"])
    op.create_index("idx_data_snapshots_task_id", "data_snapshots", ["task_id"])
    op.create_index("idx_imported_datasets_user_id", "imported_datasets", ["user_id"])
    op.create_index("idx_instruments_exch_ticker", "instruments", ["exchange_code", "ticker"])
    op.create_index("idx_research_reports_task_id", "research_reports", ["task_id"])
    op.create_index("idx_research_tasks_user_id", "research_tasks", ["user_id"])
    op.create_index("idx_saved_stocks_user_id", "saved_stocks", ["user_id"])
    op.create_index("idx_source_documents_published_at", "source_documents", ["published_at"])
    op.create_index("idx_source_documents_task_id", "source_documents", ["task_id"])
    op.create_index("idx_task_events_task_id", "task_events", ["task_id", "created_at"])
    op.create_index("idx_user_sessions_user_id", "user_sessions", ["user_id"])
