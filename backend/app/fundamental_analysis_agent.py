"""Fundamental analysis service for the Stock Research Analyst project."""
from __future__ import annotations

from typing import Any, Optional
import math
import pandas as pd
import yfinance as yf


def _clean(value: Any) -> Optional[float]:
    try:
        number = float(value)
        if math.isnan(number) or math.isinf(number):
            return None
        return number
    except (TypeError, ValueError):
        return None


def _statement_value(statement: pd.DataFrame, row_names: list[str], column: Any = None) -> Optional[float]:
    if statement is None or statement.empty:
        return None
    for row in row_names:
        if row in statement.index:
            try:
                col = column if column is not None else statement.columns[0]
                return _clean(statement.loc[row, col])
            except Exception:
                continue
    return None


def _get_statement_series(statement: pd.DataFrame, row_names: list[str]) -> list[dict[str, Any]]:
    if statement is None or statement.empty:
        return []
    row = next((name for name in row_names if name in statement.index), None)
    if row is None:
        return []
    results = []
    for col in statement.columns:
        value = _clean(statement.loc[row, col])
        if value is not None:
            results.append({"period": str(col.date()) if hasattr(col, "date") else str(col), "value": value})
    results.sort(key=lambda x: x["period"])
    return results


def _growth(series: list[dict[str, Any]]) -> Optional[float]:
    if len(series) < 2:
        return None
    old, new = series[-2]["value"], series[-1]["value"]
    if old == 0:
        return None
    return (new - old) / abs(old) * 100


def _percent(value: Optional[float]) -> Optional[float]:
    return None if value is None else value * 100


