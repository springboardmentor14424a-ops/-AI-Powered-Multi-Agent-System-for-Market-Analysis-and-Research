from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base

# Allowed values for ResearchTask.status
PENDING, PROCESSING, COMPLETED, FAILED = "pending", "processing", "completed", "failed"

# Primary-key columns are named user_id / task_id / saved_stock_id in the database
# (as in the module guide); in Python they are all just `.id`.


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column("user_id", Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Stored lowercase; the UNIQUE constraint is what really prevents duplicates.
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True, nullable=False)
    # bcrypt hash only - the plain-text password is never stored. NULL for accounts
    # created through social sign-in (they have no password).
    password_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OAuthAccount(Base):
    """Links a user to an identity at a social provider (Google, Microsoft, Apple, X)."""

    __tablename__ = "oauth_accounts"
    __table_args__ = (
        # One provider identity can only ever belong to one user.
        UniqueConstraint("provider", "subject", name="uq_oauth_provider_subject"),
    )

    id: Mapped[int] = mapped_column("oauth_account_id", Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)  # the provider's stable user id
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PasswordResetToken(Base):
    """Single-use, expiring password reset token (stored as a SHA-256 hash)."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column("reset_token_id", Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DataRetrieval(Base):
    """Audit trail: which dataset was served to a user, from which source, and when the
    provider was actually asked (retrieved_at), not just when the user looked."""

    __tablename__ = "data_retrievals"

    id: Mapped[int] = mapped_column("retrieval_id", Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    market: Mapped[str] = mapped_column(String(20), nullable=False)
    ticker: Mapped[str] = mapped_column(String(12), nullable=False)
    dataset: Mapped[str] = mapped_column(String(20), nullable=False)  # prices | profile | financials
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    retrieved_at: Mapped[str | None] = mapped_column(String(25), nullable=True)  # ISO 8601 UTC
    from_cache: Mapped[bool] = mapped_column(nullable=False, default=False)
    rows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ResearchTask(Base):
    """One stock-research request. Always belongs to exactly one user."""

    __tablename__ = "research_tasks"

    id: Mapped[int] = mapped_column("task_id", Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_name: Mapped[str] = mapped_column(String(100), nullable=False)
    ticker: Mapped[str] = mapped_column(String(12), nullable=False)
    market: Mapped[str] = mapped_column(String(20), nullable=False)
    analysis_period: Mapped[str] = mapped_column(String(20), nullable=False)
    research_goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=PENDING, nullable=False)
    report: Mapped[str | None] = mapped_column(Text, nullable=True)
    orchestration_state: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SavedStock(Base):
    """A stock on a user's watchlist."""

    __tablename__ = "saved_stocks"
    __table_args__ = (
        # The same user can't save the same listing twice.
        UniqueConstraint("user_id", "market", "ticker", name="uq_saved_stock_user_market_ticker"),
    )

    id: Mapped[int] = mapped_column("saved_stock_id", Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    ticker: Mapped[str] = mapped_column(String(12), nullable=False)
    company_name: Mapped[str] = mapped_column(String(100), nullable=False)
    market: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class UserPreference(Base):
    """At most one row per user (user_id is the primary key)."""

    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    preferred_market: Mapped[str] = mapped_column(String(20), nullable=False)
    default_analysis_period: Mapped[str] = mapped_column(String(20), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
