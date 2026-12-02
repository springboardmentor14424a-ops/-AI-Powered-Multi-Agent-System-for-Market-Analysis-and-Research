import yfinance as yf


def analyze_fundamentals(symbol: str):

    stock = yf.Ticker(symbol)

    try:
        info = stock.info

        if not info or not info.get("symbol"):
            return {
                "error": "Fundamental data not available for this stock"
            }

        fundamental_data = {
            "symbol": symbol.upper(),
            "company_name": info.get("longName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "market_cap": info.get("marketCap"),
            "current_price": info.get("currentPrice"),
            "pe_ratio": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "price_to_book": info.get("priceToBook"),
            "return_on_equity": info.get("returnOnEquity"),
            "profit_margin": info.get("profitMargins"),
            "revenue_growth": info.get("revenueGrowth"),
            "debt_to_equity": info.get("debtToEquity"),
            "current_ratio": info.get("currentRatio"),
            "dividend_yield": info.get("dividendYield")
        }

        return {
            "analysis_type": "Fundamental Analysis",
            "data": fundamental_data
        }

    except Exception as e:
        return {
            "error": f"Unable to analyse stock: {str(e)}"
        }