def _company_snapshot(ticker_symbol: str) -> dict[str, Any]:
    stock = yf.Ticker(ticker_symbol.upper().strip())
    info = stock.get_info() or {}
    income = stock.income_stmt
    balance = stock.balance_sheet
    cashflow = stock.cashflow

    revenue = _get_statement_series(income, ["Total Revenue", "Revenue"])
    net_income = _get_statement_series(income, ["Net Income", "Net Income Common Stockholders"])
    gross_profit = _get_statement_series(income, ["Gross Profit"])
    operating_income = _get_statement_series(income, ["Operating Income"])

    latest_income_col = income.columns[0] if income is not None and not income.empty else None
    latest_balance_col = balance.columns[0] if balance is not None and not balance.empty else None

    latest_revenue = revenue[-1]["value"] if revenue else None
    latest_net_income = net_income[-1]["value"] if net_income else None
    latest_gross_profit = gross_profit[-1]["value"] if gross_profit else None
    latest_operating_income = operating_income[-1]["value"] if operating_income else None

    total_debt = _statement_value(balance, ["Total Debt"], latest_balance_col)
    total_equity = _statement_value(balance, ["Stockholders Equity", "Total Stockholder Equity", "Total Equity Gross Minority Interest"], latest_balance_col)
    total_assets = _statement_value(balance, ["Total Assets"], latest_balance_col)
    current_assets = _statement_value(balance, ["Current Assets"], latest_balance_col)
    current_liabilities = _statement_value(balance, ["Current Liabilities"], latest_balance_col)
    cash = _statement_value(balance, ["Cash And Cash Equivalents", "Cash And Cash Equivalents And Short Term Investments"], latest_balance_col)

    price = _clean(info.get("currentPrice") or info.get("regularMarketPrice"))
    market_cap = _clean(info.get("marketCap"))
    pe = _clean(info.get("trailingPE") or info.get("forwardPE"))
    pb = _clean(info.get("priceToBook"))
    roe = _clean(info.get("returnOnEquity"))
    debt_to_equity_yahoo = _clean(info.get("debtToEquity"))

    gross_margin = (latest_gross_profit / latest_revenue) if latest_revenue else None
    operating_margin = (latest_operating_income / latest_revenue) if latest_revenue else None
    net_margin = (latest_net_income / latest_revenue) if latest_revenue else None
    debt_to_equity = (total_debt / total_equity * 100) if total_debt is not None and total_equity not in (None, 0) else debt_to_equity_yahoo
    current_ratio = (current_assets / current_liabilities) if current_assets is not None and current_liabilities not in (None, 0) else None

    warnings = []
    if not revenue: warnings.append("Revenue statement data unavailable.")
    if not net_income: warnings.append("Net income data unavailable.")
    if total_debt is None: warnings.append("Total debt unavailable; debt metrics may be incomplete.")
    if total_equity is None: warnings.append("Shareholders' equity unavailable; debt-to-equity and ROE may be incomplete.")
    if price is None: warnings.append("Current price unavailable from provider.")
    if latest_revenue is not None and latest_revenue < 0: warnings.append("Reported revenue is negative; verify source data.")
    if total_assets is not None and total_equity is not None and total_assets < total_equity: warnings.append("Equity exceeds assets; check statement consistency and minority-interest treatment.")

    return {
        "ticker": ticker_symbol.upper(),
        "company_name": info.get("longName") or info.get("shortName") or ticker_symbol.upper(),
        "currency": info.get("currency"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "price": price,
        "market_cap": market_cap,
        "metrics": {
            "pe_ratio": pe,
            "pb_ratio": pb,
            "roe_percent": _percent(roe),
            "gross_margin_percent": _percent(gross_margin),
            "operating_margin_percent": _percent(operating_margin),
            "net_margin_percent": _percent(net_margin),
            "debt_to_equity_percent": debt_to_equity,
            "current_ratio": current_ratio,
        },
        "revenue_history": revenue,
        "net_income_history": net_income,
        "gross_profit_history": gross_profit,
        "operating_income_history": operating_income,
        "growth": {
            "revenue_growth_percent": _growth(revenue),
            "net_income_growth_percent": _growth(net_income),
        },
        "balance_sheet_summary": {
            "total_debt": total_debt,
            "total_equity": total_equity,
            "total_assets": total_assets,
            "cash_and_equivalents": cash,
            "current_assets": current_assets,
            "current_liabilities": current_liabilities,
        },
        "warnings": warnings,
    }


def _trend_label(value: Optional[float], metric: str) -> str:
    if value is None:
        return f"{metric} trend cannot be assessed because comparable data is unavailable."
    if value > 5:
        return f"{metric} increased by {value:.2f}% between the two latest reported periods."
    if value < -5:
        return f"{metric} decreased by {abs(value):.2f}% between the two latest reported periods."
    return f"{metric} was broadly stable ({value:.2f}% change between the two latest reported periods)."


def _peer_snapshot(peer_tickers: list[str]) -> list[dict[str, Any]]:
    peers = []
    for symbol in peer_tickers:
        try:
            snapshot = _company_snapshot(symbol)
            peers.append({
                "ticker": snapshot["ticker"],
                "company_name": snapshot["company_name"],
                "sector": snapshot["sector"],
                "industry": snapshot["industry"],
                "price": snapshot["price"],
                "market_cap": snapshot["market_cap"],
                "metrics": snapshot["metrics"],
                "growth": snapshot["growth"],
                "warnings": snapshot["warnings"],
            })
        except Exception as exc:
            peers.append({"ticker": symbol.upper(), "error": f"Unable to retrieve peer data: {exc}"})
    return peers


def run_fundamental_analysis(ticker: str, peer_tickers: Optional[list[str]] = None) -> dict[str, Any]:
    ticker = ticker.upper().strip()
    peers_requested = [p.upper().strip() for p in (peer_tickers or []) if p.strip() and p.upper().strip() != ticker]
    try:
        company = _company_snapshot(ticker)
    except Exception as exc:
        raise ValueError(f"Unable to retrieve fundamental data for {ticker}: {exc}") from exc

    peers = _peer_snapshot(peers_requested)
    metrics = company["metrics"]
    growth = company["growth"]
    messages = [
        _trend_label(growth.get("revenue_growth_percent"), "Revenue"),
        _trend_label(growth.get("net_income_growth_percent"), "Net income"),
    ]
    if metrics.get("net_margin_percent") is not None:
        messages.append(f"Latest net margin is {metrics['net_margin_percent']:.2f}%.")
    if metrics.get("roe_percent") is not None:
        messages.append(f"Reported return on equity is {metrics['roe_percent']:.2f}%.")
    if metrics.get("debt_to_equity_percent") is not None:
        messages.append(f"Debt-to-equity is approximately {metrics['debt_to_equity_percent']:.2f}% (provider conventions may differ).")
    if metrics.get("current_ratio") is not None:
        messages.append(f"Current ratio is {metrics['current_ratio']:.2f}.")
    if metrics.get("pe_ratio") is not None:
        messages.append(f"P/E ratio reported by the provider is {metrics['pe_ratio']:.2f}.")
    if metrics.get("pb_ratio") is not None:
        messages.append(f"P/B ratio reported by the provider is {metrics['pb_ratio']:.2f}.")

    issues = list(company["warnings"])
    if company["metrics"].get("net_margin_percent") is not None and company["metrics"]["net_margin_percent"] < 0:
        issues.append("Net margin is negative; the company reported a loss relative to revenue for the latest period.")
    if company["metrics"].get("debt_to_equity_percent") is not None and company["metrics"]["debt_to_equity_percent"] > 200:
        issues.append("Debt-to-equity is high under this calculation; review the company's industry and capital structure.")
    if company["metrics"].get("current_ratio") is not None and company["metrics"]["current_ratio"] < 1:
        issues.append("Current ratio is below 1; short-term liabilities exceed current assets under the available figures.")

    return {
        "agent": "Fundamental Analysis Agent",
        "ticker": company["ticker"],
        "company": company,
        "peer_comparison": peers,
        "analysis_summary": messages,
        "data_quality_issues": issues,
        "disclaimer": "Automated financial-data analysis, not investment advice. Data availability, accounting conventions, provider timing, and industry context can affect interpretation. Peer tickers are user-supplied and are not automatically selected as industry peers.",
    }
