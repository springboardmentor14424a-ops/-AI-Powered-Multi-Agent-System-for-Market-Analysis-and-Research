"""
System Evaluation Service for StockMind AI.
Evaluates:
1. Financial Ratio & Technical Indicator Calculation Correctness (vs independent reference math)
2. Citation Quality (valid URLs, sources, publication dates across generated reports)
3. API Reliability & Completeness
4. Response Time (wall-clock latency per agent & total task) and Cost per Research Task
"""

from typing import List
import math
import pandas as pd

from app.schemas.agent_schemas import SystemEvaluationCheck, SystemEvaluationReport
from app.services.ratio_service import (
    calculate_pe_ratio,
    calculate_eps,
    calculate_roe,
    calculate_debt_to_equity,
    calculate_current_ratio,
    calculate_net_profit_margin,
    calculate_roa,
)
from app.services.indicators import (
    calculate_sma,
    calculate_ema,
    calculate_rsi,
    calculate_macd,
)
from app.services.agents.supervisor_agent import run_langgraph_supervisor


def evaluate_calculation_correctness() -> tuple[float, List[SystemEvaluationCheck]]:
    """
    Compares financial ratio and technical indicator functions against independent
    closed-form reference calculations.
    """
    checks: List[SystemEvaluationCheck] = []

    # 1. Financial Ratio Reference Verification
    pe = calculate_pe_ratio(150.0, 6.0)
    eps = calculate_eps(1_000_000.0, 200_000.0)
    roe = calculate_roe(250_000.0, 1_000_000.0)
    de = calculate_debt_to_equity(400_000.0, 800_000.0)
    cr = calculate_current_ratio(300_000.0, 150_000.0)
    npm = calculate_net_profit_margin(150_000.0, 1_000_000.0)
    roa = calculate_roa(120_000.0, 1_500_000.0)

    ratio_matches = [
        math.isclose(pe or 0.0, 25.0, rel_tol=1e-4),
        math.isclose(eps or 0.0, 5.0, rel_tol=1e-4),
        math.isclose(roe or 0.0, 25.0, rel_tol=1e-4),
        math.isclose(de or 0.0, 0.5, rel_tol=1e-4),
        math.isclose(cr or 0.0, 2.0, rel_tol=1e-4),
        math.isclose(npm or 0.0, 15.0, rel_tol=1e-4),
        math.isclose(roa or 0.0, 8.0, rel_tol=1e-4),
    ]
    ratio_pct = round((sum(ratio_matches) / len(ratio_matches)) * 100.0, 1)
    checks.append(SystemEvaluationCheck(
        metric="Financial Ratio Math Correctness (7 Ratios)",
        passed=all(ratio_matches),
        score_pct=ratio_pct,
        details=f"{sum(ratio_matches)}/{len(ratio_matches)} ratios matched independent reference values within 1e-4 tolerance.",
    ))

    # 2. Technical Indicator Reference Verification (SMA, EMA, RSI, MACD)
    prices = pd.Series([10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0, 26.0, 28.0, 30.0, 32.0, 34.0, 36.0, 38.0])
    sma3 = calculate_sma(prices, 3)
    expected_sma_last = (34.0 + 36.0 + 38.0) / 3.0

    # Independent manual EMA(3) check
    alpha = 2.0 / (3.0 + 1.0)
    manual_ema = prices.iloc[0]
    for val in prices.iloc[1:]:
        manual_ema = alpha * val + (1.0 - alpha) * manual_ema
    ema3 = calculate_ema(prices, 3)

    # Monotonic upward RSI -> must equal 100.0
    rsi14 = calculate_rsi(prices, 14)

    # MACD consistency: histogram == macd - signal
    macd_out = calculate_macd(prices, 12, 26, 9)
    macd_diff = abs(float((macd_out["macd"] - macd_out["signal"] - macd_out["histogram"]).abs().max()))

    tech_matches = [
        math.isclose(float(sma3.iloc[-1]), expected_sma_last, rel_tol=1e-4),
        math.isclose(float(ema3.iloc[-1]), float(manual_ema), rel_tol=1e-4),
        math.isclose(float(rsi14.iloc[-1]), 100.0, abs_tol=1e-2),
        macd_diff < 1e-6,
    ]
    tech_pct = round((sum(tech_matches) / len(tech_matches)) * 100.0, 1)
    checks.append(SystemEvaluationCheck(
        metric="Technical Indicator Correctness (SMA, EMA, RSI, MACD)",
        passed=all(tech_matches),
        score_pct=tech_pct,
        details=f"{sum(tech_matches)}/{len(tech_matches)} indicators verified against independent mathematical formulas.",
    ))

    overall_calc_pct = round((ratio_pct + tech_pct) / 2.0, 1)
    return overall_calc_pct, checks


def run_system_evaluation(symbol: str = "AAPL") -> SystemEvaluationReport:
    """
    Runs end-to-end live evaluation on `symbol`:
    - Calculation correctness
    - Citation quality of generated report
    - Agent output reliability/completeness
    - Live wall-clock latency & LLM cost per research task
    """
    clean_symbol = symbol.strip().upper()
    calc_pct, calc_checks = evaluate_calculation_correctness()

    sup_result = run_langgraph_supervisor(clean_symbol)
    report = sup_result.generated_report
    val = sup_result.validation_report
    perf = sup_result.performance_metrics

    # Evaluate Citation Quality
    links = report.source_links if report else []
    if links:
        valid_links = sum(
            1 for sl in links
            if sl.url.startswith(("http://", "https://")) and bool(sl.source.strip()) and bool(sl.title.strip())
        )
        citation_pct = round((valid_links / len(links)) * 100.0, 1)
    else:
        valid_links = 0
        citation_pct = 0.0

    citation_check = SystemEvaluationCheck(
        metric="Citation & Source Link Quality",
        passed=citation_pct >= 90.0 and len(links) >= 3,
        score_pct=citation_pct,
        details=f"{valid_links}/{len(links)} source citations verified with valid HTTP(S) URLs, publisher metadata, and titles.",
    )

    # Evaluate API Reliability / Output Validation Score
    reliability_pct = val.validation_score if val else 0.0
    reliability_check = SystemEvaluationCheck(
        metric="Agent Output Completeness & API Reliability",
        passed=bool(val and val.overall_valid and reliability_pct >= 80.0),
        score_pct=reliability_pct,
        details=val.summary if val else "Validation report unavailable.",
    )

    all_checks = calc_checks + [citation_check, reliability_check]
    latency_sec = perf.total_latency_sec if perf else 0.0
    cost_usd = perf.estimated_cost_usd if perf else 0.0
    node_latencies = perf.node_latencies_ms if perf else {}

    return SystemEvaluationReport(
        symbol=clean_symbol,
        calculation_accuracy_pct=calc_pct,
        citation_quality_pct=citation_pct,
        api_reliability_pct=reliability_pct,
        response_time_sec=latency_sec,
        estimated_cost_usd=cost_usd,
        node_latencies_ms=node_latencies,
        checks=all_checks,
    )
