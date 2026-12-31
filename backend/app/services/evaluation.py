import math
from sqlalchemy.orm import Session

from ..models import AgentResult, ResearchReport, ResearchTask, SourceDocument
from .report_generator import ALL_SECTIONS

SECTION_HEADINGS = {
    "overview": "## 1. Company Overview",
    "summary": "## 2. Executive Summary",
    "fundamental": "## 3. Fundamental Analysis",
    "technical": "## 4. Technical Analysis",
    "news": "## 5. News & Sentiment Summary",
    "risk": "## 6. Risk Assessment",
    "conflicts": "## 7. Conflicting Findings",
    "limitations": "## 8. Data Limitations & Uncertainty",
    "sources": "## 9. Sources & Timestamps",
}


def compute_user_metrics(db: Session, user_id: int) -> dict:
    tasks = (
        db.query(ResearchTask)
        .filter(ResearchTask.user_id == user_id)
        .order_by(ResearchTask.created_at.desc())
        .all()
    )
    total_tasks = len(tasks)
    if total_tasks == 0:
        return {
            "total_tasks": 0,
            "completed_tasks": 0,
            "completion_rate_pct": 0.0,
            "agent_completion_rate_pct": 0.0,
            "avg_response_time_ms": None,
            "p95_response_time_ms": None,
            "citation_validity_pct": None,
            "report_completeness_pct": None,
            "avg_cost_per_report_usd": 0.0,
        }

    completed = [t for t in tasks if t.status == "Completed"]
    completion_rate = round(len(completed) / total_tasks * 100.0, 2)

    latencies: list[int] = []
    for t in tasks:
        if t.created_at and t.completed_at:
            ms = int(max(0.0, (t.completed_at - t.created_at).total_seconds() * 1000.0))
            latencies.append(ms)
    latencies.sort()
    avg_ms = round(sum(latencies) / len(latencies), 1) if latencies else None
    p95_ms = (
        latencies[min(len(latencies) - 1, math.ceil(0.95 * len(latencies)) - 1)]
        if latencies
        else None
    )

    task_ids = [t.task_id for t in tasks]
    agent_rows = db.query(AgentResult).filter(AgentResult.task_id.in_(task_ids)).all()
    agent_ok = sum(1 for a in agent_rows if a.status == "ok")
    agent_completion = (
        round(agent_ok / len(agent_rows) * 100.0, 2) if agent_rows else 0.0
    )

    src_rows = db.query(SourceDocument).filter(SourceDocument.task_id.in_(task_ids)).all()
    if src_rows:
        valid_src = sum(
            1
            for s in src_rows
            if s.title and s.retrieved_at and s.source_url and s.source_url.startswith(("http://", "https://"))
        )
        citation_validity = round(valid_src / len(src_rows) * 100.0, 2)
    else:
        citation_validity = None

    reports = db.query(ResearchReport).filter(ResearchReport.task_id.in_(task_ids)).all()
    if reports:
        comp_scores = []
        for rep in reports:
            present = sum(1 for h in SECTION_HEADINGS.values() if h in (rep.report_content or ""))
            comp_scores.append(present / len(ALL_SECTIONS) * 100.0)
        report_completeness = round(sum(comp_scores) / len(comp_scores), 2)
    else:
        report_completeness = None

    return {
        "total_tasks": total_tasks,
        "completed_tasks": len(completed),
        "completion_rate_pct": completion_rate,
        "agent_completion_rate_pct": agent_completion,
        "avg_response_time_ms": avg_ms,
        "p95_response_time_ms": p95_ms,
        "citation_validity_pct": citation_validity,
        "report_completeness_pct": report_completeness,
        "avg_cost_per_report_usd": 0.0,
    }
