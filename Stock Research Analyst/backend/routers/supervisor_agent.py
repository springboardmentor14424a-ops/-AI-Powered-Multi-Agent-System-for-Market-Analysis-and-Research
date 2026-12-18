"""
Module 7 Router: Supervisor Agent & Multi-Agent Orchestration (LangGraph)
Coordinates specialized research agents via LangGraph, validates structured outputs,
retries failed steps within configured bounds, detects conflicts, and persists
final multi-agent reports to Research History when authenticated.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from auth.dependencies import get_current_user
from database.connection import get_db
from models.user import ResearchReport, ResearchTask, User
from services.supervisor_agent import (
    get_langgraph_topology,
    run_supervisor_orchestration,
)

router = APIRouter(prefix="/api/agent/supervisor", tags=["supervisor-agent"])

_optional_bearer = HTTPBearer(auto_error=False)


class SupervisorRunRequest(BaseModel):
    query: str = Field("", description="Natural language research request or ticker query")
    ticker: Optional[str] = Field(None, description="Optional explicit ticker override")
    market: Optional[str] = Field(None, description="Optional market hint (NSE, BSE, NASDAQ, NYSE)")
    period: Optional[str] = Field(None, description="Optional period override (3mo, 6mo, 1y, 2y, 5y, max)")
    requested_agents: Optional[List[str]] = Field(
        None,
        description="Optional subset of agents: market_data, fundamental, technical, news, risk",
    )
    max_retries: int = Field(2, ge=0, le=3, description="Maximum retries per failed agent step")
    simulate_failure_agent: Optional[str] = Field(
        None,
        description="Optional fault-injection test target: market_data, fundamental, technical, news, or risk",
    )
    simulate_failure_mode: str = Field(
        "persistent",
        description="Fault simulation mode: 'transient' (recovers on retry) or 'persistent' (marks unavailable)",
    )
    save_to_history: bool = Field(
        True,
        description="Save generated final report to Research History for authenticated users",
    )


async def _get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    if not credentials and not request.cookies.get("access_token"):
        return None
    try:
        return await get_current_user(request=request, credentials=credentials, db=db)
    except HTTPException:
        return None


@router.get("/topology")
async def get_supervisor_graph_topology() -> Dict[str, Any]:
    """Return compiled LangGraph workflow nodes and conditional edges."""
    return get_langgraph_topology()


@router.post("/run")
async def execute_supervisor_research(
    payload: SupervisorRunRequest,
    current_user: Optional[User] = Depends(_get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Execute multi-agent research orchestration via the LangGraph Supervisor Agent.
    Validates each specialized agent, handles retries/unavailability gracefully without
    inventing missing data, flags conflicts, and generates the final Markdown report.
    """
    if not (payload.query or "").strip() and not (payload.ticker or "").strip():
        raise HTTPException(status_code=400, detail="Provide a research query or ticker symbol.")

    try:
        result = await run_supervisor_orchestration(
            query=payload.query,
            ticker=payload.ticker,
            market=payload.market,
            period=payload.period,
            requested_agents=payload.requested_agents,
            max_retries=payload.max_retries,
            simulate_failure_agent=payload.simulate_failure_agent,
            simulate_failure_mode=payload.simulate_failure_mode,
            db=db,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Supervisor orchestration failed: {exc}")

    saved_task_id: Optional[int] = None
    final_rep = result.get("final_report") or {}
    parsed = result.get("parsed_request") or {}
    md_content = final_rep.get("markdown_content")

    # Save report to PostgreSQL Research History when requested and user session is valid
    if payload.save_to_history and current_user is not None and md_content:
        try:
            task = ResearchTask(
                user_id=current_user.id,
                company_name=str(parsed.get("company_name") or parsed.get("ticker") or "Company")[:255],
                ticker=str(parsed.get("ticker") or "UNKNOWN")[:50],
                market=str(parsed.get("market") or "NASDAQ")[:50],
                analysis_period=str(parsed.get("period") or "1y").upper()[:50],
                status="Completed" if result.get("report_triggered") else "Failed",
            )
            db.add(task)
            await db.flush()
            report = ResearchReport(task_id=task.id, report_content=md_content)
            db.add(report)
            await db.flush()
            saved_task_id = task.id
        except Exception:
            # Orchestration succeeded; don't fail the response if history persistence had an error
            saved_task_id = None

    result["saved_task_id"] = saved_task_id
    return result
