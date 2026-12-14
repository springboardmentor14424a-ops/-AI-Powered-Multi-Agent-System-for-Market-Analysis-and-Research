from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

import numpy as np
import pandas as pd
import yfinance as yf

from forecast_agent import resolve_symbol

SECTOR_RISK_MAP = {
    "Technology": "Rapid innovation cycles, valuation sensitivity to interest rates, and global regulatory scrutiny.",
    "Financial Services": "Interest rate shifts, credit/NPA cycles, liquidity tightening, and central bank regulations.",
    "Energy": "Crude oil and commodity price swings, geopolitical supply shocks, and energy-transition policy shifts.",
    "Healthcare": "Clinical trial outcomes, patent cliffs, drug pricing controls, and strict regulatory approvals.",
    "Consumer Cyclical": "Inflation pressure on discretionary spending, supply chain costs, and demand slowdowns.",
    "Consumer Defensive": "Input cost inflation, margin compression, and intense private-label competition.",
    "Industrials": "Capex cycles, raw material inflation, and macroeconomic slowdown sensitivity.",
    "Communication Services": "High spectrum/infrastructure capex, subscriber churn, and regulatory tariff pressure.",
    "Basic Materials": "Cyclical global commodity demand, currency fluctuations, and environmental compliance costs.",
}


def compute_volatility_and_drawdown(close: pd.Series) -> Dict[str, Any]:
    """Compute annualized historical volatility and peak-to-trough maximum drawdown."""
    daily_returns = close.pct_change().dropna()
    annualized_vol_pct = round(float(daily_returns.std() * np.sqrt(252) * 100.0), 2)
    recent_30d_vol_pct = (
        round(float(daily_returns.tail(30).std() * np.sqrt(252) * 100.0), 2)
        if len(daily_returns) >= 15
        else annualized_vol_pct
    )

    # Peak-to-trough drawdown series: (Price / Running Peak) - 1
    running_peak = close.cummax()
    drawdown_series = (close / running_peak) - 1.0

    max_dd = float(drawdown_series.min())
    trough_idx = drawdown_series.idxmin()
    peak_idx = close.loc[:trough_idx].idxmax()
    current_dd = float(drawdown_series.iloc[-1])

    # Volatility regime
    if annualized_vol_pct >= 35:
        vol_regime = "High Volatility"
    elif annualized_vol_pct >= 20:
        vol_regime = "Moderate Volatility"
    else:
        vol_regime = "Low Volatility"

    return {
        "annualized_volatility_pct": annualized_vol_pct,
        "recent_30d_volatility_pct": recent_30d_vol_pct,
        "volatility_regime": vol_regime,
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "current_drawdown_pct": round(current_dd * 100.0, 2),
        "peak_date": peak_idx.strftime("%Y-%m-%d"),
        "trough_date": trough_idx.strftime("%Y-%m-%d"),
        "peak_price": round(float(close.loc[peak_idx]), 2),
        "trough_price": round(float(close.loc[trough_idx]), 2),
    }


def detect_agent_conflicts(
    fundamental_signal: Optional[str],
    technical_signal: Optional[str],
    news_sentiment_signal: Optional[str],
    forecast_growth_pct: Optional[float],
    news_has_conflict: bool = False,
) -> List[Dict[str, str]]:
    """Detect explicit disagreements across Fundamental, Technical, Forecast, and News agents."""
    conflicts: List[Dict[str, str]] = []

    fund = (fundamental_signal or "").lower()
    tech = (technical_signal or "").lower()
    news = (news_sentiment_signal or "").lower()

    # 1. Technical vs Fundamental conflict
    if "upward" in tech and ("weak" in fund or "unverified" in fund):
        conflicts.append({
            "pair": "Technical vs. Fundamental",
            "severity": "High",
            "detail": "Technicals show an Upward Trend, but Fundamentals are Weak/Unverified — rally may lack earnings support.",
        })
    elif "downside" in tech and "strong" in fund:
        conflicts.append({
            "pair": "Technical vs. Fundamental",
            "severity": "Moderate",
            "detail": "Fundamentals look Strong, but Technicals show a Downside Trend — market sentiment is currently opposing valuation.",
        })

    # 2. Forecast vs News Sentiment conflict
    if forecast_growth_pct is not None:
        if forecast_growth_pct >= 2.0 and "negative" in news:
            conflicts.append({
                "pair": "Price Forecast vs. News Sentiment",
                "severity": "High",
                "detail": f"Price forecast projects +{forecast_growth_pct}% growth, but recent News Sentiment is Negative.",
            })
        elif forecast_growth_pct <= -2.0 and "positive" in news:
            conflicts.append({
                "pair": "Price Forecast vs. News Sentiment",
                "severity": "Moderate",
                "detail": f"Price forecast projects {forecast_growth_pct}% dip despite Positive News Sentiment.",
            })

    # 3. Technical vs News conflict
    if "upward" in tech and "negative" in news:
        conflicts.append({
            "pair": "Technical vs. News Sentiment",
            "severity": "Moderate",
            "detail": "Price trend is Upward, but recent news coverage is predominantly Negative.",
        })
    elif "downside" in tech and "positive" in news:
        conflicts.append({
            "pair": "Technical vs. News Sentiment",
            "severity": "Moderate",
            "detail": "Price trend is Downside despite Positive news headlines.",
        })

    # 4. Internal News conflict
    if news_has_conflict:
        conflicts.append({
            "pair": "Internal News Coverage",
            "severity": "Moderate",
            "detail": "Recent financial news contains both positive and negative headlines for this stock.",
        })

    return conflicts


