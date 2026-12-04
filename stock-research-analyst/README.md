# Multi-Agent Stock Research Analyst — Module 1
## User Authentication and Research Workspace

**Stack:** React.js + Tailwind CSS · FastAPI (Python) · PostgreSQL · SQLAlchemy · Pydantic · JWT · bcrypt

## What's implemented (maps to the Module 1 guide)

| Guide section | Where it lives |
|---|---|
| 1. User registration (name, email, password, confirm) | `backend/app/routers/auth.py`, `frontend/src/pages/Register.jsx` |
| 2. User login with clear error messages | `auth.py` (`/login`), `pages/Login.jsx` |
| 3. JWT authentication (user id + expiry only, HTTP-only cookie, CSRF protection) | `security.py`, `deps.py` |
| 4. User-specific research history (statuses, open report) | `routers/research.py`, `components/ResearchHistory.jsx` |
| 5. Saved stocks / watchlist (search, add, list, remove, start research, no duplicates) | `routers/watchlist.py`, `routers/stocks.py`, `components/Watchlist.jsx` |
| 6. Preferences: market (NSE/BSE/NASDAQ/NYSE) and period (1M/3M/6M/1Y/5Y) | `routers/preferences.py`, `components/Preferences.jsx` |
| 7. PostgreSQL tables, keys, unique constraints, indexes | `backend/app/models.py`, `database/schema.sql` |
| 8. React ↔ FastAPI ↔ PostgreSQL request flow | `frontend/src/api.js` |

### Security points from the guide
- Passwords are hashed with **bcrypt**; only `password_hash` is stored.
- Login errors are generic ("Invalid email or password") so emails can't be enumerated.
- JWT contains only `sub` (user id), `iat`, `exp` and a CSRF value — no passwords or personal data.
- JWT is sent in an **HTTP-only** cookie; state-changing requests also need the `X-CSRF-Token` header
  (checked against the signed token).
- **`user_id` is never taken from the browser.** Every protected endpoint derives it from the verified JWT
  (`deps.get_current_user`), and all history/watchlist queries filter on it. Other users' records return 404.
- Duplicate watchlist entries are blocked by both an app check and a DB unique constraint `(user_id, ticker)`.

### Research workflow (Module 2 data collection)
When a research task starts, `backend/app/research_workflow.py` moves it `Pending → Processing → Completed/Failed` and
collects the data for the user's selected market and analysis period: daily OHLCV prices, the company profile and the
income statement / balance sheet / cash flow. Every dataset is recorded with its source and retrieval time, and a data report
(price summary, profile, key financials, data sources, limitations) is saved on the task. If prices cannot be retrieved the
task is marked **Failed** with a clear message; if only the profile/statements are unavailable it still completes and lists
the gap under LIMITATIONS. The analysis agents (later modules) plug in after this collection step.

### Stock search (Yahoo Finance)
Stock search and ticker validation use **Yahoo Finance via the open-source `yfinance` library**
(`backend/app/yahoo_search.py`, wired in through `stock_service.py`). Results are limited to equities on NSE (`.NS`),
BSE (`.BO`), NASDAQ and NYSE, cached for 10 minutes, and each result shows its Yahoo symbol (e.g. `TCS.NS`).

If Yahoo is unreachable, rate-limits the request, or `yfinance` isn't installed, search automatically falls back
to a small built-in ticker list (`backend/app/stock_catalog.py`), so the app keeps working. The UI labels each
result "Yahoo Finance" or "built-in list". Set `YAHOO_SEARCH_ENABLED=false` in `.env` to force the built-in list.

### Historical prices (OHLCV)
`GET /api/market/history?ticker=TCS&market=NSE&period=6M` returns one row per trading day with
**Open, High, Low, Close, Volume** (oldest first), fetched from Yahoo Finance via `yfinance`
(`backend/app/market_data.py`). Prices are split/dividend-adjusted. Periods: 1M, 3M, 6M, 1Y, 5Y.
Results are cached for 10 minutes. The **Prices** button on the Watchlist and Research History pages
opens a closing-price chart plus the full OHLCV table.

## Module 2: Stock Search and Market Data Collection

