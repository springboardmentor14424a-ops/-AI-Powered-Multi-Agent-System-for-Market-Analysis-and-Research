from typing import TypedDict, Optional, List, Dict, Any

import numpy as np
import pandas as pd
import yfinance as yf
from langgraph.graph import StateGraph, START, END

from forecast_agent import run_price_forecast, resolve_symbol
from news_sentiment_agent import run_news_sentiment_analysis
from risk_analysis_agent import run_risk_analysis


class CompanyResearchState(TypedDict, total=False):
    # Inputs
    symbol: str
    market: str
    watchlist_name: str
    custom_label: Optional[str]
    horizon: str
    alert_threshold_pct: float

    # Node 1: Fundamental Snapshot
    resolved_symbol: str
    company_name: str
    sector: str
    currency: str
    fundamental_data: Dict[str, Any]
    fundamental_signal: str

    # Node 2: Technical Snapshot
    technical_data: Dict[str, Any]
    technical_signal: str

    # Node 3: Future Price Forecast (1W / 1M)
    forecast_data: Dict[str, Any]

    # Node 4: News & Sentiment Analysis
    news_sentiment_data: Dict[str, Any]
    news_sentiment_signal: str

    # Node 5: Risk Analysis & Cross-Agent Conflict Check
    risk_analysis_data: Dict[str, Any]

    # Node 6: Per-Company Label & Growth Alert
    company_tag: str
    risk_level: str
    alert_payload: Dict[str, Any]
    agent_summary: str
    execution_trace: List[str]
    error: Optional[str]


def fundamental_node(state: CompanyResearchState) -> Dict[str, Any]:
    """Node 1: Fetch core company profile and valuation health for labelling."""
    symbol = state["symbol"].strip().upper()
    market = state.get("market", "NSE").upper()
    resolved = resolve_symbol(symbol, market)
    trace = list(state.get("execution_trace", []))

    currency = "INR" if market in ("NSE", "BSE") or resolved.endswith((".NS", ".BO")) else "USD"
    company_name = state.get("custom_label") or symbol
    sector = "General"
    pe_ratio = None
    roe_pct = None
    profit_margin_pct = None

    try:
        info = yf.Ticker(resolved).info or {}
        fetched_name = info.get("shortName") or info.get("longName")
        if fetched_name and not state.get("custom_label"):
            company_name = fetched_name
        sector = info.get("sector") or sector
        currency = info.get("currency") or currency

        raw_pe = info.get("trailingPE")
        if raw_pe is not None and np.isfinite(raw_pe):
            pe_ratio = round(float(raw_pe), 2)

        raw_roe = info.get("returnOnEquity")
        if raw_roe is not None and np.isfinite(raw_roe):
            roe_pct = round(float(raw_roe) * 100.0, 2)

        raw_margin = info.get("profitMargins")
        if raw_margin is not None and np.isfinite(raw_margin):
            profit_margin_pct = round(float(raw_margin) * 100.0, 2)
    except Exception:
        pass

    score = 0
    if pe_ratio is not None and 0 < pe_ratio <= 30:
        score += 1
    if roe_pct is not None and roe_pct >= 12:
        score += 1
    if profit_margin_pct is not None and profit_margin_pct >= 10:
        score += 1

    if score >= 2:
        fundamental_signal = "Strong"
    elif score == 1:
        fundamental_signal = "Moderate"
    else:
        fundamental_signal = "Weak / Unverified"

    trace.append("fundamental_node")
    return {
        "resolved_symbol": resolved,
        "company_name": company_name,
        "sector": sector,
        "currency": currency,
        "fundamental_data": {
            "pe_ratio": pe_ratio,
            "roe_pct": roe_pct,
            "profit_margin_pct": profit_margin_pct,
            "sector": sector,
        },
        "fundamental_signal": fundamental_signal,
        "execution_trace": trace,
    }


