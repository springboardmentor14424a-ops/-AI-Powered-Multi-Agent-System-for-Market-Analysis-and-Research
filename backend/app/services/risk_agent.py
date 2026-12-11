import asyncio
from typing import Any, Dict, List, Optional
import numpy as np


def _compute_max_drawdown_pct(ohlcv: List[Dict[str, Any]]) -> Optional[float]:
    closes = []
    for row in ohlcv or []:
        val = row.get("Close") if "Close" in row else row.get("close")
        try:
            if val is not None:
                closes.append(float(val))
        except (TypeError, ValueError):
            continue
    if len(closes) < 2:
        return None
    arr = np.array(closes, dtype=float)
    running_max = np.maximum.accumulate(arr)
    drawdowns = (arr - running_max) / np.where(running_max == 0, np.nan, running_max)
    min_dd = float(np.nanmin(drawdowns)) * 100.0
    return round(abs(min_dd), 2) if np.isfinite(min_dd) else None


def analyze_risks(
    ticker: str,
    market: str = "NSE",
    risk_tolerance: str = "Moderate",
    bundle: Optional[Dict[str, Any]] = None,
    fundamental_result: Optional[Dict[str, Any]] = None,
    technical_result: Optional[Dict[str, Any]] = None,
    news_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    fund = fundamental_result or {}
    tech = technical_result or {}
    news = news_result or {}

    risk_factors: List[str] = []
    conflicts: List[str] = []
    limitations: List[str] = [
        "Historical volatility and drawdown do not guarantee future downside bounds.",
        "Automated headline sentiment does not capture full regulatory filings or macro shocks.",
    ]

    # 1. Volatility & Drawdown Risk
    vol_pct = (tech.get("volatility") or {}).get("annualized_percent")
    stability = (tech.get("volatility") or {}).get("stability", "unknown")
    max_dd_pct = _compute_max_drawdown_pct((bundle or {}).get("ohlcv") or [])

    if isinstance(vol_pct, (int, float)):
        if vol_pct > 35:
            risk_factors.append(f"High annualized price volatility ({vol_pct:.2f}%).")
        elif vol_pct > 20:
            risk_factors.append(f"Moderate annualized price volatility ({vol_pct:.2f}%).")
    else:
        limitations.append("Volatility metrics unavailable due to insufficient OHLCV history.")

    if isinstance(max_dd_pct, (int, float)) and max_dd_pct >= 15.0:
        risk_factors.append(f"Observed peak-to-trough drawdown of {max_dd_pct:.2f}% in lookback window.")

    # 2. Fundamental & Balance-Sheet Risks
    ratios = fund.get("ratios_and_metrics") or {}
    dte = ratios.get("debt_to_equity")
    pe = ratios.get("pe_ratio")
    if isinstance(dte, (int, float)) and dte > 1.5:
        risk_factors.append(f"Elevated leverage with Debt-to-Equity at {dte}.")
    if isinstance(pe, (int, float)) and pe > 45:
        risk_factors.append(f"Rich trailing valuation multiple (P/E: {pe}x) increases multiple-compression risk.")
    if fund.get("missing_fields"):
        limitations.append(
            f"Fundamental data gaps detected for: {', '.join(fund['missing_fields'])}."
        )

    # 3. Cross-Agent Conflict Detection
    tech_trend = tech.get("trend_signal", "")
    fund_verdict = fund.get("ml_verdict", "")
    news_sent = news.get("overall_sentiment", "Neutral")

    if "Upward" in tech_trend and "Weak" in fund_verdict:
        conflicts.append(
            "Technical momentum is upward while fundamental valuation/growth screens weak."
        )
    if "Downward" in tech_trend and "Strong" in fund_verdict:
        conflicts.append(
            "Fundamentals appear strong, but near-term technical trend remains downward/mixed."
        )
    if news_sent == "Negative" and "Upward" in tech_trend:
        conflicts.append(
            "Recent news sentiment skews negative despite positive technical price trend."
        )

    # 4. Overall Risk Score & Level
    score = 35
    if isinstance(vol_pct, (int, float)):
        score += 25 if vol_pct > 35 else (12 if vol_pct > 20 else 0)
    if isinstance(max_dd_pct, (int, float)) and max_dd_pct > 20:
        score += 15
    if isinstance(dte, (int, float)) and dte > 1.5:
        score += 10
    if news_sent == "Negative":
        score += 10
    if conflicts:
        score += 5
    score = max(10, min(95, score))

    risk_level = "High" if score >= 65 else ("Moderate" if score >= 40 else "Low")

    # 5. Scenario Analysis
    latest_close = (tech.get("indicators") or {}).get("latest_close")
    vol_decimal = (float(vol_pct) / 100.0) if isinstance(vol_pct, (int, float)) else 0.25
    scenarios = {
        "bull_case": {
            "assumption": "Earnings/revenue momentum holds and technical support levels remain intact.",
            "estimated_30d_move_pct": round(vol_decimal * 0.45 * 100, 2),
            "target_price": round(latest_close * (1 + vol_decimal * 0.45), 2) if latest_close else None,
        },
        "base_case": {
            "assumption": "Range-bound consolidation near moving averages with steady sector performance.",
            "estimated_30d_move_pct": round(vol_decimal * 0.08 * 100, 2),
            "target_price": round(latest_close * (1 + vol_decimal * 0.08), 2) if latest_close else None,
        },
        "bear_case": {
            "assumption": "Macro or earnings headwinds trigger multiple compression and support breakdown.",
            "estimated_30d_move_pct": round(-vol_decimal * 0.50 * 100, 2),
            "target_price": round(latest_close * (1 - vol_decimal * 0.50), 2) if latest_close else None,
        },
    }

    if not risk_factors:
        risk_factors.append("No extreme leverage or volatility anomalies flagged in available window.")

    return {
        "status": "success",
        "ticker": ticker,
        "market": market,
        "user_risk_tolerance": risk_tolerance,
        "risk_level": risk_level,
        "risk_score": score,
        "volatility_percent": vol_pct,
        "stability": stability,
        "max_drawdown_percent": max_dd_pct,
        "risk_factors": risk_factors,
        "conflicting_findings": conflicts,
        "scenarios": scenarios,
        "limitations": limitations,
        "summary": (
            f"Overall Risk: {risk_level} ({score}/100) for {ticker} "
            f"(User tolerance: {risk_tolerance}). {len(conflicts)} cross-agent conflict(s) detected."
        ),
    }


async def run_risk_agent_async(**kwargs) -> Dict[str, Any]:
    return await asyncio.to_thread(analyze_risks, **kwargs)


run_risk_agent = analyze_risks