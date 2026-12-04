"""Comprehensive technical analysis module.

Computes historical price trend metrics, Simple Moving Averages (SMA 20/50/200),
Exponential Moving Averages (EMA 12/26/50), Relative Strength Index (RSI 14),
Moving Average Convergence Divergence (MACD 12/26/9), annualised & rolling
historical volatility, and predefined technical condition flags.

Technical indicators describe historical market conditions and should not be
treated as guaranteed predictions.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from ..data.prices import PriceData

TECHNICAL_DISCLAIMER = (
    "Technical indicators describe historical market conditions and should not be "
    "treated as guaranteed predictions. Third-party price and volume feeds may be "
    "delayed, incomplete, or imperfect and cannot be guaranteed 100% accurate."
)

TRADING_DAYS_PER_YEAR = 252
MIN_REQUIRED_DAYS = 60


def _clean_float(x: Any, digits: int = 4) -> float | None:
    if x is None:
        return None
    try:
        val = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(val) or math.isinf(val):
        return None
    return round(val, digits)


def compute_sma(close: pd.Series, window: int) -> pd.Series:
    return close.rolling(window).mean()


def compute_ema(close: pd.Series, span: int) -> pd.Series:
    return close.ewm(span=span, adjust=False, min_periods=span).mean()


def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's smoothed Relative Strength Index."""
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = up / down.replace(0, np.nan)
    series = 100.0 - 100.0 / (1.0 + rs)
    # Handle flat or strictly monotonic spans once min_periods is satisfied.
    return series.where(down != 0, np.where(up > 0, 100.0, 50.0))


