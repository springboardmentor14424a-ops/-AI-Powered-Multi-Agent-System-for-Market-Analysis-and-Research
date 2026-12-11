from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base


class ResearchTask(Base):
    __tablename__ = "research_tasks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_results = relationship(
        "AgentResult",
        back_populates="task",
        cascade="all, delete-orphan",
    )
    source_documents = relationship(
        "SourceDocument",
        back_populates="task",
        cascade="all, delete-orphan",
    )
    research_report = relationship(
        "ResearchReport",
        back_populates="task",
        uselist=False,
        cascade="all, delete-orphan",
    )
    ticker = Column(String(30), nullable=False)
    market = Column(String(50), default="NSE")
    analysis_period = Column(String(50), default="1 Year")
    status = Column(String(50), default="Completed")
    summary = Column(String(2000), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="research_tasks")