def technical_node(state: CompanyResearchState) -> Dict[str, Any]:
    """Node 2: Compute SMA-20, SMA-50, and RSI-14 to determine trend direction."""
    resolved = state["resolved_symbol"]
    trace = list(state.get("execution_trace", []))

    hist = yf.Ticker(resolved).history(period="6mo", auto_adjust=True)
    if hist is None or hist.empty or len(hist) < 25:
        trace.append("technical_node")
        return {
            "technical_data": {"sma_20": None, "sma_50": None, "rsi_14": None},
            "technical_signal": "Mixed Signals",
            "execution_trace": trace,
        }

    close = hist["Close"].dropna().astype(float)
    latest_close = float(close.iloc[-1])
    sma_20 = round(float(close.rolling(20).mean().iloc[-1]), 2) if len(close) >= 20 else None
    sma_50 = round(float(close.rolling(50).mean().iloc[-1]), 2) if len(close) >= 50 else None

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    last_gain = float(gain.iloc[-1]) if pd.notna(gain.iloc[-1]) else 0.0
    last_loss = float(loss.iloc[-1]) if pd.notna(loss.iloc[-1]) else 0.0

    if last_loss == 0 and last_gain > 0:
        rsi_14 = 100.0
    elif last_loss == 0:
        rsi_14 = 50.0
    else:
        rs = last_gain / last_loss
        rsi_14 = round(100.0 - (100.0 / (1.0 + rs)), 2)

    bullish_pts = 0
    bearish_pts = 0

    if sma_20 is not None:
        if latest_close > sma_20:
            bullish_pts += 1
        else:
            bearish_pts += 1

    if sma_20 is not None and sma_50 is not None:
        if sma_20 > sma_50:
            bullish_pts += 1
        else:
            bearish_pts += 1

    if rsi_14 >= 55:
        bullish_pts += 1
    elif rsi_14 <= 45:
        bearish_pts += 1

    if bullish_pts >= 2:
        tech_signal = "Upward Trend"
    elif bearish_pts >= 2:
        tech_signal = "Downside Trend"
    else:
        tech_signal = "Mixed Signals"

    trace.append("technical_node")
    return {
        "technical_data": {
            "latest_close": round(latest_close, 2),
            "sma_20": sma_20,
            "sma_50": sma_50,
            "rsi_14": rsi_14,
        },
        "technical_signal": tech_signal,
        "execution_trace": trace,
    }


def forecast_node(state: CompanyResearchState) -> Dict[str, Any]:
    """Node 3: Run 1-Week or 1-Month price prediction and build combined graph series."""
    symbol = state["symbol"]
    market = state.get("market", "NSE")
    horizon = state.get("horizon", "1w")
    trace = list(state.get("execution_trace", []))

    forecast_result = run_price_forecast(symbol=symbol, market=market, horizon=horizon)
    trace.append("forecast_node")

    return {
        "forecast_data": forecast_result,
        "company_name": state.get("custom_label") or forecast_result["metadata"]["company_name"],
        "currency": forecast_result["metadata"]["currency"],
        "execution_trace": trace,
    }


def news_sentiment_node(state: CompanyResearchState) -> Dict[str, Any]:
    """Node 4: Analyze recent financial news, corporate events, and sentiment conflicts."""
    symbol = state["symbol"]
    market = state.get("market", "NSE")
    trace = list(state.get("execution_trace", []))

    try:
        res = run_news_sentiment_analysis(symbol=symbol, market=market, max_articles=8)
        news_data = {
            "overall_sentiment": res["overall_sentiment"],
            "sentiment_score": res["sentiment_score"],
            "sentiment_counts": res["sentiment_counts"],
            "total_articles": res["total_articles"],
            "has_conflict": res["conflicting_reports"]["has_conflict"],
            "conflict_note": res["conflicting_reports"]["note"],
            "uncertain_reports_count": res["uncertain_reports_count"],
            "event_breakdown": res["event_breakdown"],
            "top_events": [
                {
                    "title": e["title"],
                    "event_type": e["event_type"],
                    "sentiment": e["sentiment"],
                    "source": e["source"],
                    "url": e["url"],
                    "published_at": e["published_at"],
                }
                for e in res["key_corporate_events"][:3]
            ],
        }
        news_signal = res["overall_sentiment"]
    except Exception as exc:
        news_data = {
            "overall_sentiment": "Neutral / Mixed",
            "sentiment_score": 0.0,
            "sentiment_counts": {"positive": 0, "negative": 0, "neutral": 0},
            "total_articles": 0,
            "has_conflict": False,
            "conflict_note": f"News unavailable: {str(exc)}",
            "uncertain_reports_count": 0,
            "event_breakdown": {},
            "top_events": [],
        }
        news_signal = "Neutral / Mixed"

    trace.append("news_sentiment_node")
    return {
        "news_sentiment_data": news_data,
        "news_sentiment_signal": news_signal,
        "execution_trace": trace,
    }


