import asyncio
from datetime import datetime, timezone
import logging
from typing import Any, Dict

from app.services.fundamental_agent import analyze_fundamentals
from app.services.news_agent import analyze_stock_news
from app.services.report_agent import generate_research_report
from app.services.risk_agent import analyze_risks
from app.services.technical_agent import analyze_technicals

logger = logging.getLogger(__name__)


def _safe_call(fn, fallback: Dict[str, Any], *args, **kwargs) -> Dict[str, Any]:
    try:
        res = fn(*args, **kwargs)
        return res if isinstance(res, dict) else {**fallback, "data": res}
    except Exception as exc:
        logger.warning("Sub-agent %s failed: %s", getattr(fn, "__name__", fn), exc)
        return {**fallback, "status": "error", "message": str(exc)}


def generate_full_research_report(
    ticker_symbol: str,
    period: str = "6mo",
    market: str = "NSE",
    risk_tolerance: str = "Moderate",
) -> Dict[str, Any]:
    fund = _safe_call(
        analyze_fundamentals,
        {"status": "error", "message": "Fundamental analysis unavailable."},
        ticker_symbol,
        market=market,
    )
    tech = _safe_call(
        analyze_technicals,
        {"status": "error", "message": "Technical analysis unavailable."},
        ticker_symbol,
        period=period,
        market=market,
    )
    company_name = fund.get("company_name") or ticker_symbol
    news = _safe_call(
        analyze_stock_news,
        {
            "status": "error",
            "message": "News sentiment unavailable.",
            "overall_sentiment": "Neutral",
            "articles": [],
            "conflicts": [],
        },
        ticker_symbol,
        company_name=company_name,
        market=market,
    )
    risk = _safe_call(
        analyze_risks,
        {"status": "error", "message": "Risk analysis unavailable.", "risk_level": "Moderate", "risk_score": 50},
        ticker=ticker_symbol,
        market=market,
        risk_tolerance=risk_tolerance,
        fundamental_result=fund,
        technical_result=tech,
        news_result=news,
    )

    ratios = fund.get("ratios_and_metrics") or {}
    fund_text = (
        fund.get("message") or "Insufficient fundamental data."
        if fund.get("status") == "error"
        else (
            f"ML Health: {fund.get('ml_verdict', 'N/A')} ({fund.get('confidence_score', 'N/A')}%) | "
            f"P/E: {ratios.get('pe_ratio', 'N/A')} | "
            f"ROE: {ratios.get('roe_percent', 'N/A')}% | "
            f"D/E: {ratios.get('debt_to_equity', 'N/A')}"
        )
    )

    indicators = tech.get("indicators") or {}
    forecast = tech.get("forecast") or {}
    pred_prices = forecast.get("predicted_prices") or []
    last_pred = pred_prices[-1] if pred_prices else "N/A"
    horizon_days = forecast.get("horizon_days", "N/A")

    tech_text = (
        tech.get("message") or "Insufficient technical data."
        if tech.get("status") == "error"
        else (
            f"Close: {indicators.get('latest_close', 'N/A')} | "
            f"RSI: {indicators.get('rsi_14', 'N/A')} | "
            f"MACD: {indicators.get('macd', 'N/A')} | "
            f"Forecast ({horizon_days}d): {last_pred}"
        )
    )

    news_text = news.get("summary") or f"Sentiment: {news.get('overall_sentiment', 'Neutral')}"

    vol = tech.get("volatility") or {}
    risk_text = (
        risk.get("summary")
        if risk.get("status") == "success"
        else (
            "Insufficient data for volatility risk check."
            if tech.get("status") == "error"
            else f"Annual Volatility: {vol.get('annualized_percent', 'N/A')}% ({str(vol.get('stability', 'unknown')).upper()})"
        )
    )

    consolidated_report = generate_research_report(
        ticker=ticker_symbol,
        market=market,
        period=period,
        risk_tolerance=risk_tolerance,
        fundamental_result=fund,
        technical_result=tech,
        news_result=news,
        risk_result=risk,
    )

    is_strong_fund = fund.get("ml_verdict") == "Strong Fundamentals"
    is_upward_tech = "Upward" in (tech.get("trend_signal") or tech.get("summary") or "")
    conviction = "High Conviction Buy" if (is_strong_fund and is_upward_tech) else "Moderate / Hold"

    summary_combined = " ".join(
        part for part in [fund.get("explanation", ""), tech.get("summary", ""), news_text] if part
    ).strip()

    return {
        "report": {
            "company_name": company_name,
            "symbol": ticker_symbol,
            "market": market,
            "analysis_period": period,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "chart_series": tech.get("chart_series", []),
            "fundamental_details": fund,
            "technical_details": tech,
            "news_details": news,
            "risk_details": risk,
            "consolidated_report": consolidated_report,
            "cio_synthesis": {
                "conviction": conviction,
                "summary": summary_combined,
            },
            "agents": {
                "fundamental": fund_text,
                "technical": tech_text,
                "news": news_text,
                "risk": risk_text,
            },
        }
    }


async def generate_full_research_report_async(
    ticker_symbol: str,
    period: str = "6mo",
    market: str = "NSE",
    risk_tolerance: str = "Moderate",
) -> Dict[str, Any]:
    return await asyncio.to_thread(
        generate_full_research_report,
        ticker_symbol=ticker_symbol,
        period=period,
        market=market,
        risk_tolerance=risk_tolerance,
    )


async def run_task_with_status_guard(
    db,
    task_obj,
    ticker_symbol: str,
    period: str = "6mo",
    market: str = "NSE",
    risk_tolerance: str = "Moderate",
) -> Dict[str, Any]:
    """Ensures research_tasks never stays stuck in 'processing'."""
    status_out = "failed"
    try:
        task_obj.status = "processing"
        if hasattr(task_obj, "updated_at"):
            task_obj.updated_at = datetime.now(timezone.utc)
        db.commit()

        result = await generate_full_research_report_async(
            ticker_symbol=ticker_symbol,
            period=period,
            market=market,
            risk_tolerance=risk_tolerance,
        )
        status_out = "completed"
        return result
    except Exception as exc:
        logger.exception("Research task %s failed: %s", getattr(task_obj, "id", "?"), exc)
        raise
    finally:
        task_obj.status = status_out
        if hasattr(task_obj, "updated_at"):
            task_obj.updated_at = datetime.now(timezone.utc)
        db.commit()