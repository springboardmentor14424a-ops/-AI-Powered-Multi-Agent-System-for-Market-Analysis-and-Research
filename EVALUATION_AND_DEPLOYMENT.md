# Milestone 4: Evaluation, Deployment, Limitations & Future Enhancements

## 1. Automated Testing Results

### Backend Test Suite (`pytest`)
Executed across all 5 test modules on Python 3.12 against live PostgreSQL and market data APIs:
- **Total Passed**: **46 / 46** (`0 failed`, `0 skipped`)
  - `tests/test_financial_ratios.py` (19 tests): P/E, EPS, ROE, Debt-to-Equity, Current Ratio, Net Profit Margin, ROA validation, zero-division guards, and live AAPL statement computation.
  - `tests/test_technical_indicators.py` (9 tests): SMA (20/50/200), EMA (12/26/50), Wilder RSI (14), MACD (12/26/9), and Plotly multi-pane JSON chart generation.
  - `tests/test_agents.py` (7 tests): Symbol validation, drawdown/beta math, sentiment scoring, FastAPI endpoints (`/fundamental`, `/technical`, `/news-sentiment`, `/sentiment`, `/risk`, `/all`, `/supervisor`, `/validate`, `/report`, `/report/download`, `/history`), 1-week forecast validation, and synthetic conflict detection.
  - `tests/test_reliability_and_evaluation.py` (7 tests): Security headers & `/health/ready`, simulated `yfinance` / Finnhub API failure recovery, 400/404 invalid input resilience, independent calculation correctness (`100%`), latency/cost telemetry, and live `/api/agents/evaluate` benchmark.
  - `tests/test_api.py` (4 tests): Health check, auth register/login/me, stock search, and quote/history routes.

### Frontend Test & Build Suite (`vitest` & `vite build`)
- **Vitest**: **4 / 4 passed** (`src/App.test.jsx` — Landing Page rendering, Protected Route redirect, Registration API flow, and `MultiAgentHub` multi-tab UI covering Validation & Conflicts, Report Agent `.md`/`.html`/PDF export, Source Links, Data Limitations, and Latency/Cost telemetry).
- **Production Build**: `vite build` succeeded cleanly (`2960` modules transformed, `dist/` bundle generated in `2.08s`).

---

## 2. Live System Evaluation Benchmarks

Measured via `GET /api/agents/evaluate?symbol=AAPL` and `GET /api/agents/evaluate?symbol=MSFT` on `2026-12-18`:

| Evaluation Dimension | AAPL Result | MSFT Result | Methodology |
| :--- | :---: | :---: | :--- |
| **Financial Ratio Correctness** | **100.0%** (7/7) | **100.0%** (7/7) | Closed-form independent math verification (`rel_tol=1e-4`) |
| **Technical Indicator Correctness** | **100.0%** (4/4) | **100.0%** (4/4) | Independent scalar SMA/EMA/RSI/MACD validation |
| **Citation & Source Link Quality** | **100.0%** (13/13) | **100.0%** (13/13) | Verified HTTP(S) URLs, publisher metadata, titles & timestamps |
| **Agent Output Completeness & Reliability** | **100.0%** | **100.0%** | Schema bounds, completeness & cross-agent consistency |
| **Total Task Response Time** | **4.14 s** | **2.53 s** | End-to-end LangGraph `StateGraph` wall-clock latency |
| **Task LLM Cost (Fallback Mode)** | **$0.000000** | **$0.000000** | Local ML + deterministic heuristics (no LLM charges) |
| **Estimated Cost (With Gemini API)** | **~$0.0008 / task** | **~$0.0008 / task** | Blended Gemini Flash pricing (`$0.10/1M` in, `$0.40/1M` out) |

### Measured Per-Node Latency Breakdown (`ms`)

| LangGraph Node | AAPL (`ms`) | MSFT (`ms`) |
| :--- | :---: | :---: |
| `fundamental_agent` | `1886.4` | `1320.7` |
| `technical_agent` | `1060.8` | `485.6` |
| `news_agent` | `539.0` | `216.4` |
| `risk_agent` | `328.2` | `221.3` |
| `consensus_synthesizer` (incl. 1W Forecast + Validator) | `304.8` | `271.6` |
| `report_generator` | `0.8` | `0.8` |

