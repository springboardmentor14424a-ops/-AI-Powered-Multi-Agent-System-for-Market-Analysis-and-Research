import yfinance as yf
import pandas as pd
import matplotlib.pyplot as plt
import os


def analyze_technical(symbol: str):

    try:
        stock = yf.Ticker(symbol)
        data = stock.history(period="6mo")

        if data.empty or len(data) < 50:
            return {
                "error": "Insufficient stock data for technical analysis"
            }

        close = data["Close"]

        # 1. Simple Moving Average
        sma_20 = close.rolling(window=20).mean()
        sma_50 = close.rolling(window=50).mean()

        # 2. Exponential Moving Average
        ema_12 = close.ewm(span=12, adjust=False).mean()
        ema_26 = close.ewm(span=26, adjust=False).mean()

        # 3. RSI Calculation
        delta = close.diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.rolling(window=14).mean()
        avg_loss = loss.rolling(window=14).mean()

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

        # 4. MACD Calculation
        macd = ema_12 - ema_26
        signal_line = macd.ewm(
            span=9, adjust=False
        ).mean()

        # 5. Historical Volatility
        daily_returns = close.pct_change().dropna()

        volatility = (
            daily_returns.std() * (252 ** 0.5) * 100
        )

        # Latest values
        latest_price = float(close.iloc[-1])
        latest_sma_20 = float(sma_20.iloc[-1])
        latest_sma_50 = float(sma_50.iloc[-1])
        latest_ema_12 = float(ema_12.iloc[-1])
        latest_ema_26 = float(ema_26.iloc[-1])
        latest_rsi = float(rsi.iloc[-1])
        latest_macd = float(macd.iloc[-1])
        latest_signal = float(signal_line.iloc[-1])

        # 6. Trend Analysis
        if latest_sma_20 > latest_sma_50:
            trend = "Bullish"
        else:
            trend = "Bearish"

        # 7. RSI Analysis
        if latest_rsi > 70:
            rsi_signal = "Overbought"
        elif latest_rsi < 30:
            rsi_signal = "Oversold"
        else:
            rsi_signal = "Neutral"

        # 8. MACD Analysis
        if latest_macd > latest_signal:
            macd_signal = "Bullish"
        else:
            macd_signal = "Bearish"

        # 9. Predefined Technical Conditions
        conditions = {
            "price_above_sma_20": (
                latest_price > latest_sma_20
            ),
            "sma_20_above_sma_50": (
                latest_sma_20 > latest_sma_50
            ),
            "ema_12_above_ema_26": (
                latest_ema_12 > latest_ema_26
            ),
            "rsi_overbought": latest_rsi > 70,
            "rsi_oversold": latest_rsi < 30,
            "macd_bullish": latest_macd > latest_signal
        }

        # 10. Generate Technical Analysis Chart
        chart_dir = os.path.join(
            os.path.dirname(__file__), "charts"
        )

        os.makedirs(chart_dir, exist_ok=True)

        chart_path = os.path.join(
            chart_dir, f"{symbol.replace('.', '_')}_technical.png"
        )

        plt.figure(figsize=(14, 10))

        # Price and Moving Averages
        plt.subplot(3, 1, 1)
        plt.plot(close.index, close, label="Closing Price")
        plt.plot(sma_20.index, sma_20, label="SMA 20")
        plt.plot(sma_50.index, sma_50, label="SMA 50")
        plt.plot(ema_12.index, ema_12, label="EMA 12")
        plt.title(f"{symbol} Price Trend Analysis")
        plt.legend()
        plt.grid()

        # RSI Chart
        plt.subplot(3, 1, 2)
        plt.plot(rsi.index, rsi, label="RSI")
        plt.axhline(70, linestyle="--")
        plt.axhline(30, linestyle="--")
        plt.title("Relative Strength Index")
        plt.legend()
        plt.grid()

        # MACD Chart
        plt.subplot(3, 1, 3)
        plt.plot(macd.index, macd, label="MACD")
        plt.plot(
            signal_line.index,
            signal_line,
            label="Signal Line"
        )
        plt.title("MACD Indicator")
        plt.legend()
        plt.grid()

        plt.tight_layout()
        plt.savefig(chart_path)
        plt.close()

        # Final Result
        return {
            "analysis_type": "Technical Analysis",
            "symbol": symbol.upper(),
            "current_price": round(latest_price, 2),
            "sma_20": round(latest_sma_20, 2),
            "sma_50": round(latest_sma_50, 2),
            "ema_12": round(latest_ema_12, 2),
            "ema_26": round(latest_ema_26, 2),
            "rsi": round(latest_rsi, 2),
            "rsi_signal": rsi_signal,
            "macd": round(latest_macd, 2),
            "signal_line": round(latest_signal, 2),
            "macd_signal": macd_signal,
            "overall_trend": trend,
            "historical_volatility": round(
                float(volatility), 2
            ),
            "technical_conditions": conditions,
            "chart_path": chart_path
        }

    except Exception as e:
        return {
            "error": f"Technical analysis failed: {str(e)}"
        }