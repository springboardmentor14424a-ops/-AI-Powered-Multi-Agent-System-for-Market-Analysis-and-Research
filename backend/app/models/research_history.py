from sqlalchemy import Column, Integer, String, Float, Text, DateTime, ForeignKey, func
from app.database import Base


class ResearchHistory(Base):
    __tablename__ = "research_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    symbol = Column(String(20), nullable=False, index=True)
    company_name = Column(String(255), nullable=True)
    composite_verdict = Column(String(64), nullable=False)
    composite_score = Column(Float, nullable=False)
    risk_adjusted_conviction = Column(Float, nullable=False)
    risk_level = Column(String(32), nullable=False)
    current_price = Column(Float, nullable=True)
    target_price_1w = Column(Float, nullable=True)
    validation_score = Column(Float, nullable=False, default=100.0)
    conflict_count = Column(Integer, nullable=False, default=0)
    executive_summary = Column(Text, nullable=False)
    report_json = Column(Text, nullable=False)
    markdown_report = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
