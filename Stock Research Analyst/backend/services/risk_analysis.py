"""
Module 6 Service: Risk Analysis Agent
Examines potential risks and evaluates reliability across combined research findings from:
  - Technical Analysis Agent (OHLCV preprocessing, indicators, ML price forecast)
  - Fundamental Analysis Agent (profitability, debt/stability, ratios, peers, financial audit)
  - News & Sentiment Analysis Agent (financial news, SEC/exchange disclosures, conflicts, rumors)

Provides:
  1. Historical volatility analysis & rolling volatility series
  2. Maximum drawdown calculation, recovery tracking & underwater drawdown curve
  3. Identification of financial & sector-related risks
  4. Cross-agent conflict detection (Technical vs. Fundamental vs. News & Sentiment)
  5. Identification of missing or outdated information & reliability scoring
  6. Alternative scenario modeling explicitly opposite to the ML forecast prediction
  7. Transparent explanation of model/data uncertainty and limitations
"""
from __future__ import annotations

import asyncio
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from routers.fundamental_agent import analyze_company_fundamentals
from services.news_sentiment import analyze_company_news_and_sentiment
from services.ohlcv_loader import fetch_and_preprocess_ohlcv
from services.technical_analysis import (
    PERIOD_BAR_COUNTS,
    analyze_historical_trend,
    build_indicator_summaries,
    compute_technical_indicators,
    evaluate_technical_conditions,
    predict_future_stock_prices,
)

# ─── Sector Risk Knowledge Map ───────────────────────────────────────────────
_SECTOR_RISKS: Dict[str, List[Dict[str, str]]] = {
    "technology": [
        {
            "title": "Rapid Innovation & Product Obsolescence",
            "severity": "Medium",
            "detail": "Fast R&D and AI platform shifts can compress product cycles and pressure legacy software/hardware margins.",
        },
        {
            "title": "Interest Rate & Valuation Multiple Sensitivity",
            "severity": "Medium",
            "detail": "Long-duration growth valuations are sensitive to higher real bond yields and enterprise IT budget tightening.",
        },
        {
            "title": "Antitrust, Privacy & Export Controls",
            "severity": "Medium",
            "detail": "Platform antitrust enforcement, data-localization mandates, and cross-border semiconductor/export restrictions pose compliance risks.",
        },
    ],
    "financial services": [
        {
            "title": "Net Interest Margin & Rate-Cycle Compression",
            "severity": "High",
            "detail": "Central-bank policy shifts and deposit repricing can squeeze lending spreads and treasury portfolio marks.",
        },
        {
            "title": "Credit Quality & Non-Performing Asset (NPA) Risk",
            "severity": "High",
            "detail": "Economic slowdowns elevate borrower defaults across retail, commercial real estate, and unsecured credit books.",
        },
        {
            "title": "Capital Adequacy & Regulatory Oversight",
            "severity": "Medium",
            "detail": "Stricter liquidity/Basel capital rules and fintech compliance audits can restrict dividend payouts or loan growth.",
        },
    ],
    "energy": [
        {
            "title": "Crude Oil, Gas & Refining Margin Cyclicality",
            "severity": "High",
            "detail": "Earnings and free cash flow fluctuate sharply with global OPEC+ supply, benchmark crude spreads, and petrochemical demand.",
        },
        {
            "title": "Energy Transition & Carbon Regulatory Pressure",
            "severity": "Medium",
            "detail": "Decarbonization mandates and heavy renewable/green capex commitments can weigh on near-term capital returns.",
        },
    ],
    "healthcare": [
        {
            "title": "Clinical Trial & Regulatory Approval Binary Risk",
            "severity": "High",
            "detail": "FDA/CDSCO/EMA review delays, safety warnings, or Phase-3 trial misses can trigger steep single-session repricing.",
        },
        {
            "title": "Patent Cliffs & Drug Pricing Reform",
            "severity": "Medium",
            "detail": "Loss of exclusivity to generics/biosimilars and government reimbursement caps pressure revenue visibility.",
        },
    ],
    "consumer cyclical": [
        {
            "title": "Discretionary Spending & Inflation Squeeze",
            "severity": "High",
            "detail": "Household budget pressure, auto/retail financing costs, and promotional discounting can erode operating margins.",
        },
        {
            "title": "Supply-Chain, EV Capex & Tariff Exposure",
            "severity": "Medium",
            "detail": "Cross-border auto/retail tariffs, inventory buildup, and EV transition capex heighten execution risk.",
        },
    ],
    "consumer defensive": [
        {
            "title": "Input Commodity Inflation & Private-Label Competition",
            "severity": "Medium",
            "detail": "Agricultural/packaging cost spikes and volume elasticity during price hikes can pressure gross margins.",
        },
    ],
    "industrials": [
        {
            "title": "Capex Cyclicality & Fixed-Cost Leverage",
            "severity": "High",
            "detail": "Order-book cancellations, defense/aviation certification delays, and industrial slowdowns amplify earnings swings.",
        },
        {
            "title": "Raw Material, Freight & Execution Bottlenecks",
            "severity": "Medium",
            "detail": "Supply-chain disruptions and fixed-price contract cost overruns directly weigh on free cash flow.",
        },
    ],
    "communication services": [
        {
            "title": "Ad-Spend Cyclicality & Subscriber Churn",
            "severity": "Medium",
            "detail": "Digital/media advertising budgets contract rapidly in macro slowdowns while content/spectrum costs remain elevated.",
        },
        {
            "title": "Content Moderation & Spectrum/Regulatory Rules",
            "severity": "Medium",
            "detail": "Broadcasting, telecom licensing fees, and competition rulings create recurring regulatory overhang.",
        },
    ],
    "utilities": [
        {
            "title": "Leverage & Grid Modernization Capex",
            "severity": "Medium",
            "detail": "Capital-intensive regulated utilities face higher refinancing costs when interest rates stay elevated.",
        },
    ],
    "basic materials": [
        {
            "title": "Global Metal/Chemical Price & China Demand Swings",
            "severity": "High",
            "detail": "Commodity selling prices track global industrial PMIs and inventory cycles closely.",
        },
    ],
    "real estate": [
        {
            "title": "Refinancing Rates & Occupancy Pressure",
            "severity": "High",
            "detail": "Elevated borrowing yields reduce net asset values and strain commercial/office lease renewals.",
        },
    ],
}

_DEFAULT_SECTOR_RISKS: List[Dict[str, str]] = [
    {
        "title": "Macroeconomic & Interest-Rate Regime Sensitivity",
        "severity": "Medium",
        "detail": "Broad equity discount rates, inflation prints, and currency movements influence valuation multiples and cost of capital.",
    },
    {
        "title": "Competitive Margin & Execution Risk",
        "severity": "Medium",
        "detail": "Pricing competition, input-cost inflation, or slower demand can compress operating margins relative to market expectations.",
    },
]


def _safe_num(val: Any, digits: int = 2) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if not math.isfinite(f):
            return None
        return round(f, digits)
    except Exception:
        return None


def _downsample_indices(n: int, max_points: int = 160) -> List[int]:
    if n <= max_points:
        return list(range(n))
    step = (n - 1) / (max_points - 1)
    idxs = sorted({int(round(i * step)) for i in range(max_points)})
    if idxs[-1] != n - 1:
        idxs.append(n - 1)
    return idxs


