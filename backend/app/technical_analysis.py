import math

from .market_data import (
    ALLOWED_INTERVALS,
    ALLOWED_MARKETS,
    ALLOWED_PERIODS,
    YFinanceError,
    fetch_market_data,
    normalize_ticker,
)
from .schemas import (
    MarketDataResponse,
    TechnicalAnalysisRequest,
    TechnicalAnalysisResponse,
    TechnicalIndicatorPoint,
    TechnicalIndicatorSummary,
    TechnicalRule,
    TechnicalSignal,
)

TRADING_DAYS_PER_YEAR = 252
VOLATILITY_WINDOW = 20
RSI_PERIOD = 14
SMA_PERIODS = (20, 50, 200)


def _sma(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    window_sum = 0.0
    for index, value in enumerate(values):
        window_sum += value
        if index >= period:
            window_sum -= values[index - period]
        if index >= period - 1:
            result[index] = window_sum / period
    return result


def _ema(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result

    current = math.fsum(values[:period]) / period
    result[period - 1] = current
    multiplier = 2 / (period + 1)
    for index in range(period, len(values)):
        current = (values[index] - current) * multiplier + current
        result[index] = current
    return result


def _rsi(values: list[float], period: int = RSI_PERIOD) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return result

    changes = [values[index] - values[index - 1] for index in range(1, len(values))]
    average_gain = math.fsum(max(change, 0.0) for change in changes[:period]) / period
    average_loss = math.fsum(max(-change, 0.0) for change in changes[:period]) / period

    def rsi_value(gain: float, loss: float) -> float:
        if loss == 0:
            return 50.0 if gain == 0 else 100.0
        relative_strength = gain / loss
        return 100 - 100 / (1 + relative_strength)

    result[period] = rsi_value(average_gain, average_loss)
    for index in range(period + 1, len(values)):
        change = changes[index - 1]
        average_gain = (average_gain * (period - 1) + max(change, 0.0)) / period
        average_loss = (average_loss * (period - 1) + max(-change, 0.0)) / period
        result[index] = rsi_value(average_gain, average_loss)
    return result


def _macd(
    ema_12: list[float | None],
    ema_26: list[float | None],
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    macd: list[float | None] = [
        short - long if short is not None and long is not None else None
        for short, long in zip(ema_12, ema_26)
    ]
    first_valid = next((index for index, value in enumerate(macd) if value is not None), None)
    signal: list[float | None] = [None] * len(macd)
    if first_valid is not None:
        compact_values = [value for value in macd[first_valid:] if value is not None]
        compact_signal = _ema(compact_values, 9)
        signal[first_valid:] = compact_signal
    histogram = [
        value - signal_value if value is not None and signal_value is not None else None
        for value, signal_value in zip(macd, signal)
    ]
    return macd, signal, histogram


def _historical_volatility(
    values: list[float],
    window: int = VOLATILITY_WINDOW,
    periods_per_year: int = TRADING_DAYS_PER_YEAR,
) -> list[float | None]:
    returns: list[float | None] = [None]
    for previous, current in zip(values, values[1:]):
        returns.append((current / previous - 1) if previous > 0 else None)

    result: list[float | None] = [None] * len(values)
    for index in range(window, len(values)):
        return_window = returns[index - window + 1 : index + 1]
        if any(value is None for value in return_window):
            continue
        valid_returns = [value for value in return_window if value is not None]
        mean = math.fsum(valid_returns) / window
        variance = math.fsum((value - mean) ** 2 for value in valid_returns) / (window - 1)
        result[index] = math.sqrt(variance * periods_per_year) * 100
    return result


def _bollinger(
    values: list[float],
    period: int = 20,
    deviations: float = 2.0,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    middle = _sma(values, period)
    upper: list[float | None] = [None] * len(values)
    lower: list[float | None] = [None] * len(values)
    for index in range(period - 1, len(values)):
        window = values[index - period + 1 : index + 1]
        mean = middle[index]
        if mean is None:
            continue
        variance = math.fsum((value - mean) ** 2 for value in window) / period
        deviation = math.sqrt(variance) * deviations
        upper[index] = mean + deviation
        lower[index] = mean - deviation
    return upper, middle, lower


def _atr(
    highs: list[float | None],
    lows: list[float | None],
    closes: list[float],
    period: int = 14,
) -> list[float | None]:
    result: list[float | None] = [None] * len(closes)
    true_ranges: list[float] = []
    for index, (high, low) in enumerate(zip(highs, lows)):
        if high is None or low is None:
            return result
        previous_close = closes[index - 1] if index else None
        true_ranges.append(
            max(
                high - low,
                abs(high - previous_close) if previous_close is not None else 0.0,
                abs(low - previous_close) if previous_close is not None else 0.0,
            )
        )
    if len(true_ranges) < period:
        return result

    current = math.fsum(true_ranges[:period]) / period
    result[period - 1] = current
    for index in range(period, len(true_ranges)):
        current = (current * (period - 1) + true_ranges[index]) / period
        result[index] = current
    return result


def _volume_sma(volumes: list[int | None], period: int = 20) -> list[float | None]:
    result: list[float | None] = [None] * len(volumes)
    for index in range(period - 1, len(volumes)):
        window = volumes[index - period + 1 : index + 1]
        if all(value is not None for value in window):
            result[index] = math.fsum(value for value in window if value is not None) / period
    return result


def _periods_per_year(interval: str) -> int:
    if interval == "1wk":
        return 52
    if interval in {"1mo", "3mo"}:
        return 12 if interval == "1mo" else 4
    if interval in {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h"}:
        minutes = 60 if interval == "1h" else int(interval[:-1])
        return max(1, round(252 * 390 / minutes))
    if interval == "5d":
        return 50
    return TRADING_DAYS_PER_YEAR


def _latest_cross(
    first: list[float | None],
    second: list[float | None],
) -> tuple[str, int] | None:
    latest: tuple[str, int] | None = None
    for index in range(1, min(len(first), len(second))):
        previous_first, previous_second = first[index - 1], second[index - 1]
        current_first, current_second = first[index], second[index]
        if None in (previous_first, previous_second, current_first, current_second):
            continue
        if previous_first <= previous_second and current_first > current_second:
            latest = ("bullish", index)
        elif previous_first >= previous_second and current_first < current_second:
            latest = ("bearish", index)
    return latest


def _directional_signals(
    close: float,
    sma_20: float | None,
    sma_50: float | None,
    ema_12: float | None,
    ema_26: float | None,
    rsi_14: float | None,
    macd: float | None,
    macd_signal: float | None,
) -> list[TechnicalSignal]:
    signals: list[TechnicalSignal] = []
    comparisons = (
        ("price_above_sma50", "Price vs SMA 50", close, sma_50),
        ("sma20_above_sma50", "SMA 20 vs SMA 50", sma_20, sma_50),
        ("ema12_above_ema26", "EMA 12 vs EMA 26", ema_12, ema_26),
        ("macd_above_signal", "MACD vs signal line", macd, macd_signal),
        ("rsi_above_50", "RSI vs 50", rsi_14, 50.0),
    )
    for rule_id, name, first, second in comparisons:
        if first is None or second is None:
            continue
        direction = "bullish" if first > second else "bearish" if first < second else "neutral"
        signals.append(
            TechnicalSignal(
                rule_id=rule_id,
                name=name,
                direction=direction,
                detail=f"{first:.2f} is {'above' if first > second else 'below' if first < second else 'at'} {second:.2f}.",
                weight=1.0,
            )
        )
    return signals


def build_technical_analysis(market_data: MarketDataResponse) -> TechnicalAnalysisResponse:
    prices = market_data.prices
    if not prices:
        raise YFinanceError(f"Yahoo Finance returned no historical price data for {market_data.ticker}.")

    closes = [bar.close for bar in prices]
    if any(close <= 0 for close in closes):
        raise YFinanceError(
            f"Yahoo Finance returned nonpositive closing prices for {market_data.ticker}; "
            "technical indicators cannot be calculated."
        )
    sma_values = {period: _sma(closes, period) for period in SMA_PERIODS}
    ema_12_values = _ema(closes, 12)
    ema_26_values = _ema(closes, 26)
    rsi_values = _rsi(closes)
    macd_values, macd_signal_values, macd_histogram_values = _macd(ema_12_values, ema_26_values)
    annualization_periods = _periods_per_year(market_data.interval)
    volatility_values = _historical_volatility(closes, periods_per_year=annualization_periods)
    volatility_1y_values = (
        _historical_volatility(closes, window=252, periods_per_year=TRADING_DAYS_PER_YEAR)
        if market_data.interval == "1d"
        else [None] * len(closes)
    )
    bollinger_upper, bollinger_middle, bollinger_lower = _bollinger(closes)
    highs = [bar.high for bar in prices]
    lows = [bar.low for bar in prices]
    atr_values = _atr(highs, lows, closes)
    volume_sma_values = _volume_sma([bar.volume for bar in prices])

    series = [
        TechnicalIndicatorPoint(
            date=bar.date,
            timestamp=bar.timestamp,
            close=bar.close,
            open=bar.open,
            high=bar.high,
            low=bar.low,
            volume=bar.volume,
            sma_20=sma_values[20][index],
            sma_50=sma_values[50][index],
            sma_200=sma_values[200][index],
            ema_12=ema_12_values[index],
            ema_26=ema_26_values[index],
            rsi_14=rsi_values[index],
            macd=macd_values[index],
            macd_signal=macd_signal_values[index],
            macd_histogram=macd_histogram_values[index],
            volatility_20d_percent=volatility_values[index],
            volatility_1y_percent=volatility_1y_values[index],
            bollinger_upper=bollinger_upper[index],
            bollinger_middle=bollinger_middle[index],
            bollinger_lower=bollinger_lower[index],
            bollinger_percent_b=(
                (bar.close - bollinger_lower[index])
                / (bollinger_upper[index] - bollinger_lower[index])
                if bollinger_upper[index] is not None
                and bollinger_lower[index] is not None
                and bollinger_upper[index] != bollinger_lower[index]
                else None
            ),
            bollinger_bandwidth_percent=(
                (bollinger_upper[index] - bollinger_lower[index]) / bollinger_middle[index] * 100
                if bollinger_upper[index] is not None
                and bollinger_lower[index] is not None
                and bollinger_middle[index] not in (None, 0)
                else None
            ),
            atr_14=atr_values[index],
            volume_sma_20=volume_sma_values[index],
        )
        for index, bar in enumerate(prices)
    ]
    latest = series[-1]
    signals = _directional_signals(
        close=latest.close,
        sma_20=latest.sma_20,
        sma_50=latest.sma_50,
        ema_12=latest.ema_12,
        ema_26=latest.ema_26,
        rsi_14=latest.rsi_14,
        macd=latest.macd,
        macd_signal=latest.macd_signal,
    )
    bullish_count = sum(signal.direction == "bullish" for signal in signals)
    bearish_count = sum(signal.direction == "bearish" for signal in signals)
    score = sum(
        signal.weight * (1 if signal.direction == "bullish" else -1 if signal.direction == "bearish" else 0)
        for signal in signals
        if signal.weight is not None
    )
    confidence_percent = (
        round(
            max(bullish_count, bearish_count) / len(signals) * min(1.0, len(signals) / 5) * 100,
            1,
        )
        if signals
        else None
    )
    score_breakdown = [
        TechnicalRule(
            rule_id=signal.rule_id or signal.name,
            name=signal.name,
            triggered=True,
            direction=signal.direction,
            evidence=signal.detail,
            weight=signal.weight or 1.0,
        )
        for signal in signals
    ]
    trend = (
        "upward"
        if bullish_count > bearish_count
        else "downward"
        if bearish_count > bullish_count
        else "mixed"
    )
    summary = (
        f"Selected indicators show a {trend} trend "
        f"({bullish_count} bullish and {bearish_count} bearish signals)."
        if signals
        else "There is not enough history for a directional assessment from the selected indicators."
    )

    conditions: list[str] = []
    for label, value in (("SMA 50", latest.sma_50), ("SMA 200", latest.sma_200)):
        if value is not None:
            conditions.append(
                f"Price is {'above' if latest.close > value else 'below' if latest.close < value else 'at'} {label}."
            )
    if latest.rsi_14 is not None:
        if latest.rsi_14 >= 70:
            conditions.append(f"RSI is overbought at {latest.rsi_14:.1f} (70 or higher).")
        elif latest.rsi_14 <= 30:
            conditions.append(f"RSI is oversold at {latest.rsi_14:.1f} (30 or lower).")
        else:
            conditions.append(f"RSI is between 30 and 70 at {latest.rsi_14:.1f}.")
    if latest.macd is not None and latest.macd_signal is not None:
        conditions.append(
            f"MACD is {'above' if latest.macd > latest.macd_signal else 'below' if latest.macd < latest.macd_signal else 'at'} its signal line."
        )
    for label, first, second in (
        ("SMA 50 / SMA 200", sma_values[50], sma_values[200]),
        ("SMA 20 / SMA 50", sma_values[20], sma_values[50]),
        ("MACD / signal line", macd_values, macd_signal_values),
    ):
        cross = _latest_cross(first, second)
        if cross:
            direction, index = cross
            conditions.append(
                f"{label} most recently had a {direction} crossover on {prices[index].date.isoformat()}."
            )
    if not conditions:
        conditions.append("No predefined conditions could be evaluated with the available price history.")

    data_gaps = [
        f"SMA {period} requires {period} closing prices; only {len(closes)} were available."
        for period in SMA_PERIODS
        if len(closes) < period
    ]
    for period in (12, 26):
        if len(closes) < period:
            data_gaps.append(f"EMA {period} requires {period} closing prices; only {len(closes)} were available.")
    if len(closes) <= RSI_PERIOD:
        data_gaps.append(f"RSI {RSI_PERIOD} requires at least {RSI_PERIOD + 1} closing prices.")
    if len(closes) < 34:
        data_gaps.append("MACD signal line requires at least 34 closing prices.")
    if len(closes) <= VOLATILITY_WINDOW:
        data_gaps.append(f"Historical volatility requires at least {VOLATILITY_WINDOW + 1} closing prices.")
    if len(closes) < 20:
        data_gaps.append("Bollinger Bands and 20-period average volume require at least 20 candles.")
    if len(closes) < 14:
        data_gaps.append("ATR 14 requires at least 14 OHLC candles.")
    if market_data.interval == "1d" and len(closes) < 253:
        data_gaps.append("One-year annualized volatility requires at least 253 daily closing prices.")
    if market_data.interval != "1d":
        data_gaps.append("One-year volatility is unavailable for non-daily intervals.")
    if latest.atr_14 is None:
        data_gaps.append("ATR 14 is unavailable because fewer than 14 valid OHLC candles were available.")
    if latest.volume_sma_20 is None:
        data_gaps.append("20-period average volume is unavailable because 20 candles with volume were not available.")

    return TechnicalAnalysisResponse(
        ticker=market_data.ticker,
        market=market_data.market,
        company_name=market_data.company_name,
        currency=market_data.currency,
        period=market_data.period,
        interval=market_data.interval,
        trend=trend,
        confidence_percent=confidence_percent,
        score=score if signals else None,
        summary=(
            f"{summary} Weighted score: {score:.1f}; rule agreement confidence: "
            f"{confidence_percent:.1f}% (not a prediction)."
            if confidence_percent is not None
            else summary
        ),
        indicators=TechnicalIndicatorSummary(
            close=latest.close,
            open=latest.open,
            high=latest.high,
            low=latest.low,
            volume=latest.volume,
            sma_20=latest.sma_20,
            sma_50=latest.sma_50,
            sma_200=latest.sma_200,
            ema_12=latest.ema_12,
            ema_26=latest.ema_26,
            rsi_14=latest.rsi_14,
            macd=latest.macd,
            macd_signal=latest.macd_signal,
            macd_histogram=latest.macd_histogram,
            volatility_20d_percent=latest.volatility_20d_percent,
            volatility_1y_percent=latest.volatility_1y_percent,
            bollinger_upper=latest.bollinger_upper,
            bollinger_middle=latest.bollinger_middle,
            bollinger_lower=latest.bollinger_lower,
            bollinger_percent_b=latest.bollinger_percent_b,
            bollinger_bandwidth_percent=latest.bollinger_bandwidth_percent,
            atr_14=latest.atr_14,
            volume_sma_20=latest.volume_sma_20,
            volume_vs_average_percent=(
                (latest.volume / latest.volume_sma_20 - 1) * 100
                if latest.volume is not None and latest.volume_sma_20 not in (None, 0)
                else None
            ),
        ),
        series=series,
        chart_data=series,
        signals=signals,
        score_breakdown=score_breakdown,
        conditions=conditions,
        data_gaps=data_gaps,
        warnings=market_data.warnings,
        methodology=(
            "SMA uses 20, 50, and 200 sessions; EMA uses 12 and 26 sessions; MACD is EMA 12 minus EMA 26 "
            "with a 9-session EMA signal; RSI uses Wilder smoothing over 14 changes. Bollinger Bands use a "
            "20-candle simple moving average and two population standard deviations; ATR uses Wilder smoothing "
            "over 14 true ranges. Rule weights are 1.0 each; score is the weighted bullish-minus-bearish sum. "
            "Rule-agreement confidence is the majority share of evaluated rules, adjusted for the fraction of "
            "five rules available; it is not predictive confidence. Historical volatility is the sample standard "
            "deviation of close-to-close returns, annualized using the selected candle interval."
        ),
        source=market_data.source,
    )


def run_technical_analysis(request: TechnicalAnalysisRequest) -> TechnicalAnalysisResponse:
    if request.market not in ALLOWED_MARKETS:
        raise ValueError("Market must be US, NSE, or BSE")
    ticker = normalize_ticker(request.ticker, request.market)
    if request.period not in ALLOWED_PERIODS:
        raise ValueError(f"Period must be one of: {', '.join(sorted(ALLOWED_PERIODS))}")
    if request.interval not in ALLOWED_INTERVALS:
        raise ValueError(f"Interval must be one of: {', '.join(sorted(ALLOWED_INTERVALS))}")
    market_data = fetch_market_data(ticker, request.period, request.market, request.interval)
    return build_technical_analysis(market_data)
