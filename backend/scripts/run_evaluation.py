"""Run reproducible Module 10 evaluation across representative US & Indian stocks."""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import AgentResult, ResearchReport, ResearchTask, SourceDocument, User
from app.services.evaluation import SECTION_HEADINGS, compute_user_metrics
from app.services.supervisor import execute_research_task

SAMPLE_STOCKS = [
    {"ticker": "AAPL", "market": "NASDAQ", "period": "1Y"},
    {"ticker": "MSFT", "market": "NASDAQ", "period": "1Y"},
    {"ticker": "TCS.NS", "market": "NSE", "period": "1Y"},
    {"ticker": "INFY.NS", "market": "NSE", "period": "1Y"},
]


def main() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = Session()

    user = User(full_name="Eval Runner", email="eval@example.com", password_hash="x")
    db.add(user)
    db.commit()
    db.refresh(user)

    per_stock = []
    for item in SAMPLE_STOCKS:
        task = ResearchTask(
            user_id=user.user_id,
            ticker=item["ticker"],
            market=item["market"],
            requested_period=item["period"],
            status="Pending",
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        t0 = time.perf_counter()
        task = execute_research_task(db, task)
        wall_ms = int((time.perf_counter() - t0) * 1000)

        agents = db.query(AgentResult).filter(AgentResult.task_id == task.task_id).all()
        sources = db.query(SourceDocument).filter(SourceDocument.task_id == task.task_id).all()
        report = db.query(ResearchReport).filter(ResearchReport.task_id == task.task_id).first()

        present_sections = sum(
            1 for h in SECTION_HEADINGS.values() if h in (report.report_content if report else "")
        )
        per_stock.append(
            {
                "ticker": item["ticker"],
                "market": item["market"],
                "task_status": task.status,
                "wall_ms": wall_ms,
                "agents": {
                    a.agent_name: {
                        "status": a.status,
                        "attempts": (a.output_json or {}).get("attempts"),
                        "duration_ms": (a.output_json or {}).get("duration_ms"),
                    }
                    for a in agents
                },
                "source_count": len(sources),
                "report_sections_present": present_sections,
                "report_sections_total": len(SECTION_HEADINGS),
            }
        )

    # Error recovery check using simulate_mode="transient_news_retry"
    retry_task = ResearchTask(
        user_id=user.user_id,
        ticker="AAPL",
        market="NASDAQ",
        requested_period="1Y",
        status="Pending",
    )
    db.add(retry_task)
    db.commit()
    db.refresh(retry_task)
    retry_task = execute_research_task(db, retry_task, simulate_mode="transient_news_retry")
    retry_news = (
        db.query(AgentResult)
        .filter(AgentResult.task_id == retry_task.task_id, AgentResult.agent_name == "news")
        .first()
    )

    aggregate = compute_user_metrics(db, user.user_id)
    output = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "sample": SAMPLE_STOCKS,
        "per_stock": per_stock,
        "error_recovery_check": {
            "mode": "transient_news_retry",
            "task_status": retry_task.status,
            "news_status": retry_news.status if retry_news else None,
            "news_attempts": (retry_news.output_json or {}).get("attempts") if retry_news else None,
        },
        "aggregate_metrics": aggregate,
    }
    print(json.dumps(output, indent=2))
    db.close()


if __name__ == "__main__":
    main()
