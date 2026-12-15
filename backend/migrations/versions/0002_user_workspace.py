"""Extend the existing accounts for OIDC, search history and preferences."""
from alembic import op
import sqlalchemy as sa

revision = "0002_user_workspace"
down_revision = "0001_market_indexes"
branch_labels = None
depends_on = None


def owner():
    return sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_index("ux_users_email_lower", "users", [sa.text("lower(email)")], unique=True)
    op.alter_column("users", "password_hash", nullable=True)
    op.add_column("users", sa.Column("preferred_market", sa.String(20)))
    op.add_column("users", sa.Column("preferred_period", sa.String(50)))
    op.create_table("search_history",
                    sa.Column("search_id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
                    owner(), sa.Column("query", sa.String(100), nullable=False),
                    sa.Column("market", sa.String(20)),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                              server_default=sa.func.current_timestamp()))
    op.create_index("ix_search_history_user_id", "search_history", ["user_id"])
    op.create_table("external_identities", sa.Column("provider", sa.String(10), primary_key=True),
                    sa.Column("subject", sa.String(255), primary_key=True), owner())
    op.create_index("ix_external_identities_user_id", "external_identities", ["user_id"])


def downgrade():
    # Discarding history, preferences or passwordless identities requires a data migration.
    raise RuntimeError("Automatic downgrade would discard workspace data")
