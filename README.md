# R-AIstock: Multi-Agent Equity Research Analyst

An AI-powered equity research and risk intelligence platform that coordinates specialized analysis agents—**Fundamental**, **Technical**, **News & Sentiment**, and **Risk & Scenario Analysis**—to evaluate stocks across global and Indian markets (`NSE`, `BSE`, `NASDAQ`, `NYSE`) through an interactive web dashboard.

---

## Table of Contents

- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Screenshots & Working Demo](#screenshots--working-demo)
- [Disclaimer](#disclaimer)

---

## Key Features

- **Multi-Agent Research Orchestration**
  - Runs end-to-end research workflows tailored to a selected ticker, exchange, analysis lookback window, and user risk tolerance.
  - Persists task history so users can revisit past runs, inspect individual agent outputs, and compare companies side by side.
- **Fundamental Analysis Agent**
  - Evaluates core financial ratios and health indicators (`P/E`, `P/B`, `ROE`, `Debt-to-Equity`) alongside ML-driven financial health verdicts and confidence scores.
- **Technical & Trend Analysis Agent**
  - Computes momentum and trend indicators (`EMA(20)`, `RSI(14)`, `MACD`), annualized price volatility, and short-horizon price forecasts.
- **News & Sentiment Agent**
  - Collects recent company and market headlines, scores overall sentiment (`Positive`, `Neutral`, `Negative`), and flags headline-driven risks.
- **Risk & Scenario Analysis Agent**
  - **Maximum Drawdown ($\text{MDD}$) & Volatility:** Computes peak-to-trough drawdown using:
    $$\text{MDD} = \frac{\text{Peak Price} - \text{Trough Price}}{\text{Peak Price}} \times 100\%$$
  - **Capital Exposure Bounds Calculator:** Computes worst-case downside / maximum potential loss alongside base consolidation and bullish upside returns in `₹` (`NSE`/`BSE`) or `$` (`US`).
  - **Cross-Agent Conflict Detection:** Audits disagreements across Fundamental, Technical, and News agents (e.g., strong fundamentals paired with high price instability, or bullish technicals against negative news).
  - **Stale (>30 Days) & Missing Data Audit:** Verifies data timestamps and flags feeds older than 30 days or missing financial fields.
  - **Multi-Scenario Trajectory Projections:** Plots **Bullish Growth**, **Base Consolidation**, **Volatile Oscillating**, and **Downward Plummet** paths over a 14-day stress horizon.
  - **Watchlist / Multi-Company Risk Comparison:** Compares risk scores, volatility, maximum drawdown, conflicts, and stale-data flags across researched stocks in a single table.

---

## System Architecture

```text
User Query (Ticker, Market, Period, Risk Tolerance)
                       │
                       ▼
        FastAPI Research Orchestrator
   ┌───────────┬───────────────┬──────────────┐
   ▼           ▼               ▼              ▼
Fundamental  Technical    News & Sentiment   Risk & Scenario
  Agent        Agent           Agent            Agent
   │           │               │              │
   └───────────┴───────┬───────┴──────────────┘
                       ▼
      Cross-Agent Conflict & Freshness Audit
                       │
                       ▼
        React + Vite Interactive Dashboard
```

---

## Tech Stack

- **Backend:** Python, FastAPI, SQLAlchemy, NumPy, Pydantic
- **Frontend:** React, Vite, React Router, Tailwind CSS, Custom SVG Data Visualizations
- **Data & Analytics:** Multi-market OHLCV time series, financial ratios, news sentiment aggregation, and scenario stress modeling

---

## Project Structure

```text
Multi-Agent Stock Research Analyst/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── agents.py          # Direct endpoints for individual AI agents
│   │   │   ├── auth.py            # Authentication & user session dependencies
│   │   │   └── research.py        # Multi-agent research run & task history routes
│   │   ├── models/                # SQLAlchemy models (User, UserPreference, ResearchTask)
│   │   ├── services/
│   │   │   ├── fundamental_agent.py
│   │   │   ├── market_data.py
│   │   │   ├── news_agent.py
│   │   │   ├── risk_agent.py      # Drawdown, conflict audit, stale check & scenarios
│   │   │   ├── supervisor_agent.py
│   │   │   └── technical_agent.py
│   │   └── main.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── context/
│   │   │   └── ResearchContext.jsx
│   │   └── pages/
│   │       └── agents/
│   │           └── RiskAgentPage.jsx
│   └── package.json
├── docs/
│   └── screenshots/               # Place your working app screenshots here
└── README.md
```

---

## Getting Started

### Prerequisites

- **Python** 3.10+
- **Node.js** 18+ and `npm`

### 1. Backend Setup

```bash
cd backend
python -m venv venv

# Activate virtual environment (Windows PowerShell):
.\venv\Scripts\Activate.ps1
# Activate virtual environment (macOS / Linux):
source venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

The FastAPI server will start at `http://localhost:8000` (interactive API docs available at `http://localhost:8000/docs`).

### 2. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Optionally create a `frontend/.env` file to configure the backend URL:

```env
VITE_API_BASE_URL=http://localhost:8000
```

---

## Screenshots & Working Demo


### 1. Stock Research Dashboard & Multi-Agent Run
<img width="1828" height="945" alt="image" src="https://github.com/user-attachments/assets/f8dc5074-29ff-4118-aa38-eb01f7ded35e" />

<img width="1508" height="917" alt="image" src="https://github.com/user-attachments/assets/acdaeffc-30f5-4e6a-8150-ef80f4d0db43" />

<img width="1812" height="958" alt="image" src="https://github.com/user-attachments/assets/81528349-68c7-4774-af36-fd7a9d815b9e" />

<img width="1807" height="953" alt="image" src="https://github.com/user-attachments/assets/2a4e5cdc-df71-4834-b792-e2162a98dda4" />

<img width="1820" height="948" alt="image" src="https://github.com/user-attachments/assets/b69cd7df-534d-4022-aa92-6f5eda690253" />

<img width="1822" height="950" alt="image" src="https://github.com/user-attachments/assets/f84c7bc0-e259-4707-92e4-af78c0b354ab" />

<img width="1817" height="943" alt="image" src="https://github.com/user-attachments/assets/27693e2e-9a38-4105-81d1-126f78a23e74" />

<img width="1817" height="952" alt="image" src="https://github.com/user-attachments/assets/15d700be-04d5-4a7b-8b1f-7a955183f25c" />

## Disclaimer

This software is intended solely for educational and informational research purposes. Risk scores, maximum drawdown figures, and multi-path scenario projections are derived from historical market data and statistical models and do not constitute guaranteed predictions or investment advice.
