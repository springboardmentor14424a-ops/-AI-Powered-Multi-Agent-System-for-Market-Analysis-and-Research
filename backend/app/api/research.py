from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.database import get_db
from app.models.preference import UserPreference
from app.models.task import ResearchTask
from app.models.user import User
from app.services.fundamental_agent import analyze_fundamentals
from app.services.market_data import (
    fetch_market_bundle,
    normalize_market,
    normalize_period,
    run_multi_agent_analysis,
)
from app.services.news_agent import analyze_stock_news
from app.services.technical_agent import analyze_technicals

router = APIRouter(prefix="/api/research", tags=["Research"])

PERIOD_TO_YF = {
    "1 Month": "1mo",
    "3 Months": "3mo",
    "6 Months": "6mo",
    "1 Year": "1y",
    "2 Years": "2y",
    "5 Years": "5y",
}


class ResearchRunRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=30)
    market: str | None = Field(default=None, max_length=50)
    analysis_period: str | None = Field(default=None, max_length=50)
    risk_tolerance: str | None = Field(default=None, max_length=50)


def _serialize_task(task: ResearchTask) -> dict:
    return {
        "id": task.id,
        "task_id": task.id,
        "ticker": task.ticker,
        "market": task.market,
        "analysis_period": task.analysis_period,
        "status": task.status,
        "summary": task.summary,
        "created_at": task.created_at.isoformat() if task.created_at else None,
    }


@router.get("/history")
@router.get("/tasks")
def get_research_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tasks = (
        db.query(ResearchTask)
        .filter(ResearchTask.user_id == current_user.id)
        .order_by(ResearchTask.created_at.desc())
        .all()
    )
    return {"tasks": [_serialize_task(t) for t in tasks]}


@router.post("/run", status_code=status.HTTP_201_CREATED)
def run_stock_research(
    payload: ResearchRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()

    raw_market = payload.market or (pref.preferred_market if pref else "NASDAQ")
    raw_period = payload.analysis_period or (pref.analysis_period if pref else "1 Year")
    raw_risk = payload.risk_tolerance or (
        getattr(pref, "risk_tolerance", None) if pref else "Moderate"
    )

    try:
        normalized_market = normalize_market(raw_market)
        period_label, _ = normalize_period(raw_period)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    clean_input_ticker = payload.ticker.strip().upper().removesuffix(".NS").removesuffix(".BO")
    if not clean_input_ticker:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ticker cannot be empty.")

    task = ResearchTask(
        user_id=current_user.id,
        ticker=clean_input_ticker,
        market=normalized_market,
        analysis_period=period_label,
        status="Processing",
        summary="Running multi-agent market data collection and analysis...",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    try:
        bundle = fetch_market_bundle(
            symbol=clean_input_ticker,
            market=normalized_market,
            period=period_label,
        )
        report = run_multi_agent_analysis(bundle=bundle, risk_tolerance=raw_risk or "Moderate")
        if not isinstance(report, dict):
            report = {}

        yf_symbol = bundle.get("symbol") or (
            f"{clean_input_ticker}.NS"
            if normalized_market == "NSE"
            else f"{clean_input_ticker}.BO"
            if normalized_market == "BSE"
            else clean_input_ticker
        )
        yf_period = PERIOD_TO_YF.get(period_label, "6mo")
        company_name = bundle.get("company_name") or report.get("company_name") or clean_input_ticker

        try:
            fund_res = analyze_fundamentals(yf_symbol)
        except Exception as exc:
            fund_res = {"status": "error", "message": f"Fundamental analysis error: {exc}"}

        try:
            tech_res = analyze_technicals(yf_symbol, yf_period)
        except Exception as exc:
            tech_res = {"status": "error", "message": f"Technical analysis error: {exc}"}

        try:
            news_res = analyze_stock_news(
                symbol=yf_symbol,
                company_name=company_name,
                market=normalized_market,
            )
        except Exception as exc:
            news_res = {
                "status": "error",
                "message": f"News analysis error: {exc}",
                "overall_sentiment": "Neutral",
                "articles": [],
                "conflicts": [],
            }

        report["fundamental_details"] = fund_res
        report["technical_details"] = tech_res
        report["news_details"] = news_res

        agents = report.get("agents")
        if not isinstance(agents, dict):
            agents = {}
        report["agents"] = agents

        if isinstance(fund_res, dict):
            if fund_res.get("status") == "error":
                agents["fundamental"] = fund_res.get("message", "Fundamental analysis unavailable.")
            else:
                ratios = fund_res.get("ratios_and_metrics") or {}
                verdict = fund_res.get("ml_verdict", "N/A")
                conf = fund_res.get("confidence_score", "N/A")
                agents["fundamental"] = (
                    f"ML Health: {verdict} ({conf}%) | "
                    f"P/E: {ratios.get('pe_ratio', 'N/A')} | "
                    f"P/B: {ratios.get('pb_ratio', 'N/A')} | "
                    f"ROE: {ratios.get('roe_percent', 'N/A')}% | "
                    f"D/E: {ratios.get('debt_to_equity', 'N/A')}"
                )

        if isinstance(tech_res, dict) and tech_res.get("status") == "success":
            ind = tech_res.get("indicators") or {}
            vol = tech_res.get("volatility") or {}
            fc = tech_res.get("forecast") or {}
            prices = fc.get("predicted_prices") or []
            last_forecast = prices[-1] if len(prices) > 0 else "N/A"
            horizon = fc.get("horizon_days", "N/A")

            agents["technical"] = (
                f"EMA(20): {ind.get('ema_20', 'N/A')} | "
                f"RSI(14): {ind.get('rsi_14', 'N/A')} | "
                f"MACD: {ind.get('macd', 'N/A')} | "
                f"{horizon}d Forecast: {last_forecast}"
            )
            if vol:
                agents["risk"] = (
                    f"Historical Volatility: {vol.get('annualized_percent', 'N/A')}% "
                    f"({str(vol.get('stability', 'N/A')).upper()})"
                )

        if isinstance(news_res, dict) and news_res.get("summary"):
            agents["news"] = news_res["summary"]

        cio = report.get("cio_synthesis") or {}
        summary_text = (
            cio.get("summary")
            or agents.get("fundamental")
            or f"Completed research analysis for {bundle.get('ticker') or clean_input_ticker}."
        )

        task.ticker = bundle.get("ticker") or clean_input_ticker
        task.status = "Completed"
        task.summary = str(summary_text)[:2000]
        db.commit()
        db.refresh(task)

        return {
            "task": _serialize_task(task) | {"symbol": yf_symbol},
            "report": report,
            "market_data": bundle,
        }

    except ValueError as exc:
        task.status = "Failed"
        task.summary = f"Validation error: {exc}"[:2000]
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    except Exception as exc:
        task.status = "Failed"
        task.summary = f"Research workflow failed: {exc}"[:2000]
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Research workflow failed: {exc}",
        ) from exc