import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

def analyze_risk(symbol: str):

    try:
        stock = yf.Ticker(symbol)
        data = stock.history(period="1y")
        retrieved_at = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )
        if data.empty or len(data) < 30:
            return {
                "error": "Insufficient stock data for risk analysis"
            }

        close = data["Close"]

        # 1. Daily Returns
        daily_returns = close.pct_change().dropna()

        # 2. Annualized Volatility
        volatility = (
            daily_returns.std() * np.sqrt(252) * 100
        )

        # 3. Maximum Drawdown
        running_max = close.cummax()
        drawdown = (close - running_max) / running_max

        max_drawdown = abs(drawdown.min()) * 100

        # 4. Value at Risk (95%)
        var_95 = daily_returns.quantile(0.05) * 100

        # 5. Conditional Value at Risk (95%)
        worst_returns = daily_returns[
            daily_returns <= daily_returns.quantile(0.05)
        ]

        cvar_95 = worst_returns.mean() * 100

        # 6. Downside Deviation
        negative_returns = daily_returns[
            daily_returns < 0
        ]

        downside_deviation = (
            negative_returns.std() * np.sqrt(252) * 100
            if len(negative_returns) > 1
            else 0.0
        )

        # 7. Sharpe Ratio
        annualized_return = (
            (1 + daily_returns.mean()) ** 252 - 1
        )

        annualized_volatility = daily_returns.std() * np.sqrt(252)

        sharpe_ratio = (
            annualized_return / annualized_volatility
            if annualized_volatility != 0
            else 0.0
        )

        # 8. Risk Classification
        if volatility < 20:
            risk_level = "Low"

        elif volatility < 40:
            risk_level = "Medium"

        else:
            risk_level = "High"

        # 9. Risk Summary
        risk_summary = (
            f"{symbol.upper()} has {risk_level.lower()} historical risk. "
            f"Annualized volatility is {volatility:.2f}% and "
            f"maximum drawdown is {max_drawdown:.2f}%. "
            f"The estimated 95% daily VaR is {var_95:.2f}%."
        )

        return {
            "analysis_type": "Advanced Risk Analysis",
            "symbol": symbol.upper(),
            "data_provider": "yfinance",
            "data_source": "Yahoo Finance",
            "retrieved_at": retrieved_at,
            "annualized_volatility": round(
                float(volatility), 2
            ),

            "maximum_drawdown": round(
                float(max_drawdown), 2
            ),

            "value_at_risk_95": round(
                float(var_95), 2
            ),

            "conditional_value_at_risk_95": round(
                float(cvar_95), 2
            ),

            "downside_deviation": round(
                float(downside_deviation), 2
            ),

            "sharpe_ratio": round(
                float(sharpe_ratio), 2
            ),

            "risk_level": risk_level,

            "risk_summary": risk_summary
        }

    except Exception as e:

        return {
            "error": f"Risk analysis failed: {str(e)}"
        }