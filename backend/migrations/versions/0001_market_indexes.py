"""Add exchange checks and indexes to the existing Section 8 schema."""
from alembic import op

revision = "0001_market_indexes"
down_revision = None
branch_labels = None
depends_on = None

market_tables = ("research_tasks", "saved_stocks")
foreign_keys = (
    ("research_tasks", "user_id"),
    ("agent_results", "task_id"),
    ("source_documents", "task_id"),
    ("research_reports", "task_id"),
)


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    for table in market_tables:
        op.create_check_constraint(
            f"{table}_market_check", table, "market IN ('NSE', 'BSE', 'NASDAQ')"
        )
    for table, column in foreign_keys:
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    for table, column in reversed(foreign_keys):
        op.drop_index(f"ix_{table}_{column}", table_name=table)
    for table in reversed(market_tables):
        op.drop_constraint(f"{table}_market_check", table, type_="check")
