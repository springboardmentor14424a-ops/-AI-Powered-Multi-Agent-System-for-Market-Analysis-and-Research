from datetime import datetime, timezone
import os
import numpy as np
import pandas as pd
import yfinance as yf


DEFAULT_DATA_DIR = r"C:\Users\sanst_5a1e4f1\Downloads\archive (2)"


class TechnicalAnalysisAgent:
    """Technical Analysis Agent covering all Section 4 features."""

    def __init__(
        self,
        name: str = "TechnicalAnalysisAgent",
        data_dir: str = DEFAULT_DATA_DIR,
    ):
        self.name = name
        self.data_dir = data_dir

    @staticmethod
    def normalize_symbol(raw_ticker: str) -> str:
        symbol = raw_ticker.strip().upper()
        for suffix in (".NS", ".BO"):
            if symbol.endswith(suffix):
                symbol = symbol[: -len(suffix)]
        return symbol.removeprefix("STOCK_")

    @staticmethod
    def format_yf_symbol(symbol: str, market: str | None) -> str:
        mkt = (market or "").strip().upper()
        if symbol.endswith(".NS") or symbol.endswith(".BO"):
            return symbol
        if "NSE" in mkt:
            return f"{symbol}.NS"
        if "BSE" in mkt:
            return f"{symbol}.BO"
        return symbol

    @staticmethod
    def _round_or_none(val, digits: int = 2) -> float | None:
        if val is None or pd.isna(val):
            return None
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return round(f, digits)

    def _load_price_df(self, symbol: str, market: str | None) -> tuple[pd.DataFrame, str]:
        if os.path.isdir(self.data_dir):
            direct_file = os.path.join(self.data_dir, f"Stock_{symbol}.xlsx")
            if os.path.isfile(direct_file):
                df = pd.read_excel(direct_file)
                source_ref = f"Static Dataset ({os.path.basename(direct_file)})"
            else:
                frames = []
                for fname in sorted(os.listdir(self.data_dir)):
                    if fname.endswith(".xlsx") and not fname.startswith("Index_"):
                        fpath = os.path.join(self.data_dir, fname)
                        try:
                            temp = pd.read_excel(fpath)
                            sym_col = "Symbol" if "Symbol" in temp.columns else ("Ticker" if "Ticker" in temp.columns else None)
                            if sym_col:
                                matched = temp[temp[sym_col].astype(str).str.strip().str.upper() == symbol]
                                if not matched.empty:
                                    frames.append(matched)
                        except Exception:
                            continue
                if frames:
                    df = pd.concat(frames, ignore_index=True)
                    source_ref = f"Static Dataset ({symbol})"
                else:
                    df = pd.DataFrame()
                    source_ref = ""
        else:
            df = pd.DataFrame()
            source_ref = ""

        if df.empty:
            yf_sym = self.format_yf_symbol(symbol, market)
            hist = yf.Ticker(yf_sym).history(period="1y", interval="1d")
            if hist is None or hist.empty:
                raise ValueError(f"No historical price data available for '{symbol}'.")
            df = hist.reset_index()
            source_ref = f"Yahoo Finance ({yf_sym})"

        df.columns = [str(c).strip() for c in df.columns]
        if "Date" in df.columns:
            df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
            df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)

        close_col = "Close" if "Close" in df.columns else next((c for c in df.columns if c.lower() in ("close", "last", "ltp")), None)
        if not close_col:
            raise ValueError(f"No Close price column found for '{symbol}'.")

        df["_close"] = pd.to_numeric(df[close_col], errors="coerce")
        df = df.dropna(subset=["_close"]).reset_index(drop=True)
        if len(df) < 15:
            raise ValueError(f"Insufficient historical rows ({len(df)}) for technical indicators on '{symbol}'.")

        return df, source_ref

    @staticmethod
    def _compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
        delta = close.diff()
        gain = delta.clip(lower=0.0)
        loss = -delta.clip(upper=0.0)
        avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi = 100.0 - (100.0 / (1.0 + rs))
        return rsi.fillna(50.0)

    def run(self, raw_ticker: str, market: str | None = None) -> dict:
        symbol = self.normalize_symbol(raw_ticker)
        df, source_ref = self._load_price_df(symbol, market)
        close = df["_close"]

        # 1. SMA & EMA
        sma_20 = close.rolling(window=20, min_periods=1).mean()
        sma_50 = close.rolling(window=50, min_periods=1).mean()
        ema_12 = close.ewm(span=12, adjust=False).mean()
        ema_26 = close.ewm(span=26, adjust=False).mean()
        ema_20 = close.ewm(span=20, adjust=False).mean()

        # 2. RSI (14)
        rsi_14 = self._compute_rsi(close, period=14)

        # 3. MACD (12, 26, 9)
        macd_line = ema_12 - ema_26
        macd_signal = macd_line.ewm(span=9, adjust=False).mean()
        macd_hist = macd_line - macd_signal

        # 4. Historical Volatility (daily std & annualized volatility)
        daily_returns = close.pct_change().dropna()
        daily_vol_pct = float(daily_returns.std() * 100.0) if not daily_returns.empty else 0.0
        annualized_vol_pct = float(daily_returns.std() * np.sqrt(252) * 100.0) if not daily_returns.empty else 0.0

        latest_close = float(close.iloc[-1])
        s20_val = float(sma_20.iloc[-1])
        s50_val = float(sma_50.iloc[-1])
        e20_val = float(ema_20.iloc[-1])
        rsi_val = float(rsi_14.iloc[-1])
        macd_val = float(macd_line.iloc[-1])
        sig_val = float(macd_signal.iloc[-1])
        hist_val = float(macd_hist.iloc[-1])

        # 5. Historical Price Trend & Predefined Technical Conditions
        ret_20d_pct = ((latest_close / float(close.iloc[-20])) - 1.0) * 100.0 if len(close) >= 20 and float(close.iloc[-20]) != 0 else None
        ret_60d_pct = ((latest_close / float(close.iloc[-60])) - 1.0) * 100.0 if len(close) >= 60 and float(close.iloc[-60]) != 0 else None

        conditions = []
        bull_points = 0
        bear_points = 0

        if latest_close > s20_val:
            conditions.append("Price above 20-day SMA")
            bull_points += 1
        else:
            conditions.append("Price below 20-day SMA")
            bear_points += 1

        if s20_val > s50_val:
            conditions.append("20-day SMA above 50-day SMA (Golden/Bullish alignment)")
            bull_points += 1
        elif s20_val < s50_val:
            conditions.append("20-day SMA below 50-day SMA (Bearish alignment)")
            bear_points += 1

        if latest_close > e20_val:
            conditions.append("Price above 20-day EMA")
            bull_points += 1
        else:
            conditions.append("Price below 20-day EMA")
            bear_points += 1

        if rsi_val >= 70:
            conditions.append(f"RSI(14) at {rsi_val:.1f} — Overbought zone")
        elif rsi_val <= 30:
            conditions.append(f"RSI(14) at {rsi_val:.1f} — Oversold zone")
        elif rsi_val > 50:
            conditions.append(f"RSI(14) at {rsi_val:.1f} — Bullish momentum (>50)")
            bull_points += 1
        else:
            conditions.append(f"RSI(14) at {rsi_val:.1f} — Bearish momentum (<50)")
            bear_points += 1

        if macd_val > sig_val:
            conditions.append("MACD line above Signal line (Bullish momentum)")
            bull_points += 1
        else:
            conditions.append("MACD line below Signal line (Bearish momentum)")
            bear_points += 1

        if bull_points >= 4 and bear_points <= 1:
            trend_signal = "Upward Trend"
        elif bear_points >= 4 and bull_points <= 1:
            trend_signal = "Downward Trend"
        else:
            trend_signal = "Mixed Signals"

        # 6. Chart Series (last 90 points for clean rendering)
        tail_n = min(90, len(df))
        chart_series = []
        start_idx = len(df) - tail_n
        for idx in range(start_idx, len(df)):
            dt_str = (
                df["Date"].iloc[idx].strftime("%Y-%m-%d")
                if "Date" in df.columns and pd.notna(df["Date"].iloc[idx])
                else str(idx)
            )
            chart_series.append({
                "date": dt_str,
                "close": self._round_or_none(close.iloc[idx]),
                "sma_20": self._round_or_none(sma_20.iloc[idx]),
                "sma_50": self._round_or_none(sma_50.iloc[idx]),
                "ema_20": self._round_or_none(ema_20.iloc[idx]),
                "rsi_14": self._round_or_none(rsi_14.iloc[idx]),
                "macd": self._round_or_none(macd_line.iloc[idx], 4),
                "macd_signal": self._round_or_none(macd_signal.iloc[idx], 4),
                "macd_hist": self._round_or_none(macd_hist.iloc[idx], 4),
            })

        return {
            "agent": self.name,
            "ticker": symbol,
            "market": (market or "NSE").upper(),
            "trend_signal": trend_signal,
            "latest_close": self._round_or_none(latest_close),
            "price_trend": {
                "return_20d_pct": self._round_or_none(ret_20d_pct),
                "return_60d_pct": self._round_or_none(ret_60d_pct),
                "summary": (
                    f"{trend_signal} based on {len(df)} historical sessions "
                    + (f"(20D return: {ret_20d_pct:+.2f}%" if ret_20d_pct is not None else "")
                    + (f", 60D return: {ret_60d_pct:+.2f}%)." if ret_60d_pct is not None else ".)")
                ),
            },
            "moving_averages": {
                "sma_20": self._round_or_none(s20_val),
                "sma_50": self._round_or_none(s50_val),
                "ema_12": self._round_or_none(ema_12.iloc[-1]),
                "ema_26": self._round_or_none(ema_26.iloc[-1]),
                "ema_20": self._round_or_none(e20_val),
            },
            "momentum": {
                "rsi_14": self._round_or_none(rsi_val),
                "macd": self._round_or_none(macd_val, 4),
                "macd_signal": self._round_or_none(sig_val, 4),
                "macd_histogram": self._round_or_none(hist_val, 4),
            },
            "volatility": {
                "daily_volatility_pct": self._round_or_none(daily_vol_pct),
                "annualized_volatility_pct": self._round_or_none(annualized_vol_pct),
            },
            "technical_conditions": conditions,
            "chart_series": chart_series,
            "source": source_ref,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.",
        }