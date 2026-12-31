# StockPilot — Multi-Agent Market Research Workspace

StockPilot is a multi-user equity research workspace coordinating four specialist agents (**Fundamental**, **Technical**, **News & Sentiment**, and **Risk & Cross-Agent Conflict Detection**) under a supervised workflow, backed by relational PostgreSQL persistence, Alembic migrations, salted password hashing, JWT/cookie sessions, CSRF protection, and a durable lease-based background worker.

> **Research & Educational Disclaimer:** StockPilot is an analytical research and decision-support application—not a brokerage, trading terminal, or licensed investment advisor. Outputs separate `source_fact`, `calculated_metric`, and `ai_interpretation` and do not issue buy/sell recommendations or price targets.

---

## Architecture Overview

1. **Python 3.11+ FastAPI Backend (`/backend/`):**
   - **ORM & Migrations:** SQLAlchemy 2.x, `psycopg` 3, and Alembic (`/backend/alembic/versions/0001_initial_schema.py`) managing `users`, `user_sessions`, `user_preferences`, `instruments`, `saved_stocks`, `research_tasks`, `task_events`, `agent_results`, `source_documents`, `data_snapshots`, `research_reports`, and `imported_datasets`.
   - **Authentication & Isolation:** Email/password registration and login with Argon2id (and scrypt fallback), HS256 JWT tokens in `HttpOnly` cookies + double-submit `X-CSRF-Token` validation, and strict server-side `user_id` ownership filtering across all endpoints.
   - **Durable Queue & Supervisor Graph:** `DurableWorker` claims queued tasks via PostgreSQL `FOR UPDATE SKIP LOCKED`, renews leases with background heartbeats, recovers stale crashed leases on startup, persists intermediate snapshots/results/sources/reports before finalizing task status, and executes independently of the browser tab.
2. **React + TypeScript + Vite Frontend (`/src/`):**
   - Email/password Registration and Sign-In UI (with optional Firebase Google Sign-In exchange), Dashboard search across `NSE`, `BSE`, `NASDAQ`, `NYSE`, Recharts interactive OHLCV/SMA/RSI/MACD/Drawdown charts, CSV & Excel (`.csv`, `.xlsx`) import via `read-excel-file`, Research History, Watchlist, Preferences, and persisted Markdown/PDF exports.
3. **Node/Express API Gateway (`/server/` & `/server.ts`):**
   - Serves Vite dev assets and `/api/v1/*` routes on port 3000 (`DATABASE_URL` PostgreSQL or local SQLite fallback via `node:sqlite`), or forwards `/api/*` directly to FastAPI when `FASTAPI_URL=http://127.0.0.1:8000` is set.

---

## Windows Local Setup (Already-Installed PostgreSQL)

### 1. Create the PostgreSQL Database (Windows Command Prompt or PowerShell)

Open PowerShell or Command Prompt and create a dedicated database for StockPilot using your existing PostgreSQL installation:

```powershell
psql -U postgres -c "CREATE DATABASE stockpilot;"
```

*(If `psql` is not in your `PATH`, run `"C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE stockpilot;"` matching your installed version.)*

### 2. Configure Environment Variables

Create a root `.env` (and/or `/backend/.env`) based on `.env.example` and `/backend/.env.example`:

```env
DATABASE_URL=postgresql+psycopg://postgres:YOUR_POSTGRES_PASSWORD@127.0.0.1:5432/stockpilot
JWT_SECRET_KEY=replace-with-a-random-secret-at-least-32-characters
GEMINI_API_KEY=your-gemini-api-key-optional
COOKIE_SECURE=false
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
FASTAPI_URL=http://127.0.0.1:8000
```

> Note: Keep secrets out of Git. If using the Node/Express PostgreSQL driver directly without FastAPI, use `postgres://postgres:YOUR_POSTGRES_PASSWORD@127.0.0.1:5432/stockpilot` for `DATABASE_URL`.

### 3. Set Up Python Virtual Environment & Run Alembic Migrations

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL="postgresql+psycopg://postgres:YOUR_POSTGRES_PASSWORD@127.0.0.1:5432/stockpilot"
alembic upgrade head
```

### 4. Start FastAPI Backend, Durable Worker, and Frontend

**Terminal 1 — FastAPI API Server (port 8000):**
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

*(Optional separate worker process if setting `STOCKPILOT_EMBEDDED_WORKER=false` on the API server:)*
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.workers.durable_worker
```

**Terminal 2 — Frontend + Proxy Dev Server (port 3000):**
```powershell
npm install
$env:FASTAPI_URL="http://127.0.0.1:8000"
npm run dev
```

Open `http://localhost:3000` in your browser.

---

## Running Tests & Verification Checks

**Python Backend Suite (in Windows `backend\.venv`):**
```powershell
cd backend
python -m unittest discover -s tests -p "test_financial_math.py" -v
pytest tests -v
```

**Frontend + Node API & Integration Suite:**
```powershell
npm test
npm run lint
npm run build
```

---

## Windows Troubleshooting

- **`alembic` fails with password/authentication error:** Verify your `postgres` password and that PostgreSQL service (`postgresql-x64-*`) is running in `services.msc`, and ensure `DATABASE_URL` escapes special characters in passwords (e.g., `@` -> `%40`).
- **Port `3000` or `8000` already in use:** Check running processes with `netstat -ano | findstr :8000` and terminate stale PIDs or adjust the uvicorn port alongside `FASTAPI_URL`.
- **Legacy `.xls` spreadsheets:** StockPilot uses `read-excel-file` for `.xlsx` and `parseCsvText` for `.csv` to eliminate high-severity parser CVEs; re-save older `.xls` workbooks as `.xlsx` or `.csv` before uploading.
- **Live Yahoo Finance rate limiting / offline work:** Switch to **Offline Demo** mode on the Dashboard to execute the full 4-agent workflow with deterministic demo fixtures, or use **Imported CSV** mode with uploaded OHLCV data.
