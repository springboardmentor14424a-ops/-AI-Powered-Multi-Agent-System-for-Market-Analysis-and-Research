
import yfinance as yf
import pandas as pd
import numpy as np


class TechnicalAnalysisAgent:

    def __init__(self):
        self.indicators = {}

    # --------------------------------------------------
    # Fetch Historical Data
    # --------------------------------------------------
    def get_historical_data(self, ticker, period="1y", interval="1d"):

        ticker = ticker.upper().strip()

        stock = yf.Ticker(ticker)

        data = stock.history(
            period=period,
            interval=interval,
            auto_adjust=False
        )

        if data.empty:
            raise ValueError(
                f"No historical data found for {ticker}"
            )

        data = data.dropna(subset=["Close"]).copy()

        if len(data) < 30:
            raise ValueError(
                "Insufficient historical data for technical analysis."
            )

        return data

    # --------------------------------------------------
    # Simple Moving Average (SMA)
    # --------------------------------------------------
    def calculate_sma(self, data, window=20):

        data[f"SMA_{window}"] = (
            data["Close"].rolling(window=window).mean()
        )

        return data

    # --------------------------------------------------
    # Exponential Moving Average (EMA)
    # --------------------------------------------------
    def calculate_ema(self, data, window=20):

        data[f"EMA_{window}"] = (
            data["Close"].ewm(
                span=window,
                adjust=False
            ).mean()
        )

        return data

    # --------------------------------------------------
    # Relative Strength Index (RSI)
    # --------------------------------------------------
    def calculate_rsi(self, data, window=14):

        delta = data["Close"].diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1/window,
            min_periods=window,
            adjust=False
        ).mean()

        avg_loss = loss.ewm(
            alpha=1/window,
            min_periods=window,
            adjust=False
        ).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)

        rsi = 100 - (100 / (1 + rs))

        rsi = rsi.mask(
            (avg_loss == 0) & (avg_gain > 0),
            100
        )

        rsi = rsi.mask(
            (avg_gain == 0) & (avg_loss > 0),
            0
        )

        rsi = rsi.mask(
            (avg_gain == 0) & (avg_loss == 0),
            50
        )

        data["RSI_14"] = rsi

        return data

    # --------------------------------------------------
    # MACD
    # --------------------------------------------------
    def calculate_macd(self, data):

        ema_12 = data["Close"].ewm(
            span=12,
            adjust=False
        ).mean()

        ema_26 = data["Close"].ewm(
            span=26,
            adjust=False
        ).mean()

        data["MACD"] = ema_12 - ema_26

        data["MACD_Signal"] = data["MACD"].ewm(
            span=9,
            adjust=False
        ).mean()

        data["MACD_Histogram"] = (
            data["MACD"] - data["MACD_Signal"]
        )

        return data

    # --------------------------------------------------
    # Historical Volatility
    # --------------------------------------------------
    def calculate_volatility(self, data, window=20):

        data["Daily_Return"] = data["Close"].pct_change()

        data["Historical_Volatility"] = (
            data["Daily_Return"]
            .rolling(window=window)
            .std()
            * np.sqrt(252)
            * 100
        )

        return data

    # --------------------------------------------------
    # Calculate All Indicators
    # --------------------------------------------------
    def calculate_all_indicators(self, data):

        data = data.copy()

        data = self.calculate_sma(data, 20)
        data = self.calculate_sma(data, 50)

        data = self.calculate_ema(data, 20)
        data = self.calculate_ema(data, 50)

        data = self.calculate_rsi(data, 14)

        data = self.calculate_macd(data)

        data = self.calculate_volatility(data, 20)

        return data

    # --------------------------------------------------
    # Identify Technical Conditions
    # --------------------------------------------------
    def identify_conditions(self, data):

        latest = data.iloc[-1]

        conditions = []

        close = latest["Close"]
        sma20 = latest["SMA_20"]
        sma50 = latest["SMA_50"]
        ema20 = latest["EMA_20"]
        rsi = latest["RSI_14"]
        macd = latest["MACD"]
        signal = latest["MACD_Signal"]
        volatility = latest["Historical_Volatility"]

        # Price versus moving averages
        if close > sma20:
            conditions.append(
                "Price is above the 20-day SMA."
            )
        else:
            conditions.append(
                "Price is below the 20-day SMA."
            )

        if close > sma50:
            conditions.append(
                "Price is above the 50-day SMA."
            )
        else:
            conditions.append(
                "Price is below the 50-day SMA."
            )

        # SMA crossover condition
        if sma20 > sma50:
            conditions.append(
                "20-day SMA is above 50-day SMA."
            )
        else:
            conditions.append(
                "20-day SMA is below 50-day SMA."
            )

        # EMA
        if close > ema20:
            conditions.append(
                "Price is above the 20-day EMA."
            )
        else:
            conditions.append(
                "Price is below the 20-day EMA."
            )

        # RSI
        if rsi >= 70:
            conditions.append(
                "RSI indicates an overbought condition."
            )
        elif rsi <= 30:
            conditions.append(
                "RSI indicates an oversold condition."
            )
        else:
            conditions.append(
                "RSI is within the neutral range."
            )

        # MACD
        if macd > signal:
            conditions.append(
                "MACD is above its signal line."
            )
        else:
            conditions.append(
                "MACD is below its signal line."
            )

        # Volatility
        if pd.notna(volatility):

            if volatility >= 40:
                conditions.append(
                    "Historical volatility is relatively high."
                )
            else:
                conditions.append(
                    "Historical volatility is below the "
                    "40% threshold used by this agent."
                )

        return conditions

    # --------------------------------------------------
    # Trend Analysis
    # --------------------------------------------------
    def analyze_trend(self, data):

        latest = data.iloc[-1]

        bullish_points = 0
        bearish_points = 0

        close = latest["Close"]

        # Moving averages
        if close > latest["SMA_20"]:
            bullish_points += 1
        else:
            bearish_points += 1

        if close > latest["SMA_50"]:
            bullish_points += 1
        else:
            bearish_points += 1

        if latest["SMA_20"] > latest["SMA_50"]:
            bullish_points += 1
        else:
            bearish_points += 1

        # RSI
        if 50 < latest["RSI_14"] < 70:
            bullish_points += 1
        elif latest["RSI_14"] < 50:
            bearish_points += 1

        # MACD
        if latest["MACD"] > latest["MACD_Signal"]:
            bullish_points += 1
        else:
            bearish_points += 1

        if bullish_points > bearish_points:
            trend = "Upward Trend"
        elif bearish_points > bullish_points:
            trend = "Downward Trend"
        else:
            trend = "Mixed Signals"

        return {
            "trend": trend,
            "bullish_points": bullish_points,
            "bearish_points": bearish_points
        }

    # --------------------------------------------------
    # Generate Analysis Summary
    # --------------------------------------------------
    def generate_summary(self, data, trend, conditions):

        latest = data.iloc[-1]

        summary = []

        summary.append(
            f"Current closing price: "
            f"{latest['Close']:.2f}"
        )

        summary.append(
            f"RSI: {latest['RSI_14']:.2f}"
        )

        summary.append(
            f"MACD: {latest['MACD']:.4f}"
        )

        summary.append(
            f"MACD Signal: {latest['MACD_Signal']:.4f}"
        )

        summary.append(
            f"Historical volatility: "
            f"{latest['Historical_Volatility']:.2f}%"
        )

        summary.append(
            f"Overall historical trend: {trend['trend']}"
        )

        summary.append(
            "Technical conditions detected:"
        )

        summary.extend(conditions)

        summary.append(
            "These indicators describe historical market "
            "conditions and are not guaranteed predictions."
        )

        return summary

    # --------------------------------------------------
    # Main Analysis
    # --------------------------------------------------
    def analyze_stock(self, ticker, period="1y", interval="1d"):

        data = self.get_historical_data(
            ticker,
            period,
            interval
        )

        data = self.calculate_all_indicators(data)

        data = data.dropna(
            subset=[
                "SMA_20",
                "SMA_50",
                "EMA_20",
                "EMA_50",
                "RSI_14",
                "MACD",
                "MACD_Signal",
                "Historical_Volatility"
            ]
        )

        if data.empty:
            raise ValueError(
                "Insufficient data to calculate all indicators."
            )

        trend = self.analyze_trend(data)

        conditions = self.identify_conditions(data)

        summary = self.generate_summary(
            data,
            trend,
            conditions
        )

        latest = data.iloc[-1]

        return {
            "ticker": ticker.upper(),
            "period": period,
            "interval": interval,
            "trend": trend["trend"],
            "bullish_points": trend["bullish_points"],
            "bearish_points": trend["bearish_points"],
            "latest_price": round(
                float(latest["Close"]), 2
            ),
            "sma_20": round(
                float(latest["SMA_20"]), 2
            ),
            "sma_50": round(
                float(latest["SMA_50"]), 2
            ),
            "ema_20": round(
                float(latest["EMA_20"]), 2
            ),
            "ema_50": round(
                float(latest["EMA_50"]), 2
            ),
            "rsi": round(
                float(latest["RSI_14"]), 2
            ),
            "macd": round(
                float(latest["MACD"]), 4
            ),
            "macd_signal": round(
                float(latest["MACD_Signal"]), 4
            ),
            "macd_histogram": round(
                float(latest["MACD_Histogram"]), 4
            ),
            "historical_volatility": round(
                float(latest["Historical_Volatility"]), 2
            ),
            "conditions": conditions,
            "summary": summary,
            "chart_data": [
                {
                    "date": index.strftime("%Y-%m-%d"),
                    "close": round(float(row["Close"]), 2),
                    "sma_20": round(float(row["SMA_20"]), 2),
                    "sma_50": round(float(row["SMA_50"]), 2),
                    "ema_20": round(float(row["EMA_20"]), 2),
                    "ema_50": round(float(row["EMA_50"]), 2),
                    "rsi": round(float(row["RSI_14"]), 2),
                    "macd": round(float(row["MACD"]), 4),
                    "macd_signal": round(float(row["MACD_Signal"]), 4),
                    "macd_histogram": round(
                        float(row["MACD_Histogram"]), 4
                    ),
                    "volatility": round(
                        float(row["Historical_Volatility"]), 2
                    )
                }
                for index, row in data.iterrows()
            ]
        }
