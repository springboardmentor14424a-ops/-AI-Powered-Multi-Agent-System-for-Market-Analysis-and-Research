"""Fundamentals agent: growth, profitability, leverage, valuation, multi-year
historical trends, peer group comparison, and financial data consistency checks.
"""
from __future__ import annotations

import logging

from ..data.fundamentals import Fundamentals
from .base import AgentResult, clip, pct, stance, unavailable

log = logging.getLogger(__name__)

NAME = "Fundamentals"


def _money(x: float) -> str:
    for unit, size in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if abs(x) >= size:
            return f"{x / size:,.2f}{unit}"
    return f"{x:,.0f}"


def analyze(
    f: Fundamentals,
    market: str | None = None,
    ticker: str | None = None,
) -> AgentResult:
    m = dict(f.metrics)
    score, points, scored = 0.0, [], 0
    warnings = list(f.notes)

    # 1. Base metric evaluation & points
    g = m.get("revenue_growth")
    if g is not None:
        scored += 1
        score += 0.3 if g > 0.10 else 0.1 if g > 0 else -0.3
        points.append(f"Revenue growth: {pct(g)} ({'strong' if g > 0.10 else 'modest' if g > 0 else 'shrinking'}).")

    nm = m.get("net_margin")
    if nm is not None:
        scored += 1
        score += 0.25 if nm > 0.15 else 0.05 if nm > 0.05 else -0.1 if nm >= 0 else -0.4
        points.append(f"Net profit margin: {nm * 100:.1f}% ({'high' if nm > 0.15 else 'healthy' if nm > 0.05 else 'thin' if nm >= 0 else 'loss-making'}).")

    roe = m.get("roe")
    if roe is not None:
        scored += 1
        score += 0.25 if roe > 0.15 else 0.05 if roe > 0.08 else -0.15
        points.append(f"Return on equity: {roe * 100:.1f}%.")

    la = m.get("liabilities_to_assets")
    if la is not None:
        scored += 1
        score += 0.1 if la < 0.6 else -0.1 if la < 0.8 else -0.25
        points.append(f"Liabilities are {la * 100:.0f}% of assets ({'conservative' if la < 0.6 else 'moderate' if la < 0.8 else 'heavy'} leverage).")

    de = m.get("debt_to_equity")
    if de is not None:
        scored += 1
        score += 0.1 if de < 0.5 else 0.0 if de < 1.5 else -0.2
        points.append(f"Debt-to-equity: {de:.2f}x.")

    pe = m.get("trailing_pe")
    if pe is not None and pe > 0:
        scored += 1
        score += 0.1 if pe < 15 else 0.0 if pe < 30 else -0.15
        points.append(f"Trailing P/E: {pe:.1f} ({'inexpensive' if pe < 15 else 'fair' if pe < 30 else 'expensive'} relative to earnings).")
    elif pe is not None:
        points.append("Trailing P/E is not meaningful (negative earnings).")

    pb = m.get("price_to_book")
    if pb is not None:
        points.append(f"Price-to-book: {pb:.1f}.")
    if "revenue" in m:
        points.append(f"Latest annual revenue: {_money(m['revenue'])}" + (f", net income: {_money(m['net_income'])}." if "net_income" in m else "."))
    if "market_cap" in m:
        points.append(f"Market capitalisation: {_money(m['market_cap'])}.")

    if scored == 0:
        return unavailable(NAME, "The data source returned no scoreable fundamentals.")

    # 2. Rich statement, trend, peer, and quality analysis when market & ticker are provided
    analysis_dict = None
    if market and ticker:
        try:
            from ..analysis.fundamentals import analyze_fundamentals
            from ..data import company

            stmts = None
            try:
                c = company.get_statements(market, ticker)
                stmts = c.payload
            except Exception as e:
                log.info("Could not fetch statements for rich fundamentals (%s %s): %s", market, ticker, e)

            fa = analyze_fundamentals(market, ticker, statements=stmts, headline=f)
            analysis_dict = fa.to_dict()

            # Append historical trends if available
            if fa.historical_trends:
                active_trends = [f"{h.metric} is {h.trend}" for h in fa.historical_trends if h.trend in ("improving", "declining")]
                if active_trends:
                    points.append(f"Multi-year trend: {', '.join(active_trends[:3])}.")

            # Append peer comparison highlights if available
            comps = fa.peer_comparison.get("comparisons") or []
            if comps:
                peer_highlights = [c["explanation"] for c in comps if c.get("status") in ("favorable", "unfavorable")]
                if peer_highlights:
                    points.append(f"Peer comparison: {' '.join(peer_highlights[:2])}")

            # Append data quality checks & inconsistencies
            for q in fa.data_quality:
                warnings.append(f"[{q['type'].upper()}]: {q['message']}")

        except Exception as e:
            log.warning("Advanced fundamental analysis failed for %s %s: %s", market, ticker, e)

    score = clip(score)
    if f.as_of:
        warnings.append(f"Based on the fiscal year ending {f.as_of}.")

    res_metrics = dict(m)
    if analysis_dict:
        res_metrics["analysis"] = analysis_dict

    return AgentResult(NAME, score, stance(score), points, [f.source], warnings, res_metrics)
