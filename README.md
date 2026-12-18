# Multi-Agent Stock Research Analyst

A full-stack equity research and market intelligence platform built with **React 18**, **FastAPI**, **PostgreSQL**, and machine learning agents for fundamental analysis, technical forecasting, and financial news sentiment across Indian (`NSE`, `BSE`) and US (`NASDAQ`, `NYSE`) stocks.

## Core Features

- **Authentication & Research Workspace**: `bcrypt` + HS256 JWT authentication, Google OAuth sign-in, user preferences, asynchronous Markdown research report generation, and multi-watchlist management with side-by-side performance and ML forecast comparison charts.
- **Market Data & Charting**: Live ticker search, OHLCV charts (`1D`–`5Y`), company profiles, financial statements, automated data validation (`_validate_ohlcv_dataset`), and PostgreSQL audit logging.
- **Fundamental Analysis Agent**: Evaluates revenue/earnings growth, 3-tier profitability classification, debt and solvency stability, valuation ratios (`P/E`, `P/B`, `ROE`), historical performance, peer benchmarking, and data-quality audits using an **XGBoost** classifier trained on 98 NIFTY stocks (`94.21%` accuracy).
- **Technical Analysis Agent**: Computes `SMA`, `EMA`, `RSI`, `MACD`, volatility, and Bollinger Bands alongside stability-adaptive ML price forecasts (**XGBoost + LightGBM** quantile-tilted ensemble, `1 Week` or `1 Month` horizon) and predefined trend conditions (`Upward Trend`, `Downward Trend`, `Mixed Signals`).
- **News & Sentiment Analysis Agent**: Aggregates live news and official filings from **Yahoo Finance**, **Google News RSS**, and **SEC EDGAR** (`8-K`, `10-K`, `10-Q`, `S-4`, `DEF 14A`, `SC 13D`), classifies sentiment (`Positive`, `Neutral`, `Negative`) using a `Calibrated LinearSVC` pipeline trained on `yiogrdg/FinancialPhraseBank` (`80.17%` test accuracy), summarizes key corporate events (M&A, earnings, regulatory, capital actions) with investor impact analysis, and flags conflicting or uncertain reports.
- **Risk Analysis Agent**: Evaluates historical volatility and tail risk (`VaR`/`CVaR`), calculates peak-to-trough maximum drawdown and recovery curves, detects financial and sector risks, identifies cross-agent disagreements (e.g. bullish technicals vs. declining profitability), audits missing or outdated information, and models counter-scenarios opposite to ML price forecasts.
- **Supervisor Agent & Multi-Agent Orchestration**: Uses a **LangGraph** `StateGraph` to interpret natural-language research requests, plan steps, dispatch specialized agents, validate structured results, retry failed retrievals within configured limits (marking persistent failures `unavailable` without fabricating data), detect cross-agent conflicts, and generate final Markdown reports.

## Tech Stack

- **Frontend**: React 18, Vite, Tailwind CSS, React Router, React Hook Form + Zod, Axios, `@react-oauth/google`, `lucide-react`
- **Backend**: FastAPI, Uvicorn, LangGraph, SQLAlchemy (asyncio), PostgreSQL (`asyncpg`), `httpx`, `scikit-learn`, `XGBoost`, `LightGBM`

## Project Structure

```text
├── backend/
│   ├── main.py                # FastAPI entrypoint & CORS/router setup
│   ├── routers/               # Auth, stocks, research, watchlists, and agent endpoints
│   ├── services/              # Data validation, forecasting, news sentiment, risk & LangGraph supervisor
│   ├── database/              # PostgreSQL async engine & ORM models
│   └── ml_artifacts/          # Serialized ML models (XGBoost, LightGBM, LinearSVC)
├── frontend/
│   └── src/                   # Dashboard UI, interactive SVG charts & agent tabs
└── notebooks/                 # Reproducible ML training, feature & benchmark notebooks
```

## Running Locally

### 1. Backend
```powershell
cd backend
.\venv\Scripts\uvicorn.exe main:app --reload --port 8000
```

### 2. Frontend
```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:3000`** in your browser *(API docs available at `http://localhost:8000/docs`)*.

> **Disclaimer**: Technical indicators, forecasts, and automated sentiment classifications are provided for research purposes only and should not be treated as financial advice or guaranteed predictions.
