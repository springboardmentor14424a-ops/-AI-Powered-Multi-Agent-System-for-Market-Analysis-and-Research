from sqlalchemy import Column, Integer, String, Float, Boolean, Text, DateTime, func, ForeignKey
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)

    # User Preferences
    preferred_market = Column(String(50), server_default="NASDAQ")
    preferred_period = Column(String(50), server_default="1 Year")

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Watchlist(Base):
    __tablename__ = "watchlist"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    stock_symbol = Column(String, index=True, nullable=False)
    added_at = Column(DateTime(timezone=True), server_default=func.now())


class ResearchTask(Base):
    __tablename__ = "research_tasks"

    task_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    ticker = Column(String, index=True, nullable=False)
    market = Column(String, nullable=False)
    requested_period = Column(String, nullable=False)
    status = Column(String, default="Pending")  # Pending, Processing, Completed, or Failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)


# --- MULTI-WATCHLIST & LANGGRAPH GROWTH ALERTS MODELS ---

class WatchlistGroup(Base):
    __tablename__ = "watchlist_groups"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    category = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    companies = relationship(
        "WatchlistCompany",
        back_populates="group",
        cascade="all, delete-orphan"
    )


class WatchlistCompany(Base):
    __tablename__ = "watchlist_companies"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("watchlist_groups.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    stock_symbol = Column(String(30), index=True, nullable=False)
    company_label = Column(String(150), nullable=True)
    market = Column(String(20), nullable=False, default="NSE")
    added_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("WatchlistGroup", back_populates="companies")


class GrowthAlert(Base):
    __tablename__ = "growth_alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    group_id = Column(Integer, ForeignKey("watchlist_groups.id"), nullable=True)
    watchlist_name = Column(String(100), nullable=True)
    stock_symbol = Column(String(30), index=True, nullable=False)
    company_label = Column(String(150), nullable=False)
    market = Column(String(20), nullable=False, default="NSE")
    horizon = Column(String(20), nullable=False)  # "1w" or "1m"
    current_price = Column(Float, nullable=False)
    predicted_price = Column(Float, nullable=False)
    expected_growth_pct = Column(Float, nullable=False)
    alert_type = Column(String(40), nullable=False)  # BULLISH_GROWTH, DOWNSIDE_RISK, NEUTRAL_WATCH
    company_tag = Column(String(80), nullable=True)  # LangGraph company classification label
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# --- MODULE 9: SAVED RESEARCH REPORTS HISTORY ---

class SavedResearchReport(Base):
    __tablename__ = "saved_research_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    symbol = Column(String(30), nullable=False, index=True)
    resolved_symbol = Column(String(40), nullable=False)
    company_name = Column(String(150), nullable=False)
    market = Column(String(20), nullable=False, default="NSE")
    horizon = Column(String(20), nullable=False, default="1w")
    overall_stance = Column(String(80), nullable=False, default="Neutral / Watch")
    status = Column(String(30), nullable=False, default="Completed")
    report_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())