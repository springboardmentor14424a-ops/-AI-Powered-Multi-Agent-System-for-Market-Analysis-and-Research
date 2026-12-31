# Evaluation Report — Multi-Agent Stock Research Analyst

**Execution Date:** 2026-12-31T09:44:16Z  
**Evaluation Script:** `backend/scripts/run_evaluation.py`  
**Metrics Endpoint:** `GET /research/metrics` (`backend/app/services/evaluation.py`)

---

## 1. Evaluation Sample & Data Sources
- **Representative Sample (4 Stocks across US & Indian Exchanges, `1Y` period):**
  1. `AAPL` (`NASDAQ`) — US Large-Cap Technology
  2. `MSFT` (`NASDAQ`) — US Large-Cap Technology
  3. `TCS.NS` (`NSE`) — India Large-Cap IT Services
  4. `INFY.NS` (`NSE`) — India Large-Cap IT Services
- **Error-Recovery Sample:** `AAPL` (`NASDAQ`) run with `simulate_mode="transient_news_retry"` to verify bounded retry recovery.
- **Data Sources:** Live Yahoo Finance market data, company profiles, financial statements, and news via `yfinance`.

---

## 2. Measured Evaluation Metrics

| Metric | Measured Value | Methodology / Source |
|---|---|---|
| **Calculation accuracy** | **100% pass** across reference test suite | Verified in `test_fundamental.py`, `test_technical.py`, `test_momentum.py`, `test_signals.py`, `test_risk.py` against hand calculations, `numpy`, and `pandas.ewm` |
| **Citation validity** | **100.0%** | Percentage of persisted `SourceDocument` rows with non-empty title, `retrieved_at`, and valid `http(s)` URL |
| **Citation coverage (claim-level)** | **Unavailable (automated NLP check)** | Persisted sources (`12` per stock) back each section, but automated sentence-to-source NLI verification is not implemented |
| **Agent completion rate** | **100.0%** (`20/20` agent runs) | `AgentResult.status == "ok"` across all 4 agents on all 5 tasks |
| **Task completion rate** | **100.0%** (`5/5` tasks) | `ResearchTask.status == "Completed"` |
| **Error recovery** | **PASS (`try 2/3`)** | `transient_news_retry` recovered on attempt `2` of `3`; `NoDataError` degrades to `unavailable` without fabricating data |
| **Report generation latency** | **Avg: `3,865.2 ms` \| P95: `9,431 ms`** | Measured end-to-end wall time (`created_at` to `completed_at`) across the 5 tasks |
| **Cost per report** | **`$0.00`** | Deterministic Python rules + local scikit-learn `.joblib` models; zero external LLM API calls |
| **Report completeness** | **100.0%** (`9/9` sections) | All 9 required Markdown sections verified present in every generated `ResearchReport` |

---

## 3. Per-Stock Live Breakdown

| Ticker | Market | Wall Time | Fundamental | Technical | News | Risk | Sources | Sections |
|---|---|---|---|---|---|---|---|---|
| `AAPL` | `NASDAQ` | `9,298 ms` | `ok` (`9,238 ms`) | `ok` (`7,159 ms`) | `ok` (`2,251 ms`) | `ok` (`17 ms`) | 12 | `9/9` |
| `MSFT` | `NASDAQ` | `3,396 ms` | `ok` (`3,360 ms`) | `ok` (`1,700 ms`) | `ok` (`1,031 ms`) | `ok` (`14 ms`) | 12 | `9/9` |
| `TCS.NS` | `NSE` | `2,786 ms` | `ok` (`2,740 ms`) | `ok` (`593 ms`) | `ok` (`250 ms`) | `ok` (`22 ms`) | 12 | `9/9` |
| `INFY.NS` | `NSE` | `1,458 ms` | `ok` (`1,417 ms`) | `ok` (`506 ms`) | `ok` (`356 ms`) | `ok` (`15 ms`) | 12 | `9/9` |

---

## 4. Known Limitations
1. **Live Provider Dependency**: Latency depends on Yahoo Finance response times (`AAPL` cold fetch took `9.3 s` vs. `1.5–3.4 s` for subsequent stocks).
2. **Claim-Level Citation Coverage**: Automated NLI-based claim-to-URL verification is not implemented; `citation_validity_pct` measures structural validity of persisted `SourceDocument` records.
3. **ML Direction Accuracy**: As documented in [PROJECT_HANDOVER.md](file:///c:/Users/Hamza/Projects/stock-research-analyst/PROJECT_HANDOVER.md), 5-day price-direction accuracy (`52.22%`) is near the majority-class baseline (`52.28%`), so rule-based indicators and calibrated uncertainty bands are used instead of presenting ML direction as a verdict.