def build_alternative_scenarios(
    current_price: float,
    annualized_vol_pct: float,
    horizon_days: int = 21,
) -> List[Dict[str, Any]]:
    """Generate Bull, Base, and Bear 1-month scenarios scaled by historical volatility."""
    horizon_vol = (annualized_vol_pct / 100.0) * np.sqrt(horizon_days / 252.0)

    bull_price = round(current_price * (1 + horizon_vol), 2)
    base_price = round(current_price * (1 + 0.15 * horizon_vol), 2)
    bear_price = round(current_price * max(0.5, 1 - horizon_vol), 2)

    return [
        {
            "scenario": "Bull Case",
            "target_price": bull_price,
            "expected_move_pct": round(((bull_price - current_price) / current_price) * 100.0, 2),
            "trigger": "Positive earnings surprise, sector tailwinds, or sustained momentum breakout.",
        },
        {
            "scenario": "Base Case",
            "target_price": base_price,
            "expected_move_pct": round(((base_price - current_price) / current_price) * 100.0, 2),
            "trigger": "Company performs in line with consensus estimates and broader market trend.",
        },
        {
            "scenario": "Bear Case",
            "target_price": bear_price,
            "expected_move_pct": round(((bear_price - current_price) / current_price) * 100.0, 2),
            "trigger": "Margin compression, negative news shock, or broader market/sector drawdown.",
        },
    ]


