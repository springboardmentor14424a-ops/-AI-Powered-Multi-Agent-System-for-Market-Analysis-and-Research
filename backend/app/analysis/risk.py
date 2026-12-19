"""Comprehensive Risk Analysis & Cross-Agent Reliability Engine (Module 6).

Evaluates:
1. Historical volatility (annualised & 20-day rolling, regime, 1-day 95% VaR, beta, VIX context)
2. Maximum drawdown (worst peak-to-trough decline, peak/trough dates, current drawdown from peak)
3. Financial & sector-related risks (leverage, margins, ROE, declining trends, valuation, macro sensitivity)
4. Conflicting findings across Technical, Fundamental, and Sentiment agents
5. Missing or outdated information across prices, fundamentals, macro indices, and news
6. Alternative Bull / Base / Bear scenarios calibrated to historical dispersion
7. Overall research reliability assessment, uncertainty, and analytical limitations
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import math
from typing import Any

import numpy as np
import pandas as pd

from ..data.macro import VolIndex
from ..data.prices import PriceData

RISK_DISCLAIMER = (
    "Risk metrics (historical volatility, drawdown, VaR, beta, and scenario ranges) are computed from "
    "past returns and third-party market feeds. Past dispersion cannot guarantee future loss limits, "
    "and external financial data may be delayed or incomplete."
)

# (annualised volatility upper bound, level, base score)
_VOL_LEVELS = [
    (0.20, "Low", 0.15),
    (0.30, "Moderate", 0.0),
    (0.45, "High", -0.25),
    (9.99, "Very high", -0.50),
]

# Cyclical / macro-sensitive sectors flagged when combined with elevated beta or volatility
_CYCLICAL_SECTORS = {
    "technology",
    "consumer cyclical",
    "energy",
    "financial services",
    "basic materials",
    "industrials",
    "real estate",
    "communication services",
}


@dataclass
class FinancialSectorRiskItem:
    category: str  # financial | sector | valuation | market
    severity: str  # high | moderate | low
    title: str
    detail: str


@dataclass
class CrossAgentConflictItem:
    severity: str  # high | moderate | info
    agents: list[str]
    title: str
    detail: str


@dataclass
class MissingOutdatedItem:
    severity: str  # warning | error | info
    area: str
    title: str
    detail: str


@dataclass
class ScenarioCase:
    name: str  # Bull Case | Base Case | Bear Case
    probability_label: str
    horizon_days: int
    expected_return_low: float
    expected_return_high: float
    target_price_low: float | None
    target_price_high: float | None
    summary: str
    drivers: list[str] = field(default_factory=list)


@dataclass
class RiskAnalysisResult:
    score: float | None
    label: str
    available: bool
    summary_points: list[str]
    sources: list[str]
    warnings: list[str]
    metrics: dict[str, Any]
    financial_sector_risks: list[FinancialSectorRiskItem]
    cross_agent_conflicts: list[CrossAgentConflictItem]
    data_gaps: list[MissingOutdatedItem]
    scenarios: list[ScenarioCase]
    reliability: dict[str, Any]
    limitations: list[str]
    volatility_series: list[dict[str, Any]] = field(default_factory=list)
    drawdown_series: list[dict[str, Any]] = field(default_factory=list)
    drawdown_episodes: list[dict[str, Any]] = field(default_factory=list)
    disclaimer: str = RISK_DISCLAIMER

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "label": self.label,
            "available": self.available,
            "summary_points": list(self.summary_points),
            "sources": list(self.sources),
            "warnings": list(self.warnings),
            "metrics": dict(self.metrics),
            "financial_sector_risks": [asdict(x) for x in self.financial_sector_risks],
            "cross_agent_conflicts": [asdict(x) for x in self.cross_agent_conflicts],
            "data_gaps": [asdict(x) for x in self.data_gaps],
            "scenarios": [asdict(x) for x in self.scenarios],
            "reliability": dict(self.reliability),
            "limitations": list(self.limitations),
            "volatility_series": list(self.volatility_series),
            "drawdown_series": list(self.drawdown_series),
            "drawdown_episodes": list(self.drawdown_episodes),
            "disclaimer": self.disclaimer,
        }


def _clip(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _age_days(date_str: str | None) -> int | None:
    if not date_str:
        return None
    try:
        dt = pd.Timestamp(date_str).tz_localize(None).normalize()
        today = pd.Timestamp(datetime.now(timezone.utc).date())
        return int((today - dt).days)
    except Exception:
        return None


def _extract_fundamental_snapshot(
    fundamentals_agent: dict[str, Any] | None = None,
    fundamentals_analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize fundamentals data whether passed from AgentResult or /fundamentals payload."""
    snap: dict[str, Any] = {
        "available": False,
        "score": None,
        "stance": None,
        "metrics": {},
        "trends": [],
        "data_quality": [],
        "as_of": None,
        "notes": [],
        "declining_profitability": False,
    }
    if fundamentals_agent:
        snap["score"] = fundamentals_agent.get("score")
        snap["stance"] = fundamentals_agent.get("label")
        snap["available"] = snap["score"] is not None
        m = dict(fundamentals_agent.get("metrics") or {})
        nested = m.pop("analysis", None)
        snap["metrics"].update(m)
        snap["notes"].extend(fundamentals_agent.get("warnings") or [])
        if isinstance(nested, dict) and not fundamentals_analysis:
            fundamentals_analysis = nested

    if fundamentals_analysis:
        snap["score"] = fundamentals_analysis.get("score", snap["score"])
        snap["stance"] = fundamentals_analysis.get("stance", snap["stance"])
        if snap["score"] is not None:
            snap["available"] = True
        snap["as_of"] = fundamentals_analysis.get("as_of") or snap["as_of"]
        snap["trends"] = list(fundamentals_analysis.get("historical_trends") or [])
        snap["data_quality"] = list(fundamentals_analysis.get("data_quality") or [])
        snap["notes"].extend(fundamentals_analysis.get("notes") or [])
        for r in fundamentals_analysis.get("ratios") or []:
            key = r.get("key")
            val = r.get("value")
            if key and val is not None and key not in snap["metrics"]:
                snap["metrics"][key] = val

    # Check if profitability or margins are shrinking / negative
    metrics = snap["metrics"]
    net_margin = metrics.get("net_margin")
    op_margin = metrics.get("operating_margin")
    rev_growth = metrics.get("revenue_growth")
    roe = metrics.get("roe")
    for t in snap["trends"]:
        metric_name = str(t.get("metric", "")).lower()
        trend_dir = str(t.get("trend", "")).lower()
        if trend_dir == "declining" and any(
            k in metric_name for k in ("net income", "profit", "margin", "operating", "earnings", "roe")
        ):
            snap["declining_profitability"] = True
    if (net_margin is not None and net_margin < 0.03) or (op_margin is not None and op_margin < 0.05):
        if net_margin is not None and net_margin < 0:
            snap["declining_profitability"] = True
    if rev_growth is not None and rev_growth < 0 and net_margin is not None and net_margin < 0.08:
        snap["declining_profitability"] = True
    if roe is not None and roe < 0:
        snap["declining_profitability"] = True

    return snap


