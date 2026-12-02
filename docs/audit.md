# Baseline Audit

**Scope:** Current working tree, including the existing uncommitted changes. This is a read-only application audit apart from adding this document; no application code was changed. The application currently contains authentication/workspace, Yahoo Finance search and market data, fundamental analysis, and technical analysis. There is no LLM integration in the inspected code.

## Executive summary

The application has a functioning FastAPI + PostgreSQL backend and React/Vite frontend. The backend test suite passes and the frontend production bundle builds. The most important risks before adding more agents are production authentication defaults, unadjusted market-price handling, and financially misleading ratios for negative earnings/equity or financial-sector companies. Indicator implementations have not been compared with an independent reference, so their maximum error is not known.

### Baseline checks and measures

| Measure | Baseline |
|---|---|
| Backend tests | 23 passed, 0 failed; no skipped tests reported |
| Backend warnings | 56 dependency/framework deprecation warnings |
| Frontend production build | Passed (`vite build`) |
| Lint/type checks | No Ruff, mypy, ESLint, or TypeScript check is configured; tools are absent from the Python environment |
| Coverage | Not measured: `coverage`/`pytest-cov` are absent. The requested `/tools` and `/services` packages do not exist; current backend code is under `backend/app` |
| Indicator max error vs TA-Lib/reference CSV | Not measurable: neither TA-Lib nor reference price/indicator CSVs are present |
| Request latency p50/p95 | Not measured; no repeatable benchmark/load-test harness is present |
| Cache hit rate | Not applicable; provider/computation caching is not implemented |
| LLM cost/latency | Not applicable; there are no LLM calls |

These are baseline evidence limits, not claims that unmeasured checks pass.

## Architecture as built

- **Frontend:** React 18 application in `frontend/src/main.jsx` and `styles.css`, built and served by Vite. It handles login/registration, workspace preferences, stock search, fundamental and technical result views, watchlists, and fundamental research history. Vite proxies `/api` to FastAPI.
- **Backend:** FastAPI routes and dependency wiring in `backend/app/main.py`; Pydantic request/response models in `schemas.py`; SQLAlchemy models and PostgreSQL engine/session setup in `models.py` and `db.py`.
- **Authentication:** Password hashes use Passlib bcrypt schemes. JWTs are accepted from an HTTP-only cookie or a Bearer header. Optional Google ID-token login uses Google's token verification.
- **Market data:** Search, ticker normalization, OHLCV validation, source metadata, and yfinance provider calls are in `market_data.py`. Fundamentals in `fundamental_analysis.py` retrieve profile/statements/history and optionally search for peers. Technical calculations in `technical_analysis.py` use deterministic Python list-based formulas.
- **Persistence:** Tables are created with `Base.metadata.create_all()` at application startup. `users`, preferences, saved stocks, and fundamental research tasks are modeled. Technical responses are not stored as research tasks.
- **Agent/LLM boundary:** The existing analyses are rule/calculation based. There is no common `AgentResult`, LLM prompt/output validation, token tracking, `agent_results`, or `source_documents` persistence. Accordingly, no LLM-generated text can introduce unsupported numbers in the current implementation.
- **Operations:** Docker Compose provides PostgreSQL. There are no migration scripts, CI workflow, API metrics endpoint, or application-level DB/provider health checks.

## Test coverage by module

Coverage percentages cannot be reported because coverage instrumentation is unavailable. The test inventory is:

| Area | Tests | Existing coverage and notable gaps |
|---|---:|---|
| Authentication | 7 (`backend/tests/test_auth.py`) | Registration password matching, protected route, password hashing, and Google configuration/token cases. No end-to-end DB-backed registration/login/logout, expiry/revocation, rate-limit, or CSRF tests. |
| Fundamental + market data/search | 10 (`backend/tests/test_fundamental_analysis.py`) | Basic growth/ratios, missing statements, peers, market filtering, ticker normalization, invalid/duplicate bars, and an auth check. No negative-equity/earnings or financial-sector cases, adjusted-price/split cases, provider timeout/failure scenarios, or true DB integration coverage. |
| Technical | 6 (`backend/tests/test_technical_analysis.py`) | Synthetic trend/flat/short-history checks and one endpoint contract/auth check. No independent numerical reference, property-based tests, Bollinger/ATR or additional-indicator tests, or timezone/partial-session cases. |
| Frontend | 0 | No frontend test runner or component/E2E tests are configured. |

