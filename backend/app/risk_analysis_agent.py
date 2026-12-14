from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional, List
import math
import re

import numpy as np
import pandas as pd


def _finite(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _records(data: Any) -> pd.DataFrame:
    """Normalize get_stock_data output, a DataFrame, or a list of OHLCV records."""
    if isinstance(data, pd.DataFrame):
        frame = data.copy()
    elif isinstance(data, list):
        frame = pd.DataFrame(data)
    elif isinstance(data, dict):
        raw = data.get("historical_data", data.get("prices", data.get("data")))
        if isinstance(raw, pd.DataFrame):
            frame = raw.copy()
        elif isinstance(raw, (list, dict)):
            frame = pd.DataFrame(raw)
        else:
            return pd.DataFrame()
    else:
        return pd.DataFrame()

    if frame.empty:
        return frame

    normalized = {str(c).strip().lower().replace(" ", "_"): c for c in frame.columns}
    close_col = next(
        (normalized[k] for k in ("adj_close", "adjusted_close", "close", "closing_price", "price")
         if k in normalized), None
    )
    if close_col is None:
        return pd.DataFrame()

    date_col = next(
        (normalized[k] for k in ("date", "datetime", "timestamp") if k in normalized), None
    )
    output = pd.DataFrame({
        "close": pd.to_numeric(frame[close_col], errors="coerce")
    })
    if date_col is not None:
        output["date"] = pd.to_datetime(frame[date_col], errors="coerce", utc=True)
    else:
        output["date"] = pd.NaT

    output = output.dropna(subset=["close"])
    output = output[output["close"] > 0]
    if output["date"].notna().any():
        output = output.sort_values("date")
    return output.reset_index(drop=True)


def _metric(obj: Any, aliases: List[str]) -> Optional[float]:
    wanted = {re.sub(r"[^a-z0-9]", "", x.lower()) for x in aliases}
    stack = [obj]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            for key, value in current.items():
                key_norm = re.sub(r"[^a-z0-9]", "", str(key).lower())
                if key_norm in wanted:
                    found = _finite(value)
                    if found is not None:
                        return found
                if isinstance(value, (dict, list)):
                    stack.append(value)
        elif isinstance(current, list):
            stack.extend(x for x in current if isinstance(x, (dict, list)))
    return None


def _text(obj: Any) -> str:
    return str(obj or "").lower()


def _rolling_series(frame: pd.DataFrame, window: int = 30) -> tuple[list, list]:
    if len(frame) < 3:
        return [], []
    close = frame["close"].astype(float)
    returns = close.pct_change()
    rolling_vol = returns.rolling(window=min(window, max(2, len(returns)-1))).std() * math.sqrt(252) * 100
    peak = close.cummax()
    drawdown = (close / peak - 1) * 100

    def date_label(i):
        value = frame.iloc[i]["date"]
        return value.strftime("%Y-%m-%d") if pd.notna(value) else str(i + 1)

    volatility_points = [
        {"date": date_label(i), "value": round(float(v), 3)}
        for i, v in enumerate(rolling_vol) if pd.notna(v) and math.isfinite(float(v))
    ]
    drawdown_points = [
        {"date": date_label(i), "value": round(float(v), 3)}
        for i, v in enumerate(drawdown) if pd.notna(v) and math.isfinite(float(v))
    ]
    return volatility_points, drawdown_points


def _historical_metrics(data: Any) -> Dict[str, Any]:
    frame = _records(data)
    if len(frame) < 3:
        return {
            "available": False, "observations": int(len(frame)),
            "annualized_volatility": None, "maximum_drawdown": None,
            "reason": "At least three valid closing prices are required."
        }

    returns = frame["close"].pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    if len(returns) < 2:
        return {
            "available": False, "observations": int(len(frame)),
            "annualized_volatility": None, "maximum_drawdown": None,
            "reason": "Insufficient valid daily returns."
        }

    daily_vol = float(returns.std(ddof=1))
    annual_vol = daily_vol * math.sqrt(252) * 100
    drawdown = (frame["close"] / frame["close"].cummax() - 1) * 100
    max_drawdown = float(drawdown.min())
    vol_series, dd_series = _rolling_series(frame, 30)
    dates = frame["date"].dropna()

    return {
        "available": True,
        "observations": int(len(frame)),
        "return_observations": int(len(returns)),
        "start_price": round(float(frame["close"].iloc[0]), 4),
        "end_price": round(float(frame["close"].iloc[-1]), 4),
        "daily_volatility": round(daily_vol * 100, 4),
        "annualized_volatility": round(annual_vol, 4),
        "maximum_drawdown": round(max_drawdown, 4),
        "data_start_date": dates.iloc[0].strftime("%Y-%m-%d") if len(dates) else None,
        "data_end_date": dates.iloc[-1].strftime("%Y-%m-%d") if len(dates) else None,
        "rolling_volatility": vol_series,
        "drawdown_series": dd_series,
        "method": "Standard deviation of daily returns annualized by sqrt(252); drawdown from running peak."
    }


def _beta_from_benchmark(stock_data: Any, benchmark_data: Any = None) -> Dict[str, Any]:
    stock = _records(stock_data)
    bench = _records(benchmark_data) if benchmark_data is not None else pd.DataFrame()
    if stock.empty or bench.empty or stock["date"].isna().all() or bench["date"].isna().all():
        return {"available": False, "value": None, "benchmark": "SPY",
                "reason": "Aligned stock and benchmark price history was not available."}

    stock = stock.dropna(subset=["date"]).drop_duplicates("date").set_index("date")["close"].pct_change()
    bench = bench.dropna(subset=["date"]).drop_duplicates("date").set_index("date")["close"].pct_change()
    joined = pd.concat([stock.rename("stock"), bench.rename("benchmark")], axis=1).dropna()
    if len(joined) < 20 or joined["benchmark"].var() == 0:
        return {"available": False, "value": None, "benchmark": "SPY",
                "reason": "At least 20 aligned return observations are required to estimate beta."}
    beta = joined["stock"].cov(joined["benchmark"]) / joined["benchmark"].var()
    return {"available": True, "value": round(float(beta), 3), "benchmark": "SPY",
            "observations": int(len(joined)),
            "interpretation": "Historical sensitivity estimate relative to SPY; not a stable or forward-looking measure."}


def _financial_risks(fundamental: dict) -> list:
    risks = []
    company = fundamental.get("company", {}) if isinstance(fundamental, dict) else {}
    metrics = company.get("metrics", {}) if isinstance(company, dict) else {}
    growth = company.get("growth", {}) if isinstance(company, dict) else {}

    net_margin = _finite(metrics.get("net_margin_percent"))
    revenue_growth = _finite(growth.get("revenue_growth_percent"))
    roe = _finite(metrics.get("roe_percent"))
    debt_equity = _finite(metrics.get("debt_to_equity_percent"))
    current_ratio = _finite(metrics.get("current_ratio"))

    checks = []
    if net_margin is not None and net_margin < 0:
        checks.append((True, "Declining or negative profitability", f"Latest net margin: {net_margin:.2f}%", "high"))
    if revenue_growth is not None and revenue_growth < 0:
        checks.append((True, "Negative revenue growth", f"Revenue growth: {revenue_growth:.2f}%", "medium"))
    if roe is not None and roe < 0:
        checks.append((True, "Negative return on equity", f"ROE: {roe:.2f}%", "medium"))
    if debt_equity is not None and debt_equity > 200:
        checks.append((True, "Elevated debt-to-equity", f"Debt-to-equity: {debt_equity:.2f}% (confirm provider units and sector norms)", "medium"))
    if current_ratio is not None and current_ratio < 1:
        checks.append((True, "Potential short-term liquidity pressure", f"Current ratio: {current_ratio:.2f}", "medium"))
    for condition, title, evidence, severity in checks:
        if condition:
            risks.append({"category": "Financial", "title": title, "evidence": evidence,
                          "severity": severity, "source": "Fundamental Analysis Agent"})
    return risks


def _conflicts(fundamental: dict, technical: dict, news: dict) -> list:
    conflicts = []
    trend = _text(technical.get("trend"))
    summaries = fundamental.get("analysis_summary", [])
    fund_text = _text(summaries) + " " + _text(fundamental.get("company", {}).get("metrics", {})) + " " + _text(fundamental.get("company", {}).get("growth", {}))
    positive_technical = any(x in trend for x in ("upward", "bullish", "positive"))
    negative_technical = any(x in trend for x in ("downward", "bearish", "negative"))
    net_margin = _metric(fundamental, ["net_margin_percent"])
    revenue_growth = _metric(fundamental, ["revenue_growth_percent"])
    negative_fundamental = (net_margin is not None and net_margin < 0) or (revenue_growth is not None and revenue_growth < 0) or any(x in fund_text for x in ("decreased", "negative", "declined"))
    positive_fundamental = (net_margin is not None and net_margin > 0 and revenue_growth is not None and revenue_growth > 0) or "increased" in fund_text

    if positive_technical and negative_fundamental:
        conflicts.append({
            "type": "Technical vs Fundamental", "severity": "high",
            "left_agent": "Technical Analysis", "left_signal": f"{technical.get('trend', 'Positive trend')}",
            "right_agent": "Fundamental Analysis", "right_signal": "Weakening profitability or growth",
            "message": "Technical price momentum is positive, while available fundamental metrics or summaries indicate weakening business performance.",
            "why_it_matters": "Price momentum and business performance may be moving in different directions."
        })
    elif negative_technical and positive_fundamental:
        conflicts.append({
            "type": "Technical vs Fundamental", "severity": "medium",
            "left_agent": "Technical Analysis", "left_signal": f"{technical.get('trend', 'Negative trend')}",
            "right_agent": "Fundamental Analysis", "right_signal": "Positive profitability or growth",
            "message": "Technical trend is negative while available fundamental indicators appear positive.",
            "why_it_matters": "Market pricing may not yet reflect reported business strength, or expectations may be changing."
        })

    counts = news.get("sentiment_summary", {}) if isinstance(news, dict) else {}
    pos = int(_finite(counts.get("positive")) or 0)
    neg = int(_finite(counts.get("negative")) or 0)
    if positive_technical and neg > pos:
        conflicts.append({
            "type": "Technical vs News & Sentiment", "severity": "medium",
            "left_agent": "Technical Analysis", "left_signal": "Positive price trend",
            "right_agent": "News & Sentiment", "right_signal": f"{neg} negative vs {pos} positive items",
            "message": "Price trend is positive, but negative news classifications outnumber positive ones.",
            "why_it_matters": "Market prices and headline tone may reflect different time horizons."
        })
    elif negative_technical and pos > neg:
        conflicts.append({
            "type": "Technical vs News & Sentiment", "severity": "low",
            "left_agent": "Technical Analysis", "left_signal": "Negative price trend",
            "right_agent": "News & Sentiment", "right_signal": f"{pos} positive vs {neg} negative items",
            "message": "Price trend is negative, but positive news classifications outnumber negative ones.",
            "why_it_matters": "Positive headlines may not yet be reflected in prices."
        })
    return conflicts


def run_risk_analysis(
    ticker: str,
    historical_data: Any,
    fundamental_analysis: Optional[Dict[str, Any]] = None,
    technical_analysis: Optional[Dict[str, Any]] = None,
    news_analysis: Optional[Dict[str, Any]] = None,
    sector_risks: Optional[List[str]] = None,
    benchmark_data: Any = None,
    source_metadata: Optional[dict] = None
) -> Dict[str, Any]:
    ticker = str(ticker or "").strip().upper()
    if not ticker:
        raise ValueError("Ticker symbol is required.")

    fundamental = fundamental_analysis or {}
    technical = technical_analysis or {}
    news = news_analysis or {}
    metrics = _historical_metrics(historical_data)
    beta = _beta_from_benchmark(historical_data, benchmark_data)

    findings = _financial_risks(fundamental)
    if metrics.get("available"):
        vol = metrics["annualized_volatility"]
        dd = metrics["maximum_drawdown"]
        if vol >= 60:
            findings.append({"category": "Market", "title": "High historical price volatility",
                             "evidence": f"Annualized volatility: {vol:.2f}%", "severity": "high",
                             "source": "Historical price data"})
        elif vol >= 30:
            findings.append({"category": "Market", "title": "Elevated historical price volatility",
                             "evidence": f"Annualized volatility: {vol:.2f}%", "severity": "high",
                             "source": "Historical price data"})
        if dd <= -30:
            findings.append({"category": "Market", "title": "Large historical peak-to-trough decline",
                             "evidence": f"Maximum drawdown: {dd:.2f}%", "severity": "high",
                             "source": "Historical price data"})
        elif dd <= -15:
            findings.append({"category": "Market", "title": "Meaningful historical drawdown",
                             "evidence": f"Maximum drawdown: {dd:.2f}%", "severity": "medium",
                             "source": "Historical price data"})

    for risk in sector_risks or []:
        findings.append({"category": "Sector", "title": str(risk),
                         "evidence": "Sector monitoring consideration; validate against current company disclosures.",
                         "severity": "medium", "source": "Sector context"})

    trend = _text(technical.get("trend"))
    if any(x in trend for x in ("downward", "bearish", "negative")):
        findings.append({"category": "Technical", "title": "Bearish technical trend",
                         "evidence": f"Technical agent trend: {technical.get('trend')}",
                         "severity": "medium", "source": "Technical Analysis Agent"})

    counts = news.get("sentiment_summary", {}) if isinstance(news, dict) else {}
    negative_news = int(_finite(counts.get("negative")) or 0)
    positive_news = int(_finite(counts.get("positive")) or 0)
    if negative_news > positive_news:
        findings.append({"category": "News", "title": "Negative news classifications exceed positive",
                         "evidence": f"{negative_news} negative, {positive_news} positive items.",
                         "severity": "medium", "source": "News & Sentiment Agent"})

    conflicts = _conflicts(fundamental, technical, news)
    quality = []
    if not metrics.get("available"):
        quality.append({"severity": "high", "message": metrics.get("reason", "Historical price data unavailable.")})
    if not fundamental:
        quality.append({"severity": "medium", "message": "Fundamental analysis output was not available."})
    if not technical:
        quality.append({"severity": "medium", "message": "Technical analysis output was not available."})
    if not news or news.get("status") == "no_data":
        quality.append({"severity": "low", "message": "Recent news or sentiment data was unavailable."})

    metadata = source_metadata or {}
    end_date = metrics.get("data_end_date") or metadata.get("data_end_date")
    if end_date:
        parsed = pd.to_datetime(end_date, utc=True, errors="coerce")
        if pd.notna(parsed):
            age = (datetime.now(timezone.utc) - parsed.to_pydatetime()).days
            if age > 120:
                quality.append({"severity": "high", "message": f"Historical market data ends approximately {age} days ago."})

    total_inputs = 4
    available_inputs = sum([
        bool(metrics.get("available")),
        bool(fundamental),
        bool(technical),
        bool(news and news.get("status") != "no_data")
    ])
    reliability = round(available_inputs / total_inputs * 100)
    if quality:
        reliability = max(0, reliability - min(30, 5 * len(quality)))
    if reliability >= 85:
        reliability_label = "Good"
    elif reliability >= 65:
        reliability_label = "Fair"
    else:
        reliability_label = "Limited"

    high = sum(x["severity"] == "high" for x in findings)
    medium = sum(x["severity"] == "medium" for x in findings)
    if high >= 2:
        overall = "High Risk"
    elif high == 1 or medium >= 2 or conflicts:
        overall = "Moderate Risk"
    elif metrics.get("available") and reliability >= 65:
        overall = "Lower Observed Risk"
    else:
        overall = "Undetermined"

    company = fundamental.get("company", {}) if isinstance(fundamental, dict) else {}
    sentiment_total = sum(int(_finite(v) or 0) for v in counts.values()) if isinstance(counts, dict) else 0
    sentiment_label = "Mixed"
    if sentiment_total:
        if negative_news > positive_news:
            sentiment_label = "Negative"
        elif positive_news > negative_news:
            sentiment_label = "Positive"
        else:
            sentiment_label = "Neutral"

    scenarios = [
        {"scenario": "Upside Case", "risk_level": "Conditional",
         "description": "Revenue growth, profitability and operating cash flow improve; positive developments are sustained.",
         "monitor": "Margins, cash flow, company guidance, earnings delivery and price/volume confirmation."},
        {"scenario": "Base Case", "risk_level": "Uncertain",
         "description": "Current business and market conditions continue broadly without a material positive or negative surprise.",
         "monitor": "Quarterly results, valuation, market trend, debt and new company disclosures."},
        {"scenario": "Downside Case", "risk_level": "Elevated",
         "description": "Margins weaken, demand slows, regulatory pressure increases or broader markets decline.",
         "monitor": "Revenue growth, margins, leverage, negative announcements and further drawdown."}
    ]
    if conflicts:
        scenarios[1]["risk_level"] = "Conflicting Signals"

    return {
        "ticker": ticker,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "company": {
            "name": company.get("company_name") or ticker,
            "sector": company.get("sector") or "Sector unavailable",
            "industry": company.get("industry") or "Industry unavailable",
            "exchange": metadata.get("market") or "Exchange unavailable"
        },
        "overall_risk_assessment": overall,
        "summary": (
            f"{ticker} has {overall.lower()} based on supplied historical data and research-agent outputs. "
            f"{len(findings)} risk factors and {len(conflicts)} cross-agent conflicts were identified."
        ),
        "historical_risk_metrics": metrics,
        "beta": beta,
        "data_reliability": {"score": reliability, "label": reliability_label,
                             "available_agent_inputs": available_inputs, "expected_agent_inputs": total_inputs},
        "risk_factors": findings,
        "risk_findings": findings,
        "agent_comparison": {
            "technical": {"signal": technical.get("trend") or "Unavailable",
                          "summary": technical.get("summary") or technical.get("conditions") or "Technical output unavailable."},
            "fundamental": {"signal": "Negative" if _financial_risks(fundamental) else "Available" if fundamental else "Unavailable",
                            "summary": fundamental.get("analysis_summary") or "Fundamental output unavailable."},
            "news": {"signal": sentiment_label if sentiment_total else "Unavailable",
                     "summary": news.get("analysis_summary") or "News and sentiment output unavailable.",
                     "sentiment_summary": counts}
        },
        "cross_agent_conflicts": conflicts,
        "data_quality_issues": quality,
        "alternative_scenarios": scenarios,
        "uncertainty_and_limitations": [
            "Volatility and drawdown describe the supplied historical period and do not predict future losses.",
            "Beta is only shown when sufficient dated stock and benchmark returns can be aligned.",
            "Data reliability is a completeness indicator for the four inputs, not a guarantee of source accuracy.",
            "Sector risks are monitoring considerations and are not independently verified in this module.",
            "Agent conflict detection uses available summaries and numeric metrics; nuanced disagreements may be missed.",
            "Automated news sentiment can miss context, sarcasm, negation and the materiality of an announcement."
        ],
        "disclaimer": "Informational research support only; not investment advice or a stock-price forecast.",
        "source_metadata": metadata
    }