def _identify_financial_and_sector_risks(
    fund: dict[str, Any],
    profile: dict[str, Any] | None,
    annual_vol: float,
    beta: float | None,
    vol_index: VolIndex | None,
) -> list[FinancialSectorRiskItem]:
    risks: list[FinancialSectorRiskItem] = []
    m = fund["metrics"]

    # Financial leverage risks
    de = m.get("debt_to_equity")
    la = m.get("liabilities_to_assets")
    cr = m.get("current_ratio")
    if de is not None and de >= 1.5:
        risks.append(
            FinancialSectorRiskItem(
                category="financial",
                severity="high" if de >= 2.5 else "moderate",
                title="Elevated Debt-to-Equity Leverage",
                detail=f"Debt-to-equity stands at {de:.2f}x, amplifying interest-rate and refinancing pressure during downturns.",
            )
        )
    if la is not None and la >= 0.75:
        risks.append(
            FinancialSectorRiskItem(
                category="financial",
                severity="high" if la >= 0.85 else "moderate",
                title="Heavy Balance-Sheet Liabilities",
                detail=f"Total liabilities represent {la * 100:.0f}% of total assets, leaving a thinner equity cushion.",
            )
        )
    if cr is not None and cr < 1.0:
        risks.append(
            FinancialSectorRiskItem(
                category="financial",
                severity="high" if cr < 0.75 else "moderate",
                title="Tight Short-Term Liquidity",
                detail=f"Current ratio is {cr:.2f}x (< 1.0x), indicating current liabilities exceed short-term assets.",
            )
        )

    # Profitability & growth compression risks
    nm = m.get("net_margin")
    rev_g = m.get("revenue_growth")
    roe = m.get("roe")
    if nm is not None and nm < 0.05:
        risks.append(
            FinancialSectorRiskItem(
                category="financial",
                severity="high" if nm < 0 else "moderate",
                title="Negative or Thin Profit Margins" if nm >= 0 else "Operating Losses / Negative Net Margin",
                detail=f"Net profit margin is {nm * 100:.1f}%, reducing resilience against input cost shocks or demand slowdowns.",
            )
        )
    if rev_g is not None and rev_g < 0:
        risks.append(
            FinancialSectorRiskItem(
                category="financial",
                severity="high" if rev_g < -0.10 else "moderate",
                title="Contracting Top-Line Revenue",
                detail=f"Revenue growth is negative ({rev_g * 100:+.1f}%), pointing to demand headwinds or market-share loss.",
            )
        )
    if roe is not None and roe < 0.05:
        risks.append(
            FinancialSectorRiskItem(
                category="financial",
                severity="high" if roe < 0 else "moderate",
                title="Weak Return on Equity",
                detail=f"Return on equity is {roe * 100:.1f}%, indicating subdued capital efficiency for shareholders.",
            )
        )
    if fund["declining_profitability"] and not any("Margin" in r.title or "Losses" in r.title for r in risks):
        risks.append(
            FinancialSectorRiskItem(
                category="financial",
                severity="moderate",
                title="Declining Multi-Year Profitability Trend",
                detail="Multi-year income/margin trend shows compression, warranting caution despite short-term price moves.",
            )
        )

    # Valuation stretch risk
    pe = m.get("trailing_pe")
    pb = m.get("price_to_book")
    if pe is not None and pe > 35:
        risks.append(
            FinancialSectorRiskItem(
                category="valuation",
                severity="high" if pe > 55 else "moderate",
                title="Elevated Earnings Multiple",
                detail=f"Trailing P/E of {pe:.1f}x leaves limited margin of safety if earnings growth disappoints.",
            )
        )
    elif pb is not None and pb > 8:
        risks.append(
            FinancialSectorRiskItem(
                category="valuation",
                severity="moderate",
                title="Premium Price-to-Book Multiple",
                detail=f"Price-to-book ratio of {pb:.1f}x reflects steep market expectations priced into equity value.",
            )
        )

    # Sector & macro sensitivity risks
    sector = (profile or {}).get("sector") or ""
    industry = (profile or {}).get("industry") or ""
    sector_label = f"{sector}{f' ({industry})' if industry else ''}".strip() or "Equity Sector"
    if beta is not None and beta > 1.25:
        risks.append(
            FinancialSectorRiskItem(
                category="sector",
                severity="high" if beta > 1.55 else "moderate",
                title=f"High Systematic Market Beta ({sector_label})",
                detail=(
                    f"Beta of {beta:.2f} means the stock historically swings {(beta - 1) * 100:.0f}% more than its benchmark "
                    f"during broad market moves."
                ),
            )
        )
    elif sector.lower() in _CYCLICAL_SECTORS and annual_vol >= 0.25:
        risks.append(
            FinancialSectorRiskItem(
                category="sector",
                severity="moderate",
                title=f"Sector Cyclicality Exposure ({sector_label})",
                detail=(
                    f"{sector_label} equities are sensitive to interest-rate cycles, regulatory shifts, and macro demand, "
                    f"consistent with {annual_vol * 100:.1f}% annualised volatility."
                ),
            )
        )

    if vol_index is not None and vol_index.percentile > 0.66:
        risks.append(
            FinancialSectorRiskItem(
                category="market",
                severity="high" if vol_index.percentile > 0.85 else "moderate",
                title=f"Elevated Macro Volatility ({vol_index.name})",
                detail=(
                    f"{vol_index.name} is {vol_index.latest:.1f} ({vol_index.percentile * 100:.0f}th percentile over the past year), "
                    "increasing correlation and gap-down risk across equities."
                ),
            )
        )

    if not risks:
        risks.append(
            FinancialSectorRiskItem(
                category="market",
                severity="low",
                title="No Severe Financial or Sector Red Flags Detected",
                detail=(
                    "Observed leverage, margins, valuation, and beta remain within normal bounds; "
                    "standard market and earnings-event risk still applies."
                ),
            )
        )

    return risks


