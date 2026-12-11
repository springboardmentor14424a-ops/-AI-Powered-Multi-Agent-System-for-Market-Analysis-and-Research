from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Optional
import joblib
import numpy as np
import tensorflow as tf
import yfinance as yf

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/
MODEL_PATH = BASE_DIR / "fundamental_model.keras"
SCALER_PATH = BASE_DIR / "fundamental_scaler.pkl"

LABELS = {
    0: "Weak / Overvalued",
    1: "Moderate / Fair Value",
    2: "Strong Fundamentals",
}

SECTOR_PEERS: Dict[str, List[str]] = {
    "Technology": ["TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS"],
    "Financial Services": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS"],
    "Energy": ["RELIANCE.NS", "ONGC.NS", "NTPC.NS", "POWERGRID.NS"],
    "Consumer Cyclical": ["TATAMOTORS.NS", "MARUTI.NS", "M&M.NS", "BAJAJ-AUTO.NS"],
    "Healthcare": ["SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS", "APOLLOHOSP.NS"],
}

US_SECTOR_PEERS: Dict[str, List[str]] = {
    "Technology": ["AAPL", "MSFT", "GOOGL", "NVDA"],
    "Financial Services": ["JPM", "BAC", "WFC", "GS"],
    "Energy": ["XOM", "CVX", "COP", "SLB"],
    "Consumer Cyclical": ["AMZN", "TSLA", "HD", "NKE"],
    "Healthcare": ["UNH", "JNJ", "LLY", "PFE"],
}

_ml_model = None
_ml_scaler = None


def _run_with_timeout(fn, timeout_sec: float = 6.0, *args, **kwargs):
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(fn, *args, **kwargs)
        try:
            return future.result(timeout=timeout_sec)
        except FuturesTimeoutError as exc:
            raise TimeoutError(f"Fundamental lookup timed out after {timeout_sec}s.") from exc


def _get_model_and_scaler():
    global _ml_model, _ml_scaler
    if _ml_model is None and MODEL_PATH.exists():
        try:
            _ml_model = tf.keras.models.load_model(MODEL_PATH)
        except Exception as exc:
            logger.warning("Failed to load fundamental Keras model: %s", exc)
    if _ml_scaler is None and SCALER_PATH.exists():
        try:
            _ml_scaler = joblib.load(SCALER_PATH)
        except Exception as exc:
            logger.warning("Failed to load fundamental scaler: %s", exc)
    return _ml_model, _ml_scaler


def _format_ticker(ticker: str, market: str) -> str:
    clean = (ticker or "").strip().upper()
    if "." in clean:
        return clean
    if market.upper() == "NSE":
        return f"{clean}.NS"
    if market.upper() == "BSE":
        return f"{clean}.BO"
    return clean


def _to_finite_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _round_or_none(val: Any, digits: int = 2) -> Optional[float]:
    num = _to_finite_float(val)
    return round(num, digits) if num is not None else None


def _pct_or_none(val: Any, digits: int = 2) -> Optional[float]:
    num = _to_finite_float(val)
    return round(num * 100.0, digits) if num is not None else None


def _predict_fundamentals(
    trailing_pe: float,
    peg_ratio: float,
    revenue_growth: float,
    earnings_growth: float,
    debt_to_equity: float,
) -> tuple[str, int, bool]:
    """Predicts fundamental rating using the trained Keras model and scaler."""
    model, scaler = _get_model_and_scaler()
    if model is not None and scaler is not None:
        try:
            features = np.array(
                [[trailing_pe, peg_ratio, revenue_growth, earnings_growth, debt_to_equity]],
                dtype=float,
            )
            scaled = scaler.transform(features)
            probs = model.predict(scaled, verbose=0)[0]
            pred_idx = int(np.argmax(probs))
            confidence = int(round(float(probs[pred_idx]) * 100))
            return LABELS[pred_idx], max(50, min(99, confidence)), True
        except Exception as exc:
            logger.warning("Keras inference fallback triggered: %s", exc)

    return "Moderate / Fair Value", 65, False


def _fetch_peers(yf_symbol: str, market: str, sector: str) -> List[Dict[str, Any]]:
    is_indian = market.upper() in ("NSE", "BSE") or yf_symbol.endswith((".NS", ".BO"))
    peer_pool = (SECTOR_PEERS if is_indian else US_SECTOR_PEERS).get(
        sector,
        SECTOR_PEERS["Technology"] if is_indian else US_SECTOR_PEERS["Technology"],
    )

    peers_out: List[Dict[str, Any]] = []
    for peer_sym in peer_pool:
        if peer_sym == yf_symbol:
            continue
        try:
            p_info = _run_with_timeout(lambda s=peer_sym: yf.Ticker(s).info or {}, 4.0)
            peers_out.append({
                "ticker": peer_sym.replace(".NS", "").replace(".BO", ""),
                "pe_ratio": _round_or_none(p_info.get("trailingPE")) if _round_or_none(p_info.get("trailingPE")) is not None else "N/A",
                "roe_percent": _pct_or_none(p_info.get("returnOnEquity")),
                "profit_margin_percent": _pct_or_none(p_info.get("profitMargins")),
            })
        except Exception:
            continue
        if len(peers_out) >= 3:
            break
    return peers_out