def risk_analysis_node(state: CompanyResearchState) -> Dict[str, Any]:
    """Node 5: Evaluate volatility, max drawdown, data gaps, and cross-agent conflicts."""
    symbol = state["symbol"]
    market = state.get("market", "NSE")
    trace = list(state.get("execution_trace", []))

    forecast_growth = (
        state.get("forecast_data", {})
        .get("forecast_summary", {})
        .get("expected_growth_pct")
    )
    news_data = state.get("news_sentiment_data", {})

    try:
        risk_res = run_risk_analysis(
            symbol=symbol,
            market=market,
            fundamental_signal=state.get("fundamental_signal"),
            technical_signal=state.get("technical_signal"),
            news_sentiment_signal=state.get("news_sentiment_signal"),
            forecast_growth_pct=forecast_growth,
            news_has_conflict=news_data.get("has_conflict", False),
            news_article_count=news_data.get("total_articles"),
        )
    except Exception as exc:
        risk_res = {
            "overall_risk_level": "Moderate",
            "risk_score": 50,
            "reliability_score": 50,
            "reliability_label": "Moderate Reliability",
            "volatility_and_drawdown": {"max_drawdown_pct": None},
            "agent_conflicts": [],
            "missing_or_outdated_data": [f"Risk analysis fallback: {str(exc)}"],
        }

    trace.append("risk_analysis_node")
    return {
        "risk_analysis_data": risk_res,
        "execution_trace": trace,
    }