def _detect_cross_agent_conflicts(
    tech_score: float | None,
    tech_label: str | None,
    fund: dict[str, Any],
    sent_score: float | None,
    sent_label: str | None,
    sent_conflicts: list[dict[str, Any]] | None,
    annual_vol: float,
) -> list[CrossAgentConflictItem]:
    conflicts: list[CrossAgentConflictItem] = []
    f_score = fund.get("score")
    f_stance = fund.get("stance")

    # 1. Technical vs Fundamental disagreement (including declining profitability check!)
    if tech_score is not None and f_score is not None:
        if tech_score >= 0.20 and (f_score <= -0.15 or fund["declining_profitability"]):
            reason = (
                "weak or negative fundamental score"
                if f_score <= -0.15
                else "declining profitability / margin pressure"
            )
            conflicts.append(
                CrossAgentConflictItem(
                    severity="high",
                    agents=["Technical", "Fundamentals"],
                    title="Technical Strength vs. Fundamental / Profitability Weakness",
                    detail=(
                        f"Technical analysis is {tech_label or 'Positive'} ({tech_score:+.2f}), "
                        f"but Fundamental analysis flags {reason} ({f_stance or 'Caution'}, {f_score:+.2f}). "
                        "Price momentum may not be backed by earnings durability."
                    ),
                )
            )
        elif tech_score <= -0.20 and f_score >= 0.20:
            conflicts.append(
                CrossAgentConflictItem(
                    severity="moderate",
                    agents=["Technical", "Fundamentals"],
                    title="Bearish Price Trend vs. Healthy Fundamentals",
                    detail=(
                        f"Technical momentum is {tech_label or 'Bearish'} ({tech_score:+.2f}) even though "
                        f"Fundamentals look constructive ({f_stance or 'Bullish'}, {f_score:+.2f}). "
                        "Market pricing may reflect near-term catalysts or sector rotation not yet visible in annual filings."
                    ),
                )
            )

    # 2. Technical or Fundamental vs Sentiment disagreement
    if tech_score is not None and sent_score is not None:
        if tech_score >= 0.20 and sent_score <= -0.20:
            conflicts.append(
                CrossAgentConflictItem(
                    severity="moderate",
                    agents=["Technical", "Sentiment"],
                    title="Positive Price Momentum vs. Negative News Sentiment",
                    detail=(
                        f"Technical indicators lean positive ({tech_score:+.2f}) while recent news & announcements "
                        f"score negative ({sent_score:+.2f}), raising reversal risk if headlines persist."
                    ),
                )
            )
        elif tech_score <= -0.20 and sent_score >= 0.20:
            conflicts.append(
                CrossAgentConflictItem(
                    severity="info",
                    agents=["Technical", "Sentiment"],
                    title="Weak Chart Trend vs. Positive Headlines",
                    detail=(
                        f"News sentiment is positive ({sent_score:+.2f}) despite a negative technical trend ({tech_score:+.2f}); "
                        "price action has not yet confirmed the headline optimism."
                    ),
                )
            )

    if f_score is not None and sent_score is not None:
        if f_score >= 0.25 and sent_score <= -0.25 and not any(
            set(c.agents) == {"Fundamentals", "Sentiment"} for c in conflicts
        ):
            conflicts.append(
                CrossAgentConflictItem(
                    severity="moderate",
                    agents=["Fundamentals", "Sentiment"],
                    title="Solid Fundamentals vs. Negative News Cycle",
                    detail=(
                        f"Historical fundamentals score positive ({f_score:+.2f}), whereas recent news sentiment "
                        f"is negative ({sent_score:+.2f}), suggesting headline or regulatory pressure."
                    ),
                )
            )

    # 3. Sentiment internal uncertainty/conflicts carry-over
    if sent_conflicts:
        conflicts.append(
            CrossAgentConflictItem(
                severity="info",
                agents=["Sentiment"],
                title="Conflicting or Speculative Media Coverage",
                detail=f"The Sentiment Agent flagged {len(sent_conflicts)} mixed/uncertain news signal(s) within recent coverage.",
            )
        )

    # 4. High volatility contradicting bullish technical/fundamental tilt
    if annual_vol >= 0.35 and (
        (tech_score is not None and tech_score >= 0.30)
        or (f_score is not None and f_score >= 0.30)
    ):
        conflicts.append(
            CrossAgentConflictItem(
                severity="moderate",
                agents=["Risk", "Technical" if (tech_score or 0) >= (f_score or 0) else "Fundamentals"],
                title="High Return Volatility vs. Bullish Directional Signal",
                detail=(
                    f"Although directional signals are positive, annualised volatility is elevated at {annual_vol * 100:.1f}%, "
                    "widening the potential downside path."
                ),
            )
        )

    return conflicts


