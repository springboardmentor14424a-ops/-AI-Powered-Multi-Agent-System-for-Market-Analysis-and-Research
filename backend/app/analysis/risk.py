import math
from datetime import datetime, timezone
from typing import Literal

import pandas as pd
from pydantic import BaseModel

from .indicators import historical_volatility


class DrawdownPoint(BaseModel):
    date: str
    drawdown_pct: float


class DrawdownMetrics(BaseModel):
    max_drawdown_pct: float | None = None
    peak_date: str | None = None
    trough_date: str | None = None
    current_drawdown_pct: float | None = None
    detail: str


class RiskFlag(BaseModel):
    category: Literal["market", "financial", "sector", "data_quality", "conflict"]
    severity: Literal["low", "medium", "high"]
    title: str
    detail: str


class ScenarioCase(BaseModel):
    name: Literal["Bull Case", "Base Case", "Bear Case"]
    description: str
    implied_1m_range_pct: str


class RiskAnalysis(BaseModel):
    ticker: str
    symbol: str
    market: str
    source: str
    generated_at: datetime
    risk_level: Literal["low", "moderate", "high", "unknown"]
    risk_score: int
    volatility_annualized_pct: float | None = None
    volatility_level: str | None = None
    drawdown: DrawdownMetrics
    drawdown_series: list[DrawdownPoint] = []
    risk_flags: list[RiskFlag]
    conflicts: list[RiskFlag]
    missing_or_outdated: list[str]
    scenarios: list[ScenarioCase]
    summary: str
    limitations: list[str]


def compute_drawdown(close: pd.Series) -> DrawdownMetrics:
    if close is None or len(close.dropna()) < 2:
        return DrawdownMetrics(detail="Not enough price history to calculate maximum drawdown.")

    s = close.dropna().astype(float)
    running_peak = s.cummax()
    dd = (s - running_peak) / running_peak * 100.0
    trough_idx = dd.idxmin()
    max_dd = round(float(dd.loc[trough_idx]), 2)
    peak_slice = s.loc[:trough_idx]
    peak_idx = peak_slice.idxmax()
    current_dd = round(float(dd.iloc[-1]), 2)

    return DrawdownMetrics(
        max_drawdown_pct=max_dd,
        peak_date=str(peak_idx)[:10],
        trough_date=str(trough_idx)[:10],
        current_drawdown_pct=current_dd,
        detail=f"Maximum drawdown of {max_dd:.2f}% from {str(peak_idx)[:10]} peak to {str(trough_idx)[:10]} trough (currently {current_dd:.2f}% below peak).",
    )


def detect_cross_agent_conflicts(
    fundamental: dict | None,
    technical: dict | None,
    news: dict | None,
) -> list[RiskFlag]:
    conflicts: list[RiskFlag] = []
    trend = (technical or {}).get("trend")
    re_data = (fundamental or {}).get("revenue_and_earnings") or {}
    prof = (fundamental or {}).get("profitability") or {}
    debt = (fundamental or {}).get("debt_and_stability") or {}
    earnings_growth = re_data.get("earnings_growth")
    net_margin = prof.get("net_margin")
    debt_to_eq = debt.get("debt_to_equity")

    if trend == "Uptrend":
        if earnings_growth is not None and earnings_growth < -0.05:
            conflicts.append(
                RiskFlag(
                    category="conflict",
                    severity="medium",
                    title="Technical uptrend vs. declining earnings",
                    detail=f"Price trend is Uptrend, but YoY earnings declined by {earnings_growth * 100:.1f}%.",
                )
            )
        if net_margin is not None and net_margin < 0:
            conflicts.append(
                RiskFlag(
                    category="conflict",
                    severity="medium",
                    title="Technical uptrend vs. negative net margin",
                    detail=f"Price trend is Uptrend despite negative net margin ({net_margin * 100:.1f}%).",
                )
            )
        if debt_to_eq is not None and debt_to_eq > 2.5:
            conflicts.append(
                RiskFlag(
                    category="conflict",
                    severity="medium",
                    title="Technical uptrend vs. high leverage",
                    detail=f"Price trend is Uptrend while Debt-to-Equity is elevated at {debt_to_eq:.2f}.",
                )
            )

    overall_news = (news or {}).get("overall_sentiment")
    if trend == "Uptrend" and overall_news == "negative":
        conflicts.append(
            RiskFlag(
                category="conflict",
                severity="medium",
                title="Technical uptrend vs. negative news sentiment",
                detail="Technical indicators show an Uptrend while recent news sentiment is predominantly negative.",
            )
        )
    elif trend == "Downtrend" and overall_news == "positive":
        conflicts.append(
            RiskFlag(
                category="conflict",
                severity="medium",
                title="Technical downtrend vs. positive news sentiment",
                detail="Price trend is Downtrend while recent news sentiment is predominantly positive.",
            )
        )

    if (news or {}).get("conflicting_reports"):
        conflicts.append(
            RiskFlag(
                category="conflict",
                severity="low",
                title="Conflicting news reports",
                detail=(news or {}).get("conflict_summary")
                or "Recent news contains both positive and negative headlines.",
            )
        )

    return conflicts


