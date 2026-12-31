# PROJECT HANDOVER: Multi-Agent Stock Research Analyst

Written 2026-12-31, for continuing the project in Google Antigravity (or any new assistant).
Owner: Cipher (Mohd Hamza Khan), B.Tech CS & AI, GCET. Web-development **beginner**.

**How to read the status tags used in this file**

| Tag | Meaning |
|---|---|
| `[CONFIRMED]` | The user reported it working on their own machine (pasted output, screenshot, or said "done"). |
| `[BUILT, SANDBOX-TESTED]` | Code was written and tested by the previous assistant in a cloud sandbox (stub database, stub Yahoo layer, synthetic data). The user has received the files, but **has not yet confirmed** it on their machine, or confirmed only part of it. |
| `[BUILT, NOT SEEN]` | Exists in the user's repo but the previous assistant never saw the code (for example the Module 3 fundamental agent written with Gemini). Read it from the repo before relying on it. |
| `[PLANNED]` | Not implemented. A design or intention only. |

> **First instruction for the new assistant:** read the actual repository before trusting this file. The code lives on the user's machine (`C:\Users\Hamza\Projects\stock-research-analyst`, branch `hamza`). This document was written from a conversation, and the repo is the source of truth. Where this file and the repo disagree, believe the repo and tell the user.

---

## 1. Project purpose and requirements

### 1.1 What the project is
A mentor-supervised student project: an AI-powered stock research web app. A user enters a company or ticker; specialised agents (fundamental, technical, news and sentiment, risk) analyse it; a **supervisor agent built with LangGraph** coordinates them; a final **research report** (with source links, timestamps, limitations) is generated and stored.

Official project document title: *"AI-Powered Multi-Agent System for Market Analysis and Research"*, section "Multi-Agent Stock Research Analyst". It runs **8 weeks in 4 milestones**:

| Milestone | Weeks | Content |
|---|---|---|
| 1 | 1-2 | Requirements, database design, backend setup, stock search and OHLCV retrieval, data validation |
| 2 | 3-4 | Financial ratio calculations and technical indicators, individual agents (fundamental, technical, news, risk), structured agent outputs, validated calculations |
| 3 | 5-6 | Supervisor agent with LangGraph, routing, state, bounded retries, conflict detection, report generation, persistence in PostgreSQL |
| 4 | 7-8 | Dashboard, history, PDF/Markdown export, evaluation (calculation accuracy, citation quality, completion rate, response time, cost per report), deployment (HTTPS, CORS, Docker, CI) |

### 1.2 Required modules (from the project document)
1. User authentication and research workspace (registration, login, JWT, research history, saved stocks/watchlists, preferences: market and analysis period).
2. Stock search and market data (search by name/ticker, OHLCV, company profile and financial statements, record data source and retrieval timestamp, validate missing values/duplicates/inconsistencies, support NSE/BSE/NASDAQ/NYSE).
3. Fundamental Analysis Agent (revenue and earnings, profitability, debt, P/E, P/B, ROE, historical and peer comparison, flag missing/inconsistent data).
4. **Technical Analysis Agent** (price trend, SMA, EMA, RSI, MACD, historical volatility, price and indicator charts, predefined technical conditions). *The document states: indicators describe the past and are not guaranteed predictions.*
5. News and Sentiment Agent (recent news from permitted sources, official announcements, event summaries, positive/negative/neutral classification, source links and dates, conflicting reports).
6. Risk Analysis Agent (volatility, maximum drawdown, financial and sector risks, **conflicting findings across agents**, missing/outdated info, scenarios, uncertainty).
7. Supervisor Agent (LangGraph): plan, assign, track, validate structured output, handle failures, **bounded retries**, detect conflicts, trigger the report. It **must never invent data** when an agent fails; it marks the analysis unavailable.
8. Report generation: overview, fundamental, technical, news, risk, conflicts, sources and timestamps, limitations; Markdown or PDF download. **The report must separate facts, calculated metrics, and AI-generated interpretation.**
9. Dashboard and research history.
10. Testing, integration, deployment (pytest, numerical validation against independent references, agent routing tests, retry tests, API keys in env vars, Docker, GitHub Actions, HTTPS/CORS/logging).

### 1.3 Mentor's working instructions (not in the PDF, given verbally and relayed by the user)
- **Every agent gets its own small static dataset** to train an ML model: find a dataset, preprocess it in a **Jupyter notebook**, **80/20 train/test split**, compare **3-4 algorithms** (for example KNN, Logistic Regression), save the best, same process as Module 3.
- At runtime the agents then use the **Yahoo Finance API live** (mentor insisted on Yahoo Finance for all company data).
- Module 4 extras requested later: **multiple watchlists per user**; companies in a watchlist **"labelled" per company via LangGraph** (deferred, see section 12); the price indicator should show a **predicted future price plus the historical graph**; **alerts** about predicted growth (the user clarified: an alert means a clear "this is only a prediction and can be wrong" notice); prediction horizon **1 week to 1 month**.
- The user reported the mentor said accuracy "should be above 80%". See unresolved question U1: this is not achievable honestly for price-direction prediction.

---

## 2. Architecture and technology stack

```
React (Vite) + Tailwind + Plotly  --axios, Bearer JWT-->  FastAPI  --SQLAlchemy-->  PostgreSQL
                                                         |
                                                         +-- services/market_data.py  --yfinance-->  Yahoo Finance
                                                         +-- app/analysis/*  (pure pandas/numpy indicators and analysis)
                                                         +-- ml/models/*.joblib  (scikit-learn models trained in notebooks)
                                                         +-- [PLANNED] LangGraph supervisor + agents
```

