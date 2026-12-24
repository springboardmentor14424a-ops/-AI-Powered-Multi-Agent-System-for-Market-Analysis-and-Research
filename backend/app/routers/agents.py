"""
FastAPI Router for Autonomous Stock Analysis Agents:
- Fundamental Analysis Agent
- Technical Analysis Agent
- News & Sentiment Agent
- Risk Analysis Agent
- Unified Multi-Agent Synthesis
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.middleware.auth_middleware import get_optional_current_user
from app.schemas.agent_schemas import (
    FundamentalAnalysisResponse,
    TechnicalAnalysisResponse,
    NewsSentimentResponse,
    RiskAnalysisResponse,
    AgentOutputValidationReport,
    ReportGenerationResponse,
    ReportExportRequest,
    ResearchHistoryItem,
    SystemEvaluationReport,
    MultiAgentSummaryResponse,
    ResearchRequestInput,
    _normalize_symbol,
)
from app.services.agents.fundamental_agent import run_fundamental_analysis
from app.services.agents.technical_agent import run_technical_analysis
from app.services.agents.news_agent import run_news_sentiment_analysis
from app.services.agents.risk_agent import run_risk_analysis
from app.services.agents.master_agent import run_full_multi_agent_analysis
from app.services.agents.supervisor_agent import run_langgraph_supervisor
from app.services.agents.report_agent import (
    run_report_generation_pipeline,
    render_report_pdf_bytes,
)
from app.services.evaluation_service import run_system_evaluation
from app.services.research_history_service import (
    save_research_record,
    list_research_history,
    get_research_record,
    delete_research_record,
)

router = APIRouter(prefix="/api/agents", tags=["ai-agents"])


# =====================================================================
# Research History Database Endpoints (PostgreSQL)
# =====================================================================

@router.get("/history", response_model=List[ResearchHistoryItem])
def get_research_history_list(
    limit: int = Query(25, ge=1, le=100),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Retrieves persisted consolidated research history from PostgreSQL.
    """
    uid = current_user.id if current_user else None
    return list_research_history(db=db, user_id=uid, limit=limit)


@router.get("/evaluate", response_model=SystemEvaluationReport)
def evaluate_system(
    symbol: str = Query("AAPL", description="Ticker symbol to benchmark"),
):
    """
    Evaluates calculation correctness, citation quality, API reliability,
    per-agent response latency, and LLM cost per research task.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        return run_system_evaluation(norm_sym)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"System evaluation failed: {str(exc)}")


@router.get("/history/{history_id}", response_model=MultiAgentSummaryResponse)
def get_research_history_detail(
    history_id: int,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Retrieves a saved consolidated multi-agent research run from PostgreSQL by ID.
    """
    uid = current_user.id if current_user else None
    record = get_research_record(db=db, history_id=history_id, user_id=uid)
    if record is None:
        raise HTTPException(status_code=404, detail="Research history record not found.")
    return record


@router.delete("/history/{history_id}")
def delete_research_history_item(
    history_id: int,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Deletes a saved research history record from PostgreSQL.
    """
    uid = current_user.id if current_user else None
    deleted = delete_research_record(db=db, history_id=history_id, user_id=uid)
    if not deleted:
        raise HTTPException(status_code=404, detail="Research history record not found.")
    return {"message": "Research history record deleted", "id": history_id}


@router.post("/research", response_model=MultiAgentSummaryResponse)
def run_natural_language_research(
    body: ResearchRequestInput,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Natural-Language Supervisor Research Endpoint:
    Understands a user research request (e.g. 'Analyze AAPL fundamentals and risk'),
    plans required research steps, orchestrates specialized agents via LangGraph with
    configured retry limits, handles unavailable data without fabrication, validates outputs,
    compiles the report, and persists history in PostgreSQL.
    """
    try:
        symbol_arg = _normalize_symbol(body.symbol) if body.symbol else ""
        result = run_langgraph_supervisor(
            symbol=symbol_arg,
            research_request=body.query,
            max_retries=body.max_retries,
        )
        uid = current_user.id if current_user else None
        result.history_id = save_research_record(db=db, result=result, user_id=uid)
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Natural-language supervisor research failed: {str(exc)}")


@router.post("/report/export")
def export_report_artifact(body: ReportExportRequest):
    """
    Exports an already-generated research report payload directly as binary PDF (.pdf),
    Markdown (.md), or HTML (.html) without re-running agents.
    """
    report = body.report
    norm_sym = _normalize_symbol(report.symbol)
    if body.format == "pdf":
        pdf_bytes = render_report_pdf_bytes(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{norm_sym}_Research_Report.pdf"'},
        )
    if body.format == "html":
        return Response(
            content=report.html_report,
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{norm_sym}_Research_Report.html"'},
        )
    return Response(
        content=report.markdown_report,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{norm_sym}_Research_Report.md"'},
    )


@router.get("/{symbol}/fundamental", response_model=FundamentalAnalysisResponse)
def get_fundamental_analysis(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)")
):
    """
    Fundamental Analysis Agent:
    Analyzes company revenue, profit, EPS, debt and financial ratios.
    Identifies financial strengths and weaknesses.
    Generates a company financial health report with Gemini AI.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        return run_fundamental_analysis(norm_sym)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Fundamental analysis failed: {str(exc)}")


@router.get("/{symbol}/technical", response_model=TechnicalAnalysisResponse)
def get_technical_analysis(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)")
):
    """
    Technical Analysis Agent:
    Analyzes historical prices using SMA (20, 50, 200), EMA (12, 26, 50), RSI (14), and MACD.
    Identifies bullish and bearish signals.
    Generates an interactive Plotly technical chart.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        return run_technical_analysis(norm_sym)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Technical analysis failed: {str(exc)}")