def _build_scenarios(vol_ann: float | None) -> list[ScenarioCase]:
    if vol_ann is None or math.isnan(vol_ann):
        return [
            ScenarioCase(
                name="Bull Case",
                description="Earnings beat expectations and market momentum remains supportive.",
                implied_1m_range_pct="Unavailable (insufficient volatility history)",
            ),
            ScenarioCase(
                name="Base Case",
                description="Business performance and valuation remain broadly in line with recent trends.",
                implied_1m_range_pct="Unavailable (insufficient volatility history)",
            ),
            ScenarioCase(
                name="Bear Case",
                description="Margin pressure, macro headwinds, or negative news trigger a drawdown.",
                implied_1m_range_pct="Unavailable (insufficient volatility history)",
            ),
        ]

    # Approximate 1-month (21 trading days) 1-sigma move from annualized volatility
    sigma_1m = vol_ann / math.sqrt(12.0)
    return [
        ScenarioCase(
            name="Bull Case",
            description="Supportive earnings/news and favorable trend continuation (+0.5σ to +1.5σ).",
            implied_1m_range_pct=f"+{0.5 * sigma_1m:.1f}% to +{1.5 * sigma_1m:.1f}%",
        ),
        ScenarioCase(
            name="Base Case",
            description="Consolidation within normal historical volatility (-0.5σ to +0.5σ).",
            implied_1m_range_pct=f"-{0.5 * sigma_1m:.1f}% to +{0.5 * sigma_1m:.1f}%",
        ),
        ScenarioCase(
            name="Bear Case",
            description="Adverse catalyst, valuation compression, or risk-off selloff (-1.5σ to -0.5σ).",
            implied_1m_range_pct=f"-{1.5 * sigma_1m:.1f}% to -{0.5 * sigma_1m:.1f}%",
        ),
    ]


