"""Module 6: Risk Analysis Agent.

It does not recalculate what earlier agents already calculate. It asks the
technical, fundamental and news agents for their results and then looks for
risks across them.
"""
import math
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime

import fundamental_analysis
import marketdata
import news_analysis
import technical_analysis

OUTDATED_AFTER_DAYS = 30

# General risks of each industry sector (written by hand, not company specific)
SECTOR_RISKS = {
    "Energy": ["Changes in crude oil and gas prices", "Government policy and environmental rules"],
    "Technology": ["Fast changes in technology", "Dependence on global client spending and currency rates"],
    "Financial Services": ["Interest rate changes", "Borrowers not repaying loans", "Regulatory changes"],
    "Healthcare": ["Drug approval and quality rules", "Price controls"],
    "Consumer Cyclical": ["People spend less when the economy slows", "Raw material costs"],
    "Consumer Defensive": ["Raw material costs", "Strong competition on price"],
    "Industrials": ["Slowdown in construction and orders", "Raw material costs"],
    "Basic Materials": ["Swings in commodity prices", "Environmental rules"],
    "Communication Services": ["Heavy spending on networks", "Price competition and regulation"],
    "Utilities": ["Fuel costs", "Government-controlled tariffs"],
    "Real Estate": ["Interest rate changes", "Slow property demand"],
}

DEFINITIONS = {
    "Volatility": "How much the price moves up and down. Higher means less stable.",
    "Maximum drawdown": "The biggest fall from a high point to a later low in the past year.",
    "Scenario": "A 'what if' picture of the future, not a prediction.",
    "Conflicting finding": "Two parts of the analysis point in different directions.",
    "Outdated": f"Information more than {OUTDATED_AFTER_DAYS} days old.",
}

LIMITATIONS = [
    "This uses only the market data, financial statements and news that were available.",
    "Past price behaviour does not guarantee future results.",
    "News sentiment is estimated from keywords, so it can be wrong.",
    "Sudden events (policy changes, accidents, global crises) cannot be predicted.",
    "This is not a guaranteed prediction and not investment advice.",
]


def _safe(function, *args):
    """Runs another agent. If it fails, the risk analysis still continues."""
    try:
        return function(*args) or {}
    except Exception as exc:
        return {"error": str(exc)}


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return None if math.isnan(value) else value


def _simple(name):
    return str(name).lower().replace(" ", "").replace("_", "")


def _statement_item(financials, wanted):
    """Finds one line of the financial statements, e.g. 'Total Revenue'.
    Returns {year: value} for the years that have a number."""
    for items in (financials.get("statements") or {}).values():
        for item, by_year in items.items():
            if _simple(item) == _simple(wanted):
                return {str(y): v for y, v in by_year.items() if _number(v) is not None}
    return {}


def _to_date(value):
    if not value:
        return None
    text = str(value)
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        try:
            return parsedate_to_datetime(text).date()
        except (TypeError, ValueError):
            return None


# 1. Volatility: reused from the technical agent
def volatility_risk(technical):
    vol = technical.get("volatility")
    if not vol:
        return {"status": "Not available"}
    return {
        "level": vol.get("volatility_label"),
        "last_30_days_percent_a_year": vol.get("volatility_30d_pct"),
        "past_year_percent_a_year": vol.get("volatility_period_pct"),
        "taken_from": "Technical Analysis Agent",
    }


# 2a. Maximum drawdown: (price - highest price so far) / highest price so far x 100
def drawdown_risk(technical):
    rows = [r for r in technical.get("chart_data", []) if _number(r.get("close")) is not None]
    if len(rows) < 2:
        return {"status": "Not enough price history"}

    peak = rows[0]
    worst, worst_peak, worst_low = 0.0, rows[0], rows[0]
    for row in rows:
        if row["close"] > peak["close"]:
            peak = row
        fall = (row["close"] - peak["close"]) / peak["close"] * 100
        if fall < worst:
            worst, worst_peak, worst_low = fall, peak, row

    start = rows[0]["close"]

    def value_of_5000(price):
        return round(5000 * price / start, 2)

    return {
        "maximum_drawdown_percent": round(worst, 2),
        "fell_from": f"{worst_peak['close']} on {worst_peak['date']}",
        "fell_to": f"{worst_low['close']} on {worst_low['date']}",
        "formula": "(price - highest price so far) / highest price so far x 100",
        "if_5000_rupees_was_invested_at_the_start": {
            "start_date": rows[0]["date"],
            "lowest_value": value_of_5000(min(r["close"] for r in rows)),
            "highest_value": value_of_5000(max(r["close"] for r in rows)),
            "latest_value": value_of_5000(rows[-1]["close"]),
        },
    }


# 2b. Financial risks and sector risks
def financial_and_sector_risks(financials, profile):
    risks = []
    sector = profile.get("sector")

    revenue = _statement_item(financials, "Total Revenue")
    income = _statement_item(financials, "Net Income")
    debt = _statement_item(financials, "Total Debt")
    equity = _statement_item(financials, "Stockholders Equity")

    for label, series in (("Revenue", revenue), ("Net profit", income)):
        if len(series) < 2:
            risks.append(f"{label}: not enough data to check")
            continue
        years = sorted(series)
        if series[years[-1]] < series[years[-2]]:
            risks.append(f"{label} fell in the latest year ({years[-1]})")

    if income and income[max(income)] < 0:
        risks.append("The company made a loss in the latest year")

    ratio = None
    shared = sorted(set(debt) & set(equity))
    if shared and equity[shared[-1]]:
        ratio = round(debt[shared[-1]] / equity[shared[-1]], 2)
        if sector == "Financial Services":
            risks.append("Debt is a normal part of banking, so debt-to-equity is not judged here")
        elif ratio > 1:
            risks.append(f"High borrowing: debt is {ratio} times shareholders' money")
    else:
        risks.append("Debt level: data not available")

    return {
        "financial_risks": risks or ["No warning signs found in the checks done"],
        "debt_to_equity": ratio,
        "sector": sector or "Not available",
        "common_sector_risks": SECTOR_RISKS.get(sector, ["No sector notes for this company"]),
    }


