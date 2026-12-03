import yfinance as yf
import pandas as pd
import numpy as np

from fastapi import APIRouter, Depends, HTTPException, Query
from app.auth import get_current_user
from app.market_utils import resolve_ticker


router = APIRouter(
    prefix="/technical",
    tags=["Technical Analysis"]
)


class TechnicalAnalysisAgent:

    # ---------------------------------------------
    # 1. FETCH HISTORICAL STOCK DATA
    # ---------------------------------------------

    def fetch_historical_data(self, ticker, period, market):

        yahoo_ticker = resolve_ticker(ticker, market)

        stock = yf.Ticker(yahoo_ticker)

        history = stock.history(
            period=period,
            interval="1d"
        )

        if history.empty:
            raise ValueError("Historical stock data not found.")

        history = history.replace(
            [np.inf, -np.inf],
            np.nan
        )

        history = history.dropna(subset=["Close"])
        history = history.sort_index()

        if len(history) < 50:
            raise ValueError(
                "At least 50 trading days are required."
            )

        return yahoo_ticker, history

    # ---------------------------------------------
    # 2. CALCULATE SMA
    # ---------------------------------------------

    def calculate_sma(self, df):

        df["SMA_20"] = (
            df["Close"].rolling(window=20).mean()
        )

        df["SMA_50"] = (
            df["Close"].rolling(window=50).mean()
        )

        return df

    # ---------------------------------------------
    # 3. CALCULATE EMA
    # ---------------------------------------------

    def calculate_ema(self, df):

        df["EMA_20"] = (
            df["Close"].ewm(
                span=20,
                adjust=False,
                min_periods=20
            ).mean()
        )

        df["EMA_50"] = (
            df["Close"].ewm(
                span=50,
                adjust=False,
                min_periods=50
            ).mean()
        )

        return df

    # ---------------------------------------------
    # 4. CALCULATE RSI
    # ---------------------------------------------

    def calculate_rsi(self, close, period=14):

        delta = close.diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1 / period,
            min_periods=period,
            adjust=False
        ).mean()

        avg_loss = loss.ewm(
            alpha=1 / period,
            min_periods=period,
            adjust=False
        ).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)

        rsi = 100 - (100 / (1 + rs))

        # Handle periods with no losses
        rsi = rsi.where(avg_loss != 0, 100)

        # Handle completely flat periods
        rsi = rsi.where(
            ~((avg_gain == 0) & (avg_loss == 0)),
            50
        )

        return rsi

    # ---------------------------------------------
    # 5. CALCULATE MACD
    # ---------------------------------------------

    def calculate_macd(self, close):

        ema_12 = close.ewm(
            span=12,
            adjust=False,
            min_periods=12
        ).mean()

        ema_26 = close.ewm(
            span=26,
            adjust=False,
            min_periods=26
        ).mean()

        macd = ema_12 - ema_26

        signal = macd.ewm(
            span=9,
            adjust=False,
            min_periods=9
        ).mean()

        histogram = macd - signal

        return macd, signal, histogram

    # ---------------------------------------------
    # 6. CALCULATE ALL TECHNICAL INDICATORS
    # ---------------------------------------------

    def calculate_indicators(self, df):

        df = self.calculate_sma(df)
        df = self.calculate_ema(df)

        df["RSI"] = self.calculate_rsi(
            df["Close"]
        )

        (
            df["MACD"],
            df["MACD_Signal"],
            df["MACD_Histogram"]
        ) = self.calculate_macd(df["Close"])

        return df

    # ---------------------------------------------
    # 7. IDENTIFY HISTORICAL PRICE TREND
    # ---------------------------------------------

    def identify_trend(self, df):

        latest = df.iloc[-1]

        if pd.isna(latest["SMA_20"]) or pd.isna(latest["SMA_50"]):
            return "Insufficient Data"

        if latest["SMA_20"] > latest["SMA_50"]:
            return "Uptrend"

        elif latest["SMA_20"] < latest["SMA_50"]:
            return "Downtrend"

        return "Sideways"

    # ---------------------------------------------
    # 8. DETECT SMA CROSSOVER SIGNALS
    # ---------------------------------------------

    def detect_crossover(self, df):

        df["Signal"] = "No Signal"

        golden_cross = (
            (df["SMA_20"] > df["SMA_50"]) &
            (df["SMA_20"].shift(1) <= df["SMA_50"].shift(1))
        )

        death_cross = (
            (df["SMA_20"] < df["SMA_50"]) &
            (df["SMA_20"].shift(1) >= df["SMA_50"].shift(1))
        )

        df.loc[golden_cross, "Signal"] = "Golden Cross"
        df.loc[death_cross, "Signal"] = "Death Cross"

        return df

    # ---------------------------------------------
    # 9. IDENTIFY RSI STATUS
    # ---------------------------------------------

    def identify_rsi_status(self, rsi):

        if pd.isna(rsi):
            return "Insufficient Data"

        if rsi >= 70:
            return "Overbought"

        elif rsi <= 30:
            return "Oversold"

        return "Neutral"

    # ---------------------------------------------
    # 10. IDENTIFY MACD STATUS
    # ---------------------------------------------

    def identify_macd_status(self, macd, signal):

        if pd.isna(macd) or pd.isna(signal):
            return "Insufficient Data"

        if macd > signal:
            return "Bullish"

        elif macd < signal:
            return "Bearish"

        return "Neutral"

    # ---------------------------------------------
    # 11. DETECT MACD CROSSOVER
    # ---------------------------------------------

    def detect_macd_crossover(self, df):

        if len(df) < 2:
            return "No Signal"

        macd_data = df[
            ["MACD", "MACD_Signal"]
        ].dropna()

        if len(macd_data) < 2:
            return "No Signal"

        previous = macd_data.iloc[-2]
        latest = macd_data.iloc[-1]

        previous_difference = (
            previous["MACD"] - previous["MACD_Signal"]
        )

        current_difference = (
            latest["MACD"] - latest["MACD_Signal"]
        )

        if previous_difference <= 0 and current_difference > 0:
            return "Bullish Crossover"

        elif previous_difference >= 0 and current_difference < 0:
            return "Bearish Crossover"

        return "No Crossover"

    # ---------------------------------------------
    # 12. CALCULATE HISTORICAL VOLATILITY
    # ---------------------------------------------

    def calculate_historical_volatility(
        self,
        close,
        trading_days=252
    ):

        daily_returns = close.pct_change(
            fill_method=None
        ).dropna()

        if len(daily_returns) < 2:
            return {
                "value": None,
                "level": "Insufficient Data",
                "period": "Annualized"
            }

        daily_std = daily_returns.std()

        annualized_volatility = (
            daily_std * np.sqrt(trading_days) * 100
        )

        if annualized_volatility < 20:
            volatility_level = "Low"

        elif annualized_volatility < 40:
            volatility_level = "Moderate"

        else:
            volatility_level = "High"

        return {
            "value": round(float(annualized_volatility), 2),
            "level": volatility_level,
            "period": "Annualized"
        }

    # ---------------------------------------------
    # 13. IDENTIFY PREDEFINED TECHNICAL CONDITIONS
    # ---------------------------------------------

    def identify_technical_conditions(self, df, volatility):
        """
        Identify predefined technical conditions using:
        SMA crossovers, RSI, MACD crossovers and historical volatility.

        Crossover detection checks the most recent 5 trading sessions.
        """

        conditions = []

        LOOKBACK_SESSIONS = 5
        HIGH_VOLATILITY_THRESHOLD = 40

        def add_condition(name, detected, category, explanation):
            conditions.append({
                "name": name,
                "detected": bool(detected),
                "category": category,
                "explanation": explanation
            })

        def get_date_label(index):
            if hasattr(index, "strftime"):
                return index.strftime("%Y-%m-%d")
            return str(index)

        def find_recent_crossover(difference, direction):
            """
            Find whether a crossover occurred within the latest
            5 trading sessions.

            direction='bullish': negative to positive
            direction='bearish': positive to negative
            """

            recent = difference.dropna().tail(LOOKBACK_SESSIONS)

            if len(recent) < 2:
                return None

            for i in range(len(recent) - 1, 0, -1):

                previous = recent.iloc[i - 1]
                current = recent.iloc[i]

                if direction == "bullish":
                    crossed = previous <= 0 and current > 0

                else:
                    crossed = previous >= 0 and current < 0

                if crossed:
                    return recent.index[i]

            return None

        # -----------------------------------------
        # 1. GOLDEN CROSS AND DEATH CROSS
        # -----------------------------------------

        if {"SMA_20", "SMA_50"}.issubset(df.columns):

            sma_data = df[["SMA_20", "SMA_50"]].dropna()

            if len(sma_data) >= 2:

                sma_difference = (
                    sma_data["SMA_20"] - sma_data["SMA_50"]
                )

                golden_date = find_recent_crossover(
                    sma_difference,
                    "bullish"
                )

                death_date = find_recent_crossover(
                    sma_difference,
                    "bearish"
                )

                add_condition(
                    "Golden Cross",
                    golden_date is not None,
                    "Bullish",
                    (
                        f"SMA 20 crossed above SMA 50 on "
                        f"{get_date_label(golden_date)} "
                        f"within the last {LOOKBACK_SESSIONS} trading sessions."
                        if golden_date is not None
                        else
                        f"No Golden Cross detected within the last "
                        f"{LOOKBACK_SESSIONS} trading sessions."
                    )
                )

                add_condition(
                    "Death Cross",
                    death_date is not None,
                    "Bearish",
                    (
                        f"SMA 20 crossed below SMA 50 on "
                        f"{get_date_label(death_date)} "
                        f"within the last {LOOKBACK_SESSIONS} trading sessions."
                        if death_date is not None
                        else
                        f"No Death Cross detected within the last "
                        f"{LOOKBACK_SESSIONS} trading sessions."
                    )
                )

            else:

                add_condition(
                    "Golden Cross",
                    False,
                    "Bullish",
                    "Insufficient moving average data."
                )

                add_condition(
                    "Death Cross",
                    False,
                    "Bearish",
                    "Insufficient moving average data."
                )

        else:

            add_condition(
                "Golden Cross",
                False,
                "Bullish",
                "SMA 20 or SMA 50 data is unavailable."
            )

            add_condition(
                "Death Cross",
                False,
                "Bearish",
                "SMA 20 or SMA 50 data is unavailable."
            )

        # -----------------------------------------
        # 2. RSI OVERBOUGHT AND OVERSOLD
        # -----------------------------------------

        if "RSI" in df.columns:

            rsi_values = df["RSI"].dropna()

            if not rsi_values.empty:

                current_rsi = float(rsi_values.iloc[-1])

                add_condition(
                    "RSI Overbought",
                    current_rsi >= 70,
                    "Bearish",
                    (
                        f"Current RSI is {current_rsi:.2f}. "
                        "RSI is overbought at or above 70."
                        if current_rsi >= 70
                        else
                        f"Current RSI is {current_rsi:.2f}. "
                        "RSI is below the overbought threshold of 70."
                    )
                )

                add_condition(
                    "RSI Oversold",
                    current_rsi <= 30,
                    "Bullish",
                    (
                        f"Current RSI is {current_rsi:.2f}. "
                        "RSI is oversold at or below 30."
                        if current_rsi <= 30
                        else
                        f"Current RSI is {current_rsi:.2f}. "
                        "RSI is above the oversold threshold of 30."
                    )
                )

            else:

                add_condition(
                    "RSI Overbought",
                    False,
                    "Bearish",
                    "Insufficient RSI data."
                )

                add_condition(
                    "RSI Oversold",
                    False,
                    "Bullish",
                    "Insufficient RSI data."
                )

        else:

            add_condition(
                "RSI Overbought",
                False,
                "Bearish",
                "RSI data is unavailable."
            )

            add_condition(
                "RSI Oversold",
                False,
                "Bullish",
                "RSI data is unavailable."
            )

        # -----------------------------------------
        # 3. MACD BULLISH AND BEARISH CROSSOVERS
        # -----------------------------------------

        if {"MACD", "MACD_Signal"}.issubset(df.columns):

            macd_data = df[
                ["MACD", "MACD_Signal"]
            ].dropna()

            if len(macd_data) >= 2:

                macd_difference = (
                    macd_data["MACD"] - macd_data["MACD_Signal"]
                )

                bullish_date = find_recent_crossover(
                    macd_difference,
                    "bullish"
                )

                bearish_date = find_recent_crossover(
                    macd_difference,
                    "bearish"
                )

                add_condition(
                    "MACD Bullish Crossover",
                    bullish_date is not None,
                    "Bullish",
                    (
                        f"MACD crossed above its signal line on "
                        f"{get_date_label(bullish_date)} "
                        f"within the last {LOOKBACK_SESSIONS} trading sessions."
                        if bullish_date is not None
                        else
                        f"No MACD bullish crossover detected within the last "
                        f"{LOOKBACK_SESSIONS} trading sessions."
                    )
                )

                add_condition(
                    "MACD Bearish Crossover",
                    bearish_date is not None,
                    "Bearish",
                    (
                        f"MACD crossed below its signal line on "
                        f"{get_date_label(bearish_date)} "
                        f"within the last {LOOKBACK_SESSIONS} trading sessions."
                        if bearish_date is not None
                        else
                        f"No MACD bearish crossover detected within the last "
                        f"{LOOKBACK_SESSIONS} trading sessions."
                    )
                )

            else:

                add_condition(
                    "MACD Bullish Crossover",
                    False,
                    "Bullish",
                    "Insufficient MACD data."
                )

                add_condition(
                    "MACD Bearish Crossover",
                    False,
                    "Bearish",
                    "Insufficient MACD data."
                )

        else:

            add_condition(
                "MACD Bullish Crossover",
                False,
                "Bullish",
                "MACD or MACD signal data is unavailable."
            )

            add_condition(
                "MACD Bearish Crossover",
                False,
                "Bearish",
                "MACD or MACD signal data is unavailable."
            )

        # -----------------------------------------
        # 4. HIGH HISTORICAL VOLATILITY
        # -----------------------------------------

        volatility_value = volatility.get("value")

        if volatility_value is not None:

            volatility_value = float(volatility_value)

            add_condition(
                "High Volatility",
                volatility_value >= HIGH_VOLATILITY_THRESHOLD,
                "Risk",
                (
                    f"Annualized historical volatility is "
                    f"{volatility_value:.2f}%. "
                    f"High volatility threshold is "
                    f"{HIGH_VOLATILITY_THRESHOLD}%."
                )
            )

        else:

            add_condition(
                "High Volatility",
                False,
                "Risk",
                "Historical volatility could not be calculated."
            )

        return conditions

    # ---------------------------------------------
    # 14. GENERATE TECHNICAL ANALYSIS
    # ---------------------------------------------

    def analyze(self, ticker, period, market):

        yahoo_ticker, df = self.fetch_historical_data(
            ticker,
            period,
            market
        )

        # Calculate all indicators
        df = self.calculate_indicators(df)

        # Detect SMA crossovers
        df = self.detect_crossover(df)

        # Calculate historical volatility
        volatility = self.calculate_historical_volatility(
            df["Close"]
        )

        # Identify predefined technical conditions
        technical_conditions = self.identify_technical_conditions(
            df,
            volatility
        )

        latest = df.iloc[-1]

        # Trend analysis
        trend = self.identify_trend(df)

        # RSI analysis
        rsi_value = latest["RSI"]

        rsi_status = self.identify_rsi_status(
            rsi_value
        )

        # MACD analysis
        macd_value = latest["MACD"]
        macd_signal_value = latest["MACD_Signal"]
        macd_histogram = latest["MACD_Histogram"]

        macd_status = self.identify_macd_status(
            macd_value,
            macd_signal_value
        )

        macd_crossover = self.detect_macd_crossover(df)

        # Latest SMA crossover event
        events = df[df["Signal"] != "No Signal"]

        last_crossover = None

        if not events.empty:

            event = events.iloc[-1]

            last_crossover = {
                "date": event.name.strftime("%Y-%m-%d"),
                "signal": event["Signal"]
            }

        # -----------------------------------------
        # HISTORICAL CHART DATA
        # -----------------------------------------

        chart_data = []

        for date, row in df.iterrows():

            chart_data.append({
                "date": date.strftime("%Y-%m-%d"),

                "close": row["Close"],

                "sma_20": row["SMA_20"],
                "sma_50": row["SMA_50"],

                "ema_20": row["EMA_20"],
                "ema_50": row["EMA_50"],

                "rsi": row["RSI"],

                "macd": row["MACD"],
                "macd_signal": row["MACD_Signal"],
                "macd_histogram": row["MACD_Histogram"],

                "signal": row["Signal"]
            })

        # -----------------------------------------
        # FINAL RESPONSE
        # -----------------------------------------

        return {

            "success": True,

            "ticker": yahoo_ticker,
            "period": period,
            "source": "Yahoo Finance",

            "latest_price": latest["Close"],

            "indicators": {

                # SMA
                "sma_20": latest["SMA_20"],
                "sma_50": latest["SMA_50"],

                # EMA
                "ema_20": latest["EMA_20"],
                "ema_50": latest["EMA_50"],

                # RSI
                "rsi": rsi_value,
                "rsi_status": rsi_status,

                # MACD
                "macd": macd_value,
                "macd_signal": macd_signal_value,
                "macd_histogram": macd_histogram,
                "macd_status": macd_status,
                "macd_crossover": macd_crossover
            },

            # New feature 1
            "historical_volatility": volatility,

            # New feature 2
            "technical_conditions": technical_conditions,

            "trend": trend,

            "current_signal": latest["Signal"],

            "last_crossover": last_crossover,

            "chart_data": chart_data,

            "analysis": (
                f"{yahoo_ticker} currently shows a "
                f"{trend.lower()} based on its 20-day "
                "and 50-day SMA. "
                f"RSI indicates {rsi_status.lower()} conditions. "
                f"MACD indicates {macd_status.lower()} momentum."
            )
        }


