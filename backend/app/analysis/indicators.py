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
