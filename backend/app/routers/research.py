from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import AgentResult, ResearchReport, ResearchTask, SourceDocument, User, UserPreference
from ..schemas import ResearchCreate, ResearchReportOut, ResearchTaskDetailOut, ResearchTaskOut
from ..services.evaluation import compute_user_metrics
from ..services.report_generator import (
    ALL_SECTIONS,
    compose_markdown_report,
    generate_and_persist_report,
    render_structured_pdf,
)
from ..services.supervisor import execute_research_task

router = APIRouter(prefix="/research", tags=["research"])


@router.get("", response_model=list[ResearchTaskOut])
def list_tasks(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(ResearchTask)
        .filter(ResearchTask.user_id == current_user.user_id)
        .order_by(ResearchTask.created_at.desc())
        .limit(50)
        .all()
    )


@router.post("", response_model=ResearchTaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    data: ResearchCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pref = db.get(UserPreference, current_user.user_id)
    market = data.market or (pref.market if pref else "NSE")
    period = data.requested_period or (pref.default_period if pref else "1Y")

    task = ResearchTask(
        user_id=current_user.user_id,
        ticker=data.ticker,
        market=market,
        requested_period=period,
        status="Pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return execute_research_task(db, task, simulate_mode=data.simulate_mode)


@router.get("/metrics")
def get_research_metrics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return compute_user_metrics(db, current_user.user_id)


@router.get("/{task_id}", response_model=ResearchTaskDetailOut)
def get_task_detail(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = (
        db.query(ResearchTask)
        .filter(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == current_user.user_id,
        )
        .first()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Research task not found")

    agent_results = (
        db.query(AgentResult)
        .filter(AgentResult.task_id == task.task_id)
        .order_by(AgentResult.result_id.asc())
        .all()
    )
    sources = (
        db.query(SourceDocument)
        .filter(SourceDocument.task_id == task.task_id)
        .order_by(SourceDocument.source_id.asc())
        .all()
    )
    return ResearchTaskDetailOut(
        task_id=task.task_id,
        ticker=task.ticker,
        market=task.market,
        requested_period=task.requested_period,
        status=task.status,
        created_at=task.created_at,
        completed_at=task.completed_at,
        agent_results=agent_results,
        sources=sources,
    )


def _own_task(db: Session, task_id: int, user_id: int) -> ResearchTask:
    task = (
        db.query(ResearchTask)
        .filter(ResearchTask.task_id == task_id, ResearchTask.user_id == user_id)
        .first()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    return task


def _parse_sections(sections: str | None) -> list[str] | None:
    if sections is None:
        return None
    picked = [s.strip().lower() for s in sections.split(",") if s.strip().lower() in ALL_SECTIONS]
    if not picked:
        raise HTTPException(status_code=422, detail="Select at least one valid report section.")
    return picked


@router.get("/{task_id}/report", response_model=ResearchReportOut)
def get_task_report(
    task_id: int,
    sections: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = _own_task(db, task_id, current_user.user_id)
    report = db.query(ResearchReport).filter(ResearchReport.task_id == task.task_id).first()
    if report is None:
        report = generate_and_persist_report(db, task)

    agent_results = (
        db.query(AgentResult)
        .filter(AgentResult.task_id == task.task_id)
        .order_by(AgentResult.result_id.asc())
        .all()
    )
    sources = (
        db.query(SourceDocument)
        .filter(SourceDocument.task_id == task.task_id)
        .order_by(SourceDocument.source_id.asc())
        .all()
    )
    selected = _parse_sections(sections)
    content = (
        compose_markdown_report(task, agent_results, sources, sections=selected)[0]
        if selected is not None
        else report.report_content
    )
    return ResearchReportOut(
        report_id=report.report_id,
        task_id=task.task_id,
        ticker=task.ticker,
        market=task.market,
        requested_period=task.requested_period,
        status=task.status,
        summary=report.summary,
        limitations=report.limitations,
        report_content=content,
        created_at=report.created_at,
        agent_results=agent_results,
        sources=sources,
    )


@router.post("/{task_id}/report/regenerate", response_model=ResearchReportOut)
def regenerate_task_report(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = _own_task(db, task_id, current_user.user_id)
    report = generate_and_persist_report(db, task)
    agent_results = (
        db.query(AgentResult)
        .filter(AgentResult.task_id == task.task_id)
        .order_by(AgentResult.result_id.asc())
        .all()
    )
    sources = (
        db.query(SourceDocument)
        .filter(SourceDocument.task_id == task.task_id)
        .order_by(SourceDocument.source_id.asc())
        .all()
    )
    return ResearchReportOut(
        report_id=report.report_id,
        task_id=task.task_id,
        ticker=task.ticker,
        market=task.market,
        requested_period=task.requested_period,
        status=task.status,
        summary=report.summary,
        limitations=report.limitations,
        report_content=report.report_content,
        created_at=report.created_at,
        agent_results=agent_results,
        sources=sources,
    )


@router.get("/{task_id}/report/export")
def export_task_report(
    task_id: int,
    format: Literal["markdown", "pdf"] = "markdown",
    sections: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = _own_task(db, task_id, current_user.user_id)
    report = db.query(ResearchReport).filter(ResearchReport.task_id == task.task_id).first()
    if report is None:
        report = generate_and_persist_report(db, task)

    selected = _parse_sections(sections)
    agent_results = (
        db.query(AgentResult)
        .filter(AgentResult.task_id == task.task_id)
        .order_by(AgentResult.result_id.asc())
        .all()
    )
    sources = (
        db.query(SourceDocument)
        .filter(SourceDocument.task_id == task.task_id)
        .order_by(SourceDocument.source_id.asc())
        .all()
    )

    safe_ticker = task.ticker.replace(".", "_")
    if format == "pdf":
        pdf_bytes = render_structured_pdf(task, agent_results, sources, sections=selected)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_ticker}_research_report.pdf"'},
        )

    content = (
        compose_markdown_report(task, agent_results, sources, sections=selected)[0]
        if selected is not None
        else report.report_content
    )
    return Response(
        content=content.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_ticker}_research_report.md"'},
    )
