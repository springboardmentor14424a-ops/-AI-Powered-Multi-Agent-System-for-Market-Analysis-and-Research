"""Mappings for the stock_research schema. Schema changes are managed by Alembic."""
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from sqlalchemy import (
    JSON, BigInteger, CheckConstraint, DateTime, Enum, ForeignKey, Identity,
    Index, Integer, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Market(StrEnum):
    NSE = "NSE"
    BSE = "BSE"
    NASDAQ = "NASDAQ"


IdType = BigInteger().with_variant(Integer, "sqlite")
PrimaryKey = Annotated[int, mapped_column(IdType, Identity(always=True), primary_key=True)]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]
CreatedAt = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.current_timestamp())]
MarketCode = Annotated[Market, mapped_column(Enum(Market, native_enum=False, length=20, validate_strings=True))]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="users_email_key"),
                      Index("ux_users_email_lower", func.lower(text("email")), unique=True))

    user_id: Mapped[PrimaryKey]
    email: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str | None] = mapped_column(Text)
    preferred_market: Mapped[MarketCode | None]
    preferred_period: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[CreatedAt]

    research_tasks: Mapped[list[ResearchTask]] = relationship(back_populates="user", cascade="all, delete", passive_deletes=True)
    saved_stocks: Mapped[list[SavedStock]] = relationship(back_populates="user", cascade="all, delete", passive_deletes=True)


class SearchEntry(Base):
    __tablename__ = "search_history"
    search_id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    query: Mapped[str] = mapped_column(String(100))
    market: Mapped[MarketCode | None]
    created_at: Mapped[CreatedAt]


class ExternalIdentity(Base):
    __tablename__ = "external_identities"
    provider: Mapped[str] = mapped_column(String(10), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.user_id", ondelete="CASCADE"), index=True)


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'running', 'completed', 'failed')", name="research_tasks_status_check"),
        CheckConstraint("market IN ('NSE', 'BSE', 'NASDAQ')", name="research_tasks_market_check"),
    )

    task_id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    market: Mapped[MarketCode]
    requested_period: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'pending'"))
    created_at: Mapped[CreatedAt]
    completed_at: Mapped[Timestamp | None]

    user: Mapped[User] = relationship(back_populates="research_tasks")
    agent_results: Mapped[list[AgentResult]] = relationship(back_populates="task", cascade="all, delete", passive_deletes=True)
    source_documents: Mapped[list[SourceDocument]] = relationship(back_populates="task", cascade="all, delete", passive_deletes=True)
    reports: Mapped[list[ResearchReport]] = relationship(back_populates="task", cascade="all, delete", passive_deletes=True)


class AgentResult(Base):
    __tablename__ = "agent_results"

    result_id: Mapped[PrimaryKey]
    task_id: Mapped[int] = mapped_column(IdType, ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    agent_name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'pending'"))
    output_json: Mapped[Any | None] = mapped_column(JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]

    task: Mapped[ResearchTask] = relationship(back_populates="agent_results")


class SourceDocument(Base):
    __tablename__ = "source_documents"

    source_id: Mapped[PrimaryKey]
    task_id: Mapped[int] = mapped_column(IdType, ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    source_type: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    published_at: Mapped[Timestamp | None]
    retrieved_at: Mapped[CreatedAt]
    content_hash: Mapped[str | None] = mapped_column(String(64))

    task: Mapped[ResearchTask] = relationship(back_populates="source_documents")


class ResearchReport(Base):
    __tablename__ = "research_reports"

    report_id: Mapped[PrimaryKey]
    task_id: Mapped[int] = mapped_column(IdType, ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    report_content: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    limitations: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]

    task: Mapped[ResearchTask] = relationship(back_populates="reports")


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (
        UniqueConstraint("user_id", "ticker", "market", name="unique_user_stock"),
        CheckConstraint("market IN ('NSE', 'BSE', 'NASDAQ')", name="saved_stocks_market_check"),
    )

    saved_stock_id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.user_id", ondelete="CASCADE"))
    ticker: Mapped[str] = mapped_column(String(20))
    market: Mapped[MarketCode]
    created_at: Mapped[CreatedAt]

    user: Mapped[User] = relationship(back_populates="saved_stocks")