The baseline `pytest -q` run completed with **23 passed**. No skip markers or skipped tests appeared in the inspected test files/output. No lint, static type, or coverage report is available; frontend validation currently consists of a successful production build.

## Indicator verification

No TA-Lib installation, stored reference CSV, or reproducible external golden dataset exists in the repository/environment. The maximum numerical error therefore cannot be computed honestly from the available evidence.

| Indicator | Current implementation | Maximum error vs independent reference |
|---|---|---|
| SMA 20/50/200 | Arithmetic rolling mean | N/A — no reference series |
| EMA 12/26 | Recursive EMA seeded by the first window's arithmetic mean | N/A — no reference series |
| RSI 14 | Wilder smoothing; flat gain/loss is explicitly mapped to 50 | N/A — TA-Lib edge-case behavior not checked |
| MACD 12/26/9 | Difference of the above EMA series and an EMA signal | N/A — no reference series |
| Historical volatility | Sample standard deviation of 20 simple close-to-close returns, annualized with 252 sessions | N/A — no reference series |
| Bollinger Bands, ATR | Not implemented | N/A — absent |

Current technical unit tests verify selected values on synthetic monotonic/flat sequences, but do not establish parity with TA-Lib. Before changing formulas, add a pinned reference fixture and measure per-indicator max absolute/relative error with documented warm-up alignment.

## Findings ranked by impact

### High

1. **Production JWT/cookie defaults are unsafe.** `backend/app/config.py` has a public fallback signing secret (`replace-this-in-production`), and `backend/app/main.py` sets the auth cookie with `secure=False`. The login response also returns the bearer token in JSON. Logout only deletes the cookie; issued JWTs remain valid until expiry if copied or used as Bearer tokens. Require a production secret and secure cookie configuration, then decide/document revocation or short-lived access-token behavior before deployment.
2. **Raw close prices can distort technical history around corporate actions.** Both market-data paths call yfinance with `auto_adjust=False`, and technical indicators use the returned `Close`. A split can create a discontinuity that affects moving averages, RSI, MACD, and volatility; dividend adjustment semantics are not surfaced. The output includes OHLCV and needs a documented, internally consistent adjusted/raw policy before changing this behavior.
3. **Fundamental ratios can be misleading for edge cases.** Yahoo-supplied trailing P/E and price/book values are accepted without rejecting negative values; P/E fallback only checks positive EPS, not negative earnings alongside a negative provider P/E. Some equity-derived calculations guard `equity > 0`, but provider-supplied ROE/debt-to-equity/current ratio are accepted as-is and there is no bank/financial-sector treatment. TTM/profile ratios and annual statement values can also be mixed without period alignment metadata. Return unavailable values with reasons and add focused tests before presenting these ratios.

### Medium

1. **Market-session normalization is limited.** Timestamps are reduced to calendar dates via `.date()`; market timezone conversion, partial live candles, and explicit missing-session handling are absent. Holidays naturally do not appear in daily provider data, but the code does not distinguish a holiday from a data gap. Data is labelled with currency when available, but no conversion or cross-currency comparison is performed.
2. **Provider calls are uncached and can multiply.** A fundamental request sequentially loads profile, three statements, and history, then searches peers and retrieves peer profiles serially (up to 16 search results examined to collect three peers). Technical requests retrieve profile and history even though the indicator calculation needs prices only. There are no explicit provider timeouts, retries/circuit breaker, fallback provider, or shared validated-price service. These are likely latency/cost hotspots; actual p50/p95 is not measured.
3. **History and saved-stock responses have incomplete pagination.** Research history accepts a bounded `limit` but has no offset/cursor; saved stocks return the full user collection. Large histories/watchlists can increase query and response size.
4. **Operations and schema evolution are fragile.** `/api/health` always reports `ok` without checking PostgreSQL/provider availability. Startup uses `create_all()` rather than migrations, so it will not evolve existing tables. There are no indexes on research ticker/created-at fields; user ownership IDs are indexed, and primary/unique keys provide their own indexes.
5. **No measured coverage or frontend regression protection.** The 23 backend tests pass, but coverage is unavailable and there are no frontend tests. The requested 85% threshold cannot currently be assessed; its `/tools` and `/services` target paths do not match the repository structure.
6. **No configurable indicator/rule policy or multi-agent contract exists.** Technical windows/thresholds are module constants, only daily OHLCV indicators are calculated, and technical research is not persisted. Multi-timeframe analysis, advanced indicators/patterns, rule backtests, benchmark-relative results, and common structured agent output are absent.