def compute_macd(
    close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[pd.Series, pd.Series, pd.Series]:
    macd = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    macd_signal = macd.ewm(span=signal, adjust=False).mean()
    macd_hist = macd - macd_signal
    return macd, macd_signal, macd_hist


def _daily_returns(close: pd.Series) -> pd.Series:
    if (close > 0).all():
        return np.log(close / close.shift(1))
    return close.pct_change()


def compute_historical_volatility(close: pd.Series, window: int = 20) -> pd.Series:
    """Rolling annualised historical volatility (decimal, e.g. 0.25 = 25%)."""
    rets = _daily_returns(close)
    return rets.rolling(window).std() * math.sqrt(TRADING_DAYS_PER_YEAR)


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder's Average True Range (ATR)."""
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def compute_indicator_frame(close: pd.Series) -> pd.DataFrame:
    """Compute all chartable technical indicators on the full price history."""
    macd, macd_signal, macd_hist = compute_macd(close)
    return pd.DataFrame(
        {
            "sma20": compute_sma(close, 20),
            "sma50": compute_sma(close, 50),
            "sma200": compute_sma(close, 200),
            "ema12": compute_ema(close, 12),
            "ema26": compute_ema(close, 26),
            "ema50": compute_ema(close, 50),
            "rsi": compute_rsi(close, 14),
            "macd": macd,
            "macd_signal": macd_signal,
            "macd_hist": macd_hist,
            "volatility20": compute_historical_volatility(close, 20),
        },
        index=close.index,
    )


ML_DISCLAIMER = (
    "ML probabilities and future price trajectory are statistical extrapolations trained on "
    "historical price and technical indicator patterns; they are not guaranteed predictions."
)


def compute_ml_outlook(
    df: pd.DataFrame,
    ind: pd.DataFrame | None = None,
    horizon_days: int = 20,
    prob_horizon: int = 10,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Train lightweight walk-forward scikit-learn models on historical indicators
    to estimate regime probabilities (downward/mixed/upward) and a future price trajectory."""
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    close = df["close"].astype(float)
    if ind is None:
        ind = compute_indicator_frame(close)

    feats = pd.DataFrame(
        {
            "ret_5d": close.pct_change(5),
            "ret_20d": close.pct_change(20),
            "price_vs_sma20": (close - ind["sma20"]) / ind["sma20"].replace(0, np.nan),
            "price_vs_sma50": (close - ind["sma50"]) / ind["sma50"].replace(0, np.nan),
            "ema_spread": (ind["ema12"] - ind["ema26"]) / ind["ema26"].replace(0, np.nan),
            "rsi_norm": (ind["rsi"] - 50.0) / 50.0,
            "macd_hist_norm": ind["macd_hist"] / close.replace(0, np.nan),
            "vol20": ind["volatility20"],
        },
        index=close.index,
    ).replace([np.inf, -np.inf], np.nan)

    rets = _daily_returns(close).dropna()
    sigma_daily = float(rets.iloc[-60:].std()) if len(rets) >= 5 else 0.015
    if not math.isfinite(sigma_daily) or sigma_daily <= 0:
        sigma_daily = 0.005
    sigma_daily = min(sigma_daily, 0.12)

    last_close = float(close.iloc[-1])
    last_date = df.index[-1]
    latest_row = feats.iloc[[-1]].ffill(axis=0).fillna(0.0)
    X_latest = latest_row.to_numpy(dtype=float)

    # 1. Regime classification probabilities (downward=0, mixed=1, upward=2)
    fwd_prob_ret = close.shift(-prob_horizon) / close - 1.0
    band = max(0.015, 0.5 * sigma_daily * math.sqrt(prob_horizon))
    regime_y = pd.Series(np.where(fwd_prob_ret > band, 2, np.where(fwd_prob_ret < -band, 0, 1)), index=close.index)
    valid_cls = feats.notna().all(axis=1) & fwd_prob_ret.notna()

    probs = {"downward": 0.25, "mixed": 0.50, "upward": 0.25}
    cls_samples = int(valid_cls.sum())
    if cls_samples >= 40:
        X_cls = feats.loc[valid_cls].to_numpy(dtype=float)
        y_cls = regime_y.loc[valid_cls].to_numpy(dtype=int)
        uniq = np.unique(y_cls)
        if len(uniq) >= 2:
            clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=300, C=1.0))
            clf.fit(X_cls, y_cls)
            raw_p = clf.predict_proba(X_latest)[0]
            mapped = {int(c): float(p) for c, p in zip(clf.classes_, raw_p)}
            probs = {
                "downward": round(mapped.get(0, 0.0), 4),
                "mixed": round(mapped.get(1, 0.0), 4),
                "upward": round(mapped.get(2, 0.0), 4),
            }
        else:
            only = int(uniq[0])
            probs = {
                "downward": 0.90 if only == 0 else 0.05,
                "mixed": 0.90 if only == 1 else 0.05,
                "upward": 0.90 if only == 2 else 0.05,
            }

    # 2. Future price trajectory via Ridge regression on forward log-returns
    safe_close = close.where(close > 0)
    fwd_log_ret = np.log(safe_close.shift(-horizon_days) / safe_close)
    valid_reg = feats.notna().all(axis=1) & fwd_log_ret.notna() & np.isfinite(fwd_log_ret)
    reg_samples = int(valid_reg.sum())

    pred_log_ret = 0.0
    if reg_samples >= 40 and last_close > 0:
        X_reg = feats.loc[valid_reg].to_numpy(dtype=float)
        y_reg = fwd_log_ret.loc[valid_reg].to_numpy(dtype=float)
        reg = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
        reg.fit(X_reg, y_reg)
        raw_pred = float(reg.predict(X_latest)[0])
        if math.isfinite(raw_pred):
            max_log_move = 2.5 * sigma_daily * math.sqrt(horizon_days)
            pred_log_ret = max(-max_log_move, min(max_log_move, raw_pred))
    elif last_close > 0:
        # Lightweight momentum fallback when history is very short
        slope_hint = float(latest_row["ret_20d"].iloc[0]) if "ret_20d" in latest_row else 0.0
        max_log_move = 1.5 * sigma_daily * math.sqrt(horizon_days)
        pred_log_ret = max(-max_log_move, min(max_log_move, slope_hint * 0.5))

    future_dates = pd.bdate_range(start=last_date + pd.Timedelta(days=1), periods=horizon_days)
    traj_points: list[dict[str, Any]] = []
    for step, dt in enumerate(future_dates, start=1):
        frac = step / horizon_days
        center = last_close * math.exp(pred_log_ret * frac)
        band_scale = math.exp(sigma_daily * math.sqrt(step))
        traj_points.append(
            {
                "step": step,
                "date": dt.strftime("%Y-%m-%d"),
                "predicted_close": _clean_float(center, 4),
                "upper_band": _clean_float(center * band_scale, 4),
                "lower_band": _clean_float(center / band_scale, 4),
            }
        )

    projected_end = traj_points[-1]["predicted_close"] if traj_points else _clean_float(last_close, 4)
    projected_ret = ((projected_end / last_close) - 1.0) if (projected_end and last_close > 0) else 0.0

    ml_probabilities = {
        **probs,
        "horizon_days": prob_horizon,
        "training_samples": cls_samples,
        "model": "Logistic Regression (Walk-Forward Technical Features)",
    }
    ml_trajectory = {
        "horizon_days": horizon_days,
        "training_samples": reg_samples,
        "model": "Ridge Regression + 1σ Volatility Confidence Cone",
        "last_actual_date": last_date.strftime("%Y-%m-%d"),
        "last_actual_close": _clean_float(last_close, 4),
        "projected_end_close": projected_end,
        "projected_return": _clean_float(projected_ret, 6),
        "points": traj_points,
        "disclaimer": ML_DISCLAIMER,
    }
    return ml_probabilities, ml_trajectory


def _recent_crossover(fast: pd.Series, slow: pd.Series, lookback: int = 5) -> str | None:
    """Detect whether `fast` crossed above/below `slow` within the last `lookback` sessions."""
    diff = (fast - slow).dropna()
    if len(diff) < 2:
        return None
    tail = diff.iloc[-min(len(diff), lookback + 1) :]
    prev_vals = tail.iloc[:-1].to_numpy()
    curr_vals = tail.iloc[1:].to_numpy()
    for p, c in zip(prev_vals[::-1], curr_vals[::-1]):
        if p <= 0 < c:
            return "bullish"
        if p >= 0 > c:
            return "bearish"
    return None


@dataclass
class TechnicalCondition:
    id: str
    name: str
    indicator: str
    status: str  # "bullish" | "bearish" | "neutral" | "info"
    signal: str
    summary: str
    value_text: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "indicator": self.indicator,
            "status": self.status,
            "signal": self.signal,
            "summary": self.summary,
            "value_text": self.value_text,
        }


@dataclass
class TechnicalAnalysis:
    market: str
    ticker: str
    symbol: str
    period: str
    as_of: str
    trend_signal: str  # "Upward trend" | "Downward trend" | "Mixed signals"
    score: float
    stance: str  # "Bullish" | "Bearish" | "Neutral"
    explanation: str
    disclaimer: str
    indicators: dict[str, Any]
    trend_metrics: dict[str, Any]
    volatility: dict[str, Any]
    ml_probabilities: dict[str, Any] = field(default_factory=dict)
    ml_trajectory: dict[str, Any] = field(default_factory=dict)
    conditions: list[TechnicalCondition] = field(default_factory=list)
    summary_points: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "market": self.market,
            "ticker": self.ticker,
            "symbol": self.symbol,
            "period": self.period,
            "as_of": self.as_of,
            "trend_signal": self.trend_signal,
            "score": round(self.score, 2),
            "stance": self.stance,
            "explanation": self.explanation,
            "disclaimer": self.disclaimer,
            "indicators": self.indicators,
            "trend_metrics": self.trend_metrics,
            "volatility": self.volatility,
            "ml_probabilities": self.ml_probabilities,
            "ml_trajectory": self.ml_trajectory,
            "conditions": [c.to_dict() for c in self.conditions],
            "summary_points": self.summary_points,
            "warnings": self.warnings,
        }


def _volatility_regime(vol: float | None) -> tuple[str, str]:
    if vol is None:
        return "Unavailable", "Insufficient data to compute historical volatility."
    if vol < 0.20:
        return "Low", "Price swings have been relatively calm compared with typical equity volatility."
    if vol < 0.30:
        return "Moderate", "Price fluctuations sit within a typical historical equity range."
    if vol < 0.45:
        return "Elevated", "Price swings are wider than average, indicating heightened historical dispersion."
    return "High", "Large daily price swings reflect pronounced historical volatility."


def _classify_trend(score: float, bullish_count: int, bearish_count: int) -> str:
    total_dir = bullish_count + bearish_count
    if total_dir == 0:
        return "Mixed signals"
    bull_share = bullish_count / total_dir
    bear_share = bearish_count / total_dir
    if score > 0.25 and bull_share >= 0.65:
        return "Upward trend"
    if score < -0.25 and bear_share >= 0.65:
        return "Downward trend"
    return "Mixed signals"


def analyze_technical(
    prices: PriceData,
    days: int,
    market: str = "",
    ticker: str = "",
    period_label: str | None = None,
) -> TechnicalAnalysis:
    """Run full technical indicator, trend, volatility, and condition analysis."""
    df = prices.frame
    close = df["close"]
    if len(close) < MIN_REQUIRED_DAYS:
        raise ValueError(f"Only {len(close)} days of prices; at least {MIN_REQUIRED_DAYS} are needed.")

    ind = compute_indicator_frame(close)
    atr14_series = compute_atr(df, 14)
    ml_probabilities, ml_trajectory = compute_ml_outlook(df, ind=ind)
    latest_ind = ind.iloc[-1]

    last = float(close.iloc[-1])
    sma20 = _clean_float(latest_ind["sma20"], 4)
    sma50 = _clean_float(latest_ind["sma50"], 4)
    sma200 = _clean_float(latest_ind["sma200"], 4)
    ema12 = _clean_float(latest_ind["ema12"], 4)
    ema26 = _clean_float(latest_ind["ema26"], 4)
    ema50 = _clean_float(latest_ind["ema50"], 4)
    rsi14 = _clean_float(latest_ind["rsi"], 2)
    macd_val = _clean_float(latest_ind["macd"], 4)
    macd_signal_val = _clean_float(latest_ind["macd_signal"], 4)
    macd_hist = _clean_float(latest_ind["macd_hist"], 4)
    vol20 = _clean_float(latest_ind["volatility20"], 4)
    atr14 = _clean_float(atr14_series.iloc[-1], 4)

    # Window-level historical trend & volatility
    window_df = df[df.index >= df.index[-1] - pd.Timedelta(days=days)]
    window_close = window_df["close"]
    first_close = float(window_close.iloc[0])
    period_return = last / first_close - 1.0 if first_close > 0 else 0.0
    period_high = float(window_df["high"].max())
    period_low = float(window_df["low"].min())

    year_close = close.iloc[-252:]
    hi_52w, lo_52w = float(year_close.max()), float(year_close.min())
    range_pos = (last - lo_52w) / (hi_52w - lo_52w) if hi_52w > lo_52w else 0.5

    # Log-linear regression slope (annualised %) over the analysis window
    window_rets = _daily_returns(window_close).dropna()
    period_vol = (
        float(window_rets.std() * math.sqrt(TRADING_DAYS_PER_YEAR))
        if len(window_rets) >= 5
        else None
    )
    vol60_series = compute_historical_volatility(close, 60)
    vol60 = _clean_float(vol60_series.iloc[-1], 4)
    vol_regime, vol_desc = _volatility_regime(period_vol if period_vol is not None else vol20)

    positive_days_pct = float((window_rets > 0).mean()) if len(window_rets) > 0 else None
    if len(window_close) >= 5 and (window_close > 0).all():
        x = np.arange(len(window_close), dtype=float)
        slope_daily = float(np.polyfit(x, np.log(window_close.to_numpy(dtype=float)), 1)[0])
        annualised_trend_slope = math.expm1(slope_daily * TRADING_DAYS_PER_YEAR)
    else:
        annualised_trend_slope = None

    # ---- Score & Predefined Technical Conditions ----
    score = 0.0
    points: list[str] = []
    conditions: list[TechnicalCondition] = []
    bullish_signals: list[str] = []
    bearish_signals: list[str] = []

    # 1. Price vs SMA 20
    if sma20 is not None:
        above20 = last > sma20
        (bullish_signals if above20 else bearish_signals).append("Price vs SMA(20)")
        conditions.append(
            TechnicalCondition(
                id="price_vs_sma20",
                name="Short-Term Price vs. SMA (20)",
                indicator="SMA 20",
                status="bullish" if above20 else "bearish",
                signal="Above SMA 20" if above20 else "Below SMA 20",
                summary=(
                    f"Latest close ({last:,.2f}) is {'above' if above20 else 'below'} "
                    f"the 20-day SMA ({sma20:,.2f}), reflecting {'short-term upward' if above20 else 'short-term downward'} bias."
                ),
                value_text=f"{((last / sma20) - 1) * 100:+.1f}% vs SMA20",
            )
        )

    # 2. Price vs SMA 50 (contributes +-0.25 to score, matching original rule)
    if sma50 is not None:
        above50 = last > sma50
        score += 0.25 if above50 else -0.25
        (bullish_signals if above50 else bearish_signals).append("Price vs SMA(50)")
        points.append(
            f"Price {last:,.2f} is {'above' if above50 else 'below'} its 50-day average ({sma50:,.2f}): "
            f"{'short-term uptrend' if above50 else 'short-term downtrend'}."
        )
        conditions.append(
            TechnicalCondition(
                id="price_vs_sma50",
                name="Medium-Term Price vs. SMA (50)",
                indicator="SMA 50",
                status="bullish" if above50 else "bearish",
                signal="Above SMA 50" if above50 else "Below SMA 50",
                summary=(
                    f"Closing price ({last:,.2f}) trades {'above' if above50 else 'below'} "
                    f"its 50-day SMA ({sma50:,.2f})."
                ),
                value_text=f"{((last / sma50) - 1) * 100:+.1f}% vs SMA50",
            )
        )

    # 3. SMA 50 vs SMA 200 (Golden Cross / Death Cross; contributes +-0.25 to score)
    if sma50 is not None and sma200 is not None:
        golden = sma50 > sma200
        recent_sma_cross = _recent_crossover(ind["sma50"], ind["sma200"], lookback=10)
        score += 0.25 if golden else -0.25
        (bullish_signals if golden else bearish_signals).append("SMA(50) vs SMA(200)")
        points.append(
            f"50-day average is {'above' if golden else 'below'} the 200-day ({sma200:,.2f}): "
            f"{'long-term uptrend' if golden else 'long-term downtrend'}."
        )
        if recent_sma_cross == "bullish":
            sig_label = "Golden Cross (Recent)"
        elif recent_sma_cross == "bearish":
            sig_label = "Death Cross (Recent)"
        else:
            sig_label = "Golden Cross Alignment" if golden else "Death Cross Alignment"
        conditions.append(
            TechnicalCondition(
                id="sma_50_200_cross",
                name="Long-Term Moving Average Cross (50/200)",
                indicator="SMA 50 / SMA 200",
                status="bullish" if golden else "bearish",
                signal=sig_label,
                summary=(
                    f"SMA 50 ({sma50:,.2f}) is {'above' if golden else 'below'} SMA 200 ({sma200:,.2f})"
                    + (" with a crossover within the last 10 trading sessions." if recent_sma_cross else ".")
                ),
                value_text=f"Spread {((sma50 / sma200) - 1) * 100:+.1f}%",
            )
        )

    # 4. EMA 12 vs EMA 26 alignment & recent crossover
    if ema12 is not None and ema26 is not None:
        ema_bull = ema12 > ema26
        recent_ema_cross = _recent_crossover(ind["ema12"], ind["ema26"], lookback=5)
        (bullish_signals if ema_bull else bearish_signals).append("EMA(12) vs EMA(26)")
        if recent_ema_cross == "bullish":
            ema_signal = "Bullish EMA Crossover"
        elif recent_ema_cross == "bearish":
            ema_signal = "Bearish EMA Crossover"
        else:
            ema_signal = "Bullish EMA Alignment" if ema_bull else "Bearish EMA Alignment"
        points.append(
            f"EMA(12) ({ema12:,.2f}) is {'above' if ema_bull else 'below'} EMA(26) ({ema26:,.2f}): "
            f"{ema_signal.lower()}."
        )
        conditions.append(
            TechnicalCondition(
                id="ema_12_26_cross",
                name="EMA Trend Alignment (12/26)",
                indicator="EMA 12 / EMA 26",
                status="bullish" if ema_bull else "bearish",
                signal=ema_signal,
                summary=(
                    f"Fast EMA 12 ({ema12:,.2f}) is {'above' if ema_bull else 'below'} slow EMA 26 ({ema26:,.2f})"
                    + (" after crossing within the past 5 sessions." if recent_ema_cross else ".")
                ),
                value_text=f"EMA12 {ema12:,.2f} / EMA26 {ema26:,.2f}",
            )
        )

    # 5. Price vs EMA 50
    if ema50 is not None:
        above_ema50 = last > ema50
        conditions.append(
            TechnicalCondition(
                id="price_vs_ema50",
                name="Price vs. EMA (50)",
                indicator="EMA 50",
                status="bullish" if above_ema50 else "bearish",
                signal="Above EMA 50" if above_ema50 else "Below EMA 50",
                summary=(
                    f"Price ({last:,.2f}) sits {'above' if above_ema50 else 'below'} the 50-day EMA ({ema50:,.2f}), "
                    "which weights recent sessions more heavily than the SMA."
                ),
                value_text=f"{((last / ema50) - 1) * 100:+.1f}% vs EMA50",
            )
        )

    # 6. MACD (12, 26, 9) histogram & signal crossover (contributes +-0.20 to score)
    if macd_val is not None and macd_signal_val is not None and macd_hist is not None:
        macd_pos = macd_hist > 0
        recent_macd_cross = _recent_crossover(ind["macd"], ind["macd_signal"], lookback=5)
        score += 0.2 if macd_pos else -0.2
        (bullish_signals if macd_pos else bearish_signals).append("MACD")
        points.append(
            f"MACD ({macd_val:+.2f}) vs signal ({macd_signal_val:+.2f}), histogram {macd_hist:+.2f}: "
            f"momentum is {'building' if macd_pos else 'fading'}."
        )
        if recent_macd_cross == "bullish":
            macd_sig_label = "Bullish MACD Crossover"
        elif recent_macd_cross == "bearish":
            macd_sig_label = "Bearish MACD Crossover"
        else:
            macd_sig_label = "MACD Above Signal" if macd_pos else "MACD Below Signal"
        conditions.append(
            TechnicalCondition(
                id="macd_momentum",
                name="MACD Momentum & Signal Cross",
                indicator="MACD (12, 26, 9)",
                status="bullish" if macd_pos else "bearish",
                signal=macd_sig_label,
                summary=(
                    f"MACD line ({macd_val:+.2f}) is {'above' if macd_pos else 'below'} its 9-day signal ({macd_signal_val:+.2f}) "
                    f"with histogram at {macd_hist:+.2f}."
                ),
                value_text=f"Hist {macd_hist:+.2f}",
            )
        )

    # 7. RSI (14) overbought / oversold / neutral (contributes -0.15 / +0.15 / 0)
    if rsi14 is not None:
        if rsi14 > 70:
            score -= 0.15
            rsi_status, rsi_signal = "bearish", "Overbought (RSI > 70)"
            rsi_text = f"RSI is {rsi14:.0f} (above 70): overbought, so a pullback is more likely."
        elif rsi14 < 30:
            score += 0.15
            rsi_status, rsi_signal = "bullish", "Oversold (RSI < 30)"
            rsi_text = f"RSI is {rsi14:.0f} (below 30): oversold, so a rebound is more likely."
        else:
            rsi_status = "neutral"
            bias = "bullish momentum tilt" if rsi14 >= 55 else "bearish momentum tilt" if rsi14 <= 45 else "balanced momentum"
            rsi_signal = f"Neutral ({bias})"
            rsi_text = f"RSI is {rsi14:.0f}: neither overbought nor oversold ({bias})."
        points.append(rsi_text)
        conditions.append(
            TechnicalCondition(
                id="rsi_14_state",
                name="RSI (14) Overbought / Oversold",
                indicator="RSI (14)",
                status=rsi_status,
                signal=rsi_signal,
                summary=rsi_text,
                value_text=f"RSI {rsi14:.1f}",
            )
        )

    # 8. Period return & 52-week range position (+-0.15 to score)
    score += 0.15 if period_return > 0 else -0.15
    (bullish_signals if period_return > 0 else bearish_signals).append("Window Return")
    points.append(f"Return over the analysis window: {period_return * 100:+.1f}%.")
    points.append(
        f"Trading at {range_pos * 100:.0f}% of its 52-week range ({lo_52w:,.2f} to {hi_52w:,.2f})."
    )
    if range_pos >= 0.85:
        range_status, range_signal = "bullish", "Near 52-Week High"
    elif range_pos <= 0.15:
        range_status, range_signal = "bearish", "Near 52-Week Low"
    else:
        range_status, range_signal = "neutral", "Mid-Range Consolidation"
    conditions.append(
        TechnicalCondition(
            id="range_52w_position",
            name="52-Week Price Range Position",
            indicator="52W Range",
            status=range_status,
            signal=range_signal,
            summary=(
                f"Trading at {range_pos * 100:.0f}% of the 52-week range ({lo_52w:,.2f} – {hi_52w:,.2f}) "
                f"with a {period_return * 100:+.1f}% window return."
            ),
            value_text=f"{range_pos * 100:.0f}% of 52W",
        )
    )

    # 9. Historical volatility condition
    vol_display = period_vol if period_vol is not None else vol20
    vol_shift_note = ""
    if period_vol is not None and vol20 is not None and period_vol > 0:
        ratio = vol20 / period_vol
        if ratio >= 1.25:
            vol_shift_note = " Recent 20-day volatility is expanding above the window average."
        elif ratio <= 0.75:
            vol_shift_note = " Recent 20-day volatility is moderating below the window average."
    if vol_display is not None:
        points.append(
            f"Historical volatility: {vol_display * 100:.1f}% annualised ({vol_regime.lower()} regime"
            + (f"; 20-day rolling {vol20 * 100:.1f}%" if vol20 is not None else "")
            + ")."
        )
    conditions.append(
        TechnicalCondition(
            id="historical_volatility",
            name="Historical Volatility Regime",
            indicator="Volatility (Annualised)",
            status="info",
            signal=f"{vol_regime} Volatility",
            summary=vol_desc + vol_shift_note,
            value_text=f"{vol_display * 100:.1f}% ann." if vol_display is not None else "—",
        )
    )

    # ---- Synthesise overall trend signal & narrative ----
    score = max(-1.0, min(1.0, score))
    stance_label = "Bullish" if score > 0.25 else "Bearish" if score < -0.25 else "Neutral"
    trend_signal = _classify_trend(score, len(bullish_signals), len(bearish_signals))

    bull_str = ", ".join(bullish_signals) if bullish_signals else "none"
    bear_str = ", ".join(bearish_signals) if bearish_signals else "none"
    vol_clause = (
        f" Annualised historical volatility over the window is {vol_display * 100:.1f}% ({vol_regime.lower()})."
        if vol_display is not None
        else ""
    )
    if trend_signal == "Upward trend":
        explanation = (
            f"Selected indicators point to an upward trend across the historical window ({period_return * 100:+.1f}%): "
            f"bullish alignment appears in {bull_str}"
            + (f", while {bear_str} lag." if bearish_signals else ".")
            + (f" RSI (14) sits at {rsi14:.1f}." if rsi14 is not None else "")
            + vol_clause
        )
    elif trend_signal == "Downward trend":
        explanation = (
            f"Selected indicators point to a downward trend across the historical window ({period_return * 100:+.1f}%): "
            f"bearish readings appear in {bear_str}"
            + (f", with only {bull_str} showing support." if bullish_signals else ".")
            + (f" RSI (14) sits at {rsi14:.1f}." if rsi14 is not None else "")
            + vol_clause
        )
    else:
        explanation = (
            f"Selected indicators show mixed signals over the historical window ({period_return * 100:+.1f}%): "
            f"bullish readings ({bull_str}) are offset by bearish readings ({bear_str})."
            + (f" RSI (14) is {rsi14:.1f}." if rsi14 is not None else "")
            + vol_clause
        )

    points.insert(0, f"Technical trend signal: {trend_signal}. {explanation}")
    points.append(TECHNICAL_DISCLAIMER)

    warnings: list[str] = []
    age = (pd.Timestamp.today().normalize() - prices.last_date).days
    if age > 10:
        warnings.append(
            f"Price data ends {prices.last_date:%Y-%m-%d} ({age} days ago), so this reflects that date, not today."
        )

    return TechnicalAnalysis(
        market=market,
        ticker=ticker,
        symbol=prices.symbol,
        period=period_label or f"{days} days",
        as_of=prices.last_date.strftime("%Y-%m-%d"),
        trend_signal=trend_signal,
        score=score,
        stance=stance_label,
        explanation=explanation,
        disclaimer=TECHNICAL_DISCLAIMER,
        indicators={
            "last_close": _clean_float(last, 4),
            "sma20": sma20,
            "sma50": sma50,
            "sma200": sma200,
            "ema12": ema12,
            "ema26": ema26,
            "ema50": ema50,
            "rsi14": rsi14,
            "macd": macd_val,
            "macd_signal": macd_signal_val,
            "macd_hist": macd_hist,
            "atr14": atr14,
        },
        trend_metrics={
            "start_date": window_df.index[0].strftime("%Y-%m-%d"),
            "end_date": window_df.index[-1].strftime("%Y-%m-%d"),
            "first_close": _clean_float(first_close, 4),
            "last_close": _clean_float(last, 4),
            "period_return": _clean_float(period_return, 6),
            "period_high": _clean_float(period_high, 4),
            "period_low": _clean_float(period_low, 4),
            "high_52w": _clean_float(hi_52w, 4),
            "low_52w": _clean_float(lo_52w, 4),
            "range_position": _clean_float(range_pos, 4),
            "annualised_trend_slope": _clean_float(annualised_trend_slope, 4),
            "positive_days_share": _clean_float(positive_days_pct, 4),
            "trading_sessions": int(len(window_df)),
        },
        volatility={
            "period_annual_volatility": _clean_float(period_vol, 4),
            "rolling_20d_volatility": vol20,
            "rolling_60d_volatility": vol60,
            "regime": vol_regime,
            "description": vol_desc + vol_shift_note,
        },
        ml_probabilities=ml_probabilities,
        ml_trajectory=ml_trajectory,
        conditions=conditions,
        summary_points=points,
        warnings=warnings,
    )


def build_chart_rows(prices: PriceData, days: int) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    """Build windowed OHLCV + indicator chart rows warmed up on full price history."""
    df = prices.frame
    ind = compute_indicator_frame(df["close"])
    window = df.index >= df.index[-1] - pd.Timedelta(days=days)
    w_df, w_ind = df[window], ind[window]

    rows: list[dict[str, Any]] = []
    for d in w_df.index:
        r, i = w_df.loc[d], w_ind.loc[d]
        vol = r["volume"]
        rows.append(
            {
                "date": d.strftime("%Y-%m-%d"),
                "open": _clean_float(r["open"]),
                "high": _clean_float(r["high"]),
                "low": _clean_float(r["low"]),
                "close": _clean_float(r["close"]),
                "volume": None if pd.isna(vol) else int(vol),
                **{k: _clean_float(i[k]) for k in w_ind.columns},
            }
        )
    return rows, w_df
