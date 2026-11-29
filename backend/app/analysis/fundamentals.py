"""Comprehensive fundamental analysis module.

Calculates key ratios (profitability, debt/leverage, stability, valuation),
compares multi-year historical performance (improving / declining / stable),
benchmarks against hand-picked peer group medians,
and flags missing or inconsistent financial statements.
"""
from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass, field
from typing import Any

from ..data.fundamentals import Fundamentals
from ..stocks import find_stock, get_peers

log = logging.getLogger(__name__)


def _money(x: float | None) -> str:
    if x is None:
        return "—"
    for unit, size in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if abs(x) >= size:
            return f"{x / size:,.2f}{unit}"
    return f"{x:,.0f}"


def _pct(x: float | None, digits: int = 1) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.{digits}f}%"


def _multiple(x: float | None, digits: int = 1) -> str:
    if x is None:
        return "—"
    return f"{x:.{digits}f}x"


@dataclass
class RatioItem:
    name: str
    category: str  # "Growth", "Profitability", "Debt & Stability", "Valuation"
    value: float | None
    formatted: str
    formula: str
    description: str


@dataclass
class HistoricalTrend:
    metric: str
    category: str
    periods: list[str]
    values: list[float | None]
    trend: str  # "improving", "declining", "stable", or "insufficient_data"
    change_yoy: float | None
    formula: str


@dataclass
class FundamentalAnalysis:
    market: str
    ticker: str
    company_name: str
    as_of: str | None
    ratios: list[RatioItem] = field(default_factory=list)
    historical_trends: list[HistoricalTrend] = field(default_factory=list)
    peer_comparison: dict[str, Any] = field(default_factory=dict)
    data_quality: list[dict[str, str]] = field(default_factory=list)
    summary_points: list[str] = field(default_factory=list)
    score: float = 0.0
    stance: str = "Neutral"
    sources: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    headline_metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "market": self.market,
            "ticker": self.ticker,
            "company_name": self.company_name,
            "as_of": self.as_of,
            "score": round(self.score, 2),
            "stance": self.stance,
            "ratios": [r.__dict__ for r in self.ratios],
            "historical_trends": [h.__dict__ for h in self.historical_trends],
            "peer_comparison": self.peer_comparison,
            "data_quality": self.data_quality,
            "summary_points": self.summary_points,
            "sources": self.sources,
            "notes": self.notes,
            "headline_metrics": self.headline_metrics,
        }


def _extract_series(statements: dict, sheet_name: str, item_name: str) -> tuple[list[str], list[float | None]]:
    """Extract (periods, values) for a line item from statements dict."""
    sheet = statements.get(sheet_name) or {}
    periods = sheet.get("periods") or []
    rows = sheet.get("rows") or []
    for r in rows:
        if r.get("item") == item_name:
            vals = [float(v) if v is not None else None for v in r.get("values", [])]
            return periods, vals
    return periods, [None] * len(periods)


def _calc_trend(values: list[float | None], lower_is_better: bool = False, threshold: float = 0.02) -> tuple[str, float | None]:
    """Determine if a metric is improving, declining, or stable based on recent periods."""
    valid = [v for v in values if v is not None]
    if len(valid) < 2:
        return "insufficient_data", None
    v0, v1 = valid[0], valid[1]
    if v1 == 0:
        change = (v0 - v1)
    else:
        change = (v0 - v1) / abs(v1)

    if abs(change) <= threshold:
        return "stable", change
    if change > threshold:
        return "declining" if lower_is_better else "improving", change
    return "improving" if lower_is_better else "declining", change


