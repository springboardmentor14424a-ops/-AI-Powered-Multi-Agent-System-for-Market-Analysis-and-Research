import yfinance as yf
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import os
from datetime import datetime


def analyze_technical(symbol: str):

    try:
        # 1. Retrieve Stock Data
        stock = yf.Ticker(symbol)

        retrieved_at = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )

        # 1. Fetch and validate historical stock data
        data = stock.history(period="1y")

        if data.empty:
            return {
                "error": "No historical stock data available for this symbol"
            }
        # Remove rows with missing closing prices
        data = data.dropna(subset=["Close"]).copy()

        if len(data) < 50:
            return {
                "error": "Insufficient valid stock data. At least 50 trading days are required."
            }

        # Validate required price columns
        required_columns = ["Close", "High", "Low"]

        for column in required_columns:
            if column not in data.columns:
                return {
                    "error": f"Missing required stock data column: {column}"
                }

        # Convert price columns to numeric values
        for column in required_columns:
            data[column] = data[column].astype(float)

        # Remove rows containing invalid price values
        data = data.dropna(subset=required_columns)

        if len(data) < 50:
            return {
                "error": "Insufficient valid price records after data cleaning"
            }

        # Extract validated price data
        close = data["Close"]
        high = data["High"]
        low = data["Low"]

        # Latest stock price
        latest_price = round(float(close.iloc[-1]), 2)

        # 2. Simple Moving Averages
        sma_20 = close.rolling(window=20).mean()
        sma_50 = close.rolling(window=50).mean()

        # 3. Exponential Moving Averages
        ema_12 = close.ewm(span=12, adjust=False).mean()
        ema_26 = close.ewm(span=26, adjust=False).mean()

        # 4. RSI Calculation
        delta = close.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1 / 14,
            min_periods=14,
            adjust=False
        ).mean()

        avg_loss = loss.ewm(
            alpha=1 / 14,
            min_periods=14,
            adjust=False
        ).mean()

        rs = avg_gain / avg_loss.replace(0, float("nan"))
        rsi = 100 - (100 / (1 + rs))

        # 5. MACD Calculation
        macd = ema_12 - ema_26

        signal_line = macd.ewm(
            span=9,
            adjust=False
        ).mean()

        macd_histogram = macd - signal_line

        # 6. ADX Calculation
        plus_dm_raw = high.diff()
        minus_dm_raw = -low.diff()

        plus_dm = plus_dm_raw.where(
            (plus_dm_raw > minus_dm_raw) & (plus_dm_raw > 0),
            0
        )

        minus_dm = minus_dm_raw.where(
            (minus_dm_raw > plus_dm_raw) & (minus_dm_raw > 0),
            0
        )

        true_range = pd.concat(
            [
                high - low,
                (high - close.shift()).abs(),
                (low - close.shift()).abs()
            ],
            axis=1
        ).max(axis=1)

        atr = true_range.ewm(
            alpha=1 / 14,
            min_periods=14,
            adjust=False
        ).mean()

        plus_di = 100 * (
            plus_dm.ewm(
                alpha=1 / 14,
                min_periods=14,
                adjust=False
            ).mean() / atr
        )

        minus_di = 100 * (
            minus_dm.ewm(
                alpha=1 / 14,
                min_periods=14,
                adjust=False
            ).mean() / atr
        )

        di_sum = (plus_di + minus_di).replace(
            0,
            float("nan")
        )

        dx = (
            (plus_di - minus_di).abs() / di_sum
        ) * 100

        adx = dx.ewm(
            alpha=1 / 14,
            min_periods=14,
            adjust=False
        ).mean()

        # 7. Bollinger Bands
        middle_band = close.rolling(window=20).mean()
        std_dev = close.rolling(window=20).std()

        upper_band = middle_band + (2 * std_dev)
        lower_band = middle_band - (2 * std_dev)

        # 8. Historical Volatility
        daily_returns = close.pct_change().dropna()

        volatility = (
            daily_returns.std() * (252 ** 0.5) * 100
        )

        # 9. Latest Values
        latest_price = float(close.iloc[-1])

        latest_sma_20 = float(sma_20.iloc[-1])
        latest_sma_50 = float(sma_50.iloc[-1])

        latest_ema_12 = float(ema_12.iloc[-1])
        latest_ema_26 = float(ema_26.iloc[-1])

        latest_rsi = float(rsi.iloc[-1])

        latest_macd = float(macd.iloc[-1])
        latest_signal = float(signal_line.iloc[-1])
        latest_histogram = float(macd_histogram.iloc[-1])

        latest_adx = float(adx.iloc[-1])
        latest_plus_di = float(plus_di.iloc[-1])
        latest_minus_di = float(minus_di.iloc[-1])

        latest_upper = float(upper_band.iloc[-1])
        latest_lower = float(lower_band.iloc[-1])

        # 10. Trend Analysis
        if latest_sma_20 > latest_sma_50:
            trend = "Bullish"
        elif latest_sma_20 < latest_sma_50:
            trend = "Bearish"
        else:
            trend = "Neutral"

        # 11. RSI Analysis
        if latest_rsi > 70:
            rsi_signal = "Overbought"
        elif latest_rsi < 30:
            rsi_signal = "Oversold"
        else:
            rsi_signal = "Neutral"

        # 12. MACD Analysis
        if latest_macd > latest_signal:
            macd_signal = "Bullish"
        elif latest_macd < latest_signal:
            macd_signal = "Bearish"
        else:
            macd_signal = "Neutral"

        if latest_histogram > 0:
            macd_momentum = "Positive Momentum"
        elif latest_histogram < 0:
            macd_momentum = "Negative Momentum"
        else:
            macd_momentum = "Neutral Momentum"

        # 13. ADX Interpretation
        if latest_adx >= 25:
            adx_strength = "Strong Trend"
        elif latest_adx >= 20:
            adx_strength = "Developing Trend"
        else:
            adx_strength = "Weak Trend"

        if latest_plus_di > latest_minus_di:
            adx_direction = "Bullish"
        elif latest_plus_di < latest_minus_di:
            adx_direction = "Bearish"
        else:
            adx_direction = "Neutral"

        # 14. Golden Cross and Death Cross
        previous_sma_20 = float(sma_20.iloc[-2])
        previous_sma_50 = float(sma_50.iloc[-2])

        if (
            previous_sma_20 <= previous_sma_50
            and latest_sma_20 > latest_sma_50
        ):
            crossover = "Golden Cross"

        elif (
            previous_sma_20 >= previous_sma_50
            and latest_sma_20 < latest_sma_50
        ):
            crossover = "Death Cross"

        else:
            crossover = "No Recent Crossover"

        # 15. Support and Resistance
        recent_data = data.tail(20)

        support = float(recent_data["Low"].min())
        resistance = float(recent_data["High"].max())

        # 16. Technical Conditions
        conditions = {
            "price_above_sma_20": bool(
                latest_price > latest_sma_20
            ),
            "sma_20_above_sma_50": bool(
                latest_sma_20 > latest_sma_50
            ),
            "ema_12_above_ema_26": bool(
                latest_ema_12 > latest_ema_26
            ),
            "rsi_oversold": bool(latest_rsi < 30),
            "rsi_overbought": bool(latest_rsi > 70),
            "macd_bullish": bool(
                latest_macd > latest_signal
            ),
            "price_above_middle_band": bool(
                latest_price > middle_band.iloc[-1]
            )
        }

        # 17. Overall Technical Signal
        bullish_points = 0
        bearish_points = 0

        if latest_price > latest_sma_20:
            bullish_points += 1
        else:
            bearish_points += 1

        if latest_sma_20 > latest_sma_50:
            bullish_points += 1
        else:
            bearish_points += 1

        if latest_ema_12 > latest_ema_26:
            bullish_points += 1
        else:
            bearish_points += 1

        if latest_macd > latest_signal:
            bullish_points += 1
        else:
            bearish_points += 1

        if latest_rsi < 30:
            bullish_points += 1
        elif latest_rsi > 70:
            bearish_points += 1

        if bullish_points >= 4:
            overall_signal = "Buy"
        elif bearish_points >= 4:
            overall_signal = "Sell"
        else:
            overall_signal = "Hold"

        # 18. Signal Explanation
        explanation = (
            f"{bullish_points} bullish conditions and "
            f"{bearish_points} bearish conditions detected."
        )

        # 19. Generate Technical Chart
        chart_dir = os.path.join(
            os.path.dirname(__file__),
            "charts"
        )

        os.makedirs(chart_dir, exist_ok=True)

        safe_symbol = symbol.replace(".", "_").replace("/", "_")

        chart_path = os.path.join(
            chart_dir,
            f"{safe_symbol}_technical.png"
        )

        plt.figure(figsize=(14, 18))

        # Price Chart
        plt.subplot(4, 1, 1)

        plt.plot(close.index, close, label="Closing Price")
        plt.plot(sma_20.index, sma_20, label="SMA 20")
        plt.plot(sma_50.index, sma_50, label="SMA 50")
        plt.plot(ema_12.index, ema_12, label="EMA 12")

        plt.plot(
            upper_band.index,
            upper_band,
            label="Upper Bollinger Band"
        )

        plt.plot(
            lower_band.index,
            lower_band,
            label="Lower Bollinger Band"
        )

        plt.title(f"{symbol} Technical Analysis")
        plt.legend()
        plt.grid()

        # RSI Chart
        plt.subplot(4, 1, 2)

        plt.plot(rsi.index, rsi, label="RSI")
        plt.axhline(70, linestyle="--", label="Overbought")
        plt.axhline(30, linestyle="--", label="Oversold")

        plt.title("Relative Strength Index")
        plt.legend()
        plt.grid()

        # MACD Chart
        plt.subplot(4, 1, 3)

        plt.plot(macd.index, macd, label="MACD")
        plt.plot(
            signal_line.index,
            signal_line,
            label="Signal Line"
        )

        plt.bar(
            macd_histogram.index,
            macd_histogram,
            label="MACD Histogram",
            alpha=0.3
        )

        plt.title("MACD Indicator")
        plt.legend()
        plt.grid()

        # ADX Chart
        plt.subplot(4, 1, 4)

        plt.plot(adx.index, adx, label="ADX")
        plt.plot(plus_di.index, plus_di, label="+DI")
        plt.plot(minus_di.index, minus_di, label="-DI")

        plt.axhline(
            25,
            linestyle="--",
            label="Strong Trend Level"
        )

        plt.title("ADX - Trend Strength")
        plt.legend()
        plt.grid()

        plt.tight_layout()
        plt.savefig(chart_path)
        plt.close()
            # 20. Return Technical Analysis Results
        return {
            "symbol": symbol,
            "analysis_type": "Technical Analysis",
            "data_provider": "yfinance",
            "data_source": "Yahoo Finance",
            "retrieved_at": retrieved_at,

            "latest_price": latest_price,

            "moving_averages": {
                "sma_20": latest_sma_20,
                "sma_50": latest_sma_50,
                "ema_12": latest_ema_12,
                "ema_26": latest_ema_26
            },

            "rsi": latest_rsi,
            "rsi_signal": rsi_signal,

            "macd": round(latest_macd, 2),
            "macd_signal": round(latest_signal, 2),
            "macd_histogram": round(latest_histogram, 2),
            "macd_interpretation": macd_signal,
            "macd_momentum": macd_momentum,

            "adx": round(latest_adx, 2),
            "adx_strength": adx_strength,
            "adx_direction": adx_direction,
            "plus_di": round(latest_plus_di, 2),
            "minus_di": round(latest_minus_di, 2),

            "trend": trend,
            "crossover": crossover,

            "bollinger_bands": {
                "upper": latest_upper,
                "lower": latest_lower
            },

            "support": support,
            "resistance": resistance,

            "historical_volatility": round(float(volatility), 2),

            "conditions": conditions,
            "bullish_points": bullish_points,
            "bearish_points": bearish_points,

            "overall_signal": overall_signal,
            "signal_explanation": explanation,

            "chart_path": chart_path
        }

    except Exception as e:
        return {
            "error": "Technical analysis failed due to a data-provider or processing error.",
            "details": str(e)
        }
        