def _identify_missing_or_outdated_data(
    prices: PriceData,
    returns_count: int,
    benchmark: PriceData | None,
    beta_computed: bool,
    vol_index: VolIndex | None,
    profile: dict[str, Any] | None,
    fund: dict[str, Any],
    tech_available: bool,
    sent_available: bool,
    sent_method: str | None,
    notes: list[str],
) -> list[MissingOutdatedItem]:
    gaps: list[MissingOutdatedItem] = []

    # Price freshness & offline fallback check
    price_age = (pd.Timestamp.today().normalize() - prices.last_date).days
    if price_age > 10 or "offline" in prices.source.lower() or "kaggle" in prices.source.lower():
        gaps.append(
            MissingOutdatedItem(
                severity="warning",
                area="prices",
                title="Stale or Offline Historical Price Feed",
                detail=(
                    f"Latest price bar is from {prices.last_date:%Y-%m-%d} ({price_age:,} days old; source: {prices.source}). "
                    "Verify live exchange quotes before making decisions."
                ),
            )
        )
    if returns_count < 60:
        gaps.append(
            MissingOutdatedItem(
                severity="warning",
                area="prices",
                title="Short Historical Return Window",
                detail=f"Only {returns_count} daily returns are in the window (< 60), making volatility and VaR estimates noisier.",
            )
        )

    if benchmark is None or not beta_computed:
        gaps.append(
            MissingOutdatedItem(
                severity="info",
                area="benchmark",
                title="Market Beta Unavailable or Incomplete",
                detail="Market benchmark prices were unavailable or had fewer than 30 overlapping days to compute reliable beta.",
            )
        )

    if vol_index is None:
        gaps.append(
            MissingOutdatedItem(
                severity="info",
                area="macro",
                title="Market Volatility Index (VIX / India VIX) Missing",
                detail="Macro fear-gauge context could not be retrieved, so market-wide volatility adjustment was skipped.",
            )
        )

    if not fund["available"]:
        gaps.append(
            MissingOutdatedItem(
                severity="warning",
                area="fundamentals",
                title="Fundamental Ratios Missing or Unavailable",
                detail="Company financial ratios were unavailable; profitability, leverage, and valuation risks could not be fully checked.",
            )
        )
    else:
        as_of_age = _age_days(fund.get("as_of"))
        if as_of_age is not None and as_of_age > 540:
            gaps.append(
                MissingOutdatedItem(
                    severity="warning",
                    area="fundamentals",
                    title="Outdated Financial Statements",
                    detail=f"Latest fiscal statement date ({fund['as_of']}) is {as_of_age} days old (> 18 months).",
                )
            )
        for dq in fund.get("data_quality") or []:
            if dq.get("severity") in ("warning", "error"):
                gaps.append(
                    MissingOutdatedItem(
                        severity=dq.get("severity", "warning"),
                        area="fundamentals",
                        title="Fundamental Data Quality Alert",
                        detail=str(dq.get("message", "")),
                    )
                )

    if not tech_available:
        gaps.append(
            MissingOutdatedItem(
                severity="info",
                area="technical",
                title="Technical Analysis Unavailable",
                detail="Insufficient price history to evaluate moving-average and momentum cross-checks.",
            )
        )

    if not sent_available:
        gaps.append(
            MissingOutdatedItem(
                severity="info",
                area="sentiment",
                title="News & Sentiment Coverage Missing",
                detail="Recent financial headlines or filings were unavailable for cross-agent sentiment verification.",
            )
        )
    elif sent_method and "keyword" in sent_method.lower():
        gaps.append(
            MissingOutdatedItem(
                severity="info",
                area="sentiment",
                title="Sentiment Scored Without Trained ML Model",
                detail="Headlines were scored with the keyword fallback rather than the trained TF-IDF + Logistic Regression model.",
            )
        )

    if profile is not None and not profile.get("sector") and not profile.get("industry"):
        gaps.append(
            MissingOutdatedItem(
                severity="info",
                area="profile",
                title="Sector & Industry Metadata Missing",
                detail="Provider did not return sector/industry classifications, limiting sector-specific risk screening.",
            )
        )

    for note in notes:
        if any(k in note.lower() for k in ("missing", "unavailable", "offline", "skipped")):
            if not any(note in g.detail for g in gaps):
                gaps.append(
                    MissingOutdatedItem(
                        severity="info",
                        area="feed",
                        title="Provider Notice",
                        detail=note,
                    )
                )

    return gaps