def run_fundamental_agent(ticker: str, market: str = "NSE") -> Dict[str, Any]:
    """
    Module 3: Fetches Yahoo Finance financial ratios, runs Keras ML inference when enough
    core inputs exist, flags missing/inconsistent fields explicitly, and compares peers.
    """
    yf_symbol = _format_ticker(ticker, market)
    missing_fields: List[str] = []
    warnings: List[str] = []

    try:
        info = _run_with_timeout(lambda: yf.Ticker(yf_symbol).info or {}, 6.0)
    except Exception as exc:
        logger.warning("Fundamental info fetch failed for %s: %s", yf_symbol, exc)
        return {
            "status": "error",
            "symbol": yf_symbol,
            "message": "The data is insufficient for this particular company.",
            "missing_fields": ["trailingPE", "revenueGrowth", "earningsGrowth", "debtToEquity"],
            "warnings": [str(exc)],
        }

    if not info:
        return {
            "status": "error",
            "symbol": yf_symbol,
            "message": "The data is insufficient for this particular company.",
            "missing_fields": ["trailingPE", "revenueGrowth", "earningsGrowth", "debtToEquity"],
            "warnings": ["Empty company info payload returned."],
        }

    pe_raw = _to_finite_float(info.get("trailingPE"))
    peg_raw = _to_finite_float(info.get("pegRatio"))
    rev_growth_raw = _to_finite_float(info.get("revenueGrowth"))
    earn_growth_raw = _to_finite_float(info.get("earningsGrowth"))
    dte_raw = _to_finite_float(info.get("debtToEquity"))
    roe_raw = _to_finite_float(info.get("returnOnEquity"))
    margin_raw = _to_finite_float(info.get("profitMargins"))
    pb_raw = _to_finite_float(info.get("priceToBook"))

    if pe_raw is None:
        missing_fields.append("trailing_pe")
    elif pe_raw < 0:
        warnings.append("Trailing P/E is negative (trailing earnings loss).")

    if rev_growth_raw is None:
        missing_fields.append("revenue_growth")
    if earn_growth_raw is None:
        missing_fields.append("earnings_growth")
    if dte_raw is None:
        missing_fields.append("debt_to_equity")
    elif dte_raw < 0:
        warnings.append("Debt-to-Equity is negative; review equity balance.")

    if roe_raw is None:
        missing_fields.append("return_on_equity")
    if margin_raw is None:
        missing_fields.append("profit_margin")
    if pb_raw is None:
        missing_fields.append("price_to_book")

    ratios = {
        "pe_ratio": _round_or_none(pe_raw),
        "peg_ratio": _round_or_none(peg_raw),
        "revenue_growth_percent": _pct_or_none(rev_growth_raw),
        "earnings_growth_percent": _pct_or_none(earn_growth_raw),
        "profit_margin_percent": _pct_or_none(margin_raw),
        "debt_to_equity": _round_or_none(dte_raw / 100.0, 4) if dte_raw is not None else None,
        "roe_percent": _pct_or_none(roe_raw),
        "pb_ratio": _round_or_none(pb_raw),
    }

    populated_count = sum(1 for v in ratios.values() if v is not None)
    if populated_count == 0:
        return {
            "status": "error",
            "symbol": yf_symbol,
            "message": "The data is insufficient for this particular company.",
            "missing_fields": missing_fields,
            "warnings": warnings or ["No valid financial ratios available."],
        }

    # Run ML inference with sensible neutral fallbacks only for missing model inputs
    ml_pe = pe_raw if pe_raw is not None else 20.0
    ml_peg = peg_raw if peg_raw is not None else 1.5
    ml_rev_g = rev_growth_raw if rev_growth_raw is not None else 0.0
    ml_earn_g = earn_growth_raw if earn_growth_raw is not None else 0.0
    ml_dte = (dte_raw / 100.0) if dte_raw is not None else 0.5

    if pe_raw is None or rev_growth_raw is None or earn_growth_raw is None or dte_raw is None:
        warnings.append(
            "Some ML model inputs were missing and defaulted neutrally; treat verdict with caution."
        )

    verdict, confidence, used_keras = _predict_fundamentals(
        trailing_pe=ml_pe,
        peg_ratio=ml_peg,
        revenue_growth=ml_rev_g,
        earnings_growth=ml_earn_g,
        debt_to_equity=ml_dte,
    )
    if not used_keras:
        warnings.append("Keras model/scaler not loaded; used baseline neutral rating.")

    sector = info.get("sector") or "Technology"
    peers_out = _fetch_peers(yf_symbol=yf_symbol, market=market, sector=sector)
    rev_growth_str = (
            f"{ratios['revenue_growth_percent']}%"
            if ratios["revenue_growth_percent"] is not None
            else "N/A"
        )
    roe_str = (
            f"{ratios['roe_percent']}%"
            if ratios["roe_percent"] is not None
            else "N/A"
        )
    margin_str = (
            f"{ratios['profit_margin_percent']}%"
            if ratios["profit_margin_percent"] is not None
            else "N/A"
        )
    pe_str = (
            str(ratios["pe_ratio"])
            if ratios["pe_ratio"] is not None
            else "N/A"
        )
    dte_str = (
            str(ratios["debt_to_equity"])
            if ratios["debt_to_equity"] is not None
            else "N/A"
        )

    summary_text = (
            f"{verdict} ({confidence}% confidence) — "
            f"P/E: {pe_str}, "
            f"Rev Growth: {rev_growth_str}, "
            f"ROE: {roe_str}, "
            f"Profit Margin: {margin_str}, "
            f"D/E: {dte_str}."
        )

    return {
            "status": "success",
            "company_name": info.get("shortName") or info.get("longName") or yf_symbol,
            "symbol": yf_symbol,
            "sector": sector,
            "ml_verdict": verdict,
            "confidence_score": confidence,
            "ratios_and_metrics": ratios,
            "peer_comparison": peers_out,
            "missing_fields": missing_fields,
            "warnings": warnings,
            "summary": summary_text,
            "explanation": summary_text,
        }


# Alias at module top level for supervisor_agent.py and agents.py imports
analyze_fundamentals = run_fundamental_agent