from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import re
from typing import Any


def _to_float(val: Any) -> float | None:
    if val is None or val == "" or isinstance(val, bool):
        return None
    try:
        num = float(str(val).replace(",", "").strip())
        return num if math.isfinite(num) else None
    except (ValueError, TypeError):
        return None


def _parse_iso_date(raw: Any) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    trimmed = raw.strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", trimmed)
    if m:
        try:
            datetime.strptime(f"{m.group(1)}-{m.group(2)}-{m.group(3)}", "%Y-%m-%d")
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        except ValueError:
            return None
    try:
        dt = datetime.fromisoformat(trimmed.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def _count_weekdays(start_iso: str, end_iso: str) -> int:
    start = datetime.strptime(start_iso, "%Y-%m-%d").date()
    end = datetime.strptime(end_iso, "%Y-%m-%d").date()
    if end < start:
        return 0
    count = 0
    cur = start
    while cur <= end:
        if cur.weekday() < 5:
            count += 1
        cur += timedelta(days=1)
    return count


def validate_and_normalize_ohlcv(
    raw_rows: list[dict[str, Any]],
    *,
    provider: str,
    provenance: str,
    retrieved_at: str | None = None,
    price_basis: str | None = None,
) -> dict[str, Any]:
    ts = retrieved_at or datetime.now(timezone.utc).isoformat()
    warnings: list[str] = []
    errors: list[str] = []

    if not raw_rows:
        return {
            "bars": [],
            "summary": {
                "isValid": False,
                "totalRows": 0,
                "validRows": 0,
                "duplicateDatesRemoved": 0,
                "invalidRowsDropped": 0,
                "missingSessionsEstimated": 0,
                "warnings": [],
                "errors": ["No OHLCV price rows were returned for the requested period."],
                "dateFrom": "",
                "dateTo": "",
                "priceBasis": price_basis or "unadjusted",
                "provenance": provenance,
                "retrievedAt": ts,
                "provider": provider,
                "isStale": True,
            },
        }

    invalid_dropped = 0
    duplicates_removed = 0
    ohlc_warnings = 0
    by_date: dict[str, dict[str, Any]] = {}

    for row in raw_rows:
        date_str = _parse_iso_date(row.get("date"))
        o = _to_float(row.get("open"))
        h = _to_float(row.get("high"))
        l = _to_float(row.get("low"))
        c = _to_float(row.get("close"))
        adj = _to_float(row.get("adjClose"))
        vol = _to_float(row.get("volume"))

        if not date_str or o is None or h is None or l is None or c is None:
            invalid_dropped += 1
            continue
        if o <= 0 or h <= 0 or l <= 0 or c <= 0:
            invalid_dropped += 1
            continue

        if vol is None or vol < 0:
            invalid_dropped += 1
            continue
        safe_vol = vol

        if h < l:
            invalid_dropped += 1
            continue
        if h < max(o, c) - 1e-6 or l > min(o, c) + 1e-6:
            ohlc_warnings += 1

        if date_str in by_date:
            duplicates_removed += 1

        bar: dict[str, Any] = {
            "date": date_str,
            "open": round(o, 4),
            "high": round(h, 4),
            "low": round(l, 4),
            "close": round(c, 4),
            "volume": round(safe_vol),
        }
        if adj is not None and adj > 0:
            bar["adjClose"] = round(adj, 4)
        by_date[date_str] = bar

    bars = [by_date[k] for k in sorted(by_date.keys())]

    if invalid_dropped > 0:
        warnings.append(f"Dropped {invalid_dropped} row(s) with missing, non-positive, or invalid OHLCV fields.")
    if duplicates_removed > 0:
        warnings.append(f"Deduplicated {duplicates_removed} duplicate trading date(s).")
    if ohlc_warnings > 0:
        warnings.append(f"Detected {ohlc_warnings} session(s) with minor High/Low vs Open/Close spread.")
    if not bars:
        errors.append("All OHLCV rows failed data integrity validation.")

    date_from = bars[0]["date"] if bars else ""
    date_to = bars[-1]["date"] if bars else ""
    expected_weekdays = _count_weekdays(date_from, date_to) if date_from and date_to else 0
    missing_sessions = max(0, expected_weekdays - len(bars))

    is_stale = False
    if date_to and provenance == "provider_fetched":
        last_dt = datetime.strptime(date_to, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        ref_dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        age_days = (ref_dt - last_dt).total_seconds() / 86400.0
        if age_days > 7:
            is_stale = True
            warnings.append(f"Latest trading session ({date_to}) is {int(age_days)} days old.")

    basis = price_basis or ("adjusted" if any("adjClose" in b for b in bars) else "unadjusted")

    return {
        "bars": bars,
        "summary": {
            "isValid": len(bars) >= 2 and len(errors) == 0,
            "totalRows": len(raw_rows),
            "validRows": len(bars),
            "duplicateDatesRemoved": duplicates_removed,
            "invalidRowsDropped": invalid_dropped,
            "missingSessionsEstimated": missing_sessions,
            "warnings": warnings,
            "errors": errors,
            "dateFrom": date_from,
            "dateTo": date_to,
            "priceBasis": basis,
            "provenance": provenance,
            "retrievedAt": ts,
            "provider": provider,
            "isStale": is_stale,
        },
    }


def compute_fundamental_metrics(fin: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    metrics: list[dict[str, Any]] = []
    data_gaps = [
        item.strip() for item in (fin.get("dataGaps") or [])
        if isinstance(item, str) and item.strip()
    ]
    currency = fin.get("currency") or "USD"
    as_of = fin.get("asOfDate")
    version = "fund-v1.1"

    keys = (
        "currentPrice", "eps", "bookValuePerShare", "netIncome",
        "shareholdersEquity", "shareholdersEquityPrior", "totalDebt",
        "revenue", "revenuePrior", "netIncomePrior",
        "operatingMarginPct", "netMarginPct",
    )
    values = {key: _to_float(fin.get(key)) for key in keys}

    def add(
        name: str,
        value: float | None,
        unit: str,
        formula: str,
        *,
        status: str = "computed",
        reason: str | None = None,
        inputs: dict[str, Any] | None = None,
    ) -> None:
        if value is not None and not math.isfinite(value):
            value = None
            status = "unavailable"
            reason = "Calculated result was non-finite and was rejected."
        elif value is None and status == "computed":
            status = "unavailable"

        if status != "computed":
            value = None
            data_gaps.append(f"{name}: {reason or 'Required financial data is unavailable.'}")

        if value is None:
            formatted = "Not Meaningful" if status == "not_meaningful" else "Unavailable"
        elif unit == "%":
            formatted = f"{value:+.2f}%" if "Growth" in name else f"{value:.2f}%"
        else:
            formatted = f"{value:.2f}x"

        item: dict[str, Any] = {
            "name": name,
            "value": round(value, 2) if value is not None else None,
            "formatted": formatted,
            "unit": unit,
            "formulaVersion": version,
            "formula": formula,
            "status": status,
            "asOfDate": as_of,
        }
        if reason:
            item["reason"] = reason
        if inputs is not None:
            item["inputs"] = inputs
        metrics.append(item)

    price = values["currentPrice"]
    eps = values["eps"]
    bvps = values["bookValuePerShare"]
    income = values["netIncome"]
    equity = values["shareholdersEquity"]
    prior_equity = values["shareholdersEquityPrior"]
    debt = values["totalDebt"]
    revenue = values["revenue"]
    prior_revenue = values["revenuePrior"]
    prior_income = values["netIncomePrior"]

    # Price-to-earnings.
    if eps is not None and eps <= 0:
        add("P/E Ratio", None, "x", "price_per_share / trailing_eps",
            status="not_meaningful", reason="Trailing EPS is zero or negative.")
    elif price is None or eps is None:
        add("P/E Ratio", None, "x", "price_per_share / trailing_eps",
            reason="Missing or invalid current price or trailing EPS.")
    elif price <= 0:
        add("P/E Ratio", None, "x", "price_per_share / trailing_eps",
            status="not_meaningful", reason="Current share price is non-positive.")
    else:
        add("P/E Ratio", price / eps, "x", "price_per_share / trailing_eps",
            inputs={"price": price, "eps": eps, "currency": currency})

    # Price-to-book.
    if bvps is not None and bvps <= 0:
        add("P/B Ratio", None, "x", "price_per_share / book_value_per_share",
            status="not_meaningful", reason="Book value per share is zero or negative.")
    elif price is None or bvps is None:
        add("P/B Ratio", None, "x", "price_per_share / book_value_per_share",
            reason="Missing or invalid current price or book value per share.")
    elif price <= 0:
        add("P/B Ratio", None, "x", "price_per_share / book_value_per_share",
            status="not_meaningful", reason="Current share price is non-positive.")
    else:
        add("P/B Ratio", price / bvps, "x", "price_per_share / book_value_per_share",
            inputs={"price": price, "bvps": bvps, "currency": currency})

    # Return on equity.
    average_equity = (
        (equity + prior_equity) / 2
        if equity is not None and prior_equity is not None
        else equity
    )
    if income is None or average_equity is None:
        add("Return on Equity (ROE)", None, "%", "(net_income / average_shareholders_equity) * 100",
            reason="Net income or shareholders' equity is missing or invalid.")
    elif average_equity <= 0:
        add("Return on Equity (ROE)", None, "%", "(net_income / average_shareholders_equity) * 100",
            status="not_meaningful", reason="Average shareholders' equity is non-positive.")
    else:
        add("Return on Equity (ROE)", income / average_equity * 100, "%",
            "(net_income / average_shareholders_equity) * 100",
            inputs={"netIncome": income, "avgEquity": average_equity})

    # Operating margin.
    operating_margin = values["operatingMarginPct"]
    if operating_margin is None:
        add("Operating Margin", None, "%", "(operating_income / revenue) * 100",
            reason="Operating margin was not supplied or was invalid by the provider.")
    else:
        add("Operating Margin", operating_margin, "%",
            "(operating_income / revenue) * 100")

    # Net profit margin: prefer provider-supplied value, otherwise calculate.
    net_margin = values["netMarginPct"]
    if net_margin is not None:
        add("Net Profit Margin", net_margin, "%", "(net_income / revenue) * 100")
    elif income is not None and revenue is not None and revenue > 0:
        add("Net Profit Margin", income / revenue * 100, "%",
            "(net_income / revenue) * 100",
            inputs={"netIncome": income, "revenue": revenue})
    else:
        add("Net Profit Margin", None, "%", "(net_income / revenue) * 100",
            reason="Provider margin is missing and valid net income and positive revenue are unavailable.")

    # Debt-to-equity.
    if debt is None or equity is None:
        add("Debt-to-Equity", None, "x", "total_debt / shareholders_equity",
            reason="Total debt or shareholders' equity is missing or invalid.")
    elif debt < 0:
        add("Debt-to-Equity", None, "x", "total_debt / shareholders_equity",
            status="not_meaningful", reason="Reported total debt is negative and cannot be used for leverage.")
    elif equity <= 0:
        add("Debt-to-Equity", None, "x", "total_debt / shareholders_equity",
            status="not_meaningful", reason="Shareholders' equity is non-positive.")
    else:
        add("Debt-to-Equity", debt / equity, "x", "total_debt / shareholders_equity",
            inputs={"totalDebt": debt, "shareholdersEquity": equity})

    # Revenue growth.
    growth_formula = "((current_period - prior_period) / prior_period) * 100"
    if revenue is None or prior_revenue is None:
        add("Revenue Growth (YoY)", None, "%", growth_formula,
            reason="Current or prior-period revenue is missing or invalid.")
    elif prior_revenue <= 0:
        add("Revenue Growth (YoY)", None, "%", growth_formula,
            status="not_meaningful", reason="Prior-period revenue is zero or negative; percentage growth is not meaningful.")
    else:
        add("Revenue Growth (YoY)", (revenue - prior_revenue) / prior_revenue * 100,
            "%", growth_formula,
            inputs={"currentRevenue": revenue, "priorRevenue": prior_revenue})

    # Net income growth. A non-positive baseline makes conventional growth misleading.
    income_growth_formula = "((current_net_income - prior_net_income) / prior_net_income) * 100"
    if income is None or prior_income is None:
        add("Net Income Growth (YoY)", None, "%", income_growth_formula,
            reason="Current or prior-period net income is missing or invalid.")
    elif prior_income <= 0:
        add("Net Income Growth (YoY)", None, "%", income_growth_formula,
            status="not_meaningful",
            reason="Prior-period net income is zero or negative; percentage growth across a non-positive earnings baseline is not meaningful.")
    else:
        add("Net Income Growth (YoY)", (income - prior_income) / prior_income * 100,
            "%", income_growth_formula,
            inputs={"currentNetIncome": income, "priorNetIncome": prior_income})

    return metrics, list(dict.fromkeys(data_gaps))



def compute_sma(values: list[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    rolling = sum(values[:period])
    out[period - 1] = round(rolling / period, 4)
    for i in range(period, len(values)):
        rolling += values[i] - values[i - period]
        out[i] = round(rolling / period, 4)
    return out


def compute_ema(values: list[float], span: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if span <= 0 or len(values) < span:
        return out
    k = 2.0 / (span + 1.0)
    ema = sum(values[:span]) / span
    out[span - 1] = round(ema, 4)
    for i in range(span, len(values)):
        ema = values[i] * k + ema * (1.0 - k)
        out[i] = round(ema, 4)
    return out


def compute_rsi(closes: list[float], period: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        if delta >= 0:
            gains += delta
        else:
            losses += -delta
    avg_gain = gains / period
    avg_loss = losses / period

    def _rsi_from_avgs(ag: float, al: float) -> float:
        if ag == 0 and al == 0:
            return 50.0
        if al == 0:
            return 100.0
        if ag == 0:
            return 0.0
        rs = ag / al
        return round(100.0 - 100.0 / (1.0 + rs), 2)

    out[period] = _rsi_from_avgs(avg_gain, avg_loss)
    for i in range(period + 1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gain = delta if delta > 0 else 0.0
        loss = -delta if delta < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = _rsi_from_avgs(avg_gain, avg_loss)
    return out


def compute_macd(
    closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> dict[str, list[float | None]]:
    n = len(closes)
    ema_fast = compute_ema(closes, fast)
    ema_slow = compute_ema(closes, slow)
    macd_line: list[float | None] = [None] * n
    valid_vals: list[float] = []
    valid_idx: list[int] = []
    for i in range(n):
        if ema_fast[i] is not None and ema_slow[i] is not None:
            val = round(float(ema_fast[i]) - float(ema_slow[i]), 4)
            macd_line[i] = val
            valid_vals.append(val)
            valid_idx.append(i)

    signal_line: list[float | None] = [None] * n
    histogram: list[float | None] = [None] * n
    sig_ema = compute_ema(valid_vals, signal)
    for j, orig_i in enumerate(valid_idx):
        if sig_ema[j] is not None and macd_line[orig_i] is not None:
            signal_line[orig_i] = sig_ema[j]
            histogram[orig_i] = round(float(macd_line[orig_i]) - float(sig_ema[j]), 4)

    return {"macd": macd_line, "signal": signal_line, "histogram": histogram}


def compute_historical_volatility(closes: list[float], trading_days: int = 252) -> float | None:
    if isinstance(trading_days, bool) or not isinstance(trading_days, int) or trading_days <= 0:
        return None
    if not isinstance(closes, (list, tuple)) or len(closes) < 5:
        return None

    parsed = [_to_float(value) for value in closes]
    if any(value is None or value <= 0 for value in parsed):
        return None

    values = [float(value) for value in parsed]
    log_returns = [
        math.log(values[i] / values[i - 1])
        for i in range(1, len(values))
    ]
    if len(log_returns) < 3:
        return None

    mean = sum(log_returns) / len(log_returns)
    variance = sum((value - mean) ** 2 for value in log_returns) / (len(log_returns) - 1)
    result = math.sqrt(variance) * math.sqrt(trading_days) * 100.0
    return round(result, 2) if math.isfinite(result) else None


def compute_max_drawdown(bars: list[dict[str, Any]]) -> dict[str, Any]:
    empty = {"maxDrawdownPct": None, "peakDate": None, "troughDate": None, "drawdownSeries": []}
    if not isinstance(bars, (list, tuple)) or not bars:
        return empty

    valid: list[tuple[float, Any]] = []
    for bar in bars:
        if not isinstance(bar, dict):
            continue
        close = _to_float(bar.get("close"))
        date = bar.get("date")
        if close is not None and close > 0 and isinstance(date, str) and date.strip():
            valid.append((close, date))

    if not valid:
        return empty

    peak, peak_date = valid[0]
    max_dd = 0.0
    max_peak_date = peak_date
    max_trough_date = peak_date
    series: list[float] = []

    for close, date in valid:
        if close > peak:
            peak = close
            peak_date = date
        drawdown = ((close - peak) / peak) * 100.0
        if not math.isfinite(drawdown):
            continue
        series.append(round(drawdown, 2))
        if drawdown < max_dd:
            max_dd = drawdown
            max_peak_date = peak_date
            max_trough_date = date

    return {
        "maxDrawdownPct": round(max_dd, 2),
        "peakDate": max_peak_date,
        "troughDate": max_trough_date,
        "drawdownSeries": series,
    }


def build_technical_analysis(bars: list[dict[str, Any]]) -> dict[str, Any]:
    if len(bars) < 2:
        return {
            "metrics": [],
            "chartSeries": [],
            "signals": [],
            "trendBias": "unavailable",
            "dataGaps": ["At least 2 validated OHLCV bars are required."],
        }

    closes = [float(b["close"]) for b in bars]
    sma20 = compute_sma(closes, 20)
    sma50 = compute_sma(closes, 50)
    ema12 = compute_ema(closes, 12)
    ema26 = compute_ema(closes, 26)
    rsi14 = compute_rsi(closes, 14)
    macd_data = compute_macd(closes, 12, 26, 9)
    dd_info = compute_max_drawdown(bars)
    ann_vol = compute_historical_volatility(closes, 252)

    last_idx = len(bars) - 1
    last_close = closes[last_idx]
    first_close = closes[0]
    period_return = round(((last_close - first_close) / first_close) * 100.0, 2)
    last_date = bars[last_idx]["date"]

    data_gaps: list[str] = []
    signals: list[str] = []
    bullish_pts = 0
    bearish_pts = 0

    latest_sma20 = sma20[last_idx]
    latest_sma50 = sma50[last_idx]
    latest_rsi14 = rsi14[last_idx]
    latest_macd = macd_data["macd"][last_idx]
    latest_sig = macd_data["signal"][last_idx]

    if latest_sma20 is not None:
        if last_close > latest_sma20:
            bullish_pts += 1
            signals.append(f"Close ({last_close:.2f}) trades above SMA-20 ({latest_sma20:.2f}).")
        else:
            bearish_pts += 1
            signals.append(f"Close ({last_close:.2f}) trades below SMA-20 ({latest_sma20:.2f}).")
    else:
        data_gaps.append("SMA(20) requires at least 20 trading sessions.")

    if latest_sma50 is not None:
        if last_close > latest_sma50:
            bullish_pts += 1
            signals.append(f"Close exceeds SMA-50 ({latest_sma50:.2f}), reflecting medium-term support.")
        else:
            bearish_pts += 1
            signals.append(f"Close trails SMA-50 ({latest_sma50:.2f}).")
    else:
        data_gaps.append("SMA(50) requires at least 50 trading sessions.")

    if latest_rsi14 is not None:
        if latest_rsi14 >= 70:
            signals.append(f"Wilder RSI(14) at {latest_rsi14:.2f} sits in overbought territory (>=70).")
        elif latest_rsi14 <= 30:
            signals.append(f"Wilder RSI(14) at {latest_rsi14:.2f} sits in oversold territory (<=30).")
        elif latest_rsi14 > 55:
            bullish_pts += 1
            signals.append(f"Wilder RSI(14) at {latest_rsi14:.2f} shows neutral-positive momentum.")
        elif latest_rsi14 < 45:
            bearish_pts += 1
            signals.append(f"Wilder RSI(14) at {latest_rsi14:.2f} shows soft momentum.")
    else:
        data_gaps.append("RSI(14) requires at least 15 trading sessions.")

    if latest_macd is not None and latest_sig is not None:
        if latest_macd > latest_sig:
            bullish_pts += 1
            signals.append(f"MACD ({latest_macd:.2f}) is above Signal ({latest_sig:.2f}).")
        else:
            bearish_pts += 1
            signals.append(f"MACD ({latest_macd:.2f}) is below Signal ({latest_sig:.2f}).")
    else:
        data_gaps.append("MACD(12,26,9) requires at least 34 trading sessions.")

    if bullish_pts >= 2 and bearish_pts == 0:
        trend_bias = "bullish"
    elif bearish_pts >= 2 and bullish_pts == 0:
        trend_bias = "bearish"
    elif bullish_pts > 0 or bearish_pts > 0:
        trend_bias = "mixed"
    else:
        trend_bias = "neutral"

    metrics = [
        {
            "name": "Period Cumulative Return",
            "value": period_return,
            "formatted": f"{'+' if period_return >= 0 else ''}{period_return:.2f}%",
            "unit": "%",
            "formulaVersion": "tech-v1.0",
            "formula": "(close_end - close_start) / close_start * 100",
            "status": "computed",
            "asOfDate": last_date,
        },
        {
            "name": "SMA (20)",
            "value": latest_sma20,
            "formatted": f"{latest_sma20:.2f}" if latest_sma20 is not None else "Unavailable",
            "unit": "price",
            "formulaVersion": "tech-v1.0",
            "formula": "mean(close[-20:])",
            "status": "computed" if latest_sma20 is not None else "unavailable",
            "asOfDate": last_date,
        },
        {
            "name": "SMA (50)",
            "value": latest_sma50,
            "formatted": f"{latest_sma50:.2f}" if latest_sma50 is not None else "Unavailable",
            "unit": "price",
            "formulaVersion": "tech-v1.0",
            "formula": "mean(close[-50:])",
            "status": "computed" if latest_sma50 is not None else "unavailable",
            "asOfDate": last_date,
        },
        {
            "name": "Wilder RSI (14)",
            "value": latest_rsi14,
            "formatted": f"{latest_rsi14:.2f}" if latest_rsi14 is not None else "Unavailable",
            "unit": "index",
            "formulaVersion": "tech-v1.0",
            "formula": "100 - 100 / (1 + wilder_avg_gain_14 / wilder_avg_loss_14)",
            "status": "computed" if latest_rsi14 is not None else "unavailable",
            "asOfDate": last_date,
        },
        {
            "name": "MACD (12, 26, 9)",
            "value": latest_macd,
            "formatted": (
                f"{latest_macd:.2f} (Sig {latest_sig:.2f})"
                if (latest_macd is not None and latest_sig is not None)
                else "Unavailable"
            ),
            "unit": "spread",
            "formulaVersion": "tech-v1.0",
            "formula": "EMA(12) - EMA(26); Signal = EMA(9, MACD)",
            "status": "computed" if (latest_macd is not None and latest_sig is not None) else "unavailable",
            "asOfDate": last_date,
        },
        {
            "name": "Annualized Volatility",
            "value": ann_vol,
            "formatted": f"{ann_vol:.2f}%" if ann_vol is not None else "Unavailable",
            "unit": "%",
            "formulaVersion": "risk-v1.0",
            "formula": "sample_stdev(log_returns) * sqrt(252) * 100",
            "status": "computed" if ann_vol is not None else "unavailable",
            "asOfDate": last_date,
        },
    ]

    chart_series = [
        {
            "date": bar["date"],
            "close": bar["close"],
            "volume": bar["volume"],
            "sma20": sma20[idx],
            "sma50": sma50[idx],
            "ema12": ema12[idx],
            "ema26": ema26[idx],
            "rsi14": rsi14[idx],
            "macd": macd_data["macd"][idx],
            "macdSignal": macd_data["signal"][idx],
            "macdHist": macd_data["histogram"][idx],
            "drawdownPct": dd_info["drawdownSeries"][idx] if idx < len(dd_info["drawdownSeries"]) else None,
        }
        for idx, bar in enumerate(bars)
    ]

    return {
        "metrics": metrics,
        "chartSeries": chart_series,
        "signals": signals,
        "trendBias": trend_bias,
        "dataGaps": data_gaps,
    }