@router.get("/{symbol}/news-sentiment", response_model=NewsSentimentResponse)
@router.get("/{symbol}/sentiment", response_model=NewsSentimentResponse)
def get_news_sentiment_analysis(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)")
):
    """
    News & Sentiment Agent:
    Retrieves real-time financial news via Finnhub/market feeds (headlines, summaries, source, URL, date).
    Classifies news as Positive, Negative or Neutral with sentiment scores.
    Generates an executive news summary with Gemini AI.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        return run_news_sentiment_analysis(norm_sym)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"News & sentiment analysis failed: {str(exc)}")


@router.get("/{symbol}/risk", response_model=RiskAnalysisResponse)
def get_risk_analysis(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)")
):
    """
    Risk Analysis Agent:
    Calculates stock volatility, beta (vs SPY), maximum drawdown, and standard deviation.
    Identifies financial and market risks.
    Generates a 0-100 risk score and classifies as Low, Moderate, or High.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        return run_risk_analysis(norm_sym)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Risk analysis failed: {str(exc)}")


@router.get("/{symbol}/all", response_model=MultiAgentSummaryResponse)
def get_all_agents_analysis(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)"),
    query: Optional[str] = Query(None, description="Optional natural-language research request"),
    max_retries: int = Query(2, ge=0, le=5, description="Max retries per failed agent step"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Full Multi-Agent Orchestration via LangGraph Supervisor:
    Runs all 4 analysis agents via StateGraph, validates outputs, generates consolidated report,
    and saves research history to PostgreSQL.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        result = run_full_multi_agent_analysis(
            norm_sym,
            research_request=query,
            max_retries=max_retries,
        )
        uid = current_user.id if current_user else None
        result.history_id = save_research_record(db=db, result=result, user_id=uid)
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Multi-agent synthesis failed: {str(exc)}")


@router.get("/{symbol}/supervisor", response_model=MultiAgentSummaryResponse)
def get_supervisor_analysis(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)"),
    query: Optional[str] = Query(None, description="Optional natural-language research request"),
    max_retries: int = Query(2, ge=0, le=5, description="Max retries per failed agent step"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    LangGraph Supervisor Agent:
    Orchestrates the StateGraph across Fundamental, Technical, News & Sentiment, and Risk agents,
    validates outputs, resolves cross-agent conflicts, computes Risk-Adjusted Conviction,
    generates 1-week prediction, compiles the institutional report, and stores history in PostgreSQL.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        result = run_langgraph_supervisor(
            norm_sym,
            research_request=query,
            max_retries=max_retries,
        )
        uid = current_user.id if current_user else None
        result.history_id = save_research_record(db=db, result=result, user_id=uid)
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"LangGraph supervisor failed: {str(exc)}")


@router.get("/{symbol}/validate", response_model=AgentOutputValidationReport)
def validate_agent_outputs(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)")
):
    """
    Validates all agent outputs (bounds, completeness, internal consistency)
    and identifies cross-agent conflicting findings with severity and resolutions.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        res = run_langgraph_supervisor(norm_sym)
        if res.validation_report is None:
            raise RuntimeError("Validation report was not produced.")
        return res.validation_report
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent validation failed: {str(exc)}")


@router.get("/{symbol}/report", response_model=ReportGenerationResponse)
def generate_stock_report(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Report Generation Agent:
    Produces a complete institutional equity research report (structured JSON sections,
    Markdown, printable HTML, source links, and data limitations) and stores it in PostgreSQL.
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        supervisor_res = run_langgraph_supervisor(norm_sym)
        uid = current_user.id if current_user else None
        save_research_record(db=db, result=supervisor_res, user_id=uid)
        if supervisor_res.generated_report is None:
            return run_report_generation_pipeline(norm_sym)
        return supervisor_res.generated_report
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(exc)}")


@router.get("/{symbol}/report/download")
def download_stock_report(
    symbol: str = Path(..., description="Stock ticker symbol (e.g. AAPL, MSFT)"),
    format: str = Query("pdf", pattern="^(md|html|pdf)$", description="Export format: 'pdf', 'md', or 'html'"),
    history_id: Optional[int] = Query(None, description="Optional saved history ID to export immediately"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Downloads the generated equity research report as binary PDF (.pdf), Markdown (.md), or HTML (.html).
    """
    try:
        norm_sym = _normalize_symbol(symbol)
        report = None
        if history_id is not None:
            uid = current_user.id if current_user else None
            saved = get_research_record(db=db, history_id=history_id, user_id=uid)
            if saved is not None and saved.generated_report is not None:
                report = saved.generated_report
        if report is None:
            report = run_report_generation_pipeline(norm_sym)

        if format == "pdf":
            pdf_bytes = render_report_pdf_bytes(report)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{norm_sym}_Research_Report.pdf"'},
            )
        if format == "html":
            return Response(
                content=report.html_report,
                media_type="text/html; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{norm_sym}_Research_Report.html"'},
            )
        return Response(
            content=report.markdown_report,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{norm_sym}_Research_Report.md"'},
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report download failed: {str(exc)}")