def _build_scenarios(
    last_close: float,
    annual_vol: float,
    max_drawdown: float,
    horizon_days: int,
    composite_tilt: float,
    beta: float | None,
) -> list[ScenarioCase]:
    """Generate Bull / Base / Bear scenario paths scaled by √t historical volatility."""
    t_years = max(horizon_days, 20) / 252.0
    sigma_t = annual_vol * math.sqrt(t_years)
    # Drift tilt bounded smoothly by composite score
    drift = max(-0.18, min(0.18, composite_tilt * 0.14 * t_years))

    bull_low = drift + 0.55 * sigma_t
    bull_high = drift + 1.35 * sigma_t
    base_low = drift - 0.35 * sigma_t
    base_high = drift + 0.45 * sigma_t
    bear_low = min(drift - 1.35 * sigma_t, max_drawdown * 0.95)
    bear_high = drift - 0.50 * sigma_t

    def _p(ret: float) -> float:
        return round(max(0.01, last_close * (1.0 + ret)), 2)

    beta_note = f" (beta {beta:.2f}x vs benchmark)" if beta is not None else ""
    return [
        ScenarioCase(
            name="Bull Case",
            probability_label="Upside Scenario (+0.6σ to +1.4σ)",
            horizon_days=horizon_days,
            expected_return_low=round(bull_low, 4),
            expected_return_high=round(bull_high, 4),
            target_price_low=_p(bull_low),
            target_price_high=_p(bull_high),
            summary=(
                f"Favorable earnings execution, constructive sentiment, and calm volatility allow a "
                f"{bull_low * 100:+.1f}% to {bull_high * 100:+.1f}% move over ~{horizon_days} trading days."
            ),
            drivers=[
                "Margins and revenue growth beat consensus expectations",
                "Technical trend holds above key moving-average support",
                f"Market volatility remains contained{beta_note}",
            ],
        ),
        ScenarioCase(
            name="Base Case",
            probability_label="Central Range (-0.4σ to +0.5σ)",
            horizon_days=horizon_days,
            expected_return_low=round(base_low, 4),
            expected_return_high=round(base_high, 4),
            target_price_low=_p(base_low),
            target_price_high=_p(base_high),
            summary=(
                f"Range-bound consolidation within normal {annual_vol * 100:.1f}% annualised volatility implies "
                f"{base_low * 100:+.1f}% to {base_high * 100:+.1f}% over ~{horizon_days} trading days."
            ),
            drivers=[
                "Company performs broadly in line with historical fundamentals",
                "Mixed or offsetting signals across technical and news flows",
            ],
        ),
        ScenarioCase(
            name="Bear Case",
            probability_label="Downside Stress (-0.5σ to Drawdown Stress)",
            horizon_days=horizon_days,
            expected_return_low=round(bear_low, 4),
            expected_return_high=round(bear_high, 4),
            target_price_low=_p(bear_low),
            target_price_high=_p(bear_high),
            summary=(
                f"Macro shock, margin compression, or negative catalyst triggers a {bear_low * 100:+.1f}% to "
                f"{bear_high * 100:+.1f}% drawdown toward prior stress levels ({max_drawdown * 100:.1f}% max drawdown)."
            ),
            drivers=[
                "Profitability weakness or valuation multiple contraction",
                f"Broad equity selloff amplified by stock volatility{beta_note}",
            ],
        ),
    ]


def _assess_reliability(
    agent_scores: list[float],
    gaps: list[MissingOutdatedItem],
    conflicts: list[CrossAgentConflictItem],
    returns_count: int,
) -> dict[str, Any]:
    score = 1.0
    warning_gaps = sum(1 for g in gaps if g.severity in ("warning", "error"))
    info_gaps = sum(1 for g in gaps if g.severity == "info")
    high_conflicts = sum(1 for c in conflicts if c.severity == "high")
    mod_conflicts = sum(1 for c in conflicts if c.severity == "moderate")

    score -= 0.16 * warning_gaps
    score -= 0.05 * info_gaps
    score -= 0.16 * high_conflicts
    score -= 0.08 * mod_conflicts
    if len(agent_scores) < 3:
        score -= 0.18
    if returns_count < 60:
        score -= 0.12

    score = round(max(0.15, min(0.98, score)), 2)
    if score >= 0.78 and high_conflicts == 0 and warning_gaps == 0:
        grade = "High"
        summary = "Agents are well-aligned and core price, fundamental, and market inputs are present and current."
    elif score >= 0.52:
        grade = "Moderate"
        summary = (
            "Core historical metrics are usable, though partial data gaps or cross-agent disagreements "
            "reduce overall conviction."
        )
    else:
        grade = "Low"
        summary = (
            "Significant cross-agent conflicts, stale/missing data feeds, or elevated volatility limit "
            "confidence in any single directional conclusion."
        )
    return {"grade": grade, "score": score, "summary": summary}


