# StockMind AI — Multi-Agent Stock Research Analyst

An end-to-end AI-powered stock research and market intelligence platform orchestrated with **LangGraph**, **FastAPI**, **React 19**, **PostgreSQL**, **Scikit-Learn**, **Plotly/Recharts**, **Finnhub**, and **Google Gemini API**.

---

## Core Architecture & Features

### 1. Multi-Agent LangGraph Supervisor (`LangGraph StateGraph`)
- **Supervisor Router Node**: Dispatches worker agents, collects state, tracks per-node latency (`ms`) and LLM token/USD cost telemetry.
- **Fundamental Analysis Agent**: Extracts real balance sheet & income statement figures (`yfinance`), calculates **P/E, EPS, ROE, Debt-to-Equity, Current Ratio, Net Profit Margin, and ROA**, identifies strengths & weaknesses, and generates a financial health report (`0–100`).
- **Technical Analysis Agent**: Computes **SMA (20, 50, 200)**, **EMA (12, 26, 50)**, **RSI (14)**, and **MACD (12, 26, 9)**, flags bullish/bearish signals, and exports interactive Plotly charts.
- **News & Sentiment Agent**: Fetches real financial articles via **Finnhub API** (with Yahoo Finance fallback), classifies headlines as Positive/Negative/Neutral, and preserves original article URLs, sources, and timestamps.
- **Risk Analysis Agent**: Calculates annualized volatility, daily/annualized standard deviation, market **Beta (vs. SPY)**, and **1-Year Max Drawdown**, assigning a `0–100` risk score (`Low`, `Moderate`, `High`).
- **Cross-Agent Output Validator**: Audits numeric bounds, completeness, and consistency across all agents while detecting cross-agent **Conflicting Findings** (`High`, `Moderate`, `Low` severity) with resolution guidance.
- **1-Week Future Price Forecast**: Blends the trained ML 5-day return regressor (60%) + LangGraph consensus tilt (40%) with an expanding 80% volatility confidence cone rendered interactively in Recharts.
- **Report Generation Agent**: Compiles structured 8-section institutional reports including **Source Links** and **Data Limitations**, exportable as **Markdown (`.md`)**, **HTML (`.html`)**, and **Print / Save PDF**.

### 2. Full-Stack Dashboard & PostgreSQL Persistence
- **Authentication & Profile Settings**: Argon2 password hashing, JWT auth (`PyJWT`), optional Google OAuth login, and user profile management.
- **Saved Stocks & History**: Watchlist, Recent Searches, and full **Research History Archive** stored in PostgreSQL (`research_history` table) allowing one-click reload of past multi-agent reports.
- **Live System Evaluation Benchmark**: Real-time endpoint (`GET /api/agents/evaluate`) & cockpit panel measuring calculation accuracy, citation quality, API reliability, response latency, and task cost.

---

## Project Structure

```text
infosys-project/
├── backend/
│   ├── alembic/                  # Database schema migrations
│   ├── app/
│   │   ├── middleware/           # Auth & optional JWT user extraction
│   │   ├── models/               # User, Watchlist, RecentSearch, ResearchHistory
│   │   ├── models_ml/            # Trained S&P 500 Random Forest & Gradient Boosting models
│   │   ├── routers/              # auth, stocks, user_stocks, agents
│   │   ├── schemas/              # Pydantic input/output validation schemas
│   │   └── services/             # ratios, indicators, evaluation, gemini, agents/*
│   ├── tests/                    # 46 Pytest unit, integration & reliability tests
│   ├── Dockerfile
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/           # StockSearch, StockChart, MultiAgentHub, Navbar
│   │   └── pages/                # LandingPage, LoginPage, RegisterPage, DashboardPage
│   ├── Dockerfile
│   ├── nginx.conf                # Reverse proxy + security headers
│   ├── .env.example
│   └── package.json
├── docker-compose.yml            # PostgreSQL + FastAPI + Nginx Frontend stack
├── render.yaml                   # Cloud deployment blueprint (Render)
└── EVALUATION_AND_DEPLOYMENT.md  # Test results, benchmarks, limitations & roadmap
```

---

## Local Setup & Running

### 1. Backend
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate        # Windows (or `source venv/bin/activate` on macOS/Linux)
pip install -r requirements.txt
cp .env.example .env          # Configure DATABASE_URL, SECRET_KEY, GEMINI_API_KEY, FINNHUB_API_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```
Access the app at `http://localhost:5173` and API docs at `http://localhost:8000/docs`.

---

## Docker Production Deployment

```bash
# Configure environment variables (SECRET_KEY, POSTGRES_PASSWORD, GEMINI_API_KEY, FINNHUB_API_KEY, CORS_ORIGINS)
docker compose up --build -d
```

See [EVALUATION_AND_DEPLOYMENT.md](./EVALUATION_AND_DEPLOYMENT.md) for detailed **Evaluation Benchmarks**, **CORS & HTTPS configuration**, **Project Limitations**, and **Future Enhancements**.

---

## Testing

```bash
# Backend (46 Pytest tests)
cd backend
python -m pytest tests/ -v

# Frontend (4 Vitest specs + production build)
cd frontend
npm test
npm run build
```