def run_risk_analysis(
    symbol: str,
    market: str = "NSE",
    fundamental_signal: Optional[str] = None,
    technical_signal: Optional[str] = None,
    news_sentiment_signal: Optional[str] = None,
    forecast_growth_pct: Optional[float] = None,
    news_has_conflict: bool = False,
    news_article_count: Optional[int] = None,
) -> Dict[str, Any]:
    """Run comprehensive Module 6 Risk Analysis for a stock (standalone or inside LangGraph)."""
    resolved = resolve_symbol(symbol, market)
    ticker = yf.Ticker(resolved)

    hist = ticker.history(period="1y", auto_adjust=True)
    if hist is None or hist.empty or len(hist) < 30:
        raise ValueError(f"Insufficient historical price data to run risk analysis for {resolved}")

    close = hist["Close"].dropna().astype(float)
    current_price = round(float(close.iloc[-1]), 2)
    latest_price_date = close.index[-1].strftime("%Y-%m-%d")

    info = {}
    try:
        info = ticker.info or {}
    except Exception:
        info = {}

    company_name = info.get("shortName") or info.get("longName") or symbol.upper()
    sector = info.get("sector") or "Unknown"
    currency = info.get("currency") or ("INR" if market.upper() in ("NSE", "BSE") else "USD")

    # 1. Historical Volatility & Maximum Drawdown
    vol_dd = compute_volatility_and_drawdown(close)

    # 2. Financial & Sector Risks + Missing/Outdated Data Detection
    financial_risks: List[str] = []
    data_gaps: List[str] = []

    pe_ratio = info.get("trailingPE")
    roe = info.get("returnOnEquity")
    profit_margin = info.get("profitMargins")
    debt_to_equity = info.get("debtToEquity")
    beta = info.get("beta")

    if pe_ratio is None:
        data_gaps.append("Trailing P/E ratio is missing from Yahoo Finance.")
    elif pe_ratio > 40:
        financial_risks.append(f"High Valuation Risk: Trailing P/E is elevated at {round(float(pe_ratio), 2)}.")
    elif pe_ratio < 0:
        financial_risks.append("Negative Earnings Risk: Company currently reports negative trailing earnings.")

    if roe is None:
        data_gaps.append("Return on Equity (ROE) is unavailable.")
    elif roe < 0.08:
        financial_risks.append(f"Low Profitability Efficiency: ROE is {round(float(roe) * 100, 2)}% (below 8%).")

    if profit_margin is None:
        data_gaps.append("Net Profit Margin data is missing.")
    elif profit_margin < 0.05:
        financial_risks.append(f"Thin Profit Margins: Net margin is {round(float(profit_margin) * 100, 2)}%.")

    if debt_to_equity is None:
        data_gaps.append("Debt-to-Equity ratio is unavailable.")
    elif debt_to_equity > 150:
        financial_risks.append(f"High Leverage Risk: Debt-to-Equity ratio is {round(float(debt_to_equity), 2)}%.")

    if beta is not None and beta > 1.3:
        financial_risks.append(f"High Market Sensitivity: Beta is {round(float(beta), 2)} (moves more sharply than the market).")

    if len(close) < 200:
        data_gaps.append(f"Short price history: Only {len(close)} trading days available in the past year.")

    if news_article_count is not None and news_article_count == 0:
        data_gaps.append("No recent financial news articles were found; sentiment reliability is limited.")

    sector_risk = SECTOR_RISK_MAP.get(
        sector,
        "Exposed to macroeconomic cycles, regulatory changes, and competitive margin pressures.",
    )

    # 3. Cross-Agent Conflict Detection
    agent_conflicts = detect_agent_conflicts(
        fundamental_signal=fundamental_signal,
        technical_signal=technical_signal,
        news_sentiment_signal=news_sentiment_signal,
        forecast_growth_pct=forecast_growth_pct,
        news_has_conflict=news_has_conflict,
    )

    # 4. Overall Risk Score (0-100) & Risk Rating
    risk_score = 20
    if vol_dd["annualized_volatility_pct"] >= 35:
        risk_score += 30
    elif vol_dd["annualized_volatility_pct"] >= 20:
        risk_score += 15

    if abs(vol_dd["max_drawdown_pct"]) >= 30:
        risk_score += 25
    elif abs(vol_dd["max_drawdown_pct"]) >= 15:
        risk_score += 12

    risk_score += min(len(financial_risks) * 8, 20)
    risk_score += min(len(agent_conflicts) * 8, 15)
    risk_score = min(risk_score, 100)

    if risk_score >= 65:
        overall_risk_level = "High"
    elif risk_score >= 40:
        overall_risk_level = "Moderate"
    else:
        overall_risk_level = "Low"

    # 5. Reliability Score based on missing data & agent conflicts
    reliability_score = max(30, 100 - (len(data_gaps) * 10) - (len(agent_conflicts) * 12))
    reliability_label = (
        "High Reliability" if reliability_score >= 80
        else "Moderate Reliability" if reliability_score >= 55
        else "Low Reliability (Verify Manually)"
    )

    # 6. Alternative Scenarios
    scenarios = build_alternative_scenarios(current_price, vol_dd["annualized_volatility_pct"])

    # 7. Uncertainty & Limitations
    limitations = [
        "Historical volatility and maximum drawdown reflect past market behavior and cannot predict black-swan events.",
        "Financial ratios from Yahoo Finance may lag the latest quarterly filings or contain incomplete fields.",
        "This risk profile is generated for research purposes only and does not constitute financial advice.",
    ]

    return {
        "symbol": symbol.strip().upper(),
        "resolved_symbol": resolved,
        "company_name": company_name,
        "market": market.strip().upper(),
        "sector": sector,
        "currency": currency,
        "current_price": current_price,
        "latest_price_date": latest_price_date,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "overall_risk_level": overall_risk_level,
        "risk_score": risk_score,
        "reliability_score": reliability_score,
        "reliability_label": reliability_label,
        "volatility_and_drawdown": vol_dd,
        "financial_risks": financial_risks,
        "sector_risk": sector_risk,
        "agent_conflicts": agent_conflicts,
        "missing_or_outdated_data": data_gaps,
        "alternative_scenarios": scenarios,
        "limitations": limitations,
    }