# ---------------------------------------------
# CREATE AGENT INSTANCE
# ---------------------------------------------

technical_agent = TechnicalAnalysisAgent()


# ---------------------------------------------
# 15. FASTAPI ENDPOINT
# ---------------------------------------------

@router.get("/analyze/{ticker}")
def analyze_stock(
    ticker: str,
    period: str = Query("1y"),
    market: str = Query("NSE"),
    current_user=Depends(get_current_user)
):

    allowed_periods = ["3mo", "6mo", "1y", "5y"]

    if period not in allowed_periods:
        raise HTTPException(
            status_code=400,
            detail="Invalid analysis period."
        )

    try:

        result = technical_agent.analyze(
            ticker=ticker,
            period=period,
            market=market
        )

        return make_json_safe(result)

    except HTTPException:
        raise

    except ValueError as e:

        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:

        print("Technical Analysis Error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Unable to perform technical analysis."
        )


# ---------------------------------------------
# 16. JSON SAFE RESPONSE
# ---------------------------------------------

def make_json_safe(value):

    if isinstance(value, dict):

        return {
            key: make_json_safe(val)
            for key, val in value.items()
        }

    if isinstance(value, (list, tuple)):

        return [
            make_json_safe(item)
            for item in value
        ]

    if isinstance(value, (pd.Timestamp,)):

        return value.isoformat()

    if isinstance(value, (np.bool_,)):
        return bool(value)

    if isinstance(value, (bool,)):
        return value

    if isinstance(value, (float, np.floating)):

        return float(value) if np.isfinite(value) else None

    if isinstance(value, (int, np.integer)):

        return int(value)

    if value is None:
        return None

    if pd.isna(value):
        return None

    return value