def analyze_fundamentals(
    market: str,
    ticker: str,
    statements: dict | None = None,
    headline: Fundamentals | None = None,
    profile: dict | None = None,
    peers_override: list[tuple[str, str]] | None = None,
) -> FundamentalAnalysis:
    """Run full fundamental analysis including ratios, historical trends, peer comparison, and quality checks."""
    stock = find_stock(market, ticker)
    company_name = stock["company_name"] if stock else ticker
    sources: list[str] = []
    notes: list[str] = []
    data_quality: list[dict[str, str]] = []

    # 1. Gather statements and headline metrics
    if headline:
        sources.append(headline.source)
        notes.extend(headline.notes)
    hm = dict(headline.metrics) if headline else {}
    as_of = headline.as_of if headline else None

    # Load statement data if provided
    has_statements = bool(statements and any(statements.get(k) for k in ("income_statement", "balance_sheet", "cash_flow")))

    # Line item series
    rev_periods, rev_vals = _extract_series(statements or {}, "income_statement", "Total revenue")
    _, gp_vals = _extract_series(statements or {}, "income_statement", "Gross profit")
    _, op_vals = _extract_series(statements or {}, "income_statement", "Operating income")
    _, ni_vals = _extract_series(statements or {}, "income_statement", "Net income")
    _, asset_vals = _extract_series(statements or {}, "balance_sheet", "Total assets")
    _, liab_vals = _extract_series(statements or {}, "balance_sheet", "Total liabilities")
    _, eq_vals = _extract_series(statements or {}, "balance_sheet", "Stockholders' equity")
    _, debt_vals = _extract_series(statements or {}, "balance_sheet", "Total debt")
    _, cash_vals = _extract_series(statements or {}, "balance_sheet", "Cash and equivalents")
    _, ocf_vals = _extract_series(statements or {}, "cash_flow", "Operating cash flow")
    _, fcf_vals = _extract_series(statements or {}, "cash_flow", "Free cash flow")

    if rev_periods and not as_of:
        as_of = rev_periods[0]

    # Latest values with headline fallback
    latest_rev = rev_vals[0] if rev_vals and rev_vals[0] is not None else hm.get("revenue")
    latest_ni = ni_vals[0] if ni_vals and ni_vals[0] is not None else hm.get("net_income")
    latest_assets = asset_vals[0] if asset_vals and asset_vals[0] is not None else hm.get("total_assets")
    latest_liab = liab_vals[0] if liab_vals and liab_vals[0] is not None else hm.get("total_liabilities")
    latest_eq = eq_vals[0] if eq_vals and eq_vals[0] is not None else hm.get("total_equity")
    latest_debt = debt_vals[0] if debt_vals and debt_vals[0] is not None else None
    latest_cash = cash_vals[0] if cash_vals and cash_vals[0] is not None else None
    latest_ocf = ocf_vals[0] if ocf_vals and ocf_vals[0] is not None else None
    latest_fcf = fcf_vals[0] if fcf_vals and fcf_vals[0] is not None else None
    latest_op = op_vals[0] if op_vals and op_vals[0] is not None else None
    latest_gp = gp_vals[0] if gp_vals and gp_vals[0] is not None else None

    # Sync into headline metrics
    if latest_rev is not None:
        hm["revenue"] = latest_rev
    if latest_ni is not None:
        hm["net_income"] = latest_ni
    if latest_assets is not None:
        hm["total_assets"] = latest_assets
    if latest_liab is not None:
        hm["total_liabilities"] = latest_liab

    # 2. Compute key financial ratios
    ratios: list[RatioItem] = []

    # Revenue growth
    rev_growth = hm.get("revenue_growth")
    if rev_growth is None and len(rev_vals) > 1 and rev_vals[0] is not None and rev_vals[1]:
        rev_growth = (rev_vals[0] - rev_vals[1]) / abs(rev_vals[1])
        hm["revenue_growth"] = rev_growth
    ratios.append(RatioItem(
        "Revenue Growth (YoY)", "Growth", rev_growth,
        _pct(rev_growth), "Annual Revenue[t] / Revenue[t-1] - 1",
        "Year-over-year revenue expansion or contraction rate."
    ))

    # Net Margin
    net_margin = hm.get("net_margin")
    if net_margin is None and latest_rev and latest_ni is not None:
        net_margin = latest_ni / latest_rev
        hm["net_margin"] = net_margin
    ratios.append(RatioItem(
        "Net Profit Margin", "Profitability", net_margin,
        _pct(net_margin), "Net Income / Total Revenue",
        "Percentage of revenue retained as net profit."
    ))

    # Operating Margin
    op_margin = (latest_op / latest_rev) if (latest_op is not None and latest_rev) else None
    ratios.append(RatioItem(
        "Operating Margin", "Profitability", op_margin,
        _pct(op_margin), "Operating Income / Total Revenue",
        "Operating profit generated per dollar of revenue."
    ))

    # Gross Margin
    gross_margin = (latest_gp / latest_rev) if (latest_gp is not None and latest_rev) else None
    ratios.append(RatioItem(
        "Gross Margin", "Profitability", gross_margin,
        _pct(gross_margin), "Gross Profit / Total Revenue",
        "Profit remaining after direct cost of goods sold."
    ))

    # ROE
    roe = hm.get("roe")
    if roe is None and latest_ni is not None and latest_eq and latest_eq > 0:
        roe = latest_ni / latest_eq
        hm["roe"] = roe
    ratios.append(RatioItem(
        "Return on Equity (ROE)", "Profitability", roe,
        _pct(roe), "Net Income / Stockholders' Equity",
        "Efficiency at generating profit from shareholders' capital."
    ))

    # ROA
    roa = (latest_ni / latest_assets) if (latest_ni is not None and latest_assets and latest_assets > 0) else None
    ratios.append(RatioItem(
        "Return on Assets (ROA)", "Profitability", roa,
        _pct(roa), "Net Income / Total Assets",
        "Efficiency at turning total assets into net earnings."
    ))

    # Debt to Equity
    de = hm.get("debt_to_equity")
    if de is None and latest_debt is not None and latest_eq and latest_eq > 0:
        de = latest_debt / latest_eq
        hm["debt_to_equity"] = de
    ratios.append(RatioItem(
        "Debt-to-Equity", "Debt & Stability", de,
        _multiple(de), "Total Debt / Stockholders' Equity",
        "Proportion of debt financing relative to shareholders' equity."
    ))

    # Liabilities to Assets
    la = hm.get("liabilities_to_assets")
    if la is None and latest_liab is not None and latest_assets and latest_assets > 0:
        la = latest_liab / latest_assets
        hm["liabilities_to_assets"] = la
    ratios.append(RatioItem(
        "Liabilities-to-Assets", "Debt & Stability", la,
        _pct(la), "Total Liabilities / Total Assets",
        "Proportion of company assets financed through liabilities."
    ))

    # Free Cash Flow
    if latest_fcf is None and latest_ocf is not None:
        _, capex_vals = _extract_series(statements or {}, "cash_flow", "Capital expenditure")
        capex = capex_vals[0] if capex_vals and capex_vals[0] is not None else 0.0
        latest_fcf = latest_ocf - abs(capex)
    ratios.append(RatioItem(
        "Free Cash Flow", "Debt & Stability", latest_fcf,
        _money(latest_fcf), "Operating Cash Flow - Capital Expenditure",
        "Cash generated by operations after capital reinvestment."
    ))

    # Valuation ratios
    pe = hm.get("trailing_pe")
    ratios.append(RatioItem(
        "Trailing P/E", "Valuation", pe,
        f"{pe:.1f}" if pe and pe > 0 else ("Negative earnings" if pe is not None else "—"),
        "Share Price / Diluted EPS",
        "Price paid per unit of historical earnings."
    ))

    pb = hm.get("price_to_book")
    ratios.append(RatioItem(
        "Price-to-Book (P/B)", "Valuation", pb,
        f"{pb:.2f}" if pb is not None else "—",
        "Market Capitalisation / Book Value of Equity",
        "Price paid relative to the accounting net asset value."
    ))

    mcap = hm.get("market_cap")
    if mcap is None and profile and profile.get("market_cap"):
        mcap = profile["market_cap"]
        hm["market_cap"] = mcap
    ratios.append(RatioItem(
        "Market Capitalisation", "Valuation", mcap,
        _money(mcap), "Share Price × Total Shares Outstanding",
        "Total market equity valuation of the company."
    ))

    # 3. Multi-Year Historical Performance Trends
    historical_trends: list[HistoricalTrend] = []
    periods = rev_periods[:5]

    if len(periods) >= 2:
        # Multi-year revenue
        trend_label, chg = _calc_trend(rev_vals[:len(periods)], lower_is_better=False)
        historical_trends.append(HistoricalTrend(
            "Revenue", "Growth", periods, rev_vals[:len(periods)], trend_label, chg, "Annual Total Revenue"
        ))

        # Multi-year net income
        trend_label, chg = _calc_trend(ni_vals[:len(periods)], lower_is_better=False)
        historical_trends.append(HistoricalTrend(
            "Net Income", "Profitability", periods, ni_vals[:len(periods)], trend_label, chg, "Annual Net Profit / Loss"
        ))

        # Multi-year net margin
        nm_series = [(ni / rev) if (ni is not None and rev) else None for rev, ni in zip(rev_vals, ni_vals)][:len(periods)]
        trend_label, chg = _calc_trend(nm_series, lower_is_better=False, threshold=0.01)
        historical_trends.append(HistoricalTrend(
            "Net Profit Margin", "Profitability", periods, nm_series, trend_label, chg, "Net Income / Revenue"
        ))

        # Multi-year ROE
        roe_series = [(ni / eq) if (ni is not None and eq and eq > 0) else None for ni, eq in zip(ni_vals, eq_vals)][:len(periods)]
        trend_label, chg = _calc_trend(roe_series, lower_is_better=False, threshold=0.01)
        historical_trends.append(HistoricalTrend(
            "Return on Equity", "Profitability", periods, roe_series, trend_label, chg, "Net Income / Equity"
        ))

        # Multi-year Liabilities-to-Assets (lower is better!)
        la_series = [(liab / a) if (liab is not None and a and a > 0) else None for liab, a in zip(liab_vals, asset_vals)][:len(periods)]
        trend_label, chg = _calc_trend(la_series, lower_is_better=True, threshold=0.02)
        historical_trends.append(HistoricalTrend(
            "Liabilities-to-Assets", "Debt & Stability", periods, la_series, trend_label, chg, "Total Liabilities / Total Assets"
        ))

        # Multi-year Free Cash Flow
        if any(v is not None for v in fcf_vals):
            trend_label, chg = _calc_trend(fcf_vals[:len(periods)], lower_is_better=False)
            historical_trends.append(HistoricalTrend(
                "Free Cash Flow", "Debt & Stability", periods, fcf_vals[:len(periods)], trend_label, chg, "Operating Cash Flow - Capex"
            ))

    # 4. Identification of Missing or Inconsistent Information
    if not has_statements:
        data_quality.append({
            "type": "missing_data",
            "severity": "warning",
            "message": "Detailed multi-year financial statements could not be retrieved; using headline figures only.",
        })
    else:
        for sheet_key in ("income_statement", "balance_sheet", "cash_flow"):
            if sheet_key not in (statements or {}):
                data_quality.append({
                    "type": "missing_statement",
                    "severity": "warning",
                    "message": f"Annual {sheet_key.replace('_', ' ')} is missing from the provider output.",
                })

    # Inconsistency checks
    if latest_rev is not None and latest_ni is not None and latest_rev > 0:
        if latest_ni > latest_rev * 1.05:
            data_quality.append({
                "type": "inconsistent_data",
                "severity": "error",
                "message": f"Net income ({_money(latest_ni)}) exceeds total revenue ({_money(latest_rev)}), which indicates an accounting anomaly or abnormal one-off items.",
            })

    if latest_assets is not None and latest_liab is not None and latest_eq is not None and latest_assets > 0:
        balance_diff = abs(latest_assets - (latest_liab + latest_eq))
        if balance_diff / latest_assets > 0.05:
            data_quality.append({
                "type": "inconsistent_data",
                "severity": "warning",
                "message": f"Balance sheet discrepancy: Total assets ({_money(latest_assets)}) differ from Liabilities + Equity ({_money(latest_liab + latest_eq)}) by {balance_diff / latest_assets:.1%}.",
            })

    if roe is not None and hm.get("roe") is not None and roe != hm.get("roe"):
        if abs(roe - hm["roe"]) > 0.08:
            data_quality.append({
                "type": "discrepancy",
                "severity": "info",
                "message": f"Computed ROE ({roe:.1%}) deviates from provider reported ROE ({hm['roe']:.1%}).",
            })

    if latest_eq is not None and latest_eq < 0:
        data_quality.append({
            "type": "solvency_risk",
            "severity": "error",
            "message": f"Stockholders' equity is negative ({_money(latest_eq)}), indicating book-value insolvency and rendering P/B non-standard.",
        })

    if latest_ni is not None and latest_ni > 0 and latest_ocf is not None and latest_ocf < 0:
        data_quality.append({
            "type": "cash_conversion_warning",
            "severity": "warning",
            "message": f"Operating cash flow is negative ({_money(latest_ocf)}) despite positive net income ({_money(latest_ni)}), signalling weak earnings cash conversion.",
        })

    # 5. Peer Comparison
    peer_tuples = peers_override if peers_override is not None else get_peers(market, ticker)
    peer_data_list: list[dict[str, Any]] = []
    missing_peers: list[dict[str, str]] = []

    if peer_tuples:
        from ..data import fundamentals as fund_module
        for pm, pt in peer_tuples:
            pstock = find_stock(pm, pt)
            pname = pstock["company_name"] if pstock else pt
            try:
                pfund = fund_module.get_fundamentals(pm, pt)
                m = pfund.metrics
                peer_data_list.append({
                    "market": pm,
                    "ticker": pt,
                    "name": pname,
                    "trailing_pe": m.get("trailing_pe"),
                    "price_to_book": m.get("price_to_book"),
                    "net_margin": m.get("net_margin"),
                    "roe": m.get("roe"),
                    "debt_to_equity": m.get("debt_to_equity"),
                    "revenue_growth": m.get("revenue_growth"),
                })
            except Exception as e:
                missing_peers.append({"market": pm, "ticker": pt, "name": pname, "reason": str(e)})


    # Calculate peer medians
    comparable_keys = [
        ("trailing_pe", "Trailing P/E", True),       # lower is better
        ("price_to_book", "Price-to-Book", True),   # lower is better
        ("net_margin", "Net Margin", False),        # higher is better
        ("roe", "Return on Equity", False),         # higher is better
        ("debt_to_equity", "Debt-to-Equity", True), # lower is better
        ("revenue_growth", "Revenue Growth", False),# higher is better
    ]
    medians: dict[str, float] = {}
    peer_comparisons: list[dict[str, Any]] = []

    for key, label, lower_is_better in comparable_keys:
        vals = [p[key] for p in peer_data_list if isinstance(p.get(key), (int, float))]
        if vals:
            med = statistics.median(vals)
            medians[key] = med
            self_val = hm.get(key)
            if self_val is not None and isinstance(self_val, (int, float)):
                diff = self_val - med
                if key in ("trailing_pe", "price_to_book", "debt_to_equity"):
                    if self_val < med * 0.90:
                        status = "favorable"
                        expl = f"{label} of {self_val:.1f}x is below peer median ({med:.1f}x)."
                    elif self_val > med * 1.10:
                        status = "unfavorable"
                        expl = f"{label} of {self_val:.1f}x is above peer median ({med:.1f}x)."
                    else:
                        status = "in_line"
                        expl = f"{label} of {self_val:.1f}x is inline with peer median ({med:.1f}x)."
                else:
                    if self_val > med * 1.10:
                        status = "favorable"
                        expl = f"{label} of {self_val * 100:.1f}% exceeds peer median ({med * 100:.1f}%)."
                    elif self_val < med * 0.90:
                        status = "unfavorable"
                        expl = f"{label} of {self_val * 100:.1f}% lags peer median ({med * 100:.1f}%)."
                    else:
                        status = "in_line"
                        expl = f"{label} of {self_val * 100:.1f}% is inline with peer median ({med * 100:.1f}%)."

                peer_comparisons.append({
                    "metric": key,
                    "label": label,
                    "company_value": self_val,
                    "peer_median": med,
                    "difference": diff,
                    "status": status,
                    "explanation": expl,
                })

    peer_section = {
        "peer_group": peer_data_list,
        "medians": medians,
        "comparisons": peer_comparisons,
        "missing_peers": missing_peers,
    }

    # 6. Scoring and Stance
    score = 0.0
    scored = 0

    if rev_growth is not None:
        scored += 1
        score += 0.25 if rev_growth > 0.10 else 0.10 if rev_growth > 0 else -0.25

    if net_margin is not None:
        scored += 1
        score += 0.25 if net_margin > 0.15 else 0.10 if net_margin > 0.05 else -0.10 if net_margin >= 0 else -0.35

    if roe is not None:
        scored += 1
        score += 0.20 if roe > 0.15 else 0.05 if roe > 0.08 else -0.15

    if la is not None:
        scored += 1
        score += 0.10 if la < 0.6 else -0.05 if la < 0.8 else -0.20

    if de is not None:
        scored += 1
        score += 0.10 if de < 0.5 else 0.0 if de < 1.5 else -0.15

    if pe is not None and pe > 0:
        scored += 1
        score += 0.10 if pe < 15 else 0.0 if pe < 30 else -0.15
    elif pe is not None:
        scored += 1
        score -= 0.20

    # Peer tilt (up to +/- 0.15)
    favorable_peer_count = sum(1 for c in peer_comparisons if c["status"] == "favorable")
    unfavorable_peer_count = sum(1 for c in peer_comparisons if c["status"] == "unfavorable")
    if favorable_peer_count > unfavorable_peer_count:
        score += 0.10
    elif unfavorable_peer_count > favorable_peer_count:
        score -= 0.10

    # Historical trend tilt (up to +/- 0.10)
    improving_trends = sum(1 for h in historical_trends if h.trend == "improving")
    declining_trends = sum(1 for h in historical_trends if h.trend == "declining")
    if improving_trends > declining_trends:
        score += 0.05
    elif declining_trends > improving_trends:
        score -= 0.05

    score = max(-1.0, min(1.0, score if scored > 0 else 0.0))
    stance_label = "Bullish" if score > 0.25 else "Bearish" if score < -0.25 else "Neutral"

    # 7. Summary bullet points explaining findings
    summary_points: list[str] = []
    if rev_growth is not None:
        rev_text = f"Revenue growth is {_pct(rev_growth)} ({'strong' if rev_growth > 0.10 else 'modest' if rev_growth > 0 else 'declining'})"
        if latest_rev:
            rev_text += f", with annual revenue of {_money(latest_rev)}"
        summary_points.append(rev_text + ".")

    if net_margin is not None:
        margin_text = f"Net profit margin stands at {_pct(net_margin)} ({'high' if net_margin > 0.15 else 'healthy' if net_margin > 0.05 else 'thin' if net_margin >= 0 else 'loss-making'})"
        if roe is not None:
            margin_text += f", generating an ROE of {_pct(roe)}"
        summary_points.append(margin_text + ".")

    if de is not None or la is not None:
        debt_parts = []
        if de is not None:
            debt_parts.append(f"debt-to-equity is {de:.2f}x")
        if la is not None:
            debt_parts.append(f"liabilities are {_pct(la, 0)} of assets ({'conservative' if la < 0.6 else 'moderate' if la < 0.8 else 'elevated'} leverage)")
        if latest_fcf is not None:
            debt_parts.append(f"free cash flow is {_money(latest_fcf)}")
        summary_points.append("Financial stability: " + ", ".join(debt_parts) + ".")

    if pe is not None and pe > 0:
        val_text = f"Trailing P/E ratio is {pe:.1f} ({'inexpensive' if pe < 15 else 'fair' if pe < 30 else 'premium'} valuation)"
        if pb is not None:
            val_text += f" with price-to-book of {pb:.1f}x"
        summary_points.append(val_text + ".")
    elif pe is not None:
        summary_points.append("Trailing P/E is not meaningful due to negative net earnings.")

    if historical_trends:
        trends_summary = [f"{h.metric} is {h.trend}" for h in historical_trends if h.trend in ("improving", "declining")]
        if trends_summary:
            summary_points.append("Multi-year trend: " + ", ".join(trends_summary[:3]) + ".")

    if peer_comparisons:
        peer_highlights = [c["explanation"] for c in peer_comparisons if c["status"] in ("favorable", "unfavorable")]
        if peer_highlights:
            summary_points.append("Peer comparison: " + " ".join(peer_highlights[:2]))

    if missing_peers:
        missing_names = ", ".join(f"{p['ticker']} ({p['name']})" for p in missing_peers)
        notes.append(f"Peers with unavailable data: {missing_names}.")

    return FundamentalAnalysis(
        market=market,
        ticker=ticker,
        company_name=company_name,
        as_of=as_of,
        ratios=ratios,
        historical_trends=historical_trends,
        peer_comparison=peer_section,
        data_quality=data_quality,
        summary_points=summary_points,
        score=score,
        stance=stance_label,
        sources=sources,
        notes=notes,
        headline_metrics=hm,
    )