# 3. Conflicts between the results of the different agents
def agent_conflicts(technical, financials, news):
    conflicts = []
    signal = str((technical.get("technical_conditions") or {}).get("overall_signal", "")).lower()
    volatility = str((technical.get("volatility") or {}).get("volatility_label", "")).lower()
    change = _number((technical.get("price_trend") or {}).get("change_period_pct"))
    sentiment = news.get("overall_sentiment")

    income = _statement_item(financials, "Net Income")
    years = sorted(income)
    profit_growing = len(years) >= 2 and income[years[-1]] > income[years[-2]] and income[years[-1]] > 0

    if profit_growing and "high" in volatility:
        conflicts.append("Profit is growing, but the share price is very unstable (high volatility)")
    if profit_growing and change is not None and change < 0:
        conflicts.append("Profit is growing, but the share price fell over the past year")
    if "bullish" in signal and "high" in volatility:
        conflicts.append("Price signals look upward, but volatility is high")
    if "bullish" in signal and sentiment == "Negative":
        conflicts.append("Price signals look upward, but recent news is negative")
    if "bearish" in signal and sentiment == "Positive":
        conflicts.append("Price signals look downward, but recent news is positive")

    return conflicts or ["No conflicts found between the agents' results"]


# 4. Missing or outdated information
def data_freshness(technical, financials, news):
    today = datetime.now(timezone.utc).date()
    prices = technical.get("chart_data") or []
    years = [y for items in (financials.get("statements") or {}).values()
             for by_year in items.values() for y in by_year]
    stories = (news.get("stories") or []) + (news.get("announcements") or [])
    story_dates = [d for d in (_to_date(s.get("date")) for s in stories) if d]

    sources = {
        "Share prices": _to_date(prices[-1].get("date")) if prices else None,
        "Annual financial statements": _to_date(max(map(str, years))) if years else None,
        "News": max(story_dates) if story_dates else None,
    }

    result = []
    for name, last in sources.items():
        if last is None and name == "Annual financial statements" and years:
            result.append(f"{name}: latest year {max(map(str, years))} (exact date not given, "
                          "annual figures are usually months old)")
            continue
        if last is None:
            result.append(f"{name}: date not available")
            continue
        age = (today - last).days
        status = "OUTDATED" if age > OUTDATED_AFTER_DAYS else "up to date"
        result.append(f"{name}: latest {last}, {age} days old, {status}")

    for name, agent in (("Technical", technical), ("Financial", financials), ("News", news)):
        if agent.get("error"):
            result.append(f"{name} data is missing: {agent['error']}")
    return result


# 5. Alternative scenarios: the trend estimate and a bad-case fall
def alternative_scenarios(technical):
    estimates = technical.get("future_estimate") or {}
    vol = _number((technical.get("volatility") or {}).get("volatility_30d_pct"))
    prices = technical.get("chart_data") or []
    if vol is None or not prices:
        return {"status": "Not enough data"}

    latest = prices[-1]["close"]
    result = {"latest_price": latest}
    for key, label in (("1w", "one_week"), ("1m", "one_month")):
        horizon = estimates.get(key)
        if not horizon or not horizon.get("points"):
            continue
        points = []
        for day, p in enumerate(horizon["points"], start=1):
            # Bad case: a fall of twice the usual movement for that many trading days
            fall = 2 * (vol / 100) * math.sqrt(day / 252)
            points.append({
                "date": p["date"],
                "trend": p["estimate"],
                "downside": round(latest * (1 - fall), 2),
            })
        result[label] = {
            "trend_estimate_at_end": points[-1]["trend"],
            "downside_case_at_end": points[-1]["downside"],
            "points": points,
        }
    result["note"] = "Illustrations only. The price can move more than the downside case."
    return result


def run_risk_agent(symbol: str):
    technical = _safe(technical_analysis.run_technical_agent, symbol, "1y")
    financials = _safe(marketdata.get_financials, symbol)
    profile = _safe(marketdata.get_profile, symbol)
    news = _safe(news_analysis.run_news_agent, symbol)
    fundamental = _safe(fundamental_analysis.run_fundamental_agent, financials, symbol)

    return {
        "ticker": symbol,
        "volatility": volatility_risk(technical),
        "drawdown": drawdown_risk(technical),
        "financial_and_sector": financial_and_sector_risks(financials, profile),
        "conflicting_findings": agent_conflicts(technical, financials, news),
        "missing_or_outdated": data_freshness(technical, financials, news)
        + list(fundamental.get("data_issues", [])),
        "alternative_scenarios": alternative_scenarios(technical),
        "uncertainty_and_limitations": {"meaning_of_terms": DEFINITIONS, "limits": LIMITATIONS},
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
