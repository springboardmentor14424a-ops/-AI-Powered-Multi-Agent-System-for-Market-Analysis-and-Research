# Test Report — Multi-Agent Stock Research Analyst

**Execution Date:** 2026-12-31  
**Backend Suite:** `95 passed, 0 failed` in `15.49s` (`pytest -v`)  
**Frontend Build:** `PASS` in `3.02s` (`109` modules transformed)  
**Frontend Lint (`eslint .`):** `24 problems` (`19 errors`, `5 warnings`) — primarily `react-hooks/set-state-in-effect` and `no-unused-vars`.

---

## 1. Backend & Numerical Reference Tests

| ID | Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| `TC-BE-01` | API root & auth protection (`test_api.py`, `test_security.py`) | Protected endpoints reject missing/bad JWTs; bcrypt & JWT round-trip succeed | 10/10 tests passed | PASS |
| `TC-BE-02` | Market data symbol conversion & cleaning (`test_market_data.py`) | `.NS`/`.BO` suffixes mapped; duplicates, NaNs, and inconsistent rows removed | 3/3 tests passed | PASS |
| `TC-BE-03` | Fundamental ratio reference validation (`test_fundamental.py`) | YoY growth, margins, ROE, Debt/Equity, Asset Turnover match hand calculations; `Operating Revenue` fallback & negative equity flagged | 2/2 tests passed | PASS |
| `TC-BE-04` | Technical indicators & trend (`test_technical.py`) | SMA/EMA match `numpy`/`pandas.ewm`; no look-ahead leakage; golden cross & trend score verified | 16/16 tests passed | PASS |
| `TC-BE-05` | Momentum indicators (`test_momentum.py`) | Wilder RSI matches published worked examples & exact fractions; MACD matches EMA(12)-EMA(26); no look-ahead | 17/17 tests passed | PASS |
| `TC-BE-06` | Volatility & 12 technical conditions (`test_signals.py`) | Annualized volatility matches `numpy`; conditions trigger accurately without inventing missing data | 12/12 tests passed | PASS |
| `TC-BE-07` | Price forecast math & uncertainty bands (`test_forecast.py`) | Forecast matches independent math; no look-ahead; always includes non-guarantee warning | 14/14 tests passed | PASS |
| `TC-BE-08` | News sentiment, event detection & `source_documents` (`test_news.py`) | Sentiment, corporate events, conflicting reports, and DB source persistence succeed; empty feed is `unavailable` | 5/5 tests passed | PASS |
| `TC-BE-09` | Risk drawdown & cross-agent conflicts (`test_risk.py`) | Max drawdown matches hand calculation (`-50%` test); conflicts & missing agents handled cleanly | 3/3 tests passed | PASS |
| `TC-BE-10` | Multiple watchlists CRUD & privacy (`test_watchlists.py`) | Lazy default list, 10-list/50-stock caps, move between lists, cross-user 404 isolation | 6/6 tests passed | PASS |

---

## 2. LangGraph Agent & Report Tests

| ID | Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| `TC-AG-01` | Parallel fan-out & full DB persistence (`test_supervisor.py`) | `POST /research` persists `ResearchTask` (`Completed`), 4 `AgentResult` rows, `SourceDocument`s, and `ResearchReport` | Passed; Risk received Fundamental, Technical, and News findings | PASS |
| `TC-AG-02` | Bounded retries on transient failures (`test_supervisor.py`) | Transient `ProviderError` retried up to `MAX_RETRIES=2` (3 attempts); `NoDataError` not retried | Passed (`attempts=3` on flaky news, `attempts=1` on `NoDataError`) | PASS |
| `TC-AG-03` | Total failure handling (`test_supervisor.py`) | When all 4 agents fail, `ResearchTask.status == "Failed"` and errors are persisted | Passed | PASS |
| `TC-AG-04` | Demo failure-recovery simulation (`test_supervisor.py`) | `transient_news_retry` recovers on `2/3`; `missing_news` marks `unavailable` | Passed | PASS |
| `TC-AG-05` | Structured report, custom sections & PDF/MD export (`test_report.py`) | All 9 sections, `[FACT]`/`[CALCULATED]`/`[MODEL/AI]` tags, `?sections=` filter, `.md` & `%PDF-` export, `/research/metrics`, and 404 privacy | 3/3 tests passed | PASS |

---

## 3. Frontend Verification

| ID | Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| `TC-FE-01` | Production Vite build (`npm run build`) | Zero compilation/bundling errors across all routes and components | Built 109 modules in `3.02s` | PASS |
| `TC-FE-02` | ESLint static check (`npm run lint`) | Zero lint errors | 19 errors (`react-hooks/set-state-in-effect`, `no-unused-vars`), 5 warnings | FAIL |
| `TC-FE-03` | Public routes desktop (`1440x900`) & mobile (`390x844`) | Dark Navy tokens, Inter/JetBrains Mono, focus rings, zero horizontal overflow | Verified in browser on `/`, `/login`, `/register` | PASS |
| `TC-FE-04` | Authenticated workspace (`/dashboard`, `/market`, `/watchlist`, `/history`, `/preferences`) | All routes render and connect to backend APIs | Compiled cleanly in Vite; automated live browser walkthrough not run without active backend session | UNAVAILABLE |

---

## 4. Known Limitations & Reproduction Commands
- **Limitations**:
  - `pytest` runs against an in-memory SQLite database with mocked Yahoo Finance responses for determinism; live Yahoo Finance behavior was separately verified via `scripts/run_evaluation.py`.
  - ESLint (`npm run lint`) flags `react-hooks/set-state-in-effect` in components that reset loading state at the start of `useEffect`.
- **Reproduction Commands**:
  ```powershell
  # Backend unit & integration tests (95 tests)
  cd backend ; .\venv\Scripts\python.exe -m pytest -v

  # Live multi-stock evaluation
  cd backend ; .\venv\Scripts\python.exe scripts\run_evaluation.py

  # Frontend lint & build
  cd frontend ; npm run lint ; npm run build
  ```