# ─── 1. Historical Volatility Analysis ─────────────────────────────────────────
def compute_historical_volatility_analysis(
    df_full: pd.DataFrame,
    df_window: pd.DataFrame,
    ind_vol: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute multi-horizon annualized volatility, downside deviation, VaR/CVaR, Sharpe/Sortino, and chart series."""
    close_win = df_window["Close"].astype(float).reset_index(drop=True)
    dates_win = pd.to_datetime(df_window["Date"]).dt.strftime("%Y-%m-%d").reset_index(drop=True)

    simple_ret = close_win.pct_change().dropna()
    log_ret = np.log(close_win / close_win.shift(1)).dropna()

    n_ret = len(log_ret)
    ann_vol = _safe_num(float(log_ret.std() * math.sqrt(252.0) * 100.0)) if n_ret >= 2 else None
    daily_std = _safe_num(float(simple_ret.std() * 100.0)) if n_ret >= 2 else None

    vol_20 = _safe_num(ind_vol.get("rolling_short_ann_pct"))
    vol_60 = _safe_num(ind_vol.get("rolling_60d_ann_pct"))
    atr_pct = _safe_num(ind_vol.get("atr_pct_of_price"))

    # Downside deviation (semi-deviation below 0%) annualized
    neg_rets = simple_ret[simple_ret < 0.0]
    if len(simple_ret) >= 5:
        downside_sq_mean = float(np.mean(np.minimum(simple_ret.values, 0.0) ** 2))
        downside_ann = _safe_num(math.sqrt(downside_sq_mean) * math.sqrt(252.0) * 100.0)
    else:
        downside_ann = None

    # Historical 95% 1-Day Value-at-Risk & Conditional VaR (Expected Shortfall)
    var_95_pct: Optional[float] = None
    cvar_95_pct: Optional[float] = None
    if len(simple_ret) >= 10:
        q05 = float(np.percentile(simple_ret.values, 5.0))
        tail = simple_ret.values[simple_ret.values <= q05]
        var_95_pct = round(q05 * 100.0, 2)
        cvar_95_pct = round(float(np.mean(tail)) * 100.0, 2) if len(tail) > 0 else var_95_pct

    # Worst & best single sessions
    worst_day_pct = None
    worst_day_date = None
    best_day_pct = None
    best_day_date = None
    if not simple_ret.empty:
        w_idx = simple_ret.idxmin()
        b_idx = simple_ret.idxmax()
        worst_day_pct = round(float(simple_ret.loc[w_idx]) * 100.0, 2)
        worst_day_date = str(dates_win.loc[w_idx])
        best_day_pct = round(float(simple_ret.loc[b_idx]) * 100.0, 2)
        best_day_date = str(dates_win.loc[b_idx])

    # Annualized return / Sharpe & Sortino proxies (zero risk-free baseline comparison)
    ann_ret_pct = None
    sharpe_approx = None
    sortino_approx = None
    if len(close_win) >= 10 and close_win.iloc[0] > 0:
        years = max(len(close_win) / 252.0, 1.0 / 12.0)
        tot_ratio = float(close_win.iloc[-1] / close_win.iloc[0])
        if tot_ratio > 0:
            ann_ret = ((tot_ratio ** (1.0 / years)) - 1.0) * 100.0
            ann_ret_pct = round(ann_ret, 2)
            if ann_vol and ann_vol > 0:
                sharpe_approx = round(ann_ret / ann_vol, 2)
            if downside_ann and downside_ann > 0:
                sortino_approx = round(ann_ret / downside_ann, 2)

    ref_vol = vol_20 if vol_20 is not None else (ann_vol or 25.0)
    if ref_vol > 50.0:
        regime = "Extreme Volatility (>50% Ann.)"
        risk_tier = "Critical"
    elif ref_vol > 35.0:
        regime = "High Volatility (35%–50% Ann.)"
        risk_tier = "High"
    elif ref_vol >= 20.0:
        regime = "Moderate Volatility (20%–35% Ann.)"
        risk_tier = "Moderate"
    else:
        regime = "Low Volatility (<20% Ann.)"
        risk_tier = "Low"

    # Downsampled rolling volatility chart series
    vol_s20 = df_window.get("Vol_Short_Ann_Pct")
    vol_s60 = df_window.get("Vol_Long_Ann_Pct")
    idxs = _downsample_indices(len(df_window), 140)
    rolling_series: List[Dict[str, Any]] = []
    for idx in idxs:
        v20_pt = _safe_num(vol_s20.iloc[idx]) if vol_s20 is not None else None
        v60_pt = _safe_num(vol_s60.iloc[idx]) if vol_s60 is not None else None
        rolling_series.append({
            "date": str(dates_win.iloc[idx]),
            "vol_20d": v20_pt,
            "vol_60d": v60_pt,
        })

    # Volatility expansion check (short-term spike vs 60D baseline)
    vol_expanding = bool(vol_20 is not None and vol_60 is not None and vol_20 > vol_60 * 1.25)

    return {
        "sessions_analyzed": int(len(close_win)),
        "vol_20d_ann_pct": vol_20,
        "vol_60d_ann_pct": vol_60,
        "period_ann_vol_pct": ann_vol,
        "daily_return_std_pct": daily_std,
        "downside_deviation_ann_pct": downside_ann,
        "atr_pct_of_price": atr_pct,
        "var_95_daily_pct": var_95_pct,
        "cvar_95_daily_pct": cvar_95_pct,
        "annualized_return_pct": ann_ret_pct,
        "sharpe_ratio_approx": sharpe_approx,
        "sortino_ratio_approx": sortino_approx,
        "worst_single_day": {"date": worst_day_date, "return_pct": worst_day_pct},
        "best_single_day": {"date": best_day_date, "return_pct": best_day_pct},
        "volatility_regime": regime,
        "volatility_risk_tier": risk_tier,
        "volatility_expanding": vol_expanding,
        "rolling_series": rolling_series,
    }


# ─── 2. Maximum Drawdown Calculation ─────────────────────────────────────────
def compute_drawdown_analysis(df_window: pd.DataFrame) -> Dict[str, Any]:
    """Compute cumulative peak-to-trough drawdown curve, Max Drawdown %, peak/trough/recovery dates, and worst episodes."""
    df = df_window.sort_values("Date").reset_index(drop=True)
    closes = df["Close"].astype(float).values
    dates = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d").tolist()
    n = len(closes)

    if n < 2:
        return {
            "max_drawdown_pct": 0.0,
            "current_drawdown_pct": 0.0,
            "drawdown_severity": "Insufficient Data",
            "episodes": [],
            "underwater_series": [],
        }

    running_max = np.maximum.accumulate(closes)
    drawdowns = (closes - running_max) / np.where(running_max > 0, running_max, 1.0) * 100.0

    # Global max drawdown in window
    trough_idx = int(np.argmin(drawdowns))
    max_dd_pct = round(float(drawdowns[trough_idx]), 2)
    trough_price = round(float(closes[trough_idx]), 2)
    trough_date = dates[trough_idx]

    # Peak preceding trough_idx
    pre_slice = closes[: trough_idx + 1]
    peak_idx = int(np.argmax(pre_slice))
    peak_price = round(float(closes[peak_idx]), 2)
    peak_date = dates[peak_idx]

    # Recovery date after trough_idx (first close >= peak_price)
    recovery_idx: Optional[int] = None
    for k in range(trough_idx + 1, n):
        if closes[k] >= closes[peak_idx]:
            recovery_idx = k
            break

    recovery_date = dates[recovery_idx] if recovery_idx is not None else "Not yet recovered"
    days_to_trough = int((pd.Timestamp(trough_date) - pd.Timestamp(peak_date)).days)
    if recovery_idx is not None:
        recovery_duration_days = int((pd.Timestamp(recovery_date) - pd.Timestamp(peak_date)).days)
    else:
        recovery_duration_days = int((pd.Timestamp(dates[-1]) - pd.Timestamp(peak_date)).days)

    current_dd_pct = round(float(drawdowns[-1]), 2)
    cur_peak_price = round(float(running_max[-1]), 2)
    cur_peak_idx = int(np.where(closes == running_max[-1])[0][-1])
    cur_peak_date = dates[cur_peak_idx]

    # Extract distinct peak-to-peak drawdown episodes
    episodes: List[Dict[str, Any]] = []
    i = 0
    while i < n:
        if drawdowns[i] < -0.5:
            # Start of underwater episode
            ep_peak_idx = max(0, i - 1)
            j = i
            while j < n and drawdowns[j] < 0.0:
                j += 1
            ep_end = min(j, n - 1)
            sub_dd = drawdowns[ep_peak_idx : ep_end + 1]
            local_trough_rel = int(np.argmin(sub_dd))
            ep_trough_idx = ep_peak_idx + local_trough_rel
            ep_dd_val = round(float(drawdowns[ep_trough_idx]), 2)
            ep_recovered = j < n and drawdowns[j] >= 0.0
            episodes.append({
                "peak_date": dates[ep_peak_idx],
                "peak_price": round(float(closes[ep_peak_idx]), 2),
                "trough_date": dates[ep_trough_idx],
                "trough_price": round(float(closes[ep_trough_idx]), 2),
                "recovery_date": dates[j] if ep_recovered else "Ongoing",
                "drawdown_pct": ep_dd_val,
                "duration_days": int((pd.Timestamp(dates[ep_trough_idx]) - pd.Timestamp(dates[ep_peak_idx])).days),
            })
            i = j + 1
        else:
            i += 1

    top_episodes = sorted(episodes, key=lambda x: x["drawdown_pct"])[:4]

    abs_mdd = abs(max_dd_pct)
    if abs_mdd >= 35.0:
        dd_severity = "Severe Drawdown (>=35% Peak-to-Trough)"
    elif abs_mdd >= 20.0:
        dd_severity = "High Drawdown (20%–35% Peak-to-Trough)"
    elif abs_mdd >= 10.0:
        dd_severity = "Moderate Drawdown (10%–20%)"
    else:
        dd_severity = "Low Drawdown (<10%)"

    # Downsampled underwater chart series (keep trough & peak exact points too)
    idxs = sorted(set(_downsample_indices(n, 150)) | {peak_idx, trough_idx})
    underwater_series = [
        {
            "date": dates[idx],
            "close": round(float(closes[idx]), 2),
            "peak": round(float(running_max[idx]), 2),
            "drawdown_pct": round(float(drawdowns[idx]), 2),
        }
        for idx in idxs
    ]

    return {
        "max_drawdown_pct": max_dd_pct,
        "peak_price": peak_price,
        "peak_date": peak_date,
        "trough_price": trough_price,
        "trough_date": trough_date,
        "recovery_date": recovery_date,
        "recovered": recovery_idx is not None,
        "days_to_trough": days_to_trough,
        "recovery_or_ongoing_days": recovery_duration_days,
        "current_drawdown_pct": current_dd_pct,
        "current_peak_price": cur_peak_price,
        "current_peak_date": cur_peak_date,
        "drawdown_severity": dd_severity,
        "episodes": top_episodes,
        "underwater_series": underwater_series,
    }


# ─── 3. Financial & Sector-Related Risks ─────────────────────────────────────
def identify_financial_and_sector_risks(
    fundamental: Dict[str, Any],
    news: Dict[str, Any],
    sector: Optional[str],
    industry: Optional[str],
) -> Dict[str, Any]:
    """Identify company-specific balance sheet/profitability/valuation risks and sector headwinds."""
    rev = fundamental.get("revenue_and_earnings_analysis") or {}
    prof = fundamental.get("profitability_analysis") or {}
    debt = fundamental.get("debt_and_financial_stability_analysis") or {}
    ratios = fundamental.get("financial_ratios_calculation") or {}
    peers = fundamental.get("peer_comparison") or {}

    fin_risks: List[Dict[str, str]] = []

    net_margin = prof.get("net_profit_margin_pct")
    roe = prof.get("roe_pct")
    prof_tier = prof.get("profitability_range", "Data Unavailable")
    rev_growth = rev.get("revenue_yoy_growth_pct")
    ni_growth = rev.get("earnings_yoy_growth_pct")
    fcf = rev.get("free_cash_flow")
    net_inc = rev.get("net_income")

    if prof_tier == "Not Profitable" or (net_inc is not None and net_inc <= 0):
        fin_risks.append({
            "category": "Profitability / Earnings Risk",
            "severity": "High",
            "title": "Loss-Making or Weak Profitability Profile",
            "detail": (
                f"Company is classified as '{prof_tier}'"
                + (f" (Net Margin {net_margin:.2f}%, ROE {roe:.2f}%)" if net_margin is not None and roe is not None else "")
                + ", limiting internal cash generation."
            ),
        })
    elif net_margin is not None and net_margin < 5.0:
        fin_risks.append({
            "category": "Profitability / Margin Risk",
            "severity": "Medium",
            "title": "Thin Operating Buffer (Net Margin < 5%)",
            "detail": f"Net profit margin of {net_margin:.2f}% leaves narrow cushion against cost inflation or revenue dips.",
        })

    if rev_growth is not None and rev_growth < 0.0:
        fin_risks.append({
            "category": "Top-Line Contraction Risk",
            "severity": "High" if rev_growth <= -10.0 else "Medium",
            "title": f"Declining Revenue ({rev_growth:+.2f}% YoY)",
            "detail": f"Year-over-year revenue contraction of {rev_growth:+.2f}% indicates demand headwinds or market-share loss.",
        })

    if ni_growth is not None and ni_growth < -10.0:
        fin_risks.append({
            "category": "Earnings Erosion Risk",
            "severity": "High" if ni_growth <= -25.0 else "Medium",
            "title": f"Declining Earnings Growth ({ni_growth:+.2f}% YoY)",
            "detail": f"Net income dropped {abs(ni_growth):.2f}% YoY, raising risk of downward earnings revisions.",
        })

    if fcf is not None and fcf < 0:
        fin_risks.append({
            "category": "Cash Burn Risk",
            "severity": "High",
            "title": "Negative Free Cash Flow",
            "detail": "Negative operating cash flow after capex increases reliance on external debt or equity dilution.",
        })

    de_ratio = debt.get("debt_to_equity_ratio")
    stab_score = debt.get("financial_stability_score")
    cash_to_debt = debt.get("cash_to_debt_ratio")
    solvency_buf = debt.get("solvency_buffer_pct")

    if (de_ratio is not None and de_ratio > 1.5) or (stab_score is not None and stab_score < 45):
        fin_risks.append({
            "category": "Leverage & Solvency Risk",
            "severity": "High",
            "title": f"Elevated Debt Burden (D/E: {de_ratio if de_ratio is not None else 'N/A'})",
            "detail": (
                f"Financial Stability Score of {stab_score}/100 ({debt.get('stability_category')})"
                + (f" and solvency buffer {solvency_buf:.1f}%" if solvency_buf is not None else "")
                + " increases refinancing vulnerability."
            ),
        })
    elif de_ratio is not None and de_ratio > 0.8:
        fin_risks.append({
            "category": "Leverage Watch",
            "severity": "Medium",
            "title": f"Moderate Debt Leverage (D/E: {de_ratio:.2f}x)",
            "detail": "Interest-rate moves and refinancing spreads should be monitored against operating cash coverage.",
        })

    if cash_to_debt is not None and cash_to_debt < 0.25 and de_ratio and de_ratio > 0.5:
        fin_risks.append({
            "category": "Liquidity Coverage Risk",
            "severity": "Medium",
            "title": f"Tight Cash-to-Debt Ratio ({cash_to_debt:.2f}x)",
            "detail": "Liquid cash & short-term investments cover less than 25% of total long-term debt obligations.",
        })

    pe = ratios.get("pe_ratio")
    if pe is not None and pe > 40.0:
        fin_risks.append({
            "category": "Valuation Compression Risk",
            "severity": "Medium",
            "title": f"Elevated Earnings Multiple (P/E: {pe:.1f}x)",
            "detail": "High valuation multiple leaves minimal margin of safety if growth slows or guidance disappoints.",
        })

    # Peer underperformance comparison
    peer_avg = peers.get("peer_average") or {}
    if peer_avg.get("net_margin_pct") is not None and net_margin is not None and net_margin + 3.0 < peer_avg["net_margin_pct"]:
        fin_risks.append({
            "category": "Competitive Margin Lag",
            "severity": "Medium",
            "title": "Trailing Sector Peer Profitability",
            "detail": f"Net margin ({net_margin:.1f}%) trails peer average ({peer_avg['net_margin_pct']:.1f}%).",
        })

    # Sector-related structural risks + live regulatory/news signals
    sector_clean = (sector or "General Equities").strip()
    sector_key = sector_clean.lower()
    base_sector_risks = list(_SECTOR_RISKS.get(sector_key, _DEFAULT_SECTOR_RISKS))

    # Inject live sector/regulatory trigger from News Agent if active
    event_counts = news.get("event_counts") or {}
    if (event_counts.get("regulatory") or 0) > 0:
        base_sector_risks.insert(0, {
            "title": f"Active Regulatory / Legal News Flow ({event_counts['regulatory']} item(s))",
            "severity": "High" if event_counts["regulatory"] >= 3 else "Medium",
            "detail": "Live news/filings monitoring detected active regulatory, compliance, or legal headlines for this issuer.",
        })
    if (event_counts.get("acquisitions") or 0) > 0:
        base_sector_risks.append({
            "title": f"M&A Integration & Deal-Closing Risk ({event_counts['acquisitions']} item(s))",
            "severity": "Medium",
            "detail": "Active acquisition or merger coverage brings capital-allocation, integration, and regulatory-clearance risks.",
        })

    fin_high = sum(1 for r in fin_risks if r["severity"] == "High")
    fin_med = sum(1 for r in fin_risks if r["severity"] == "Medium")
    fin_score = min(100.0, round(fin_high * 28.0 + fin_med * 14.0 + (10.0 if not fin_risks and prof_tier == "Data Unavailable" else 0.0), 1))

    return {
        "sector": sector_clean,
        "industry": industry or "N/A",
        "financial_risks": fin_risks,
        "sector_risks": base_sector_risks,
        "financial_risk_score": fin_score,
        "financial_risk_tier": (
            "High" if fin_score >= 55 else "Moderate" if fin_score >= 25 else "Low"
        ),
    }


# ─── 4. Cross-Agent Conflicting Findings Detection ───────────────────────────
def _classify_fundamental_stance(fundamental: Dict[str, Any]) -> Tuple[str, str]:
    rev = fundamental.get("revenue_and_earnings_analysis") or {}
    prof = fundamental.get("profitability_analysis") or {}
    debt = fundamental.get("debt_and_financial_stability_analysis") or {}

    prof_tier = prof.get("profitability_range", "Data Unavailable")
    ni_g = rev.get("earnings_yoy_growth_pct")
    rev_g = rev.get("revenue_yoy_growth_pct")
    net_m = prof.get("net_profit_margin_pct")
    stab = debt.get("financial_stability_score")

    neg_reasons: List[str] = []
    pos_reasons: List[str] = []

    if prof_tier == "Not Profitable":
        neg_reasons.append("Not Profitable tier")
    elif prof_tier == "Highly Profitable":
        pos_reasons.append("Highly Profitable tier")
    elif prof_tier == "Moderately Profitable":
        pos_reasons.append("Moderately Profitable tier")

    if ni_g is not None:
        if ni_g <= -5.0:
            neg_reasons.append(f"declining earnings ({ni_g:+.1f}% YoY)")
        elif ni_g >= 8.0:
            pos_reasons.append(f"growing earnings ({ni_g:+.1f}% YoY)")

    if rev_g is not None:
        if rev_g <= -3.0:
            neg_reasons.append(f"contracting revenue ({rev_g:+.1f}% YoY)")
        elif rev_g >= 5.0:
            pos_reasons.append(f"growing revenue ({rev_g:+.1f}% YoY)")

    if stab is not None:
        if stab < 45:
            neg_reasons.append(f"elevated leverage (stability {stab}/100)")
        elif stab >= 70:
            pos_reasons.append(f"strong balance sheet (stability {stab}/100)")

    if neg_reasons and (
        prof_tier == "Not Profitable"
        or (ni_g is not None and ni_g <= -8.0)
        or len(neg_reasons) >= len(pos_reasons)
    ):
        return "Bearish / Weak", f"Fundamental weaknesses flagged: {', '.join(neg_reasons)}."
    if pos_reasons and not neg_reasons:
        return "Bullish / Strong", f"Healthy fundamentals: {', '.join(pos_reasons)}" + (f" (Net Margin {net_m:.1f}%)." if net_m is not None else ".")
    if pos_reasons or neg_reasons:
        return "Mixed / Neutral", f"Balanced/mixed financial profile ({'; '.join(pos_reasons + neg_reasons)})."
    return "Insufficient Data", "Core financial statement metrics are incomplete."


def _classify_technical_stance(
    conditions: Dict[str, Any],
    forecast: Dict[str, Any],
) -> Tuple[str, str]:
    sig = conditions.get("overall_signal", "Mixed Signals")
    fc_chg = forecast.get("predicted_change_pct") if forecast.get("available") else None
    sc = conditions.get("signal_counts") or {}

    if sig == "Upward Trend":
        fc_txt = f" and ML forecast projects {fc_chg:+.2f}%" if fc_chg is not None else ""
        return "Bullish", f"Technical indicators signal Upward Trend ({sc.get('bullish', 0)} bullish vs {sc.get('bearish', 0)} bearish){fc_txt}."
    if sig == "Downward Trend":
        fc_txt = f" and ML forecast projects {fc_chg:+.2f}%" if fc_chg is not None else ""
        return "Bearish", f"Technical indicators signal Downward Trend ({sc.get('bearish', 0)} bearish vs {sc.get('bullish', 0)} bullish){fc_txt}."
    fc_txt = f" (ML forecast: {fc_chg:+.2f}%)" if fc_chg is not None else ""
    return "Mixed / Neutral", f"Technical indicators show Mixed Signals ({sc.get('bullish', 0)} bullish, {sc.get('bearish', 0)} bearish){fc_txt}."


def _classify_news_stance(news: Dict[str, Any]) -> Tuple[str, str]:
    if not news or (news.get("total_articles") or 0) == 0:
        return "Insufficient Data", "No recent news or filings returned for sentiment cross-check."
    overall = news.get("overall_sentiment") or {}
    label = overall.get("label", "Neutral")
    score = overall.get("score", 0.0)
    counts = overall.get("counts") or {}
    pos_c = counts.get("positive", 0)
    neg_c = counts.get("negative", 0)

    if label == "Positive" or (score >= 8.0 and pos_c >= neg_c + 2):
        return "Bullish", f"News sentiment is positive (score {score:+.1f}; {pos_c} positive vs {neg_c} negative items)."
    if label == "Negative" or (score <= -5.0 and neg_c >= pos_c + 2):
        return "Bearish", f"News sentiment leans negative (score {score:+.1f}; {neg_c} negative vs {pos_c} positive items)."
    return "Mixed / Neutral", f"News sentiment is neutral/mixed (score {score:+.1f}; {pos_c} positive, {neg_c} negative, {counts.get('neutral', 0)} neutral)."


def detect_cross_agent_conflicts(
    fundamental: Dict[str, Any],
    conditions: Dict[str, Any],
    forecast: Dict[str, Any],
    news: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Detect explicit disagreements between Technical Analysis, Fundamental Analysis,
    ML Forecasts, and News & Sentiment findings rather than smoothing them over.
    """
    fund_stance, fund_reason = _classify_fundamental_stance(fundamental)
    tech_stance, tech_reason = _classify_technical_stance(conditions, forecast)
    news_stance, news_reason = _classify_news_stance(news)

    conflicts: List[Dict[str, Any]] = []

    def is_bull(s: str) -> bool:
        return s.startswith("Bullish")

    def is_bear(s: str) -> bool:
        return s.startswith("Bearish")

    # 1. Technical vs Fundamental (Explicit prompt example!)
    if is_bull(tech_stance) and is_bear(fund_stance):
        conflicts.append({
            "pair": "Technical Analysis vs. Fundamental Analysis",
            "severity": "High",
            "type": "Positive Technicals vs. Declining / Weak Fundamentals",
            "agent_a": {"name": "Technical Agent", "stance": tech_stance, "evidence": tech_reason},
            "agent_b": {"name": "Fundamental Agent", "stance": fund_stance, "evidence": fund_reason},
            "implication": (
                "Warning: Price momentum looks positive, but underlying profitability, growth, or debt metrics "
                "are deteriorating. Rallies unsupported by fundamentals carry elevated mean-reversion risk."
            ),
        })
    elif is_bear(tech_stance) and is_bull(fund_stance):
        conflicts.append({
            "pair": "Technical Analysis vs. Fundamental Analysis",
            "severity": "Medium",
            "type": "Strong Fundamentals vs. Bearish Price Trend",
            "agent_a": {"name": "Technical Agent", "stance": tech_stance, "evidence": tech_reason},
            "agent_b": {"name": "Fundamental Agent", "stance": fund_stance, "evidence": fund_reason},
            "implication": (
                "Healthy financial statements contrast with weak near-term price action. Market may be pricing "
                "macro headwinds ahead of earnings, or presenting a pullback pending trend stabilization."
            ),
        })

    # 2. ML Price Forecast Direction vs Technical Conditions OR Fundamental Recommendation
    fc_chg = forecast.get("predicted_change_pct") if forecast.get("available") else None
    sig = conditions.get("overall_signal", "Mixed Signals")
    if fc_chg is not None:
        if fc_chg > 0.5 and sig == "Downward Trend":
            conflicts.append({
                "pair": "ML Price Forecast vs. Historical Technical Trend",
                "severity": "Medium",
                "type": "Forecast Rebound Inside Ongoing Downtrend",
                "agent_a": {"name": "ML Forecast", "stance": f"Bullish ({fc_chg:+.2f}%)", "evidence": f"Quantile ensemble projects {fc_chg:+.2f}% rebound over {forecast.get('horizon_short')}."},
                "agent_b": {"name": "Technical Conditions", "stance": "Downward Trend", "evidence": tech_reason},
                "implication": "The short-horizon ML forecast anticipates a mean-reversion bounce even though moving averages remain bearish.",
            })
        elif fc_chg < -0.5 and sig == "Upward Trend":
            conflicts.append({
                "pair": "ML Price Forecast vs. Historical Technical Trend",
                "severity": "Medium",
                "type": "Forecast Pullback Inside Uptrend",
                "agent_a": {"name": "ML Forecast", "stance": f"Bearish ({fc_chg:+.2f}%)", "evidence": f"Quantile ensemble projects {fc_chg:+.2f}% pullback over {forecast.get('horizon_short')}."},
                "agent_b": {"name": "Technical Conditions", "stance": "Upward Trend", "evidence": tech_reason},
                "implication": "Indicators reflect a prior uptrend, while short-term ML features warn of overbought exhaustion or reversal risk.",
            })

    # 3. News & Sentiment vs Technical / Fundamental
    if (is_bull(tech_stance) or is_bull(fund_stance)) and is_bear(news_stance):
        conflicts.append({
            "pair": "News & Sentiment vs. Quantitative Agents",
            "severity": "High",
            "type": "Negative News Sentiment Divergence",
            "agent_a": {"name": "News & Sentiment Agent", "stance": news_stance, "evidence": news_reason},
            "agent_b": {
                "name": "Technical / Fundamental",
                "stance": tech_stance if is_bull(tech_stance) else fund_stance,
                "evidence": tech_reason if is_bull(tech_stance) else fund_reason,
            },
            "implication": "Unfavorable news headlines or regulatory developments may override historical chart or trailing balance-sheet strength.",
        })
    elif is_bear(fund_stance) and is_bull(news_stance):
        conflicts.append({
            "pair": "News & Sentiment vs. Fundamental Health",
            "severity": "Medium",
            "type": "Optimistic Headlines vs. Weak Financial Metrics",
            "agent_a": {"name": "News & Sentiment Agent", "stance": news_stance, "evidence": news_reason},
            "agent_b": {"name": "Fundamental Agent", "stance": fund_stance, "evidence": fund_reason},
            "implication": "Upbeat press sentiment contrasts with weak reported margins or leverage; validate hype against audited cash flows.",
        })

    # 4. Internal divergences inside Technical or News agents
    if sig == "Mixed Signals":
        sc = conditions.get("signal_counts") or {}
        if (sc.get("bullish") or 0) > 0 and (sc.get("bearish") or 0) > 0:
            conflicts.append({
                "pair": "Intra-Agent Technical Divergence",
                "severity": "Low",
                "type": "Mixed Technical Indicator Signals",
                "agent_a": {"name": "Bullish Indicators", "stance": f"{sc.get('bullish')} Bullish", "evidence": "Selected trend/momentum indicators favor upside."},
                "agent_b": {"name": "Bearish Indicators", "stance": f"{sc.get('bearish')} Bearish", "evidence": "Competing moving averages or oscillators point downward."},
                "implication": "Technical indicators themselves disagree, pointing to choppy consolidation rather than a clean trend.",
            })

    news_conflicts = news.get("conflicting_reports") or {}
    if news_conflicts.get("conflict_detected"):
        conflicts.append({
            "pair": "Intra-Agent News Coverage Conflict",
            "severity": news_conflicts.get("severity", "Moderate"),
            "type": "Contradictory Market Headlines",
            "agent_a": {"name": "Positive News", "stance": f"{news_conflicts.get('positive_count', 0)} Positive", "evidence": news_conflicts.get("summary", "")},
            "agent_b": {"name": "Negative News", "stance": f"{news_conflicts.get('negative_count', 0)} Negative", "evidence": "Live media sources report competing bullish and bearish catalysts."},
            "implication": "Opposing news narratives elevate headline-driven volatility risk.",
        })

    high_c = sum(1 for c in conflicts if c["severity"] == "High")
    med_c = sum(1 for c in conflicts if c["severity"] in ("Medium", "Moderate"))
    agreement_score = round(max(15.0, 100.0 - high_c * 30.0 - med_c * 15.0 - max(0, len(conflicts) - high_c - med_c) * 8.0), 1)

    return {
        "conflicts_detected": len(conflicts) > 0,
        "conflict_count": len(conflicts),
        "agreement_score_pct": agreement_score,
        "agent_stances": [
            {"agent": "Fundamental Analysis Agent", "stance": fund_stance, "summary": fund_reason},
            {"agent": "Technical Analysis Agent", "stance": tech_stance, "summary": tech_reason},
            {"agent": "News & Sentiment Agent", "stance": news_stance, "summary": news_reason},
        ],
        "conflicts": conflicts,
    }


# ─── 5. Missing or Outdated Information Audit ────────────────────────────────
def audit_missing_and_outdated_info(
    df_window: pd.DataFrame,
    meta: Dict[str, Any],
    prep_report: Dict[str, Any],
    fundamental: Dict[str, Any],
    news: Dict[str, Any],
    fund_error: Optional[str],
    news_error: Optional[str],
) -> Dict[str, Any]:
    """Identify stale market bars, aging fiscal statements, missing ratios, SEC coverage gaps, and speculative news."""
    now_utc = datetime.now(timezone.utc)
    issues: List[Dict[str, str]] = []
    missing_items: List[str] = []
    outdated_items: List[str] = []

    # 1. OHLCV Staleness & Preprocessing Audit
    latest_bar_date_str = pd.Timestamp(df_window["Date"].iloc[-1]).strftime("%Y-%m-%d")
    bar_age_days = max(0, (now_utc.date() - pd.Timestamp(latest_bar_date_str).date()).days)
    data_src = meta.get("data_source", "")
    is_archive_fallback = "archive" in data_src.lower() or "fallback" in data_src.lower()

    if is_archive_fallback or bar_age_days > 14:
        severity = "High" if (is_archive_fallback or bar_age_days > 45) else "Medium"
        msg = (
            f"OHLCV data ends on {latest_bar_date_str} ({bar_age_days} days old; source: {data_src}). "
            "Technical and volatility metrics may not reflect current market pricing."
        )
        outdated_items.append(f"market_data.latest_bar ({latest_bar_date_str}, {bar_age_days}d old)")
        issues.append({"category": "Outdated Price Data", "severity": severity, "detail": msg})

    imputed_bars = int(prep_report.get("missing_values_imputed") or 0)
    dups = int(prep_report.get("duplicates_removed") or 0)
    if imputed_bars > 0 or dups > 0:
        issues.append({
            "category": "OHLCV Cleaning Needed",
            "severity": "Low",
            "detail": f"Preprocessed {imputed_bars} imputed bar values and {dups} duplicate date entries before computing risk metrics.",
        })

    # 2. Fundamental Completeness & Fiscal Period Freshness
    if fund_error:
        missing_items.append("fundamental_agent.full_report")
        issues.append({
            "category": "Missing Fundamental Feed",
            "severity": "High",
            "detail": f"Fundamental analysis feed returned incomplete/error response: {fund_error}",
        })
    else:
        dq = fundamental.get("missing_or_inconsistent_financial_info") or {}
        comp_pct = dq.get("data_completeness_pct")
        for mf in (dq.get("missing_fields") or [])[:10]:
            missing_items.append(mf)
        for inc in (dq.get("inconsistencies_detected") or []):
            issues.append({"category": "Accounting / Data Inconsistency", "severity": "High", "detail": inc})

        rev = fundamental.get("revenue_and_earnings_analysis") or {}
        fiscal_str = str(rev.get("fiscal_period") or "")
        if fiscal_str and fiscal_str != "Latest Available":
            try:
                fdate = pd.Timestamp(fiscal_str).date()
                fiscal_age_days = (now_utc.date() - fdate).days
                if fiscal_age_days > 450:
                    outdated_items.append(f"financials.fiscal_period ({fiscal_str}, {fiscal_age_days}d old)")
                    issues.append({
                        "category": "Outdated Financial Statements",
                        "severity": "Medium",
                        "detail": f"Most recent annual financial statement date is {fiscal_str} ({fiscal_age_days} days ago).",
                    })
            except Exception:
                pass
        elif fiscal_str == "Latest Available":
            outdated_items.append("financials.fiscal_period_unverified")

        if comp_pct is not None and comp_pct < 75.0:
            issues.append({
                "category": "Incomplete Fundamental Coverage",
                "severity": "Medium" if comp_pct >= 55.0 else "High",
                "detail": f"Fundamental statement & ratio completeness is only {comp_pct}% ({len(dq.get('missing_fields') or [])} missing field(s)).",
            })

        peers = fundamental.get("peer_comparison") or {}
        if (peers.get("comparable_peers_count") or 0) == 0:
            missing_items.append("fundamental.peer_comparison")
            issues.append({
                "category": "Missing Peer Benchmarks",
                "severity": "Low",
                "detail": peers.get("comparison_status") or "No comparable peer benchmark data configured for this ticker.",
            })

    # 3. News & Official Disclosures Completeness
    if news_error:
        missing_items.append("news_agent.live_feed")
        issues.append({
            "category": "Missing News Feed",
            "severity": "Medium",
            "detail": f"Live financial news retrieval failed or timed out: {news_error}",
        })
    else:
        tot_news = int(news.get("total_articles") or 0)
        if tot_news < 5:
            missing_items.append(f"news.low_article_volume ({tot_news})")
            issues.append({
                "category": "Sparse News Coverage",
                "severity": "Medium",
                "detail": f"Only {tot_news} recent news/disclosure item(s) retrieved, limiting sentiment confidence.",
            })
        ticker_u = str(meta.get("ticker") or "").upper()
        if ticker_u.endswith((".NS", ".BO")):
            issues.append({
                "category": "Primary Filing Coverage Boundary",
                "severity": "Low",
                "detail": "SEC EDGAR API covers US-listed issuers; Indian NSE/BSE disclosures rely on indexed exchange press & news feeds rather than direct XBRL parsing.",
            })
        uncert_cnt = int((news.get("uncertain_information") or {}).get("uncertain_count") or 0)
        if uncert_cnt > 0:
            issues.append({
                "category": "Speculative / Unconfirmed Claims",
                "severity": "Medium" if uncert_cnt >= 3 else "Low",
                "detail": f"{uncert_cnt} retrieved headline(s) contain tentative or unverified market language.",
            })

    dq_score = fundamental.get("missing_or_inconsistent_financial_info", {}).get("data_completeness_pct")
    base_score = float(dq_score) if dq_score is not None else 70.0
    penalty = len(outdated_items) * 10.0 + (20.0 if fund_error else 0.0) + (12.0 if news_error else 0.0)
    reliability_score = round(max(10.0, min(100.0, base_score - penalty)), 1)
    reliability_tier = (
        "High Reliability" if reliability_score >= 80.0
        else "Moderate Reliability" if reliability_score >= 55.0
        else "Low / Limited Reliability"
    )

    return {
        "reliability_score": reliability_score,
        "reliability_tier": reliability_tier,
        "latest_price_date": latest_bar_date_str,
        "price_data_age_days": bar_age_days,
        "missing_count": len(missing_items),
        "missing_fields": missing_items,
        "outdated_count": len(outdated_items),
        "outdated_items": outdated_items,
        "issues": issues,
    }


# ─── 6. Alternative Scenarios (Explicitly Opposite to ML Forecast Prediction) ──
def build_alternative_scenarios(
    df_window: pd.DataFrame,
    forecast: Dict[str, Any],
    vol_analysis: Dict[str, Any],
    drawdown: Dict[str, Any],
    fin_sector_risks: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Construct concrete alternative scenarios directly opposite to the Agent 4 ML price forecast:
      - If ML Forecast predicts UPWARD/Bullish -> models Bearish Reversal & Severe Downside Stress scenarios
      - If ML Forecast predicts DOWNWARD/Bearish -> models Bullish Rebound & Strong Recovery Breakout scenarios
    Plus a Sideways / Stagnation invalidation scenario and multi-step trajectory comparison curves.
    """
    last_close = round(float(df_window["Close"].iloc[-1]), 2)
    horizon_days = int(forecast.get("horizon_days") or 5)
    horizon_label = forecast.get("horizon_label") or f"{horizon_days} Trading Days"
    fc_points = forecast.get("points") or []

    vol_ann_pct = float(vol_analysis.get("vol_20d_ann_pct") or vol_analysis.get("period_ann_vol_pct") or 25.0)
    daily_sigma = (vol_ann_pct / 100.0) / math.sqrt(252.0)

    if forecast.get("available") and fc_points:
        ml_target_close = float(forecast.get("predicted_target_close") or last_close)
        ml_change_pct = float(forecast.get("predicted_change_pct") or 0.0)
        ml_direction = "Bullish / Upward" if ml_change_pct >= 0 else "Bearish / Downward"
        step_dates = [p["date"] for p in fc_points]
        ml_curve = [float(p["predicted_close"]) for p in fc_points]
    else:
        # Fallback baseline if forecast bundle missing
        ml_target_close = last_close
        ml_change_pct = 0.0
        ml_direction = "Neutral / Flat"
        step_dates = [f"Day +{k}" for k in range(1, horizon_days + 1)]
        ml_curve = [last_close for _ in range(horizon_days)]

    is_ml_bullish = ml_change_pct >= 0

    # Anchor counter-move magnitude symmetrically using historical volatility & forecast displacement
    horizon_sigma = daily_sigma * math.sqrt(horizon_days)
    base_move_mag = max(abs(ml_change_pct) / 100.0 * 1.15, 1.25 * horizon_sigma, 0.025)
    stress_move_mag = max(base_move_mag * 1.65, 2.0 * horizon_sigma, 0.045)

    if is_ml_bullish:
        opp_sign = -1.0
        opposite_title = "Bearish Reversal Scenario (Opposite to Bullish ML Forecast)"
        stress_title = "Severe Downside Stress Scenario (-2.0σ Volatility Shock)"
        opp_prob = "25%–35%"
        stress_prob = "10%–15%"
        top_fin = (fin_sector_risks.get("financial_risks") or [{}])[0].get("title", "margin or valuation compression")
        opp_rationale = (
            f"While the ML ensemble forecasts a {ml_change_pct:+.2f}% rise to {ml_target_close:.2f}, a failure of "
            f"buying momentum, {top_fin}, or renewed macro selling could reverse price back toward support."
        )
        stress_rationale = (
            f"Models a tail volatility shock ({vol_ann_pct:.1f}% annualized vol regime) echoing the stock's prior "
            f"historical drawdown behavior (Max DD {drawdown.get('max_drawdown_pct')}%)."
        )
        triggers = [
            "Earnings miss, cautious forward guidance, or gross-margin contraction",
            "Break below 20D/50D moving average support or RSI rejection below 50",
            "Negative regulatory action, credit tightening, or broad market risk-off selloff",
        ]
    else:
        opp_sign = 1.0
        opposite_title = "Bullish Relief Rebound Scenario (Opposite to Bearish ML Forecast)"
        stress_title = "Strong Upside Breakout Scenario (+2.0σ Reversal Shock)"
        opp_prob = "25%–35%"
        stress_prob = "10%–15%"
        opp_rationale = (
            f"While the ML ensemble projects a {ml_change_pct:+.2f}% decline to {ml_target_close:.2f}, oversold "
            "short-covering, positive earnings surprises, or strategic announcements could drive a sharp upside rebound."
        )
        stress_rationale = (
            "Models a rapid sentiment squeeze if macro pressure eases or institutional accumulation reverses the downtrend."
        )
        triggers = [
            "Better-than-expected quarterly results, buyback, or value-accretive M&A announcement",
            "Short-covering rally from oversold RSI conditions or reclaim of 20D/50D SMA",
            "Favorable regulatory clearance or sector-wide valuation re-rating",
        ]

    # Build day-by-day curve trajectories for both Opposite & Stress scenarios (clean smooth sqrt-time path)
    opp_log_total = math.log(max(0.25, 1.0 + opp_sign * base_move_mag))
    stress_log_total = math.log(max(0.20, 1.0 + opp_sign * stress_move_mag))

    opp_curve: List[float] = []
    stress_curve: List[float] = []
    scenario_points: List[Dict[str, Any]] = []
    for k in range(horizon_days):
        frac = math.sqrt((k + 1) / max(horizon_days, 1))
        opp_p = round(last_close * math.exp(opp_log_total * frac), 2)
        str_p = round(last_close * math.exp(stress_log_total * frac), 2)
        opp_curve.append(opp_p)
        stress_curve.append(str_p)
        scenario_points.append({
            "step": k + 1,
            "date": step_dates[k],
            "ml_forecast_close": round(ml_curve[k], 2),
            "opposite_close": opp_p,
            "stress_close": str_p,
        })

    opp_end = opp_curve[-1]
    str_end = stress_curve[-1]
    opp_chg_pct = round(((opp_end / last_close) - 1.0) * 100.0, 2)
    str_chg_pct = round(((str_end / last_close) - 1.0) * 100.0, 2)

    # Neutral / Consolidation invalidation band
    flat_low = round(last_close * (1.0 - min(0.02, 0.4 * horizon_sigma)), 2)
    flat_high = round(last_close * (1.0 + min(0.02, 0.4 * horizon_sigma)), 2)

    return {
        "ml_baseline": {
            "available": bool(forecast.get("available")),
            "direction": ml_direction,
            "horizon_days": horizon_days,
            "horizon_label": horizon_label,
            "base_close": last_close,
            "target_close": round(ml_target_close, 2),
            "expected_change_pct": round(ml_change_pct, 2),
        },
        "opposite_scenario": {
            "title": opposite_title,
            "direction": "Bearish" if is_ml_bullish else "Bullish",
            "probability_band": opp_prob,
            "target_close": opp_end,
            "expected_change_pct": opp_chg_pct,
            "rationale": opp_rationale,
            "triggers": triggers,
        },
        "extreme_opposite_scenario": {
            "title": stress_title,
            "direction": "Bearish Stress" if is_ml_bullish else "Bullish Breakout",
            "probability_band": stress_prob,
            "target_close": str_end,
            "expected_change_pct": str_chg_pct,
            "rationale": stress_rationale,
        },
        "stagnation_scenario": {
            "title": "Range-Bound / Stagnation Scenario",
            "probability_band": "20%–30%",
            "range_low": flat_low,
            "range_high": flat_high,
            "rationale": (
                f"Competing signals keep {last_close:.2f} trapped between {flat_low:.2f} and {flat_high:.2f} "
                f"until next earnings or macro catalyst resolves direction."
            ),
        },
        "trajectory_points": scenario_points,
    }


# ─── 7. Uncertainty & Limitations Explanation ────────────────────────────────
def build_uncertainty_and_limitations(
    forecast: Dict[str, Any],
    vol_analysis: Dict[str, Any],
    missing_audit: Dict[str, Any],
    news: Dict[str, Any],
    conflicts: Dict[str, Any],
) -> Dict[str, Any]:
    """Explain quantitative model limits, forecast CI dispersion, data caveats, and rumor uncertainty."""
    limitations: List[Dict[str, str]] = []

    # 1. ML Forecast Horizon & Training Scope
    if forecast.get("available"):
        base_c = float(forecast.get("base_close") or 1.0)
        lo_c = float(forecast.get("lower_target_close") or base_c)
        hi_c = float(forecast.get("upper_target_close") or base_c)
        ci_width_pct = round(((hi_c - lo_c) / max(base_c, 1e-6)) * 100.0, 2)
        limitations.append({
            "area": "ML Price Forecast Dispersion & Regime Shift",
            "impact": "High" if ci_width_pct > 15.0 else "Medium",
            "explanation": (
                f"The {forecast.get('horizon_short', '1-Week')} ML projection carries an 80% confidence interval width of "
                f"±{ci_width_pct/2:.1f}% ({lo_c:.2f}–{hi_c:.2f}). Trained on historical OHLCV patterns across 98 NIFTY stocks, "
                "the model cannot foresee sudden earnings shocks, geopolitical surprises, or M&A announcements."
            ),
        })
    else:
        ci_width_pct = None
        limitations.append({
            "area": "ML Price Forecast Unavailable",
            "impact": "Medium",
            "explanation": "Insufficient price history or model bundle prevented ML horizon projection; scenario estimates use volatility scaling alone.",
        })

    # 2. Volatility Clustering
    if vol_analysis.get("volatility_expanding") or (vol_analysis.get("vol_20d_ann_pct") or 0) > 35.0:
        limitations.append({
            "area": "Fat-Tailed Volatility & Gap Risk",
            "impact": "High",
            "explanation": (
                f"Elevated 20D volatility ({vol_analysis.get('vol_20d_ann_pct')}%) and Historical 95% CVaR "
                f"({vol_analysis.get('cvar_95_daily_pct')}% average loss in worst 5% days) mean normal-distribution intervals "
                "can understate overnight gap risk."
            ),
        })

    # 3. Sentiment Model Limits & Unconfirmed Rumors
    uncert_cnt = int((news.get("uncertain_information") or {}).get("uncertain_count") or 0)
    limitations.append({
        "area": "NLP News Sentiment Model Scope",
        "impact": "Medium" if uncert_cnt > 0 else "Low",
        "explanation": (
            "Headline sentiment uses a LinearSVC classifier trained on FinancialPhraseBank (80.17% test accuracy). "
            "It scores headline wording rather than deep legal nuances in SEC/exchange exhibits"
            + (f", and {uncert_cnt} item(s) contain unconfirmed or speculative phrasing." if uncert_cnt > 0 else ".")
        ),
    })

    # 4. Data & Conflict Limitations
    if missing_audit.get("missing_count", 0) > 0 or missing_audit.get("outdated_count", 0) > 0:
        limitations.append({
            "area": "Data Completeness & Timeliness Gaps",
            "impact": "High" if missing_audit.get("reliability_score", 100) < 60 else "Medium",
            "explanation": (
                f"Detected {missing_audit.get('missing_count', 0)} missing and {missing_audit.get('outdated_count', 0)} outdated "
                f"data point(s) (Reliability Score: {missing_audit.get('reliability_score')}/100). "
                "Missing peer multiples, delayed filings, or fallback history lower cross-check precision."
            ),
        })

    if conflicts.get("conflicts_detected"):
        limitations.append({
            "area": "Inter-Agent Signal Disagreement",
            "impact": "High" if any(c.get("severity") == "High" for c in (conflicts.get("conflicts") or [])) else "Medium",
            "explanation": (
                f"Agents disagreed on {conflicts.get('conflict_count')} dimension(s) "
                f"(Agreement Score: {conflicts.get('agreement_score_pct')}%). Contradictory evidence requires manual verification before acting."
            ),
        })

    limitations.append({
        "area": "Observational Scope Constraints",
        "impact": "Low",
        "explanation": "Analysis excludes live options implied volatility, order-book depth, insider derivative holdings, and private management guidance.",
    })

    return {
        "forecast_ci_width_pct": ci_width_pct,
        "items": limitations,
    }


# ─── 8. Composite Risk Score & Executive Synthesis ────────────────────────────
def _compute_overall_risk(
    vol_analysis: Dict[str, Any],
    drawdown: Dict[str, Any],
    fin_sector: Dict[str, Any],
    conflicts: Dict[str, Any],
    missing_audit: Dict[str, Any],
    company_name: str,
    ticker: str,
) -> Dict[str, Any]:
    # Sub-scores on 0..100 scale
    vol_ref = float(vol_analysis.get("vol_20d_ann_pct") or vol_analysis.get("period_ann_vol_pct") or 25.0)
    vol_score = min(100.0, max(5.0, (vol_ref - 10.0) * 1.9))
    dd_abs = abs(float(drawdown.get("max_drawdown_pct") or 0.0))
    dd_score = min(100.0, max(5.0, dd_abs * 1.75))
    market_risk_score = round(vol_score * 0.5 + dd_score * 0.5, 1)

    fin_risk_score = float(fin_sector.get("financial_risk_score") or 20.0)
    conflict_risk_score = round(100.0 - float(conflicts.get("agreement_score_pct") or 100.0), 1)
    data_gap_risk_score = round(100.0 - float(missing_audit.get("reliability_score") or 80.0), 1)

    composite = round(
        0.35 * market_risk_score
        + 0.25 * fin_risk_score
        + 0.20 * conflict_risk_score
        + 0.20 * data_gap_risk_score,
        1,
    )

    if composite >= 75.0:
        level = "Severe Risk"
    elif composite >= 55.0:
        level = "High Risk"
    elif composite >= 32.0:
        level = "Moderate Risk"
    else:
        level = "Low Risk"

    first_conflict = (conflicts.get("conflicts") or [None])[0]
    conflict_note = (
        f" Key Agent Disagreement: {first_conflict['pair']} ({first_conflict['type']})."
        if first_conflict
        else " Analytical signals across Fundamental, Technical, and News agents show no major structural contradiction."
    )

    summary = (
        f"{company_name} ({ticker}) carries an overall {level} rating ({composite}/100) with "
        f"{vol_analysis.get('vol_20d_ann_pct') or vol_analysis.get('period_ann_vol_pct')}% annualized volatility, "
        f"{drawdown.get('max_drawdown_pct')}% period maximum drawdown, and {missing_audit.get('reliability_tier')} "
        f"({missing_audit.get('reliability_score')}/100).{conflict_note}"
    )

    return {
        "composite_risk_score": composite,
        "risk_level": level,
        "component_scores": {
            "market_volatility_drawdown": market_risk_score,
            "financial_and_sector": fin_risk_score,
            "cross_agent_conflict": conflict_risk_score,
            "data_uncertainty_gap": data_gap_risk_score,
        },
        "executive_verdict": summary,
    }


# ─── Main Orchestrator ────────────────────────────────────────────────────────
async def run_risk_analysis_agent(
    ticker: str,
    *,
    market: Optional[str] = None,
    period: str = "2y",
    db: Optional[AsyncSession] = None,
) -> Dict[str, Any]:
    """
    Aggregate Technical, Fundamental, and News & Sentiment findings for `ticker`,
    evaluate volatility/drawdown/financial/sector risks, highlight cross-agent
    conflicts, audit missing/stale info, and model opposite-to-ML-forecast scenarios.
    """
    period_key = period.strip().lower() if period and period.strip().lower() in PERIOD_BAR_COUNTS else "2y"

    # 1. Fetch & preprocess OHLCV cleanly (sequential wrt DB session)
    df_clean, prep_report, meta = await fetch_and_preprocess_ohlcv(
        ticker,
        requested_period=period_key,
        market=market,
        source_mode="auto",
        db=db,
        enrich_company_name=True,
    )

    resolved_ticker = meta["ticker"]
    resolved_market = meta["market"]
    company_name = meta["company_name"]

    # Compute indicators & technical evaluation + ML price forecast
    params = {
        "sma_short": 20, "sma_long": 50, "sma_trend": 200,
        "ema_short": 12, "ema_medium": 20, "ema_long": 26, "ema_trend": 50,
        "rsi_period": 14, "vol_window": 20,
    }
    df_ind = compute_technical_indicators(df_clean, **params)
    bar_limit = PERIOD_BAR_COUNTS.get(period_key)
    df_window = df_ind.tail(bar_limit).reset_index(drop=True) if bar_limit else df_ind.reset_index(drop=True)

    hist_trend = analyze_historical_trend(df_window)
    ind_summaries = build_indicator_summaries(df_window, params)
    tech_conditions = evaluate_technical_conditions(
        trend=hist_trend,
        indicators=ind_summaries,
        selected_indicators=["sma", "ema", "rsi", "macd", "volatility"],
        latest_close=float(df_window["Close"].iloc[-1]),
        currency_symbol=meta["currency_symbol"],
    )
    ml_forecast = predict_future_stock_prices(df_clean, df_window)

    # 2. Launch News & Sentiment in background (does not use DB session) while running Fundamental Agent sequentially on DB session
    news_task = asyncio.create_task(
        analyze_company_news_and_sentiment(
            ticker=resolved_ticker,
            company_name=company_name,
            market=resolved_market,
        )
    )

    fundamental: Dict[str, Any] = {}
    fund_error: Optional[str] = None
    try:
        fundamental = await analyze_company_fundamentals(
            ticker=resolved_ticker,
            market=resolved_market,
            db=db,
        )
        if fundamental.get("company_name"):
            company_name = fundamental["company_name"]
    except Exception as exc:
        fund_error = str(exc)

    news: Dict[str, Any] = {}
    news_error: Optional[str] = None
    try:
        news = await news_task
    except Exception as exc:
        news_error = str(exc)

    sector = fundamental.get("sector") if fundamental.get("sector") not in (None, "N/A", "") else None
    industry = fundamental.get("industry") if fundamental.get("industry") not in (None, "N/A", "") else None

    # 3. Execute all 7 Risk Agent Analytics
    vol_analysis = compute_historical_volatility_analysis(df_clean, df_window, ind_summaries["volatility"])
    drawdown = compute_drawdown_analysis(df_window)
    fin_sector = identify_financial_and_sector_risks(fundamental, news, sector, industry)
    conflicts = detect_cross_agent_conflicts(fundamental, tech_conditions, ml_forecast, news)
    missing_audit = audit_missing_and_outdated_info(
        df_window, meta, prep_report, fundamental, news, fund_error, news_error
    )
    alt_scenarios = build_alternative_scenarios(df_window, ml_forecast, vol_analysis, drawdown, fin_sector)
    uncertainty = build_uncertainty_and_limitations(ml_forecast, vol_analysis, missing_audit, news, conflicts)
    overall = _compute_overall_risk(
        vol_analysis, drawdown, fin_sector, conflicts, missing_audit, company_name, resolved_ticker
    )

    return {
        "ticker": resolved_ticker,
        "company_name": company_name,
        "market": resolved_market,
        "currency": meta["currency"],
        "currency_symbol": meta["currency_symbol"],
        "sector": sector or "N/A",
        "industry": industry or "N/A",
        "period": period_key,
        "data_source": meta["data_source"],
        "latest_close": round(float(df_window["Close"].iloc[-1]), 2),
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "overall_risk": overall,
        "historical_volatility": vol_analysis,
        "maximum_drawdown": drawdown,
        "financial_and_sector_risks": fin_sector,
        "conflicting_findings": conflicts,
        "missing_or_outdated_information": missing_audit,
        "alternative_scenarios": alt_scenarios,
        "uncertainty_and_limitations": uncertainty,
        "disclaimer": (
            "Risk assessments quantify historical volatility, drawdowns, reported fundamentals, and scenario "
            "dispersion for research evaluation only. They do not guarantee future risk bounds or returns."
        ),
    }