---

## 3. Deployment, PostgreSQL, Environment Variables, HTTPS & CORS

### Configured Production Files
- **`docker-compose.yml`**: Multi-container orchestration (`postgres:16-alpine` with `pg_isready` healthcheck, `backend` FastAPI + Uvicorn with `--proxy-headers`, and `frontend` Nginx SPA + reverse proxy).
- **`backend/Dockerfile` & `frontend/Dockerfile` + `frontend/nginx.conf`**: Production containers with reverse proxy `/api/` forwarding, security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Strict-Transport-Security`), and SPA routing fallback.
- **`render.yaml`**: Cloud Blueprint provisioning Render Managed PostgreSQL (`stockmind-db`), FastAPI Web Service (`ENABLE_HTTPS_REDIRECT=true`), and Static React Frontend.

### Environment Variables
- **Backend (`backend/.env.example`)**:
  - `DATABASE_URL`: PostgreSQL connection URI
  - `SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`
  - `GEMINI_API_KEY`, `FINNHUB_API_KEY`, `GOOGLE_CLIENT_ID`
  - `ENVIRONMENT` (`development` / `production`)
  - `CORS_ORIGINS` (comma-separated allowed origins parsed dynamically in `app/config.py`)
  - `ENABLE_HTTPS_REDIRECT` (`true` in production TLS deployments)
  - `TRUSTED_HOSTS` (host header allowlist)
- **Frontend (`frontend/.env.example`)**:
  - `VITE_API_BASE_URL`
  - `VITE_GOOGLE_CLIENT_ID`

---

## 4. Project Limitations

1. **External Market Data Dependency & Rate Limits**: Live equity prices, fundamentals, and fallback news rely on Yahoo Finance (`yfinance`) and Finnhub; upstream throttling or temporarily missing statement lines can reduce completeness or trigger retry fallbacks.
2. **Historical Window Constraint**: Technical indicators (`SMA 200`, `RSI 14`, `MACD`) and risk metrics (`Beta`, `Max Drawdown`) operate over a 1-year daily OHLCV window and do not model intraday tick order books.
3. **1-Week Forecast Horizon Limitations**: Forward 5-trading-day predictions combine cross-sectional ML regression with historical volatility cones and cannot foresee unannounced earnings shocks, M&A events, or macroeconomic surprises.
4. **Heuristic Fallback When API Keys Are Absent**: When `GEMINI_API_KEY` or `FINNHUB_API_KEY` are omitted, narrative synthesis and sentiment classification fall back to deterministic rule-based templates and financial lexicons rather than deep contextual LLM reasoning.
5. **Sequential Worker Dispatch in LangGraph**: Currently the Supervisor dispatches the 4 specialized worker agents sequentially inside the `StateGraph` (`~2.5s–4.1s` per task) rather than executing them concurrently.

---

## 5. Future Enhancements

1. **Parallel LangGraph Fan-Out (`Send` API)**: Dispatch `fundamental_agent`, `technical_agent`, `news_agent`, and `risk_agent` concurrently to cut end-to-end research latency by ~50–60%.
2. **SEC EDGAR Filing Ingestion & RAG**: Index live 10-K / 10-Q filings and earnings call transcripts into `pgvector` for citation-backed qualitative Q&A.
3. **Redis Caching Layer**: Cache quote/statement snapshots for short TTL windows (e.g., 5–15 minutes) to insulate against `yfinance` rate limits and improve repeat response times.
4. **Portfolio & Peer Comparison Mode**: Allow multi-ticker side-by-side comparison and correlation/efficient-frontier portfolio optimization.
5. **Server-Side PDF Generation & Scheduled Alerts**: Render native binary PDFs (WeasyPrint/Playwright) and add scheduled email/webhook watchlist alerts when RSI, MACD, or risk regimes breach thresholds.