def analyze_risk(
    close_df: pd.DataFrame | None,
    ticker: str,
    symbol: str,
    market: str,
    fundamental: dict | None = None,
    technical: dict | None = None,
    news: dict | None = None,
) -> RiskAnalysis:
    flags: list[RiskFlag] = []
    missing: list[str] = []
    score = 20  # base baseline risk

    vol_ann: float | None = None
    vol_level: str | None = None
    drawdown = DrawdownMetrics(detail="Price history unavailable.")
    drawdown_series: list[DrawdownPoint] = []

    if close_df is not None and not close_df.empty and "close" in close_df.columns:
        close = close_df["close"].dropna()
        drawdown = compute_drawdown(close)
        if len(close) >= 2:
            s = close.astype(float)
            dd_pct = (s - s.cummax()) / s.cummax() * 100.0
            drawdown_series = [
                DrawdownPoint(date=str(idx)[:10], drawdown_pct=round(float(val), 2))
                for idx, val in dd_pct.items()
            ]
        vol_series = historical_volatility(close, window=20)
        valid_vol = vol_series.dropna()
        if not valid_vol.empty:
            vol_ann = round(float(valid_vol.iloc[-1]), 2)
            if vol_ann >= 40:
                vol_level = "high"
                score += 25
                flags.append(
                    RiskFlag(
                        category="market",
                        severity="high",
                        title="Elevated price volatility",
                        detail=f"20-day annualized volatility is {vol_ann:.1f}% (above 40%).",
                    )
                )
            elif vol_ann >= 25:
                vol_level = "moderate"
                score += 12
            else:
                vol_level = "low"
        else:
            missing.append("20-day historical volatility unavailable due to short price history.")

        if drawdown.max_drawdown_pct is not None and drawdown.max_drawdown_pct <= -35:
            score += 20
            flags.append(
                RiskFlag(
                    category="market",
                    severity="high",
                    title="Deep historical drawdown",
                    detail=drawdown.detail,
                )
            )
        elif drawdown.max_drawdown_pct is not None and drawdown.max_drawdown_pct <= -20:
            score += 10
            flags.append(
                RiskFlag(
                    category="market",
                    severity="medium",
                    title="Notable historical drawdown",
                    detail=drawdown.detail,
                )
            )
    else:
        missing.append("Historical price series unavailable for volatility and drawdown calculation.")

    # Fundamental & sector risk checks
    if fundamental is None:
        missing.append("Fundamental analysis output was unavailable.")
    else:
        debt = fundamental.get("debt_and_stability") or {}
        prof = fundamental.get("profitability") or {}
        re_data = fundamental.get("revenue_and_earnings") or {}
        dte = debt.get("debt_to_equity")
        eq = debt.get("stockholders_equity")
        nm = prof.get("net_margin")
        rev_g = re_data.get("revenue_growth")
        earn_g = re_data.get("earnings_growth")

        if eq is not None and eq < 0:
            score += 20
            flags.append(
                RiskFlag(
                    category="financial",
                    severity="high",
                    title="Negative stockholders' equity",
                    detail="Balance sheet shows negative equity, indicating elevated solvency risk.",
                )
            )
        elif dte is not None and dte > 2.0:
            score += 15
            flags.append(
                RiskFlag(
                    category="financial",
                    severity="high" if dte > 3.5 else "medium",
                    title="High financial leverage",
                    detail=f"Debt-to-Equity ratio is {dte:.2f} (above 2.0).",
                )
            )

        if nm is not None and nm < 0:
            score += 15
            flags.append(
                RiskFlag(
                    category="financial",
                    severity="high",
                    title="Unprofitable operations",
                    detail=f"Net profit margin is negative ({nm * 100:.1f}%).",
                )
            )

        if rev_g is not None and rev_g < 0 and earn_g is not None and earn_g < 0:
            score += 10
            flags.append(
                RiskFlag(
                    category="financial",
                    severity="medium",
                    title="Contracting revenue and earnings",
                    detail=f"Revenue ({rev_g * 100:.1f}%) and net income ({earn_g * 100:.1f}%) both declined YoY.",
                )
            )

        sector = fundamental.get("sector")
        if sector:
            flags.append(
                RiskFlag(
                    category="sector",
                    severity="low",
                    title=f"Sector exposure: {sector}",
                    detail=f"Performance is sensitive to {sector} industry cycles, competition, and regulatory shifts.",
                )
            )

        for dq in fundamental.get("data_quality_flags") or []:
            missing.append(dq)

    if news is None:
        missing.append("News and sentiment analysis was unavailable.")
    elif not news.get("available"):
        missing.append("No recent news articles were available from the provider.")
    elif news.get("overall_sentiment") == "negative":
        score += 10
        flags.append(
            RiskFlag(
                category="market",
                severity="medium",
                title="Negative news sentiment",
                detail=news.get("summary") or "Recent news headlines skew negative.",
            )
        )

    conflicts = detect_cross_agent_conflicts(fundamental, technical, news)
    if conflicts:
        score += min(15, 5 * len(conflicts))

    score = max(0, min(100, score))
    if vol_ann is None and fundamental is None:
        risk_level: Literal["low", "moderate", "high", "unknown"] = "unknown"
    elif score >= 65:
        risk_level = "high"
    elif score >= 35:
        risk_level = "moderate"
    else:
        risk_level = "low"

    summary_parts = [
        f"Overall risk assessed as {risk_level.upper()} (score {score}/100)."
    ]
    if vol_ann is not None:
        summary_parts.append(f"Annualized 20-day volatility is {vol_ann:.1f}%.")
    if drawdown.max_drawdown_pct is not None:
        summary_parts.append(f"Historical max drawdown is {drawdown.max_drawdown_pct:.1f}%.")
    if conflicts:
        summary_parts.append(f"Detected {len(conflicts)} cross-agent conflict(s).")

    return RiskAnalysis(
        ticker=ticker.strip().upper(),
        symbol=symbol,
        market=market,
        source="Derived from Yahoo Finance prices, financials, and news",
        generated_at=datetime.now(timezone.utc),
        risk_level=risk_level,
        risk_score=score,
        volatility_annualized_pct=vol_ann,
        volatility_level=vol_level,
        drawdown=drawdown,
        drawdown_series=drawdown_series,
        risk_flags=flags,
        conflicts=conflicts,
        missing_or_outdated=missing,
        scenarios=_build_scenarios(vol_ann),
        summary=" ".join(summary_parts),
        limitations=[
            "Scenario ranges are volatility-derived statistical illustrations, not price predictions.",
            "Historical volatility and drawdown do not guarantee future risk bounds.",
        ],
    )