def label_and_alert_node(state: CompanyResearchState) -> Dict[str, Any]:
    """Node 6: Assign company-specific LangGraph label and generate growth/risk alert."""
    trace = list(state.get("execution_trace", []))
    forecast_data = state["forecast_data"]
    summary = forecast_data["forecast_summary"]
    meta = forecast_data["metadata"]

    company_name = state.get("company_name") or meta["company_name"]
    watchlist_name = state.get("watchlist_name") or "General Watchlist"
    horizon_label = meta["horizon_label"]
    currency_sign = "₹" if state.get("currency", "INR") == "INR" else "$"

    current_price = summary["current_price"]
    predicted_price = summary["predicted_price"]
    growth_pct = summary["expected_growth_pct"]
    vol_pct = summary["annualized_volatility_pct"]
    threshold = float(state.get("alert_threshold_pct", 2.0))

    fund_sig = state.get("fundamental_signal", "Moderate")
    tech_sig = state.get("technical_signal", "Mixed Signals")
    news_sig = state.get("news_sentiment_signal", "Neutral / Mixed")
    news_data = state.get("news_sentiment_data", {})
    news_score = news_data.get("sentiment_score", 0.0)
    has_conflict = news_data.get("has_conflict", False)

    risk_data = state.get("risk_analysis_data", {})
    agent_conflicts = risk_data.get("agent_conflicts", [])

    # Determine company-specific classification label
    if growth_pct >= threshold and tech_sig == "Upward Trend":
        company_tag = "High Growth Opportunity"
    elif growth_pct >= threshold:
        company_tag = "Bullish Growth Watch"
    elif growth_pct <= -threshold and tech_sig == "Downside Trend":
        company_tag = "High Downside Risk"
    elif growth_pct <= -threshold:
        company_tag = "Downside Risk Alert"
    elif fund_sig == "Strong" and growth_pct >= 0:
        company_tag = "Stable / Accumulate"
    else:
        company_tag = "Hold / Neutral"

    # Enrich label with News Sentiment context
    if has_conflict:
        company_tag = f"{company_tag} (Conflicting News)"
    elif news_score >= 0.2:
        company_tag = f"{company_tag} • Bullish News"
    elif news_score <= -0.2:
        company_tag = f"{company_tag} • Bearish News"

    # Prefer Risk Analysis Agent rating if available; fallback to volatility
    if risk_data.get("overall_risk_level"):
        risk_level = risk_data["overall_risk_level"]
    elif vol_pct >= 35:
        risk_level = "High"
    elif vol_pct >= 20:
        risk_level = "Moderate"
    else:
        risk_level = "Low"

    # Alert generation logic
    if growth_pct >= threshold:
        alert_type = "BULLISH_GROWTH"
        should_alert = True
        message = (
            f"[{watchlist_name}] {company_name} ({meta['symbol']}) is projected to grow "
            f"+{growth_pct}% in {horizon_label} ({currency_sign}{current_price} -> "
            f"{currency_sign}{predicted_price}). News: {news_sig}. Risk: {risk_level}. Label: {company_tag}."
        )
    elif growth_pct <= -threshold:
        alert_type = "DOWNSIDE_RISK"
        should_alert = True
        message = (
            f"[{watchlist_name}] {company_name} ({meta['symbol']}) is projected to dip "
            f"{growth_pct}% in {horizon_label} ({currency_sign}{current_price} -> "
            f"{currency_sign}{predicted_price}). News: {news_sig}. Risk: {risk_level}. Label: {company_tag}."
        )
    else:
        alert_type = "NEUTRAL_WATCH"
        should_alert = False
        sign = "+" if growth_pct >= 0 else ""
        message = (
            f"[{watchlist_name}] {company_name} ({meta['symbol']}) shows a mild "
            f"{sign}{growth_pct}% projected move in {horizon_label}, within the ±{threshold}% alert band. "
            f"News sentiment: {news_sig}. Risk: {risk_level}."
        )

    sign_str = "+" if growth_pct >= 0 else ""
    conflict_suffix = ""
    if agent_conflicts:
        conflict_suffix = f" Risk Agent flagged {len(agent_conflicts)} cross-agent conflict(s)."
    elif has_conflict:
        conflict_suffix = " Conflicting news reports detected."

    agent_summary = (
        f"{company_name} ({state.get('sector', 'General')}) is labelled '{company_tag}' "
        f"under watchlist '{watchlist_name}'. Fundamentals are {fund_sig}, technicals show "
        f"{tech_sig}, news sentiment is {news_sig} (score: {news_score}), overall risk is {risk_level}, "
        f"and the {horizon_label} forecast projects {sign_str}{growth_pct}% to "
        f"{currency_sign}{predicted_price} (Annualized Volatility: {vol_pct}%).{conflict_suffix}"
    )

    trace.append("label_and_alert_node")
    return {
        "company_tag": company_tag,
        "risk_level": risk_level,
        "alert_payload": {
            "should_alert": should_alert,
            "alert_type": alert_type,
            "horizon": meta["horizon"],
            "horizon_label": horizon_label,
            "current_price": current_price,
            "predicted_price": predicted_price,
            "expected_growth_pct": growth_pct,
            "company_tag": company_tag,
            "message": message,
        },
        "agent_summary": agent_summary,
        "execution_trace": trace,
    }


