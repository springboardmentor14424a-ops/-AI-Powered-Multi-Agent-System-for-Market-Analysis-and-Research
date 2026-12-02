import yfinance as yf
import pandas as pd


def analyze_risk(symbol: str):

    try:
        stock = yf.Ticker(symbol)
        data = stock.history(period="1y")

        if data.empty or len(data) < 30:
            return {
                "error": "Insufficient stock data for risk analysis"
            }

        close = data["Close"]

        # Daily percentage returns
        daily_returns = close.pct_change().dropna()

        # Annualized volatility
        volatility = daily_returns.std() * (252 ** 0.5) * 100

        # Maximum drawdown
        running_max = close.cummax()
        drawdown = (close - running_max) / running_max
        max_drawdown = abs(drawdown.min()) * 100

        # Risk classification
        if volatility < 20:
            risk_level = "Low"
        elif volatility < 40:
            risk_level = "Medium"
        else:
            risk_level = "High"

        return {
            "analysis_type": "Risk Analysis",
            "symbol": symbol.upper(),
            "annualized_volatility": round(float(volatility), 2),
            "maximum_drawdown": round(float(max_drawdown), 2),
            "risk_level": risk_level,
            "risk_summary": (
                f"{risk_level} risk based on historical "
                "price volatility."
            )
        }

    except Exception as e:
        return {
            "error": f"Risk analysis failed: {str(e)}"
        }