# Research Dashboard Changelog

## Audit and scope

The existing API already returned daily OHLCV history, SMA/EMA/RSI/MACD series, basic technical signals, selected fundamental ratios, same-industry peer ratios, annual financial rows, provider links, and retrieval timestamps. It did not return a quote snapshot, quote data-quality details, candle timestamps/intervals, Bollinger Bands, ATR, weighted rule metadata, rule-agreement confidence, or benchmark-relative returns.

The UI already displayed a basic trend summary, indicator cards and SVG charts, fundamental findings, peer rows, and a short annual-financials table. It did not have URL-persisted stock-research tabs, a quote header, a quality drawer, or interactive OHLC charts.

## Implemented

- Added authenticated `GET /api/stocks/{ticker}/quote`. It returns provider-supplied quote/profile fields, exchange-local time, calculated 20-session average volume and 52-week range position, field-level unavailability reasons, quality issues, and explicit derivation/cleaning notes.
- Extended market data with an optional interval and candle timestamp while retaining the existing daily fields. The technical response now includes aligned `chart_data` (and the original `series`), OHLCV, Bollinger Bands, ATR(14), volume average, and daily one-year volatility where the history supports it.
- Added weighted technical-rule details, a deterministic score, and rule-agreement confidence. All current rules have weight `1.0`; confidence is explicitly not predictive.
- Added authenticated `GET /api/stocks/{ticker}/benchmark`. It aligns common provider dates, rebases both series to 100, reports 1/3/6/12-month returns and relative strength where enough aligned sessions exist, and explains unavailable horizons.
- Added a sticky stock identity header, quote snapshot, watchlist selector, refresh/export/print actions, data-quality drawer, URL-persisted research tabs, Overview evidence panel, Sources summary, and honest News/Risk/Report placeholders.
- Replaced the technical SVG overview with a lazy-loaded Plotly candlestick/line chart with overlays, volume, RSI and MACD subplots, shared date navigation, tooltips, and saved chart preferences. Added benchmark-relative performance and timeframe/interval selection controls (provider restrictions are reported rather than hidden).
- Added a shared market-aware formatting utility. Prices remain two-decimal, non-compact values; large INR amounts use Lakh/Crore units and USD amounts use K/M/B/T. Missing numeric values render as `—`.
- Extended peer response rows with optional provider-reported `market_cap`, and made the peer table sortable by market cap and available ratios. The selected company stays pinned; missing cells show an explanation on hover, and the table labels its calculated median as a returned-peer median rather than implying it is a provider-reported sector median.
- Added focused quote, benchmark, indicator-property, formatter, header/data-quality, and sortable-peer-table tests.

## Data contracts and assumptions

- Existing response fields and routes remain available; new quote and benchmark routes are additive. Technical response fields are additive, and the historical-market-data endpoint accepts optional interval selection.
- Yahoo Finance history is requested with `auto_adjust=False`. Returned OHLC prices and the deterministic indicators use the provider's raw OHLC series; historical split/dividend adjustment is not applied. Sudden corporate-action discontinuities may therefore affect indicators and are a known limitation.
- Market status is shown only when the provider supplies it. Exchange-local clock display uses `America/New_York` for US listings and `Asia/Kolkata` for NSE/BSE. Provider holidays/market calendars are not independently validated.
- A benchmark comparison uses Nifty 50 (`^NSEI`) for NSE/BSE and S&P 500 (`^GSPC`) for US listings. Returns require 22, 64, 127, and 253 aligned closes respectively; shorter histories return `null` with a reason.
- `chart_data` intentionally mirrors the legacy `series` to preserve old clients while supporting the requested named field. This increases technical-response payload size.

## Not yet implemented

- Quarterly financial statements, forward valuation metrics, provider-reported sector medians, full company profile/executive data, shareholder/dividend/analyst fields, and a complete financial export are not available in the current provider contract. Existing fundamentals remain visible without synthetic fill-ins.
- The dashboard currently has one active analysis result at a time; it does not calculate technical/fundamental agreement from two persisted agent results. The Overview explicitly says when one side has not been run.
- Rule-based support/resistance, Stochastic, ADX, OBV, candlestick-pattern detection, daily/weekly/monthly resampling, historical rule backtests, and per-request indicator-parameter overrides remain unavailable.
- Indicator checks cover deterministic invariants and warm-up behavior, but a TA-Lib/reference-CSV max-error comparison has not yet been completed. No before/after p50/p95 latency or cache-hit baseline was collected.
- News, Risk, and Report tabs are placeholders. Source publication dates and content hashes are not supplied by the existing provider.
- The Markdown export includes available analysis metadata and a disclaimer, but does not embed chart images. Print/PDF uses the browser print dialog.
- There is no live-market auto-refresh, cache, full watchlist comparison mode, Playwright end-to-end flow, or screenshot artifact checked into the repository.

## Validation

- Backend: `python -m pytest -q tests` in `backend\.venv` — 36 passed.
- Frontend: `npm run build` — passed; Plotly is lazy-loaded, but its dedicated bundle remains large.
- Frontend tests: `npm test` — 7 passed.
- Production dependency audit: `npm audit --omit=dev` — 0 vulnerabilities. The full audit initially found development-tooling advisories; upgrading Vitest to `5.1.2` cleared the full audit.

Screenshots are not included in this changelog; authenticated quote data is user/provider dependent, so static screenshots would risk presenting fabricated market values.
