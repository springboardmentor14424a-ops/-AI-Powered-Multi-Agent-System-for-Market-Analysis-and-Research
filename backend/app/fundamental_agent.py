import yfinance as yf
import time
from datetime import datetime

def analyze_fundamentals(symbol: str):

    last_error = None

    # Retry Yahoo Finance connection up to 3 times
    for attempt in range(3):

        try:
            stock = yf.Ticker(symbol)

            info = stock.info

            retrieved_at = datetime.now().astimezone().isoformat(
                 timespec="seconds"
            )

            if not info:
                raise ValueError("Fundamental data not available")

            # Collect financial information
            fundamental_data = {

                "symbol": symbol.upper(),
                "company_name": info.get("longName"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "market_cap": info.get("marketCap"),
                "current_price": info.get("currentPrice") or info.get("regularMarketPrice"),
                "pe_ratio": info.get("trailingPE"),
                "forward_pe": info.get("forwardPE"),
                "price_to_book": info.get("priceToBook"),
                "eps": info.get("trailingEps"),
                "return_on_equity": info.get("returnOnEquity"),
                "return_on_assets": info.get("returnOnAssets"),
                "profit_margin": info.get("profitMargins"),
                "operating_margin": info.get("operatingMargins"),
                "gross_margin": info.get("grossMargins"),
                "revenue_growth": info.get("revenueGrowth"),
                "earnings_growth": info.get("earningsGrowth"),
                "debt_to_equity": info.get("debtToEquity"),
                "current_ratio": info.get("currentRatio"),
                "dividend_yield": info.get("dividendYield"),
                "free_cash_flow": info.get("freeCashflow"),
                "total_cash": info.get("totalCash"),
                "total_debt": info.get("totalDebt")

            }

            # Financial health assessment
            score = 0
            evaluated_metrics = 0

            margin = info.get("profitMargins")

            if margin is not None:
                evaluated_metrics += 1
                if margin > 0.15:
                    score += 2
                elif margin > 0:
                    score += 1

            roe = info.get("returnOnEquity")

            if roe is not None:
                evaluated_metrics += 1
                if roe > 0.15:
                    score += 2
                elif roe > 0.05:
                    score += 1

            growth = info.get("revenueGrowth")

            if growth is not None:
                evaluated_metrics += 1
                if growth > 0.10:
                    score += 2
                elif growth > 0:
                    score += 1

            current_ratio = info.get("currentRatio")

            if current_ratio is not None:
                evaluated_metrics += 1
                if current_ratio > 1.5:
                    score += 2
                elif current_ratio >= 1:
                    score += 1

            debt = info.get("debtToEquity")

            if debt is not None:
                evaluated_metrics += 1
                if debt < 100:
                    score += 2
                elif debt < 200:
                    score += 1

            # Final assessment
            if evaluated_metrics == 0:
                financial_health = "Insufficient Data"

            elif score / (evaluated_metrics * 2) >= 0.70:
                financial_health = "Strong"

            elif score / (evaluated_metrics * 2) >= 0.40:
                financial_health = "Average"

            else:
                financial_health = "Weak"

            return {
    "analysis_type": "Fundamental Analysis",

    "data_provider": "yfinance",
    "data_source": "Yahoo Finance",
    "retrieved_at": retrieved_at,

    "data": fundamental_data,

    "financial_assessment": {
        "financial_health": financial_health,
        "score": score,
        "maximum_score": evaluated_metrics * 2,
        "evaluated_metrics": evaluated_metrics
    }
}
        except Exception as e:

            last_error = e

            print(
                f"Fundamental analysis attempt "
                f"{attempt + 1}/3 failed: {e}"
            )

            if attempt < 2:
                time.sleep(3)

    return {
    "error": (
        f"Unable to analyze stock after 3 attempts: {str(last_error)}"
    )
}