def _compute_drawdown_episodes(window: pd.Series) -> list[dict[str, Any]]:
    """Extract major peak-to-trough drawdown episodes with recovery dates."""
    if window.empty:
        return []
    episodes: list[dict[str, Any]] = []
    peak_idx = window.index[0]
    peak_val = float(window.iloc[0])
    trough_idx = peak_idx
    trough_dd = 0.0

    for idx, val in window.items():
        price = float(val)
        if price >= peak_val:
            if trough_dd <= -0.015:
                episodes.append(
                    {
                        "peak_date": peak_idx.strftime("%Y-%m-%d"),
                        "trough_date": trough_idx.strftime("%Y-%m-%d"),
                        "recovery_date": idx.strftime("%Y-%m-%d"),
                        "drawdown": round(trough_dd, 4),
                    }
                )
            peak_idx = idx
            peak_val = price
            trough_idx = idx
            trough_dd = 0.0
        elif peak_val > 0:
            dd = price / peak_val - 1.0
            if dd < trough_dd:
                trough_dd = dd
                trough_idx = idx

    if trough_dd <= -0.015:
        episodes.append(
            {
                "peak_date": peak_idx.strftime("%Y-%m-%d"),
                "trough_date": trough_idx.strftime("%Y-%m-%d"),
                "recovery_date": "Ongoing",
                "drawdown": round(trough_dd, 4),
            }
        )

    episodes.sort(key=lambda e: e["drawdown"])
    return episodes[:5]


def _downsample_indices(n: int, max_points: int = 240, must_keep: int | None = None) -> list[int]:
    if n <= max_points:
        return list(range(n))
    step = (n - 1) / (max_points - 1)
    idxs = {0, n - 1}
    if must_keep is not None and 0 <= must_keep < n:
        idxs.add(must_keep)
    for k in range(max_points):
        idxs.add(int(round(k * step)))
    return sorted(idxs)


