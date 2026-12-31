"""Technical indicators (Module 4).

Pure pandas functions. Every value at row t uses only data up to row t,
so nothing here can "see the future".
"""
import pandas as pd


def sma(close: pd.Series, window: int) -> pd.Series:
    """Simple Moving Average: the mean of the last `window` closes.
    The first window-1 rows are NaN because there is not enough history yet."""
    if window < 1:
        raise ValueError("window must be at least 1")
    return close.rolling(window=window, min_periods=window).mean()


def ema(close: pd.Series, window: int) -> pd.Series:
    """Exponential Moving Average.

    EMA_t = alpha * close_t + (1 - alpha) * EMA_(t-1),  alpha = 2 / (window + 1)
    The first EMA value (at row window-1) is the SMA of the first `window`
    closes, which is the standard textbook / TA-Lib seed. Earlier rows are NaN.
    """
    if window < 1:
        raise ValueError("window must be at least 1")
    values = close.astype(float).to_numpy()
    out = [float("nan")] * len(values)
    if len(values) < window:
        return pd.Series(out, index=close.index)

    alpha = 2.0 / (window + 1.0)
    prev = sum(values[:window]) / window
    out[window - 1] = prev
    for i in range(window, len(values)):
        prev = alpha * values[i] + (1.0 - alpha) * prev
        out[i] = prev
    return pd.Series(out, index=close.index)


def add_moving_averages(df: pd.DataFrame, sma_windows=(20, 50, 200), ema_windows=(12, 20, 26, 50)) -> pd.DataFrame:
    """Return a copy of df (needs a 'close' column) with sma_N and ema_N columns."""
    out = df.copy()
    for w in sma_windows:
        out[f"sma_{w}"] = sma(out["close"], w)
    for w in ema_windows:
        out[f"ema_{w}"] = ema(out["close"], w)
    return out


def rsi(close: pd.Series, window: int = 14) -> pd.Series:
    """Relative Strength Index (Wilder).

    change_t  = close_t - close_(t-1)
    gain / loss = the positive part / the size of the negative part of the change
    The first average gain and average loss are plain means of the first
    `window` changes; after that Wilder smoothing is used:
        avg_t = (avg_(t-1) * (window - 1) + today's value) / window
    RS  = average gain / average loss
    RSI = 100 - 100 / (1 + RS)          (always between 0 and 100)
    The first RSI value appears at row `window` (row 0 has no change).
    """
    if window < 1:
        raise ValueError("window must be at least 1")
    values = close.astype(float).to_numpy()
    out = [float("nan")] * len(values)
    if len(values) <= window:
        return pd.Series(out, index=close.index)

    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(c, 0.0) for c in changes]
    losses = [max(-c, 0.0) for c in changes]

    avg_gain = sum(gains[:window]) / window
    avg_loss = sum(losses[:window]) / window

    def to_rsi(g, l):
        if l == 0:
            return 100.0 if g > 0 else 50.0  # no losses at all (or no movement at all)
        return 100.0 - 100.0 / (1.0 + g / l)

    out[window] = to_rsi(avg_gain, avg_loss)
    for i in range(window, len(changes)):
        avg_gain = (avg_gain * (window - 1) + gains[i]) / window
        avg_loss = (avg_loss * (window - 1) + losses[i]) / window
        out[i + 1] = to_rsi(avg_gain, avg_loss)
    return pd.Series(out, index=close.index)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """MACD = EMA(fast) - EMA(slow); signal line = EMA(signal) of the MACD line;
    histogram = MACD - signal. Returns columns macd, macd_signal, macd_hist."""
    if fast >= slow:
        raise ValueError("fast window must be smaller than slow window")
    line = ema(close, fast) - ema(close, slow)
    valid = line.dropna()
    sig = ema(valid, signal).reindex(line.index)  # signal starts only once the MACD line exists
    return pd.DataFrame({"macd": line, "macd_signal": sig, "macd_hist": line - sig}, index=close.index)


def add_momentum(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df (needs 'close') with rsi_14, macd, macd_signal, macd_hist columns."""
    out = df.copy()
    out["rsi_14"] = rsi(out["close"], 14)
    return out.join(macd(out["close"]))


def historical_volatility(close: pd.Series, window: int = 20, trading_days: int = 252) -> pd.Series:
    """Historical (realised) volatility, annualised, in percent.

    daily log return r_t = ln(close_t / close_(t-1))
    volatility_t = standard deviation of the last `window` returns * sqrt(trading_days) * 100
    Uses the sample standard deviation (ddof=1). The first value appears at row `window`.
    """
    if window < 2:
        raise ValueError("window must be at least 2")
    import numpy as np

    returns = np.log(close.astype(float) / close.astype(float).shift(1))
    return returns.rolling(window=window, min_periods=window).std(ddof=1) * (trading_days ** 0.5) * 100