### Low

1. **Frontend source is concentrated in large files.** `main.jsx` is about 42 KB and combines auth, API requests, workspace state, rendering, and SVG chart generation; this raises regression and testability cost as features grow.
2. **Styles include apparent legacy/duplicate rules.** For example, `.coming-soon`, `.research-form`, `.workspace-lists`, and `.brand` selectors remain although the current JSX does not use those class names; several broad rules are restated later as visual overrides. Confirm before deleting because some selectors may be retained for planned screens.
3. **Validation rules are repeated across layers.** Market/period/ticker constraints live in Pydantic schemas and are rechecked in provider/agent functions. This is defensively useful at service boundaries, but currently duplicates allowed-value sources and error wording.
4. **Framework deprecations are already visible.** FastAPI's `@app.on_event("startup")` and transitive Starlette APIs generate deprecation warnings. They do not fail current tests, but should be migrated during an operations/lifecycle task.

## Security and dependency notes

- SQL access uses SQLAlchemy expressions and bound parameters in inspected routes; no dynamic SQL construction was found.
- CORS allows one configured frontend origin, with credentials enabled. Cookie `SameSite=Lax` offers some cross-site request mitigation, but cookie-authenticated state-changing routes have no explicit CSRF token/origin verification.
- Password length is constrained to 8–128 characters, but there is no rate limiting or lockout on authentication or expensive provider-backed endpoints.
- Ticker input uses a restrictive character whitelist and period/market values use enums/allow-lists.
- Python direct dependencies are exact-version pinned in `backend/requirements.txt`; the frontend has a lockfile but `package.json` uses semver ranges. No `pip-audit`/`npm audit` report or hash-locked Python transitive dependency set is present in this baseline.
- Google sign-in is optional and verifies credentials server-side. The configured client ID is exposed to the browser as expected for this flow.
- No production deployment configuration was audited. The unsafe defaults above should be treated as release blockers until production overrides are enforced.

## Proposed enhancement plan

1. **Reliability foundation:** add reference indicator fixtures and measurable max-error tests; define adjusted/raw corporate-action semantics and date/session policy; make fundamental ratio applicability and period alignment explicit; add property-based indicator tests and stable schema validation. Keep existing response fields/API routes compatible and add optional fields rather than renaming existing ones.
2. **Technical analysis, incrementally:** introduce typed bounded parameters and optional output modes; add resampled timeframes and new indicators/patterns in focused groups with deterministic evidence; document weighted trend/regime scoring; add carefully labelled historical rule-hit statistics and benchmark comparison only where valid data exists. Do not make predictive or buy/sell claims.
3. **Performance:** measure representative p50/p95 first; add bounded TTL caches keyed by normalized ticker/period/interval/parameters; share validated market data; avoid profile calls when not needed. Add provider timeouts and graceful, observable failure handling before considering a fallback provider.
4. **Security/operations:** enforce non-default secrets and HTTPS cookie settings in production, review token lifetime/revocation and CSRF strategy, add rate limits, DB/provider health checks, structured request IDs/metrics, indexes, and Alembic migrations. Run dependency scanners and resolve actionable findings.
5. **Frontend and tests:** split large components only as directly needed; add loading/error/empty/accessibility behavior and tests alongside delivered technical UI features. Add frontend unit tests and one authenticated browser flow when the corresponding UI/API work is complete.
6. **Agent-ready persistence:** define a backward-compatible `AgentResult` envelope with sources, limitations, and confidence; persist technical and fundamental outputs and source metadata consistently; provide a CLI only after the stable run interface and persistence contract exist.

## Baseline before/after comparison

This is the measured baseline for future implementation reports. Unmeasured values must stay marked N/A until a repeatable reference or benchmark exists.

| Metric | Before |
|---|---|
| Indicator max error | N/A — no independent reference |
| Backend line coverage | N/A — coverage tooling not installed/configured |
| Frontend test coverage | N/A — no frontend tests |
| API p50 / p95 | N/A — no benchmark harness |
| Cache hit rate | N/A — no cache |
| LLM cost per run | N/A — no LLM calls |