def analyze_risk(
    prices: PriceData,
    days: int,
    benchmark: PriceData | None = None,
    vol_index: VolIndex | None = None,
    notes: list[str] | None = None,
    *,
    profile: dict[str, Any] | None = None,
    fundamentals_agent: dict[str, Any] | None = None,
    fundamentals_analysis: dict[str, Any] | None = None,
    technical_agent: dict[str, Any] | None = None,
    technical_analysis: dict[str, Any] | None = None,
    sentiment_agent: dict[str, Any] | None = None,
    news_analysis: dict[str, Any] | None = None,
    period_label: str | None = None,
) -> RiskAnalysisResult:
    """Run the full Module 6 Risk Analysis & Cross-Agent Reliability assessment."""
    close = prices.frame["close"].dropna()
    window = close[close.index >= close.index[-1] - pd.Timedelta(days=days)]
    returns = window.pct_change().dropna()
    warnings = list(notes or [])

    if len(returns) < 15:
        reason = f"Only {len(returns)} daily returns in the window; at least 15 are needed."
        return RiskAnalysisResult(
            score=None,
            label="Unavailable",
            available=False,
            summary_points=[],
            sources=[f"{prices.source}, {prices.symbol}"],
            warnings=[reason, *warnings],
            metrics={},
            financial_sector_risks=[],
            cross_agent_conflicts=[],
            data_gaps=[
                MissingOutdatedItem(
                    severity="error",
                    area="prices",
                    title="Insufficient Price History",
                    detail=reason,
                )
            ],
            scenarios=[],
            reliability={
                "grade": "Low",
                "score": 0.15,
                "summary": "Insufficient price history to compute reliable risk statistics.",
            },
            limitations=[
                "At least 15 trading-day returns are required for volatility, drawdown, and VaR calculation."
            ],
        )

    vol = float(returns.std() * np.sqrt(252))
    all_returns = close.pct_change().dropna()
    roll20_full = all_returns.rolling(20).std() * np.sqrt(252)
    roll60_full = all_returns.rolling(60).std() * np.sqrt(252)
    roll20_win = roll20_full.reindex(window.index)
    roll60_win = roll60_full.reindex(window.index)

    rolling_20d = (
        float(roll20_win.dropna().iloc[-1])
        if not roll20_win.dropna().empty
        else (float(returns.tail(20).std() * np.sqrt(252)) if len(returns) >= 20 else vol)
    )
    rolling_60d = (
        float(roll60_win.dropna().iloc[-1])
        if not roll60_win.dropna().empty
        else (float(returns.tail(60).std() * np.sqrt(252)) if len(returns) >= 20 else vol)
    )

    downside_rets = returns.clip(upper=0.0)
    downside_dev = float(np.sqrt((downside_rets ** 2).mean()) * np.sqrt(252))
    ann_mean_ret = float(returns.mean() * 252)
    sharpe_ratio = round(ann_mean_ret / vol, 2) if vol > 1e-9 else 0.0
    sortino_ratio = round(ann_mean_ret / downside_dev, 2) if downside_dev > 1e-9 else 0.0

    cum_max = window.cummax()
    dd_series = window / cum_max - 1.0
    max_drawdown = float(dd_series.min())
    trough_idx = dd_series.idxmin()
    peak_slice = window.loc[:trough_idx]
    peak_idx = peak_slice.idxmax() if not peak_slice.empty else trough_idx
    peak_price = float(window.loc[peak_idx])
    trough_price = float(window.loc[trough_idx])
    current_drawdown = float(dd_series.iloc[-1])

    var_q = float(returns.quantile(0.05))
    var95 = float(-var_q)
    tail_rets = returns[returns <= var_q]
    cvar95 = float(-tail_rets.mean()) if not tail_rets.empty else var95
    last_close = float(window.iloc[-1])

    worst_idx = returns.idxmin()
    best_idx = returns.idxmax()
    worst_session = {"date": worst_idx.strftime("%Y-%m-%d"), "return": round(float(returns.loc[worst_idx]), 4)}
    best_session = {"date": best_idx.strftime("%Y-%m-%d"), "return": round(float(returns.loc[best_idx]), 4)}

    # Time series for Volatility (20D vs 60D) & Underwater Drawdown charts
    trough_pos = int(dd_series.index.get_loc(trough_idx)) if trough_idx in dd_series.index else None
    keep_idxs = _downsample_indices(len(window), max_points=220, must_keep=trough_pos)
    volatility_series: list[dict[str, Any]] = []
    drawdown_series: list[dict[str, Any]] = []
    for pos in keep_idxs:
        dt = window.index[pos]
        d_str = dt.strftime("%Y-%m-%d")
        v20 = roll20_win.iloc[pos]
        v60 = roll60_win.iloc[pos]
        volatility_series.append(
            {
                "date": d_str,
                "vol20": None if pd.isna(v20) else round(float(v20), 4),
                "vol60": None if pd.isna(v60) else round(float(v60), 4),
            }
        )
        drawdown_series.append(
            {
                "date": d_str,
                "drawdown": round(float(dd_series.iloc[pos]), 4),
                "close": round(float(window.iloc[pos]), 2),
            }
        )

    drawdown_episodes = _compute_drawdown_episodes(window)
    if not drawdown_episodes and max_drawdown < 0:
        drawdown_episodes = [
            {
                "peak_date": peak_idx.strftime("%Y-%m-%d"),
                "trough_date": trough_idx.strftime("%Y-%m-%d"),
                "recovery_date": "Ongoing" if current_drawdown < -0.001 else window.index[-1].strftime("%Y-%m-%d"),
                "drawdown": round(max_drawdown, 4),
            }
        ]

    level, base_score = next((lvl, s) for bound, lvl, s in _VOL_LEVELS if vol < bound)
    score = base_score + (-0.1 if max_drawdown < -0.30 else 0.0)

    points = [
        f"Annualised volatility: {vol * 100:.1f}% ({level.lower()} risk; 20D rolling: {rolling_20d * 100:.1f}%, 60D rolling: {rolling_60d * 100:.1f}%).",
        f"Worst peak-to-trough fall in the window: {max_drawdown * 100:.1f}% (peak {peak_idx:%Y-%m-%d} to trough {trough_idx:%Y-%m-%d}).",
        f"1-day 95% VaR: {var95 * 100:.2f}% | 95% CVaR (tail): {cvar95 * 100:.2f}% | Downside deviation: {downside_dev * 100:.2f}%.",
    ]
    sources = [f"{prices.source}, {prices.symbol}"]

    metrics: dict[str, Any] = {
        "annual_volatility": vol,
        "rolling_20d_volatility": rolling_20d,
        "rolling_60d_volatility": rolling_60d,
        "downside_deviation": downside_dev,
        "sharpe_ratio": sharpe_ratio,
        "sortino_ratio": sortino_ratio,
        "max_drawdown": max_drawdown,
        "peak_price": round(peak_price, 2),
        "trough_price": round(trough_price, 2),
        "drawdown_peak_date": peak_idx.strftime("%Y-%m-%d"),
        "drawdown_trough_date": trough_idx.strftime("%Y-%m-%d"),
        "current_drawdown": current_drawdown,
        "var95_1d": var95,
        "cvar95_1d": cvar95,
        "worst_session": worst_session,
        "best_session": best_session,
        "sector": (profile or {}).get("sector"),
        "industry": (profile or {}).get("industry"),
        "level": level,
        "last_close": round(last_close, 4),
    }

    beta: float | None = None
    beta_computed = False
    if benchmark is not None:
        joined = pd.concat(
            [window.pct_change(), benchmark.frame["close"].pct_change()],
            axis=1,
            join="inner",
        ).dropna()
        joined.columns = ["stock", "market"]
        if len(joined) >= 30 and joined["market"].var() > 0:
            beta = float(joined["stock"].cov(joined["market"]) / joined["market"].var())
            beta_computed = True
            metrics["beta"] = beta
            metrics["benchmark_symbol"] = benchmark.symbol
            how = (
                "moves more than"
                if beta > 1.1
                else "moves less than"
                if beta < 0.9
                else "moves roughly in line with"
            )
            points.append(
                f"Beta vs {benchmark.symbol}: {beta:.2f}; the stock {how} the market."
            )
            sources.append(f"Benchmark: {benchmark.symbol}")
        else:
            msg = "Not enough overlapping days with the market index to compute beta."
            if msg not in warnings:
                warnings.append(msg)

    if vol_index is not None:
        calm = (
            "calm"
            if vol_index.percentile < 0.33
            else "elevated"
            if vol_index.percentile > 0.66
            else "typical"
        )
        points.append(
            f"{vol_index.name} is {vol_index.latest:.1f} ({calm}; higher than {vol_index.percentile * 100:.0f}% "
            f"of the past year), as of {vol_index.as_of}."
        )
        sources.append(f"{vol_index.name}: {vol_index.source}")
        metrics["vol_index"] = vol_index.latest
        metrics["vol_index_name"] = vol_index.name
        metrics["vol_index_as_of"] = vol_index.as_of
        metrics["vol_index_percentile"] = vol_index.percentile
        if vol_index.percentile > 0.8:
            score -= 0.1

    if len(returns) < 60:
        msg = "The window is short, so the risk estimates are noisy. Use a longer period for steadier numbers."
        if msg not in warnings:
            warnings.append(msg)

    # Extract peer agent state for cross-agent checks
    fund = _extract_fundamental_snapshot(fundamentals_agent, fundamentals_analysis)

    tech_score = (
        technical_agent.get("score")
        if technical_agent
        else (technical_analysis.get("score") if technical_analysis else None)
    )
    tech_label = (
        technical_agent.get("label")
        if technical_agent
        else (technical_analysis.get("stance") or technical_analysis.get("trend_signal") if technical_analysis else None)
    )
    tech_available = tech_score is not None

    sent_score = (
        sentiment_agent.get("score")
        if sentiment_agent
        else (news_analysis.get("score") if news_analysis else None)
    )
    sent_label = (
        sentiment_agent.get("label")
        if sentiment_agent
        else (news_analysis.get("label") if news_analysis else None)
    )
    sent_available = sent_score is not None
    sent_method = (
        news_analysis.get("scoring_method")
        if news_analysis
        else (
            "keyword fallback"
            if sentiment_agent and any("keyword" in str(w).lower() for w in sentiment_agent.get("warnings") or [])
            else None
        )
    )
    sent_conflicts = (
        news_analysis.get("conflicts_and_uncertainties")
        if news_analysis
        else (
            (sentiment_agent.get("metrics") or {}).get("analysis", {}).get("conflicts_and_uncertainties")
            if sentiment_agent
            else None
        )
    )

    financial_sector_risks = _identify_financial_and_sector_risks(
        fund, profile, vol, beta, vol_index
    )
    cross_agent_conflicts = _detect_cross_agent_conflicts(
        tech_score, tech_label, fund, sent_score, sent_label, sent_conflicts, vol
    )
    data_gaps = _identify_missing_or_outdated_data(
        prices,
        len(returns),
        benchmark,
        beta_computed,
        vol_index,
        profile,
        fund,
        tech_available,
        sent_available,
        sent_method,
        warnings,
    )

    available_scores = [s for s in (tech_score, fund.get("score"), sent_score, score) if s is not None]
    composite_tilt = sum(available_scores) / len(available_scores) if available_scores else 0.0
    horizon_days = min(90, max(20, int(days // 4)))
    scenarios = _build_scenarios(last_close, vol, max_drawdown, horizon_days, composite_tilt, beta)
    reliability = _assess_reliability(available_scores, data_gaps, cross_agent_conflicts, len(returns))

    # Add high-level cross-agent & scenario points into summary_points for text reports
    if cross_agent_conflicts:
        points.append(
            f"Cross-agent conflict check: {cross_agent_conflicts[0].title} — {cross_agent_conflicts[0].detail}"
        )
    else:
        points.append("Cross-agent conflict check: no major directional disagreements detected across available agents.")

    points.append(
        f"Research reliability: {reliability['grade']} ({reliability['score']:.2f}) — {reliability['summary']}"
    )

    limitations = [
        "Historical volatility and 1-day 95% Value-at-Risk assume return patterns remain similar and can understate tail shocks, earnings gaps, or liquidity freezes.",
        "Maximum drawdown measures past peak-to-trough losses in the selected window and does not cap future downside.",
        "Beta depends on index overlap and shifts across market regimes.",
        "Cross-agent scores rely on third-party market feeds and annual/quarterly filings that may lag real-time corporate developments.",
    ]

    return RiskAnalysisResult(
        score=_clip(score),
        label=f"{level} risk",
        available=True,
        summary_points=points,
        sources=sources,
        warnings=warnings,
        metrics=metrics,
        financial_sector_risks=financial_sector_risks,
        cross_agent_conflicts=cross_agent_conflicts,
        data_gaps=data_gaps,
        scenarios=scenarios,
        reliability=reliability,
        limitations=limitations,
        volatility_series=volatility_series,
        drawdown_series=drawdown_series,
        drawdown_episodes=drawdown_episodes,
    )
