import logging
import math
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

logger = logging.getLogger("stock_research.technical_agent")


class TechnicalAnalysisEngine:
    """
    Module 4: Technical Analysis Agent
    Analyzes historical stock prices and market trends:
    1. Historical price trend analysis (return, range, linear slope, structure).
    2. Simple Moving Average (SMA 20, SMA 50, SMA 200).
    3. Exponential Moving Average (EMA 12, EMA 20, EMA 26, EMA 50, EMA 200).
    4. Relative Strength Index (RSI 14).
    5. Moving Average Convergence Divergence (MACD 12, 26, 9).
    6. Historical volatility calculation (annualized volatility, 20D rolling vol, ATR 14).
    7. Price and indicator chart series.
    8. Identification of predefined technical conditions.

    Note: Technical indicators describe historical market conditions and should not
    be treated as guaranteed predictions.
    """

    DISCLAIMER = (
        "Technical indicators describe historical market conditions and should not "
        "be treated as guaranteed predictions."
    )

    @classmethod
    def analyze(
        cls,
        ticker: str,
        market: str = "NSE",
        period: str = "6 Months",
        interval: str = "1d",
        db: Optional[Session] = None,
        custom_ohlcv: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from app.services.market_data_service import market_service

        clean_ticker = ticker.strip().upper()
        clean_market = market.strip().upper()

        ohlcv = (
            custom_ohlcv
            if custom_ohlcv is not None
            else market_service.get_historical_ohlcv(
                ticker=clean_ticker,
                market=clean_market,
                period=period,
                interval=interval,
                run_validation=True,
                db=db,
            )
        )

        points: List[Dict[str, Any]] = ohlcv.get("points") or []
        currency = ohlcv.get("currency") or ("INR" if clean_market in ["NSE", "BSE"] else "USD")
        curr_sym = "₹" if currency == "INR" else "$"

        if len(points) < 2:
            return cls._empty_report(clean_ticker, clean_market, period, interval, currency, ohlcv)

        closes = [float(p["close"]) for p in points]
        highs = [float(p["high"]) for p in points]
        lows = [float(p["low"]) for p in points]
        opens = [float(p["open"]) for p in points]
        volumes = [int(p.get("volume", 0)) for p in points]

        # 1. Moving Averages (SMA & EMA)
        sma_20 = cls._compute_sma(closes, 20)
        sma_50 = cls._compute_sma(closes, 50)
        sma_200 = cls._compute_sma(closes, 200)

        ema_12 = cls._compute_ema(closes, 12)
        ema_20 = cls._compute_ema(closes, 20)
        ema_26 = cls._compute_ema(closes, 26)
        ema_50 = cls._compute_ema(closes, 50)
        ema_200 = cls._compute_ema(closes, 200)

        # 2. RSI (14)
        rsi_14 = cls._compute_rsi(closes, 14)

        # 3. MACD (12, 26, 9)
        macd_line, signal_line, macd_hist = cls._compute_macd(closes, ema_12, ema_26, 9)

        # 4. Historical Volatility & ATR (14)
        annual_factor = 52 if interval == "1wk" else 252
        vol_20d = cls._compute_rolling_volatility(closes, 20, annual_factor)
        overall_ann_vol = cls._compute_annualized_volatility(closes, annual_factor)
        atr_14 = cls._compute_atr(highs, lows, closes, 14)

        # 5. Historical Price Trend Analysis
        trend_analysis = cls._analyze_trend(closes, highs, lows, points, curr_sym)

        # 6. Predefined Technical Conditions
        conditions, bullish_count, bearish_count = cls._evaluate_conditions(
            closes=closes,
            highs=highs,
            lows=lows,
            sma_20=sma_20,
            sma_50=sma_50,
            sma_200=sma_200,
            ema_20=ema_20,
            ema_50=ema_50,
            rsi_14=rsi_14,
            macd_line=macd_line,
            signal_line=signal_line,
            macd_hist=macd_hist,
            overall_ann_vol=overall_ann_vol,
        )

        # 7. Overall Signal Synthesis (Upward Trend / Downward Trend / Mixed Signals)
        overall_signal, signal_summary = cls._synthesize_signal(
            ticker=clean_ticker,
            period=period,
            trend_analysis=trend_analysis,
            bullish_count=bullish_count,
            bearish_count=bearish_count,
            rsi_val=rsi_14[-1],
            macd_val=macd_line[-1],
            signal_val=signal_line[-1],
            ann_vol=overall_ann_vol,
        )

        # 8. Chart Series (aligned price + indicator overlays)
        chart_series = []
        for idx, pt in enumerate(points):
            chart_series.append({
                "date": pt["date"],
                "display_date": pt.get("display_date") or pt["date"],
                "open": round(opens[idx], 2),
                "high": round(highs[idx], 2),
                "low": round(lows[idx], 2),
                "close": round(closes[idx], 2),
                "volume": volumes[idx],
                "sma_20": sma_20[idx],
                "sma_50": sma_50[idx],
                "sma_200": sma_200[idx],
                "ema_20": ema_20[idx],
                "ema_50": ema_50[idx],
                "rsi_14": rsi_14[idx],
                "macd_line": macd_line[idx],
                "signal_line": signal_line[idx],
                "macd_histogram": macd_hist[idx],
                "volatility_20d": vol_20d[idx],
            })

        latest_price = closes[-1]
        latest_rsi = rsi_14[-1]
        latest_atr = atr_14[-1]
        latest_vol_20d = vol_20d[-1]
        vol_value = latest_vol_20d if latest_vol_20d is not None else overall_ann_vol

        if vol_value is None:
            vol_regime = "Unavailable"
        elif vol_value < 20.0:
            vol_regime = "Low"
        elif vol_value <= 35.0:
            vol_regime = "Moderate"
        else:
            vol_regime = "Elevated"

        rsi_condition = cls._classify_rsi(latest_rsi)
        macd_status = cls._classify_macd(macd_line[-1], signal_line[-1], macd_hist[-1])

        # 9. AI 4-Day Projection (Tomorrow + Next 3 Days)
        ai_prediction = cls._generate_ai_prediction(
            ticker=clean_ticker,
            closes=closes,
            points=points,
            trend_analysis=trend_analysis,
            ema_20=ema_20,
            sma_20=sma_20,
            rsi_val=latest_rsi,
            macd_hist=macd_hist,
            overall_ann_vol=overall_ann_vol,
            annual_factor=annual_factor,
            curr_sym=curr_sym,
        )

        return {
            "ticker": clean_ticker,
            "market": clean_market,
            "period": period,
            "interval": interval,
            "currency": currency,
            "currency_symbol": curr_sym,
            "current_price": round(latest_price, 2),
            "data_points_count": len(points),
            "data_source": ohlcv.get("data_source", "Institutional Market Feed"),
            "retrieval_timestamp": ohlcv.get("retrieval_timestamp", datetime.utcnow().isoformat() + "Z"),
            "overall_signal": overall_signal,
            "bullish_signals_count": bullish_count,
            "bearish_signals_count": bearish_count,
            "summary": signal_summary,
            "disclaimer": cls.DISCLAIMER,
            "trend_analysis": trend_analysis,
            "indicators": {
                "sma": {
                    "sma_20": sma_20[-1],
                    "sma_50": sma_50[-1],
                    "sma_200": sma_200[-1],
                    "price_vs_sma_20": cls._relative_pct(latest_price, sma_20[-1]),
                    "price_vs_sma_50": cls._relative_pct(latest_price, sma_50[-1]),
                    "price_vs_sma_200": cls._relative_pct(latest_price, sma_200[-1]),
                },
                "ema": {
                    "ema_12": ema_12[-1],
                    "ema_20": ema_20[-1],
                    "ema_26": ema_26[-1],
                    "ema_50": ema_50[-1],
                    "ema_200": ema_200[-1],
                    "price_vs_ema_20": cls._relative_pct(latest_price, ema_20[-1]),
                    "price_vs_ema_50": cls._relative_pct(latest_price, ema_50[-1]),
                },
                "rsi": {
                    "rsi_14": latest_rsi,
                    "condition": rsi_condition,
                    "overbought_threshold": 70,
                    "oversold_threshold": 30,
                },
                "macd": {
                    "macd_line": macd_line[-1],
                    "signal_line": signal_line[-1],
                    "histogram": macd_hist[-1],
                    "status": macd_status,
                },
                "volatility": {
                    "annualized_volatility_pct": overall_ann_vol,
                    "rolling_20d_volatility_pct": latest_vol_20d,
                    "atr_14": latest_atr,
                    "atr_pct": round((latest_atr / latest_price) * 100, 2) if (latest_atr is not None and latest_price > 0) else None,
                    "regime": vol_regime,
                },
            },
            "conditions": conditions,
            "chart_series": chart_series,
            "ai_prediction": ai_prediction,
        }

    # ------------------------------------------------------------------
    # Indicator Math Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_sma(values: List[float], window: int) -> List[Optional[float]]:
        result: List[Optional[float]] = [None] * len(values)
        if len(values) < window or window <= 0:
            return result
        running_sum = sum(values[:window])
        result[window - 1] = round(running_sum / window, 2)
        for i in range(window, len(values)):
            running_sum += values[i] - values[i - window]
            result[i] = round(running_sum / window, 2)
        return result

    @staticmethod
    def _compute_ema(values: List[float], window: int) -> List[Optional[float]]:
        result: List[Optional[float]] = [None] * len(values)
        if len(values) < window or window <= 0:
            return result
        k = 2.0 / (window + 1)
        ema = sum(values[:window]) / window
        result[window - 1] = round(ema, 2)
        for i in range(window, len(values)):
            ema = (values[i] * k) + (ema * (1.0 - k))
            result[i] = round(ema, 2)
        return result

    @staticmethod
    def _compute_rsi(values: List[float], period: int = 14) -> List[Optional[float]]:
        result: List[Optional[float]] = [None] * len(values)
        if len(values) <= period:
            return result

        gains: List[float] = []
        losses: List[float] = []
        for i in range(1, len(values)):
            diff = values[i] - values[i - 1]
            gains.append(max(diff, 0.0))
            losses.append(max(-diff, 0.0))

        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period

        def _rsi_from_avgs(ag: float, al: float) -> float:
            if al == 0:
                return 100.0 if ag > 0 else 50.0
            rs = ag / al
            return round(100.0 - (100.0 / (1.0 + rs)), 2)

        result[period] = _rsi_from_avgs(avg_gain, avg_loss)
        for i in range(period, len(gains)):
            avg_gain = ((avg_gain * (period - 1)) + gains[i]) / period
            avg_loss = ((avg_loss * (period - 1)) + losses[i]) / period
            result[i + 1] = _rsi_from_avgs(avg_gain, avg_loss)

        return result

    @classmethod
    def _compute_macd(
        cls,
        values: List[float],
        ema_12: List[Optional[float]],
        ema_26: List[Optional[float]],
        signal_period: int = 9,
    ) -> tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
        n = len(values)
        macd_line: List[Optional[float]] = [None] * n
        signal_line: List[Optional[float]] = [None] * n
        histogram: List[Optional[float]] = [None] * n

        valid_indices: List[int] = []
        valid_macd_vals: List[float] = []
        for i in range(n):
            if ema_12[i] is not None and ema_26[i] is not None:
                val = round(ema_12[i] - ema_26[i], 3)
                macd_line[i] = val
                valid_indices.append(i)
                valid_macd_vals.append(val)

        if len(valid_macd_vals) >= signal_period:
            k = 2.0 / (signal_period + 1)
            sig = sum(valid_macd_vals[:signal_period]) / signal_period
            sig_idx = valid_indices[signal_period - 1]
            signal_line[sig_idx] = round(sig, 3)
            histogram[sig_idx] = round(macd_line[sig_idx] - sig, 3)

            for j in range(signal_period, len(valid_macd_vals)):
                sig = (valid_macd_vals[j] * k) + (sig * (1.0 - k))
                idx = valid_indices[j]
                signal_line[idx] = round(sig, 3)
                histogram[idx] = round(macd_line[idx] - sig, 3)

        return macd_line, signal_line, histogram

    @staticmethod
    def _compute_annualized_volatility(closes: List[float], annual_factor: int = 252) -> Optional[float]:
        if len(closes) < 3:
            return None
        returns = [
            (closes[i] - closes[i - 1]) / closes[i - 1]
            for i in range(1, len(closes))
            if closes[i - 1] > 0
        ]
        if len(returns) < 2:
            return None
        mean_r = sum(returns) / len(returns)
        variance = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
        std_dev = math.sqrt(variance)
        return round(std_dev * math.sqrt(annual_factor) * 100, 2)

    @classmethod
    def _compute_rolling_volatility(
        cls, closes: List[float], window: int = 20, annual_factor: int = 252
    ) -> List[Optional[float]]:
        result: List[Optional[float]] = [None] * len(closes)
        if len(closes) <= window:
            return result
        for i in range(window, len(closes)):
            slice_closes = closes[i - window : i + 1]
            result[i] = cls._compute_annualized_volatility(slice_closes, annual_factor)
        return result

    @staticmethod
    def _compute_atr(
        highs: List[float], lows: List[float], closes: List[float], period: int = 14
    ) -> List[Optional[float]]:
        result: List[Optional[float]] = [None] * len(closes)
        if len(closes) <= period:
            return result

        true_ranges: List[float] = []
        for i in range(1, len(closes)):
            tr = max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
            true_ranges.append(tr)

        atr = sum(true_ranges[:period]) / period
        result[period] = round(atr, 2)
        for i in range(period, len(true_ranges)):
            atr = ((atr * (period - 1)) + true_ranges[i]) / period
            result[i + 1] = round(atr, 2)

        return result

    @staticmethod
    def _relative_pct(price: float, ma: Optional[float]) -> Optional[float]:
        if ma is None or ma == 0:
            return None
        return round(((price - ma) / ma) * 100, 2)

    # ------------------------------------------------------------------
    # Trend & Condition Evaluation
    # ------------------------------------------------------------------

    @staticmethod
    def _analyze_trend(
        closes: List[float],
        highs: List[float],
        lows: List[float],
        points: List[Dict[str, Any]],
        curr_sym: str,
    ) -> Dict[str, Any]:
        start_price = closes[0]
        end_price = closes[-1]
        period_high = max(highs)
        period_low = min(lows)
        change = round(end_price - start_price, 2)
        return_pct = round(((end_price - start_price) / start_price) * 100, 2) if start_price > 0 else 0.0

        # Linear regression slope over closes (normalized as % per bar)
        n = len(closes)
        x_mean = (n - 1) / 2.0
        y_mean = sum(closes) / n
        num = sum((i - x_mean) * (closes[i] - y_mean) for i in range(n))
        den = sum((i - x_mean) ** 2 for i in range(n)) or 1.0
        slope = num / den
        slope_pct_per_bar = round((slope / y_mean) * 100, 3) if y_mean > 0 else 0.0

        if return_pct >= 3.0 and slope_pct_per_bar > 0:
            direction = "Upward Trend"
        elif return_pct <= -3.0 and slope_pct_per_bar < 0:
            direction = "Downward Trend"
        else:
            direction = "Sideways / Mixed"

        range_span = period_high - period_low
        position_in_range_pct = (
            round(((end_price - period_low) / range_span) * 100, 1) if range_span > 0 else 50.0
        )

        # Support & resistance from recent 20-bar window (or full window if shorter)
        recent_slice = min(len(closes), 20)
        support = round(min(lows[-recent_slice:]), 2)
        resistance = round(max(highs[-recent_slice:]), 2)

        return {
            "direction": direction,
            "start_date": points[0]["date"],
            "end_date": points[-1]["date"],
            "start_price": round(start_price, 2),
            "end_price": round(end_price, 2),
            "price_change": change,
            "period_return_pct": return_pct,
            "period_high": round(period_high, 2),
            "period_low": round(period_low, 2),
            "position_in_range_pct": position_in_range_pct,
            "slope_pct_per_bar": slope_pct_per_bar,
            "support_level": support,
            "resistance_level": resistance,
            "summary": (
                f"From {points[0]['date']} to {points[-1]['date']}, price moved from "
                f"{curr_sym}{round(start_price, 2)} to {curr_sym}{round(end_price, 2)} "
                f"({'+' if return_pct >= 0 else ''}{return_pct}%), indicating a {direction.lower()} "
                f"with recent support near {curr_sym}{support} and resistance near {curr_sym}{resistance}."
            ),
        }

    @staticmethod
    def _classify_rsi(rsi_val: Optional[float]) -> str:
        if rsi_val is None:
            return "Insufficient Data"
        if rsi_val >= 70:
            return "Overbought (>=70)"
        if rsi_val <= 30:
            return "Oversold (<=30)"
        if rsi_val >= 50:
            return "Bullish Momentum (50-70)"
        return "Bearish Momentum (30-50)"

    @staticmethod
    def _classify_macd(
        macd_val: Optional[float], signal_val: Optional[float], hist_val: Optional[float]
    ) -> str:
        if macd_val is None or signal_val is None:
            return "Insufficient Data"
        if macd_val > signal_val and (hist_val or 0) > 0:
            return "Bullish (MACD Above Signal)"
        if macd_val < signal_val and (hist_val or 0) < 0:
            return "Bearish (MACD Below Signal)"
        return "Neutral / Inflection"

    @classmethod
    def _evaluate_conditions(
        cls,
        closes: List[float],
        highs: List[float],
        lows: List[float],
        sma_20: List[Optional[float]],
        sma_50: List[Optional[float]],
        sma_200: List[Optional[float]],
        ema_20: List[Optional[float]],
        ema_50: List[Optional[float]],
        rsi_14: List[Optional[float]],
        macd_line: List[Optional[float]],
        signal_line: List[Optional[float]],
        macd_hist: List[Optional[float]],
        overall_ann_vol: Optional[float],
    ) -> tuple[List[Dict[str, Any]], int, int]:
        conditions: List[Dict[str, Any]] = []
        bullish = 0
        bearish = 0
        price = closes[-1]

        # 1. Price vs SMA 20
        s20 = sma_20[-1]
        if s20 is not None:
            above = price >= s20
            if above:
                bullish += 1
            else:
                bearish += 1
            conditions.append({
                "id": "PRICE_VS_SMA20",
                "name": "Short-Term Trend (Price vs SMA 20)",
                "status": "Triggered",
                "signal": "Bullish" if above else "Bearish",
                "description": f"Latest close ({price:.2f}) is {'above' if above else 'below'} SMA(20) ({s20:.2f}).",
            })

        # 2. Price vs SMA 50
        s50 = sma_50[-1]
        if s50 is not None:
            above = price >= s50
            if above:
                bullish += 1
            else:
                bearish += 1
            conditions.append({
                "id": "PRICE_VS_SMA50",
                "name": "Medium-Term Trend (Price vs SMA 50)",
                "status": "Triggered",
                "signal": "Bullish" if above else "Bearish",
                "description": f"Latest close ({price:.2f}) is {'above' if above else 'below'} SMA(50) ({s50:.2f}).",
            })
        else:
            conditions.append({
                "id": "PRICE_VS_SMA50",
                "name": "Medium-Term Trend (Price vs SMA 50)",
                "status": "Unavailable",
                "signal": "Neutral",
                "description": "Requires at least 50 historical bars to compute SMA(50).",
            })

        # 3. EMA 20 vs EMA 50 Alignment
        e20, e50 = ema_20[-1], ema_50[-1]
        if e20 is not None and e50 is not None:
            bull_cross = e20 >= e50
            if bull_cross:
                bullish += 1
            else:
                bearish += 1
            conditions.append({
                "id": "EMA_20_50_ALIGNMENT",
                "name": "EMA Crossover Alignment (EMA 20 vs EMA 50)",
                "status": "Triggered",
                "signal": "Bullish" if bull_cross else "Bearish",
                "description": f"EMA(20) ({e20:.2f}) is {'above' if bull_cross else 'below'} EMA(50) ({e50:.2f}).",
            })

        # 4. Golden Cross / Death Cross (SMA 50 vs SMA 200)
        s200 = sma_200[-1]
        if s50 is not None and s200 is not None:
            golden = s50 >= s200
            if golden:
                bullish += 1
            else:
                bearish += 1
            conditions.append({
                "id": "GOLDEN_DEATH_CROSS",
                "name": "Golden Cross / Death Cross (SMA 50 vs SMA 200)",
                "status": "Triggered",
                "signal": "Bullish" if golden else "Bearish",
                "description": (
                    f"{'Golden Cross' if golden else 'Death Cross'} condition active: "
                    f"SMA(50) ({s50:.2f}) is {'above' if golden else 'below'} SMA(200) ({s200:.2f})."
                ),
            })

        # 5. RSI (14) Condition
        r14 = rsi_14[-1]
        if r14 is not None:
            if r14 >= 70:
                sig = "Neutral"
                desc = f"RSI(14) is {r14:.1f} (>=70), indicating overbought historical momentum (caution)."
            elif r14 <= 30:
                sig = "Neutral"
                desc = f"RSI(14) is {r14:.1f} (<=30), indicating oversold historical conditions (watch)."
            elif r14 >= 50:
                sig = "Bullish"
                bullish += 1
                desc = f"RSI(14) is {r14:.1f} (50-70), reflecting constructive upward momentum."
            else:
                sig = "Bearish"
                bearish += 1
                desc = f"RSI(14) is {r14:.1f} (30-50), reflecting subdued or downward momentum."
            conditions.append({
                "id": "RSI_CONDITION",
                "name": "RSI(14) Momentum Regime",
                "status": "Triggered",
                "signal": sig,
                "description": desc,
            })

        # 6. MACD Crossover / Momentum
        m_val, s_val, h_val = macd_line[-1], signal_line[-1], macd_hist[-1]
        if m_val is not None and s_val is not None:
            if abs(m_val - s_val) < 1e-4:
                macd_bull = m_val >= 0
            else:
                macd_bull = m_val > s_val
            if macd_bull:
                bullish += 1
            else:
                bearish += 1
            # Check if crossover happened in last 3 bars
            recent_cross = False
            if len(macd_hist) >= 3 and macd_hist[-2] is not None and h_val is not None:
                recent_cross = (macd_hist[-2] <= 0 < h_val) or (macd_hist[-2] >= 0 > h_val)
            conditions.append({
                "id": "MACD_SIGNAL",
                "name": "MACD (12, 26, 9) Trend & Signal",
                "status": "Triggered" if recent_cross else "Active",
                "signal": "Bullish" if macd_bull else "Bearish",
                "description": (
                    f"MACD ({m_val:.2f}) is {'above' if macd_bull else 'below'} Signal ({s_val:.2f}) "
                    f"with histogram {h_val:.2f}."
                ),
            })

        # 7. Historical Volatility Condition
        if overall_ann_vol is not None:
            if overall_ann_vol > 35.0:
                vol_sig = "Neutral"
                vol_desc = f"Elevated annualized volatility ({overall_ann_vol:.1f}% > 35%); wider price swings observed."
            elif overall_ann_vol >= 20.0:
                vol_sig = "Neutral"
                vol_desc = f"Moderate annualized volatility ({overall_ann_vol:.1f}%), within normal equity range."
            else:
                vol_sig = "Bullish"
                vol_desc = f"Low annualized volatility ({overall_ann_vol:.1f}% < 20%), indicating stable price action."
            conditions.append({
                "id": "HISTORICAL_VOLATILITY",
                "name": "Historical Volatility Regime",
                "status": "Active",
                "signal": vol_sig,
                "description": vol_desc,
            })

        return conditions, bullish, bearish

    @classmethod
    def _synthesize_signal(
        cls,
        ticker: str,
        period: str,
        trend_analysis: Dict[str, Any],
        bullish_count: int,
        bearish_count: int,
        rsi_val: Optional[float],
        macd_val: Optional[float],
        signal_val: Optional[float],
        ann_vol: Optional[float],
    ) -> tuple[str, str]:
        total = bullish_count + bearish_count
        if total == 0:
            return "Mixed Signals", f"Insufficient historical bars for {ticker} over {period}."

        if (bullish_count >= bearish_count + 2) or (
            bullish_count > bearish_count and trend_analysis.get("direction") == "Upward Trend"
        ):
            overall = "Upward Trend"
        elif (bearish_count >= bullish_count + 2) or (
            bearish_count > bullish_count and trend_analysis.get("direction") == "Downward Trend"
        ):
            overall = "Downward Trend"
        else:
            overall = "Mixed Signals"

        rsi_str = f"{rsi_val:.1f}" if rsi_val is not None else "N/A"
        macd_str = (
            "bullish"
            if (macd_val is not None and signal_val is not None and macd_val > signal_val)
            else ("bearish" if (macd_val is not None and signal_val is not None) else "unavailable")
        )
        vol_str = f"{ann_vol:.1f}%" if ann_vol is not None else "N/A"
        ret = trend_analysis["period_return_pct"]

        summary = (
            f"Over the selected {period} window, {ticker} returned {'+' if ret >= 0 else ''}{ret}% "
            f"and exhibits {overall.lower()} ({bullish_count} bullish vs {bearish_count} bearish conditions). "
            f"14-day RSI stands at {rsi_str}, MACD momentum is {macd_str}, and annualized historical "
            f"volatility is {vol_str}. {cls.DISCLAIMER}"
        )
        return overall, summary

    @classmethod
    def _generate_ai_prediction(
        cls,
        ticker: str,
        closes: List[float],
        points: List[Dict[str, Any]],
        trend_analysis: Dict[str, Any],
        ema_20: List[Optional[float]],
        sma_20: List[Optional[float]],
        rsi_val: Optional[float],
        macd_hist: List[Optional[float]],
        overall_ann_vol: Optional[float],
        annual_factor: int,
        curr_sym: str,
    ) -> Dict[str, Any]:
        """
        Generates a 4-trading-day (Tomorrow + Next 3 Days) AI projection
        using historical trend slope, EMA/SMA momentum, MACD histogram velocity,
        RSI mean-reversion damping, and historical volatility bounds.
        Strictly an AI-generated assumption, not a guaranteed prediction.
        """
        last_price = closes[-1]
        try:
            last_dt = datetime.strptime(points[-1]["date"], "%Y-%m-%d")
        except Exception:
            last_dt = datetime.utcnow()

        # Calculate recent 10-bar momentum drift
        lookback = min(len(closes) - 1, 10)
        recent_drift = (
            ((closes[-1] - closes[-1 - lookback]) / closes[-1 - lookback]) / lookback
            if lookback > 0 and closes[-1 - lookback] > 0
            else 0.0
        )
        slope_pct = (trend_analysis.get("slope_pct_per_bar") or 0.0) / 100.0

        # Blend recent momentum with longer trend slope
        base_daily_drift = (recent_drift * 0.55) + (slope_pct * 0.45)

        # Incorporate EMA-20 vs SMA-20 alignment & MACD histogram nudge
        if ema_20[-1] is not None and sma_20[-1] is not None and sma_20[-1] > 0:
            ma_spread = (ema_20[-1] - sma_20[-1]) / sma_20[-1]
            base_daily_drift += max(min(ma_spread * 0.08, 0.004), -0.004)

        if macd_hist[-1] is not None and last_price > 0:
            macd_nudge = (macd_hist[-1] / last_price) * 0.12
            base_daily_drift += max(min(macd_nudge, 0.003), -0.003)

        # RSI mean-reversion damping
        if rsi_val is not None:
            if rsi_val >= 70 and base_daily_drift > 0:
                base_daily_drift *= 0.45
            elif rsi_val <= 30 and base_daily_drift < 0:
                base_daily_drift *= 0.45

        # Clamp daily drift to realistic +/-1.8% per day
        base_daily_drift = max(min(base_daily_drift, 0.018), -0.018)

        daily_vol = ((overall_ann_vol or 22.0) / 100.0) / math.sqrt(annual_factor)
        daily_vol = max(min(daily_vol, 0.045), 0.006)

        # Generate 4 future trading dates (skip weekends)
        future_dates: List[datetime] = []
        cursor_dt = last_dt
        while len(future_dates) < 4:
            cursor_dt += timedelta(days=1)
            if cursor_dt.weekday() < 5:
                future_dates.append(cursor_dt)

        # Project prices with slight wave oscillation derived from volatility
        projected_closes: List[float] = []
        curr_proj = last_price
        for step in range(1, 5):
            wave = math.sin(step * 1.1) * (daily_vol * 0.35)
            curr_proj = curr_proj * (1.0 + base_daily_drift + wave)
            projected_closes.append(round(curr_proj, 2))

        # Recompute indicators over historical + projected series so all 3 charts extend cleanly
        extended_closes = closes + projected_closes
        ext_sma20 = cls._compute_sma(extended_closes, 20)
        ext_sma50 = cls._compute_sma(extended_closes, 50)
        ext_ema12 = cls._compute_ema(extended_closes, 12)
        ext_ema20 = cls._compute_ema(extended_closes, 20)
        ext_ema26 = cls._compute_ema(extended_closes, 26)
        ext_ema50 = cls._compute_ema(extended_closes, 50)
        ext_rsi14 = cls._compute_rsi(extended_closes, 14)
        ext_macd, ext_sig, ext_hist = cls._compute_macd(extended_closes, ext_ema12, ext_ema26, 9)

        hist_len = len(closes)
        day_labels = ["Tomorrow (+1D)", "Day +2", "Day +3", "Day +4"]
        projected_points: List[Dict[str, Any]] = []

        for i in range(4):
            idx = hist_len + i
            p_close = projected_closes[i]
            band = p_close * daily_vol * math.sqrt(i + 1) * 1.15
            projected_points.append({
                "date": future_dates[i].strftime("%Y-%m-%d"),
                "display_date": future_dates[i].strftime("%b %d"),
                "day_label": day_labels[i],
                "is_prediction": True,
                "close": p_close,
                "upper_bound": round(p_close + band, 2),
                "lower_bound": round(max(p_close - band, 0.01), 2),
                "sma_20": ext_sma20[idx],
                "sma_50": ext_sma50[idx],
                "ema_20": ext_ema20[idx],
                "ema_50": ext_ema50[idx],
                "rsi_14": ext_rsi14[idx],
                "macd_line": ext_macd[idx],
                "signal_line": ext_sig[idx],
                "macd_histogram": ext_hist[idx],
            })

        end_proj = projected_closes[-1]
        proj_pct = round(((end_proj - last_price) / last_price) * 100, 2) if last_price > 0 else 0.0
        if proj_pct >= 0.8:
            forecast_bias = "Bullish Bias"
        elif proj_pct <= -0.8:
            forecast_bias = "Bearish Bias"
        else:
            forecast_bias = "Neutral / Sideways Bias"

        return {
            "horizon_days": 4,
            "horizon_label": "Tomorrow + Next 3 Days",
            "forecast_bias": forecast_bias,
            "projected_change_pct": proj_pct,
            "projected_end_price": end_proj,
            "alert_message": (
                f"AI Agent Assumption Alert: This 4-day projection for {ticker} "
                f"({curr_sym}{last_price} -> {curr_sym}{end_proj}, {'+' if proj_pct >= 0 else ''}{proj_pct}%) "
                f"is generated by our AI Technical Agent from historical indicators. "
                f"It is only an assumption, is NOT sure or guaranteed, and should not be used as sole financial advice."
            ),
            "projected_points": projected_points,
        }

    @classmethod
    def _empty_report(
        cls,
        ticker: str,
        market: str,
        period: str,
        interval: str,
        currency: str,
        ohlcv: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "ticker": ticker,
            "market": market,
            "period": period,
            "interval": interval,
            "currency": currency,
            "currency_symbol": "₹" if currency == "INR" else "$",
            "current_price": ohlcv.get("current_price", 0.0),
            "data_points_count": 0,
            "data_source": ohlcv.get("data_source", "Unavailable"),
            "retrieval_timestamp": ohlcv.get("retrieval_timestamp", datetime.utcnow().isoformat() + "Z"),
            "overall_signal": "Mixed Signals",
            "bullish_signals_count": 0,
            "bearish_signals_count": 0,
            "summary": f"Insufficient historical price data for {ticker} to compute technical indicators. {cls.DISCLAIMER}",
            "disclaimer": cls.DISCLAIMER,
            "trend_analysis": {},
            "indicators": {},
            "conditions": [],
            "chart_series": [],
            "ai_prediction": {},
        }