| Requirement | Where it lives |
|---|---|
| Search companies by name or ticker | `yahoo_search.py`, `stock_service.py`, `GET /api/stocks/search` |
| Retrieve historical stock prices | `market_data.py`, `GET /api/market/history` |
| Collect OHLCV (Open, High, Low, Close, Volume) | same endpoint, one row per trading day |
| Company profiles and financial statements | `fundamentals.py`, `GET /api/market/fundamentals` (annual or quarterly; unavailable sections are listed, not errors) |
| Record data sources and retrieval timestamps | `sources.py`, table `source_documents`, `GET /api/sources`; each response also carries `source.retrieved_at` |
| Support NSE/BSE and NYSE/NASDAQ | `market_support.py` (NSE `.NS`, BSE `.BO`, NASDAQ/NYSE no suffix), `GET /api/market/supported` |

*Not included:* validation of missing values / duplicate dates / inconsistent data (handled by the data provider's API).

Notes: `yfinance` is an unofficial library over Yahoo's public endpoints, so Yahoo may rate-limit it. BSE prices are
delayed (about 15 minutes) per Yahoo; NSE is real-time. The **Details** button on the Watchlist and Research History pages opens
Prices, Company, Financials and Data-sources tabs. The new `source_documents` table is created automatically on startup.

## Module 3: Fundamental analysis

| Requirement | Where it lives |
|---|---|
| Debt and financial stability analysis | `analysis.analyze_stability` (debt-to-equity, current ratio, interest coverage, net debt, free cash flow, debt trend) |
| P/E, P/B, ROE (and ROA, margins) when data is available | `analysis.compute_ratios`; missing or meaningless values return `null` plus a reason, never a guess |
| Profitability range: highly / moderately / not profitable | `analysis.rate_profitability` |
| Historical financial performance comparison | `analysis.analyze_history` (year-over-year change, CAGR, margin and leverage trends) |
| Peer comparison where comparable data is available | `analysis.compare_to_peers`, `peer_groups.py`, `GET /api/analysis/peers` |
| Identification of missing or inconsistent financial information | `analysis.check_data_quality` |

**Rules used**
- P/E = latest price / trailing EPS (falls back to market cap / annual net income). P/B = market cap / shareholders' equity. ROE = net income / shareholders' equity.
- Profitability: *highly* = ROE >= 15% and net margin >= 10%; *moderately* = ROE >= 8% or net margin >= 5%; otherwise *not profitable* (a net loss is always not profitable). Both ROE and net margin must be known to be rated highly.
- Stability: debt-to-equity, current ratio, interest coverage and free cash flow are each scored 2 (good), 1 (fair) or 0 (weak); average >= 1.5 is strong, >= 0.8 moderate, otherwise weak. At least 2 measures are needed.
- Data quality checks: missing sections and line items, gaps inside a series, short or stale history, duplicate periods, mismatched statement dates, impossible values, assets = liabilities + equity, free cash flow = operating cash flow - capex, currency mismatch, calculated vs Yahoo-reported P/E and P/B.
- Peers: a default group per industry on the same market (e.g. TCS, INFY, WIPRO) or your own tickers; a metric is compared only when at least 2 peers have it.
- Banks and other financial companies get a caveat because debt and liquidity ratios are not very meaningful for them.

The research report now includes the ratios, profitability, stability, history and data-quality sections. The **Details** window has
Analysis, History and Peers tabs. For education only, not investment advice.

## Module 4: Technical analysis

| Requirement | Where it lives |
|---|---|
| Historical price trend analysis | `technical.analyze` (window change, 1M/3M/6M changes, position in range) |
| SMA, EMA, RSI, MACD | `technical.sma / ema / rsi / macd` |
| Historical volatility | `technical.volatility` (annualised standard deviation of daily log returns) |
| Price and indicator charts | `frontend/src/components/TechnicalTab.jsx` (price + moving averages, RSI and MACD panels, hover readout) |
| Predefined technical conditions | price vs 50/200-day average, golden/death cross, MACD vs signal, RSI zones, range position, volatility level |

**Method notes**
- SMA 20/50/200, EMA 12/26 (seeded with the SMA of the first window), RSI 14 with Wilder smoothing, MACD (12, 26, 9), volatility on 252 trading days a year.
- Short periods (1M, 3M, 6M) are calculated on 1 year of history so long averages are warmed up; the chart shows the selected period.
- Overall reading: *Upward trend* when at least two thirds of the available signals are bullish, *Downward trend* when two thirds are bearish, otherwise *Mixed signals*. With fewer than 3 usable signals it says *Not enough data*.
- Indicators needing more history than available (e.g. SMA 200 with 100 days) are shown as unavailable with the reason, never guessed.
- Indicators describe historical conditions and are not predictions. The research report now has a Technical analysis section.

## UI theme
Neon green on black-grey: colours and shadows are defined in `frontend/tailwind.config.js` (`ink` greys, `neon` greens, glow shadows) and the
reusable classes (`.card`, `.btn`, `.chip`, `.tab`, `.badge`, ...) in `frontend/src/index.css`.

## Module 1 requirement check
Registration, login, JWT in an HTTP-only cookie with CSRF protection, per-user research history, watchlist with duplicate
prevention, market/period preferences passed to the research workflow, and the PostgreSQL schema with keys, unique constraints
and indexes are all implemented and covered by tests. For HTTPS deployments set `COOKIE_SECURE=true` so the cookie is only sent
over HTTPS (it is `false` by default so local `http://localhost` development works).

## Run it locally

### 1. Database (PostgreSQL)
```bash
docker compose up -d        # or use your own Postgres and edit DATABASE_URL
```

### 2. Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then set SECRET_KEY (command inside the file)
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs · health check: http://localhost:8000/api/health

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 (Vite proxies `/api` to the backend, so cookies work without CORS issues).

### 4. Tests (backend)
```bash
cd backend
pytest -v
```
Tests use in-memory SQLite and cover registration, login, JWT/cookie/CSRF handling, per-user isolation of
history and watchlist, preferences and duplicate prevention.

## API summary (all under `/api`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/auth/register` | – | Create account |
| POST | `/auth/login` | – | Verify credentials, set cookies |
| POST | `/auth/logout` | – | Clear cookies |
| GET | `/auth/me` | ✓ | Current user |
| GET / PUT | `/preferences` | ✓ | Read / save market + period |
| GET | `/stocks/search?q=&market=` | ✓ | Search companies |
| GET / POST | `/watchlist` | ✓ | List / add saved stock |
| DELETE | `/watchlist/{id}` | ✓ | Remove saved stock |
| GET | `/market/history?ticker=&market=&period=` | ✓ | Daily OHLCV history from Yahoo Finance |
| GET | `/market/fundamentals?ticker=&market=&frequency=` | ✓ | Company profile + income statement, balance sheet, cash flow |
| GET | `/market/supported` | ✓ | Supported markets and Yahoo ticker formats |
| GET | `/analysis/fundamental?ticker=&market=` | ✓ | Ratios, profitability, stability, history, data quality |
| GET | `/analysis/peers?ticker=&market=&peers=` | ✓ | Peer comparison (default peer group or your own tickers) |
| GET | `/technical/analysis?ticker=&market=&period=` | ✓ | SMA, EMA, RSI, MACD, volatility, trend and conditions |
| GET | `/sources?ticker=&market=` | ✓ | Your data-source records (source, retrieved-at) |
| GET | `/research/{id}/sources` | ✓ | Data sources used by one research task |
| POST | `/research` | ✓ | Start research (uses saved prefs by default) |
| GET | `/research` | ✓ | Logged-in user's history |
| GET | `/research/{id}` | ✓ | One task + report |

## Manual test checklist (registration → dashboard)
1. Register a user (try a weak password and a duplicate email to see the errors).
2. Log in with a wrong password (clear error), then the right one → dashboard opens.
3. Preferences: choose NSE + 6 Months, save, refresh the page — values persist.
4. Watchlist: search "tcs", add it, try adding again (blocked), remove it.
5. Research: start research from search or from the watchlist → status goes Pending → Processing → Completed; open the report.
6. Register a second user in a private window — they see none of the first user's data.
7. Log out; `/dashboard` redirects to the login page.

## Submitting to Git
```bash
cd stock-research-analyst
git init
git add .
git status            # make sure .env and node_modules are NOT listed
git commit -m "Module 1: user authentication and research workspace"
git branch -M main
git remote add origin <YOUR_REPO_URL>
git push -u origin main
```