| Layer | Technology |
|---|---|
| Language | Python 3.13 (`C:\Python313`) |
| Backend | FastAPI, Pydantic v2, SQLAlchemy (`postgresql+psycopg2://`), uvicorn |
| Auth | JWT (PyJWT), bcrypt, Bearer token stored in `localStorage` |
| Database | PostgreSQL 18 (`psql 18.6`) |
| Frontend | React with Vite, Tailwind CSS, react-router, axios, Plotly (`plotly.js-dist-min` imported **directly**, not via react-plotly) |
| Market data | `yfinance` (Yahoo Finance) |
| Analysis | pandas, numpy |
| ML | scikit-learn, joblib, matplotlib, Jupyter (`notebook`, `ipykernel`) |
| Tests | pytest |
| OS / tools of the user | Windows 11, PowerShell, VS Code, Git, GitHub |
| Repo | `C:\Users\Hamza\Projects\stock-research-analyst` (`backend\`, `frontend\`), working branch **`hamza`** |
| Not yet used | LangGraph, an LLM, a news API, Docker, GitHub Actions, deployment |

Virtual environment: `backend\venv`. Frontend routes (`frontend/src/App.jsx`, confirmed): `/` Landing, `/login`, `/register`, `/dashboard` (protected), `/market` (protected). `ProtectedRoute` is in `src/components/`.

---

## 3. Decisions made and why

### Process and working style (important for the new assistant)
- The user is a **beginner**. They asked: *explain what and why first, then give code; they run it and report back*. When short on time (presentations to a mentor), they ask for "brief and simple" answers. Keep step-by-step instructions for Windows, with exact folders and commands.
- Deadlines are tight and driven by meetings with the mentor. The user repeatedly asked to "finish fast" and leave unnecessary parts for later.
- The user pastes errors and screenshots; most failures so far were small mistakes (typos, missing files, indentation).

### Technical decisions
| Decision | Why |
|---|---|
| Bearer JWT in `localStorage` (not HTTP-only cookie) | Fastest to build on day 1. The Module 1 guide prefers cookies, so **moving to HTTP-only cookies plus CSRF protection is a hardening task** (see section 13). |
| JWT payload holds only `user_id` and `exp` | Guide: no sensitive data in the token; the backend derives identity from the verified token, never from a `user_id` sent by the browser. |
| `yfinance` as the single data source | Mentor requirement. Provider failures are mapped to HTTP 502, "no data" to 404. Every response carries `source` and `retrieved_at`. |
| Technical analysis always fetches **5 years** of history and trims to the requested period afterwards | The 200-day SMA needs 200 days of warm-up. Fetching only 1M would leave every average empty. The history call is cached for about 5 minutes. |
| EMA seeded with the SMA of the first N closes (TA-Lib style), alpha = 2/(N+1) | Standard textbook definition; verified against hand calculations and an independent pandas `ewm` reference. |
| RSI uses Wilder smoothing (first average = simple mean of first 14 changes) | Standard definition. Checked against a published worked example (within 0.1, because that sheet rounds intermediate steps) and against exact fraction arithmetic (exact match). |
| Trend verdict is **rule-based scoring** (6 checks), not ML | Transparent and explainable to a mentor. "Unavailable" checks are not scored; fewer than 3 available checks gives "Mixed". |
| ML models are kept **separate** from the rule-based logic | Mentor requires a trained and compared model per agent, but short-term price movement is close to random, so the UI never presents the ML output as the verdict. |
| Honest reporting of ML results (baseline shown next to accuracy) | High accuracy on price direction usually means data leakage. The code is built to prevent leakage and has tests for it. |
| Chronological 80/20 split with a 14-day gap, per dataset; `TimeSeriesSplit(4)` for model selection on the train part only | A random split would let the model learn from the future. |
| Every `h`-th day sampled per company (h = prediction horizon) | Prevents overlapping targets. |
| Features winsorized at the 1st and 99th percentile (limits computed on the training part only for the forecast model) | Controls outliers and bad splits in the data. |
| Forecast model predicts the change **in units of recent volatility** (`log return / (volatility_20 * sqrt(h))`), then converts back to a price | Makes calm and wild stocks comparable so one model can learn from all of them. |
| Uncertainty band = 10th to 90th percentile of out-of-sample residuals from cross-validation; coverage is then measured on the test set | The band is calibrated, not guessed. A good result has about 80% coverage. |
| One model per horizon (1W=5, 2W=10, 3W=15, 1M=21 trading days); the four points are independent predictions | Simple, honest; the chart connects them with a dotted line. |
| The forecast must never break the technical page | `forecast_all` is wrapped in try/except in the router and returns `available=False` with a note on failure. |
| Missing or untrained model returns `available=False` with a note, never a fake number | Project rule: never invent data. |
| Forecast shown **on the main price chart** (no separate chart, no horizon buttons), small amber disclaimer line under it | User's explicit request. |
| "Model signal (machine learning)" card, big alert box and "How reliable is this forecast?" box **removed from the UI** | User's request; the backend still computes `analysis.ml_signal` and the reliability numbers. |
| Multiple watchlists: new `watchlists` table; `saved_stocks.watchlist_id` NOT NULL; unique `(watchlist_id, ticker)` instead of `(user_id, ticker)` | The same stock may live in two lists, but only once per list. |
| Default list "My Watchlist" is created lazily on first use; old stocks are migrated into it by SQL | Backward compatibility; existing users lose nothing. |
| Limits: 10 lists per user, 50 stocks per list, list names unique per user ignoring case, the last list cannot be deleted | Protects the Yahoo-based UI and keeps the UX simple. |
| Old endpoints `GET/POST/DELETE /watchlist...` kept compatible (default to the first list) | Dashboard and Market pages written earlier keep working without edits. |
| Manual SQL migration (`migrate_watchlists.sql`), no Alembic | Fastest for the deadline. **Consider Alembic later.** |
| LangGraph labelling of watchlist companies **deferred until the supervisor agent exists** | Agreed with the user. |

---

## 4. Files created or modified

All paths are relative to `C:\Users\Hamza\Projects\stock-research-analyst\`.

### 4.1 Modules 1 and 2 `[CONFIRMED working, pytest 13/13 passed on the user's machine]`
Not re-listed in detail because the previous assistant wrote them in earlier sessions, but they include:
`backend/app/main.py`, `database.py`, `models.py`, `schemas.py`, `deps.py`, `config`/`.env`, `routers/{auth,watchlist,preferences,research,stocks}.py`, `services/market_data.py`, `tests/`, and the frontend pages `Landing`, `Login`, `Register`, `Dashboard`, `Market`, plus components (`ProtectedRoute`, `Watchlist`, `CompanyInfo`, and others). **Inspect the repo for the exact list.**

### 4.2 Module 3: Fundamental Analysis Agent `[BUILT, NOT SEEN]`
Written by the user with **Gemini**, pushed to branch `hamza`. `routers/fundamental.py` is imported in `main.py`; the frontend has a `FundamentalAnalysis` component used on the Market page. The previous assistant has **never seen this code**. Earlier drafts it wrote (`scratchpad/m3/`) were not used. Read this code before building the supervisor, since its output schema must be wrapped as an agent result.

### 4.3 Module 4 `[BUILT, SANDBOX-TESTED]` (user confirmed subtasks 1-3 pushed; later pieces delivered and partly seen running)

Backend:

| Path | Purpose |
|---|---|
| `backend/app/analysis/__init__.py` | empty |
| `backend/app/analysis/indicators.py` | `sma`, `ema`, `add_moving_averages`, `rsi`, `macd`, `add_momentum`, `historical_volatility` |
| `backend/app/analysis/trend.py` | `ML_FEATURES`, `build_ml_features`, `analyze_trend` (6-check score, returns, 60-day log regression, golden/death cross, ML signal) |
| `backend/app/analysis/momentum.py` | `analyze_momentum`: RSI zone, MACD state, histogram trend, latest crossover |
| `backend/app/analysis/signals.py` | `analyze_signals`: volatility reading and **12 predefined conditions** |
| `backend/app/analysis/forecast.py` | `forecast_price`, `forecast_all`, models `ForecastSummary`, `HorizonPoint`, `ForecastResult` |
| `backend/app/routers/technical.py` | `GET /stocks/{ticker}/technical` (everything on one response) |
| `backend/app/routers/forecast.py` | `GET /stocks/{ticker}/forecast` (single-horizon; **no longer used by the UI**, still registered in `main.py`) |
| `backend/ml/collect_prices.py` | downloads 5y OHLCV for 30 US + 30 NSE tickers to `ml/data/yahoo_prices.csv` |
| `backend/ml/technical_trend.ipynb` | trend (up/down) model notebook |
| `backend/ml/price_forecast.ipynb` | forecast model notebook (4 horizons x 4 algorithms) |
| `backend/ml/models/` | outputs: `trend_model.joblib`, `trend_metrics.json`, `trend_algorithm_comparison.png`, `sma_ema_example.png`, `forecast_model.joblib`, `forecast_metrics.json`, `forecast_comparison.png` |
| `backend/ml/data/` | `yahoo_prices.csv`, `prices-split-adjusted.csv` (Kaggle `dgawlik/nyse`), optional `nifty50/` (Kaggle `rohanrao/nifty50-stock-market-data`) |
| `backend/tests/test_technical.py` | 16 tests: SMA, EMA, trend, no-look-ahead |
| `backend/tests/test_momentum.py` | RSI and MACD tests |
| `backend/tests/test_signals.py` | volatility and conditions tests |
| `backend/tests/test_forecast.py` | forecast math, path shape, alert text, no-look-ahead tests |
| `backend/pytest.ini` | `pythonpath = .`, `testpaths = tests` |

Frontend:

| Path | Purpose |
|---|---|
| `frontend/src/components/TechnicalAnalysis.jsx` | price + SMA/EMA toggles + **forecast on the same chart**, momentum card (RSI and MACD charts), volatility card and chart, conditions list, trend checks, limitations |
| `frontend/src/components/PriceForecast.jsx` | **obsolete: should be deleted** along with its import and tag in `Market.jsx` |

### 4.4 Multiple watchlists `[BUILT, SANDBOX-TESTED: 14 backend tests plus a headless-browser test with a fake API; migration SQL syntax-checked with the PostgreSQL parser but NOT run against a real PostgreSQL by the assistant]`

| Path | Change |
|---|---|
| `backend/app/models.py` | new `Watchlist` model; `SavedStock.watchlist_id`; unique constraint now `(watchlist_id, ticker)` |
| `backend/app/schemas.py` | `WatchlistCreate`, `WatchlistRename`, `WatchlistOut`, `SavedStockMove`; `SavedStockCreate.watchlist_id`; `SavedStockOut.watchlist_id` |
| `backend/app/routers/watchlist.py` | list CRUD, add/move/remove stock, caps, privacy checks |
| `backend/migrate_watchlists.sql` | one-time PostgreSQL migration |
| `backend/tests/test_watchlists.py` | self-contained tests (own in-memory SQLite) |
| `frontend/src/components/Watchlist.jsx` | tabs per list, new/rename/delete list, "Move to..." menu, remembers the last list in `localStorage`; keeps the `onResearchStarted` prop |

### 4.5 Files never seen by the previous assistant (need reading)
`main.py`, `Dashboard.jsx`, `Market.jsx`, `CompanyInfo.jsx`, `FundamentalAnalysis.jsx`, `routers/{auth,preferences,research,stocks,fundamental}.py`, `services/market_data.py`, `deps.py`, `database.py`, `.env`, the older tests, and any conftest.

---

## 5. Features: completed and remaining

| Area | Status |
|---|---|
| Registration, login, JWT, protected routes, dashboard | `[CONFIRMED]` |
| Saved stocks (single watchlist), preferences (market and period), research history, market data with validation, company profile and financials, source log, 6-table schema | `[CONFIRMED]` |
| Fundamental Analysis Agent with ML (Module 3) | `[BUILT, NOT SEEN]`, pushed by the user |
| Trend analysis, SMA, EMA (subtasks 1-3) | `[CONFIRMED]` pushed to GitHub; trend model trained by the user |
| RSI, MACD, volatility, charts, 12 conditions (subtasks 4-8) | `[BUILT, SANDBOX-TESTED]`; the user pasted all files and the page was seen at least in part |
| Price forecast 1W to 1M merged into the main chart with disclaimer | `[BUILT, SANDBOX-TESTED]`; forecast model training was run by the user (they saw the page), but the printed result tables were **not** shared |
| Multiple watchlists | `[BUILT, TESTED]` (`Watchlist` model, `migrate_watchlists.sql`, `test_watchlists.py`, `Watchlist.jsx`; local PostgreSQL migration still needs to be run by user) |
| News and Sentiment Agent (Module 5) | `[BUILT, TESTED]` (`app/analysis/news.py`, `app/services/news_agent.py`, `app/routers/news.py`, `NewsAnalysis.jsx`, `tests/test_news.py`; lexicon + optional `news_sentiment_model.joblib`, no separate training notebook yet) |
| Risk Analysis Agent (Module 6) | `[BUILT, TESTED]` (`app/analysis/risk.py`, `app/services/risk_agent.py`, `app/routers/risk.py`, `RiskAnalysis.jsx`, `tests/test_risk.py`) |
| Supervisor Agent (LangGraph, Module 7) | `[BUILT, TESTED]` (`app/services/supervisor.py`, `AgentOutput` schema, parallel fan-out for fundamental/technical/news -> risk -> validation, bounded retries, persistence to `research_tasks` / `agent_results` / `source_documents`, wired to `POST /research` and `GET /research/{task_id}`, `tests/test_supervisor.py`) |
| Landing & Dashboard redesign (Hallmark Console) | `[BUILT]` (`Landing.jsx`, `Dashboard.jsx`, `Navbar.jsx`, `tokens.css`, `base.css`, `index.css`) |
| Report generation and Markdown/PDF export (Module 8) | `[BUILT, TESTED]` (`app/services/report_generator.py`, `GET /research/{task_id}/report`, `POST /research/{task_id}/report/regenerate`, `GET /research/{task_id}/report/export?format=markdown|pdf`, `tests/test_report.py`) |
| Dashboard report viewer (Module 9) | `[PLANNED]` (`ResearchHistory.jsx` "Open report" button still disabled until Module 8 exists) |
| LangGraph labelling of watchlist companies | `[PLANNED]`, deferred |
| Evaluation metrics, Docker, GitHub Actions, deployment, HTTPS, logging (Module 10) | `[PLANNED]` |

---

## 6. API endpoints

### 6.1 Seen in code `[BUILT]`
All except `/auth/*` need `Authorization: Bearer <token>`.

**Technical analysis**: `GET /stocks/{ticker}/technical?market={NSE|BSE|NASDAQ|NYSE}&period={1M|3M|6M|1Y|5Y}`
- Defaults for `market` and `period` come from the user's `UserPreference`.
- Errors: 404 (no data), 502 (Yahoo failure), 422 (invalid ticker or market).
- Response (`TechnicalOut`):
```json
{
  "period": "1Y",
  "analysis":  { "ticker","symbol","market","source","data_retrieved_at","generated_at","as_of","last_close","trading_days",
                 "trend":"Uptrend|Downtrend|Mixed","score":-6..6,"returns":[{"window":"1M","return_pct":..}],
                 "checks":[{"name","result":"bullish|bearish|neutral|unavailable","detail"}],
                 "trend_strength_r2","trend_slope_pct_per_day","latest_cross":{"kind","date","detail"},
                 "summary":[..],"limitations":[..],"ml_signal":{...} },
  "momentum":  { "rsi":{"value","zone","change_5d","detail"},
                 "macd":{"macd","signal","histogram","state","above_zero","histogram_trend","latest_cross","detail"},
                 "summary":[..],"limitations":[..] },
  "signals":   { "volatility":{"window":20,"annualized_pct","percentile_1y","level","daily_move_pct","detail"},
                 "conditions":[{"id","name","category","triggered":true|false|null,"detail"}],
                 "triggered_count","limitations":[..] },
  "forecast":  { "available":true,"as_of","last_close",
                 "points":[{"horizon":"1W","label","days","date","price","low","high","change_pct"}, ...4 items],
                 "note":null },
  "series":    [{"date","open","high","low","close","volume","sma_20","sma_50","sma_200","ema_12","ema_20","ema_26","ema_50",
                 "rsi_14","macd","macd_signal","macd_hist","vol_20"}]   // null during warm-up
}
```

**Forecast (single horizon, legacy)**: `GET /stocks/{ticker}/forecast?market=&horizon={1W|2W|3W|1M}` returns `symbol, market, source, forecast{...path, alert, quality}, history[130 closes]`. Not used by the UI.

**Watchlists** (prefix `/watchlist`; `/lists` routes are declared before `/{saved_stock_id}` so the word "lists" is not parsed as an id):

| Method and path | Purpose |
|---|---|
| `GET /watchlist/lists` | the user's lists with `item_count`; creates "My Watchlist" if none |
| `POST /watchlist/lists` `{name}` | create (limit 10; duplicate names rejected ignoring case) |
| `PATCH /watchlist/lists/{id}` `{name}` | rename |
| `DELETE /watchlist/lists/{id}` | delete list and its stocks; the last list cannot be deleted |
| `GET /watchlist?watchlist_id=` | stocks of one list (default: first list) |
| `POST /watchlist` `{ticker, watchlist_id?}` | add (ticker verified through Yahoo; limit 50 per list) |
| `PATCH /watchlist/{saved_stock_id}` `{watchlist_id}` | move to another list |
| `DELETE /watchlist/{saved_stock_id}` | remove |

**Research**: `POST /research` `{ticker}` (used by the Research button in `Watchlist.jsx`) creates a research task; the **agents are not wired to it yet** `[PLANNED]`.

### 6.2 Exist but paths not visible to the previous assistant
`/auth/register`, `/auth/login`, `/auth/me` (designed on day 1; confirmed working), preferences (GET/PUT), research history, stock search, history (OHLCV with validation report), profile, financials, source log, fundamental analysis. Open `app/routers/*.py` and `/docs` (Swagger) at `http://127.0.0.1:8000/docs` to list them.

---

## 7. Database design (PostgreSQL)

Source: `backend/app/models.py` (the latest version is the user's; seen in full).

| Table | Columns (key points) |
|---|---|
| `users` | `user_id` PK, `full_name`, `email` UNIQUE+index, `password_hash`, `created_at` |
| `watchlists` **(new)** | `watchlist_id` PK, `user_id` FK (CASCADE), `name` varchar(60), `created_at`; UNIQUE `(user_id, name)` |
| `saved_stocks` | `saved_stock_id` PK, `user_id` FK (CASCADE), **`watchlist_id` FK (CASCADE), NOT NULL (new)**, `ticker` varchar(20), `created_at`; UNIQUE `(watchlist_id, ticker)` |
| `user_preferences` | `user_id` PK/FK, `market` (default "NSE"), `default_period` (default "1Y"), `updated_at` |
| `research_tasks` | `task_id` PK, `user_id` FK, `ticker`, `market`, `requested_period`, `status` (default "Pending"), `created_at`, `completed_at` |
| `agent_results` | `result_id` PK, `task_id` FK, `agent_name`, `status`, `output_json` (JSON), `error_message`, `created_at` |
| `source_documents` | `source_id` PK, `task_id` FK (SET NULL), `user_id` FK, `source_type`, `title`, `source_url`, `published_at`, `retrieved_at`, `content_hash` |
| `research_reports` | `report_id` PK, `task_id` FK UNIQUE, `report_content`, `summary`, `limitations`, `created_at` |

**Migration `backend/migrate_watchlists.sql`** (run once, with the backend stopped; transactional and re-runnable; creates `watchlists`, adds `saved_stocks.watchlist_id`, creates "My Watchlist" for every user who already has saved stocks, moves their stocks into it, then makes the column NOT NULL and swaps the unique constraint):
```sql
BEGIN;
CREATE TABLE IF NOT EXISTS watchlists (
    watchlist_id SERIAL PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name         VARCHAR(60) NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_watchlists_user_name UNIQUE (user_id, name)
);
CREATE INDEX IF NOT EXISTS ix_watchlists_user_id ON watchlists (user_id);
ALTER TABLE saved_stocks ADD COLUMN IF NOT EXISTS watchlist_id INTEGER REFERENCES watchlists(watchlist_id) ON DELETE CASCADE;
INSERT INTO watchlists (user_id, name)
SELECT DISTINCT s.user_id, 'My Watchlist' FROM saved_stocks s
WHERE NOT EXISTS (SELECT 1 FROM watchlists w WHERE w.user_id = s.user_id AND w.name = 'My Watchlist');
UPDATE saved_stocks s SET watchlist_id = w.watchlist_id FROM watchlists w
WHERE w.user_id = s.user_id AND w.name = 'My Watchlist' AND s.watchlist_id IS NULL;
ALTER TABLE saved_stocks ALTER COLUMN watchlist_id SET NOT NULL;
ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS uq_saved_stocks_user_ticker;
ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS uq_saved_stocks_list_ticker;
ALTER TABLE saved_stocks ADD CONSTRAINT uq_saved_stocks_list_ticker UNIQUE (watchlist_id, ticker);
CREATE INDEX IF NOT EXISTS ix_saved_stocks_watchlist_id ON saved_stocks (watchlist_id);
COMMIT;
```
Note: how tables were originally created in this project (a `create_all` call or a script) was not re-checked; `create_all` does **not** alter existing tables, which is why the migration is manual.

---

## 8. LangGraph agent workflows `[BUILT, TESTED]`

Implemented in `backend/app/services/supervisor.py` using `langgraph` (`StateGraph(ResearchState)`):
- `START` fans out in parallel to `run_fundamental`, `run_technical`, and `run_news`.
- Each node runs with `_run_with_retries(..., max_retries=2)` (3 total attempts on transient errors; `NoDataError` immediately marks `"unavailable"` without retrying) and validates into `AgentOutput` (`agent_name`, `status`, `data`, `sources`, `limitations`, `error_message`, `attempts`, `generated_at`).
- All three fan in to `run_risk`, which receives `fundamental_result["data"]`, `technical_result["data"]["analysis"]`, and `news_result["data"]`, plus 5Y price history, to compute drawdown, risk flags, and cross-agent conflicts.
- `validate_and_summarize` marks `task_status = "Completed"` if at least one agent returned `"ok"` (supporting partial-failure runs), or `"Failed"` if none succeeded.
- `execute_research_task(db, task)` updates `research_tasks` (`Processing` -> `Completed`/`Failed` + `completed_at`), inserts 4 `agent_results` rows, and persists deduplicated `source_documents` linked to `task_id`.
- Wired to `POST /research` and `GET /research/{task_id}` (`ResearchTaskDetailOut`) in `backend/app/routers/research.py`.
- **Remaining limitations:** Report generation (`research_reports` + Markdown/PDF export, Module 8) and LLM-based narrative synthesis are not yet wired; `POST /research` runs synchronously in the request lifecycle (fine for single-stock analysis, but a background queue may be needed if slow LLM calls are added later).

### 8.3 Watchlist labelling `[PLANNED, deferred]`
Intended meaning (agreed to be unclear, see U2): a small LangGraph graph that runs per company in a watchlist and attaches a label (for example sector or trend verdict). Build only after the supervisor exists.

---

## 9. Bugs encountered and fixes applied

| # | Problem | Cause | Fix | Status |
|---|---|---|---|---|
| 1 | `psql` not recognised | PostgreSQL `bin` not on PATH | add it to PATH; confirmed `psql (18.6)` | `[CONFIRMED]` |
| 2 | App would not connect to DB | empty `database.py` and empty `.env`; missing psycopg driver | filled both files; `postgresql+psycopg2://` URL; installed `psycopg2-binary` | `[CONFIRMED]` |
| 3 | `models.py` SyntaxError | typo in the user's file | corrected | `[CONFIRMED]` |
| 4 | Preferences import error | wrong import in router | corrected | `[CONFIRMED]` |
| 5 | `plotly` import error in the frontend | wrong package or import style | use `plotly.js-dist-min` directly | `[CONFIRMED]` |
| 6 | Sign-in stuck on "Signing in" | **indentation error** in the frontend code | fixed indentation | `[CONFIRMED]` |
| 7 | Venv not activating | PowerShell activation steps | `venv\Scripts\activate` (or `.\venv\Scripts\Activate.ps1`) | `[CONFIRMED]` |
| 8 | Notebook `IndexError: single positional indexer is out-of-bounds` in the NIFTY-50 loader | one file in `ml/data/nifty50` had the right columns but zero rows | skip empty files (`if d.empty: continue`); the generator scripts include it | `[CONFIRMED]` |
| 9 | Backend crash `ImportError: cannot import name 'forcast'` (and login showed "Cannot reach the server") | typo `forcast` in `main.py` line 6 | rename to `forecast` everywhere; the file must be `routers/forecast.py` | `[CONFIRMED fixed by user's next run]` |
| 10 | Backend crash `No module named 'app.analysis.signals'` | `signals.py` not copied into `app/analysis/` | re-sent the file; user to place it | the user was told; not explicitly confirmed afterwards |
| 11 | Sandbox: tests appeared to still fail after reverting a deliberate break | stale bytecode cache | removed `__pycache__` and `.pytest_cache` | sandbox only |
| 12 | Sandbox: first watchlist rename test failed | test bug (the default list was not created before the test) | test corrected | sandbox only |
| 13 | A mutation check showed the forecast path-shape was untested | missing test | added `test_centre_line_grows_evenly_towards_the_prediction` | sandbox only |
| 14 | Forecast labels overlapped on the 1-year chart | long labels | short labels (1W, 2W, ...) with alternating positions | `[BUILT]` |

Test results seen by the user: pytest **13 passed** (Modules 1-2). Trend model result (user pasted): see section 10. Sandbox-only counts: 59 backend tests for Module 4 plus forecast, 14 for watchlists, 7 endpoint tests (not part of the repo).

---

## 10. Current development status (2026-12-31)

**Where things stand:** Modules 1-3 are complete. Module 4's eight subtasks, the forecast, and multiple watchlists have all been **delivered as code**. The user had pasted the Module 4 files and saw the page working in parts (they described the forecast chart, buttons and alert box before asking for changes), then asked for the merge of the forecast into the main chart, which was delivered. The **multiple-watchlist package was delivered last and has not been confirmed**.

**Pending user verification (do these first)**
1. Back up the database, then run `backend\migrate_watchlists.sql`.
2. Run `pytest -v` (the old watchlist tests may need one updated expectation: the duplicate message is now `Already in your watchlist "<list name>"`).
3. Open the Dashboard: lists, add, move, rename, delete.
4. Delete `PriceForecast.jsx` and its import and tag from `Market.jsx`.
5. Commit and push to `hamza` (check `git status` first: no `venv`, `node_modules`, `.env`, or large CSVs).

**Trend model result (`[CONFIRMED]`, user pasted):** best by cross-validation was Logistic Regression; test accuracy **0.5222** against a majority-class baseline of **0.5228** (-0.1 points). It predicts "up" for about 96% of rows. This is the expected result for 5-day direction. The previous assistant told the user this honestly and explained that 80% would indicate leakage.

**Forecast model result:** the notebook prints, for each horizon, a table of four algorithms (CV error, test error), the "no change" error, direction accuracy, and band coverage. The user did **not** paste these. On synthetic random-walk data the model matched the naive guess and the 80% band covered 79-81% of outcomes, which is the correct behaviour. Real-data numbers are unknown.

**Not tested against reality by the previous assistant:** live Yahoo data through the real `market_data.fetch_history`, the real `deps.py`/`database.py`, a real PostgreSQL migration, and the user's real notebooks' printed output.

---

## 11. Exact setup and run instructions (Windows 11, PowerShell)

**Prerequisites:** Python 3.13, Node.js, PostgreSQL 18, Git, VS Code.

**Backend**
```powershell
cd C:\Users\Hamza\Projects\stock-research-analyst\backend
venv\Scripts\activate                     # or .\venv\Scripts\Activate.ps1
pip install -r requirements.txt           # make sure it also lists: scikit-learn joblib matplotlib notebook ipykernel yfinance pandas numpy pytest
uvicorn app.main:app --reload             # http://127.0.0.1:8000/docs
```
`backend\.env` must define the database URL (`postgresql+psycopg2://USER:PASSWORD@localhost:5432/DBNAME`), the JWT secret, and the token expiry. **The exact variable names were not re-checked; read `app/config`/`deps.py`/`database.py`.** Never commit `.env`.

**Frontend**
```powershell
cd C:\Users\Hamza\Projects\stock-research-analyst\frontend
npm install
npm run dev                               # Vite dev server, normally http://localhost:5173
```
`frontend/src/api.js` (seen): axios instance with `baseURL: 'http://127.0.0.1:8000'`, attaches `Bearer <localStorage.token>`, on 401 (except `/auth/login`) clears the token and redirects to `/login`, and exports `getErrorMessage(error)` (returns "Cannot reach the server. Is the backend running?" when there is no response).

**Database**
```powershell
pg_dump -U postgres -d YOUR_DB_NAME -f backup_before_watchlists.sql
psql -U postgres -d YOUR_DB_NAME -f migrate_watchlists.sql
```

**Train the models (Jupyter, always start from `backend\ml`, otherwise `from app.analysis...` fails)**
```powershell
cd C:\Users\Hamza\Projects\stock-research-analyst\backend
venv\Scripts\activate
python ml\collect_prices.py               # once, about 2 minutes, writes ml\data\yahoo_prices.csv
cd ml
jupyter notebook                          # open technical_trend.ipynb, then price_forecast.ipynb: Restart & Run All
```
Also needed in `backend\ml\data\`: `prices-split-adjusted.csv` (Kaggle `dgawlik/nyse`). `nifty50\` is optional. After training, **restart uvicorn** so `forecast_model.joblib` is reloaded (it is cached by file modification time).

**Tests**
```powershell
cd backend ; venv\Scripts\activate ; pytest -v
```

**Git:** branch `hamza`. `git add . ; git commit -m "..." ; git push origin hamza`.

---

## 12. Next steps in priority order

1. **Close out Module 4:** the five verification items in section 10; send the notebook output tables to the mentor discussion.
2. **Resolve U1 with the mentor** (accuracy expectation and ML target) before training anything else.
3. **Read the Module 3 code and unify agent output schemas.** Define a common `AgentOutput` (status, data, sources, limitations, generated_at) for all agents, because the supervisor and report depend on it.
4. **News and Sentiment Agent:** choose a permitted news source reachable from Yahoo/`yfinance` or an RSS/API source; need a small labelled financial-sentiment dataset for the notebook (candidate: a public Financial PhraseBank-style Kaggle dataset, **not verified**); 80/20 split, 3-4 classifiers (for example TF-IDF with Logistic Regression, Naive Bayes, Linear SVM, Random Forest); output positive/negative/neutral with source URL and publication date; flag conflicting reports; never fabricate news; store `source_documents`.
5. **Risk Analysis Agent:** maximum drawdown, volatility (reuse `historical_volatility`), sector and financial risk flags, cross-agent conflict detection, missing/outdated data, scenarios; its own small dataset and trained model per mentor.
6. **Supervisor with LangGraph** (section 8.2): state, parallel nodes, bounded retries, validation, persistence to the four research tables, wire to `POST /research`, update task status.
7. **Report generation:** Markdown first, PDF second; sections per the project document; label facts vs metrics vs AI interpretation; sources and timestamps; limitations; endpoint to download.
8. **LangGraph labelling of watchlist companies** (after step 6; clarify U2).
9. **Dashboard redesign** (user request, after Module 4): a separate column per agent, more details and watchlists on the dashboard, research history with reports. Suggested first step: agree a layout (one summary card per stock) with the user before coding.
10. **Evaluation and hardening:** calculation accuracy against independent references (already done for indicators), citation coverage/correctness, completion rate, response time, cost per report; move auth to HTTP-only cookies plus CSRF; Alembic migrations; pin `requirements.txt`; logging; CORS and HTTPS; Docker Compose; GitHub Actions; deploy.

---

## 13. Important code snippets and details needed to continue

### 13.1 Indicator definitions (`app/analysis/indicators.py`)
```python
def sma(close, window):   # rolling mean; first window-1 rows are NaN
    return close.rolling(window=window, min_periods=window).mean()

def ema(close, window):   # alpha = 2/(window+1); seed = SMA of the first `window` closes at row window-1; earlier rows NaN
    ...

def rsi(close, window=14):   # Wilder: first avg = simple mean of first `window` changes, then avg = (prev*(w-1)+today)/w
    # RS = avg_gain / avg_loss; RSI = 100 - 100/(1+RS); loss==0 -> 100 (or 50 if no movement); first value at row `window`

def macd(close, fast=12, slow=26, signal=9):   # line = EMA(fast)-EMA(slow); signal = EMA(signal) of the VALID part of the line; hist = line - signal
def historical_volatility(close, window=20, trading_days=252):   # std(ddof=1) of daily log returns * sqrt(252) * 100
```

### 13.2 Trend verdict (`trend.py`)
Six checks, each bullish (+1), bearish (-1), neutral (0) or unavailable (not scored): price vs SMA50, price vs SMA200, SMA50 vs SMA200, SMA20 direction over 10 days, EMA12 vs EMA26, 3-month return. Score >= +3 gives **Uptrend**, <= -3 **Downtrend**, otherwise **Mixed**; fewer than 3 available checks gives **Mixed**. Also: 60-day log-price regression (slope in %/day and R-squared), latest golden/death cross, period returns 1M=21, 3M=63, 6M=126, 1Y=252 trading days.

### 13.3 ML features and target (`trend.py`, shared by both models)
```python
ML_FEATURES = ["ret_5","ret_20","ret_60","price_to_sma20","price_to_sma50","sma20_to_sma50",
               "sma20_slope_5","ema12_to_ema26","volatility_20","volume_ratio_20"]
# build_ml_features(df) needs columns close and volume sorted oldest first; every value uses only past data
# (a test changes future rows and asserts earlier features do not change)
```
- Trend model target: is `close[t+5]` higher than `close[t]`? Metrics file: `ml/models/trend_metrics.json`; model: `trend_model.joblib`.
- Forecast model target: `z = ln(close[t+h]/close[t]) / (volatility_20 * sqrt(h))`, `h in {5,10,15,21}`; algorithms: Ridge, KNN (k=50), Decision Tree (depth 4, min leaf 100), Random Forest (100 trees, depth 5, min leaf 100); selected by lowest cross-validation MAE; saved as `{"models": {h: pipeline}, "clip_lo": {...}, "clip_hi": {...}}`.

### 13.4 Forecast conversion (`forecast.py`)
```python
scale = vol * sqrt(days)                  # vol = volatility_20 (daily std of returns)
r     = clip(z * scale, -3*scale, 3*scale)
price = last * exp(r)
low   = last * exp(r + z_lo * scale)      # z_lo, z_hi = 10th/90th percentile of CV residuals, stored per horizon in forecast_metrics.json
high  = last * exp(r + z_hi * scale)
path  = business days after as_of (weekends skipped, holidays NOT); centre = last*exp(r*t/days); band widens with sqrt(t)
```
`forecast_all(df)` calls `forecast_price` for 1W, 2W, 3W, 1M; if any horizon is unavailable it returns `available=False` with the note. The note text when no model exists tells the user to run `ml/price_forecast.ipynb`. The disclaimer text constant `DISCLAIMER` lives in `forecast.py`; the chart shows a short amber line instead of the old alert box.

### 13.5 The 12 predefined conditions (`signals.py`)
`price_above_sma200`, `price_above_sma50`, `golden_cross` (50 crossed above 200 in the last 20 days), `death_cross`, `rsi_overbought` (>=70), `rsi_oversold` (<=30), `macd_bull_cross` (last 5 days), `macd_bear_cross`, `near_52w_high` (within 2%), `near_52w_low`, `volume_spike` (> 2x the average of the previous 20 days), `high_volatility` (20-day volatility at or above the 80th percentile of the past year). Each condition returns `triggered: true | false | null` (null = not enough data). Volatility level: high if percentile >= 80, low if <= 20, else normal.

### 13.6 Calling pattern in the router (`technical.py`)
```python
history = market_data.fetch_history(ticker, market, "5Y")           # NoDataError -> 404, ProviderError -> 502
analysis, df = analyze_trend(history, ticker.strip().upper(), history["symbol"], market)
momentum, df = analyze_momentum(df)
signals,  df = analyze_signals(df)
try:    forecast = forecast_all(df)
except Exception: forecast = ForecastSummary(available=False, note="The forecast could not be calculated for this stock.")
view = df.iloc[-SHOW_DAYS[period]:] if SHOW_DAYS[period] else df   # trim AFTER computing indicators
```

### 13.7 Frontend patterns
- Always call the backend through the shared `api` instance; show errors with `getErrorMessage`.
- Plotly is used imperatively: `Plotly.newPlot(ref.current, traces, layout, {responsive:true,displaylogo:false})` inside `useEffect`, with `Plotly.purge` in the cleanup.
- Market page passes `symbol={selected.symbol} market={selected.market}`; `period` was left as a placeholder in the first instruction and the user used `period={selected.period}` (probably `undefined`, which makes the backend fall back to the user's saved default period; works, but does not follow the page's period buttons). **Check and decide.**
- Tailwind class style: dark slate cards `rounded-xl bg-slate-800 p-6`, emerald accents.

### 13.8 Watchlist backend behaviour worth knowing
`_first_list()` creates "My Watchlist" lazily; `_own_list()` returns 404 for lists belonging to other users (privacy); list deletion explicitly deletes its stocks first; `verify_ticker()` (unchanged from Module 2) calls Yahoo for the user's preferred market, then falls back to NASDAQ for non-US markets. In the repo the user must also keep the same ticker format as their provider (for example `.NS` for NSE).

---

## 14. Unresolved questions and context a new assistant needs

**Unresolved questions**
- **U1: Mentor's "accuracy above 80%".** The 5-day direction model scored 52.2% (baseline 52.3%). An honest 80% is not achievable for this target; a result that high would signal leakage. Options already proposed to the user: (a) predict **volatility regime** (high vs low next 20 days; volatility clusters, 65-75% is plausible), which also fits subtask 6; (b) longer horizons (still about 55%); (c) label the *current* trend from indicators (90%+, but circular, so it must not be presented as a prediction). The user was to ask the mentor which target she accepts. **Not answered yet.**
- **U2: "Labelled in LangGraph".** Whether the label means sector, a trend verdict, or something else. Deferred.
- **U3: Alerts.** The user said an alert is only the "this can be wrong" notice. If the mentor later wants real alert rules (thresholds, notification delivery), nothing exists yet.
- **U4:** Which LLM, which news provider (and whether paid APIs are allowed), and where to deploy are undecided.
- **U5:** How `POST /research` and the research-history UI behave today (status values, what the "Research" button produces) was not re-inspected. Check before building the supervisor.
- **U6:** What the Module 3 (Gemini) output schema looks like.
- **U7:** `main.py` still registers the legacy `forecast` router. Decide whether to keep or remove it (and remove its tests if so).

**Known limitations / technical debt**
- Forecast dates ignore market holidays; each horizon is predicted independently (the four points can be non-monotonic).
- Training data mixes Kaggle NYSE (2010-2016, split-adjusted) with 5-year Yahoo data (auto_adjust=False); distribution shift is possible. The notebooks clean obvious errors (duplicates, non-positive prices, high<low, companies with >50% one-day moves, fewer than 120 days).
- `analysis.ml_signal` (trend model) is still computed in the API but hidden in the UI.
- The trend and forecast notebooks are generated from Python scripts in the old sandbox (`make_notebook4.py`, `make_notebook_forecast.py`); only the `.ipynb` files matter now.
- No Alembic; schema changes are hand-written SQL.
- `requirements.txt` may be missing the new ML/notebook packages: verify.
- Large CSVs in `backend/ml/data/` should be in `.gitignore`.
- Tokens in `localStorage` are exposed to XSS; the Module 1 guide prefers HTTP-only cookies.

**Behavioural rules the new assistant should keep following**
1. Do not invent data. When something is unavailable, say so (project requirement, and the supervisor must do the same).
2. Do not present indicators or forecasts as guaranteed predictions; keep the disclaimer. Report model accuracy next to its baseline.
3. Distinguish **facts**, **calculated metrics**, and **AI interpretation** in every report.
4. Test numerics against independent references; add a no-look-ahead test for anything that uses time series features.
5. Explain beginner-friendly: what a step is, why, then the exact Windows command or file location. Give files complete (the user pastes and replaces whole files), name the destination folder, and say what to expect after running.
6. When the user is rushing before a mentor meeting, give a short plain-language summary ("what to tell your mentor").
7. Be explicit about what was tested in a sandbox versus on the user's machine.