def _build_company_graph():
    builder = StateGraph(CompanyResearchState)
    builder.add_node("fundamental_node", fundamental_node)
    builder.add_node("technical_node", technical_node)
    builder.add_node("forecast_node", forecast_node)
    builder.add_node("news_sentiment_node", news_sentiment_node)
    builder.add_node("risk_analysis_node", risk_analysis_node)
    builder.add_node("label_and_alert_node", label_and_alert_node)

    builder.add_edge(START, "fundamental_node")
    builder.add_edge("fundamental_node", "technical_node")
    builder.add_edge("technical_node", "forecast_node")
    builder.add_edge("forecast_node", "news_sentiment_node")
    builder.add_edge("news_sentiment_node", "risk_analysis_node")
    builder.add_edge("risk_analysis_node", "label_and_alert_node")
    builder.add_edge("label_and_alert_node", END)

    return builder.compile()


COMPANY_LANGGRAPH = _build_company_graph()


def run_langgraph_for_company(
    symbol: str,
    market: str = "NSE",
    watchlist_name: str = "Default Watchlist",
    custom_label: Optional[str] = None,
    horizon: str = "1w",
    alert_threshold_pct: float = 2.0,
) -> Dict[str, Any]:
    """Execute the compiled LangGraph pipeline for a single company."""
    initial_state: CompanyResearchState = {
        "symbol": symbol.strip().upper(),
        "market": market.upper(),
        "watchlist_name": watchlist_name,
        "custom_label": custom_label,
        "horizon": horizon,
        "alert_threshold_pct": alert_threshold_pct,
        "execution_trace": [],
    }
    return COMPANY_LANGGRAPH.invoke(initial_state)


def run_langgraph_for_watchlist(
    watchlist_name: str,
    companies: List[Dict[str, Any]],
    horizon: str = "1w",
    alert_threshold_pct: float = 2.0,
) -> Dict[str, Any]:
    """
    Execute the LangGraph pipeline across all companies in a watchlist,
    returning individually labelled company cards and triggered alerts.
    """
    results: List[Dict[str, Any]] = []
    triggered_alerts: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []

    for comp in companies:
        sym = comp["symbol"]
        mkt = comp.get("market", "NSE")
        lbl = comp.get("company_label")
        try:
            state_out = run_langgraph_for_company(
                symbol=sym,
                market=mkt,
                watchlist_name=watchlist_name,
                custom_label=lbl,
                horizon=horizon,
                alert_threshold_pct=alert_threshold_pct,
            )
            company_card = {
                "symbol": state_out["symbol"],
                "resolved_symbol": state_out["resolved_symbol"],
                "company_label": state_out["company_name"],
                "market": state_out["market"],
                "sector": state_out["sector"],
                "currency": state_out["currency"],
                "watchlist_name": watchlist_name,
                "company_tag": state_out["company_tag"],
                "risk_level": state_out["risk_level"],
                "fundamental_signal": state_out["fundamental_signal"],
                "fundamental_data": state_out["fundamental_data"],
                "technical_signal": state_out["technical_signal"],
                "technical_data": state_out["technical_data"],
                "news_sentiment_signal": state_out["news_sentiment_signal"],
                "news_sentiment_data": state_out["news_sentiment_data"],
                "risk_analysis": state_out.get("risk_analysis_data", {}),
                "forecast": state_out["forecast_data"],
                "alert": state_out["alert_payload"],
                "agent_summary": state_out["agent_summary"],
                "execution_trace": state_out["execution_trace"],
            }
            results.append(company_card)

            if state_out["alert_payload"]["should_alert"]:
                triggered_alerts.append({
                    "symbol": state_out["symbol"],
                    "company_label": state_out["company_name"],
                    "market": state_out["market"],
                    "watchlist_name": watchlist_name,
                    **state_out["alert_payload"],
                })
        except Exception as exc:
            errors.append({"symbol": sym, "error": str(exc)})

    return {
        "watchlist_name": watchlist_name,
        "horizon": horizon,
        "alert_threshold_pct": alert_threshold_pct,
        "total_companies": len(companies),
        "analyzed_count": len(results),
        "alerts_triggered": len(triggered_alerts),
        "companies": results,
        "alerts": triggered_alerts,
        "errors": errors,
    }