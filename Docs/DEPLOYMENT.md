# Deployment Guide — Multi-Agent Stock Research Analyst

This guide covers deploying the **React (Vite)** frontend and **FastAPI** backend to **Vercel**, backed by a **hosted PostgreSQL** database (e.g., Neon or Supabase), plus the **Docker/Compose** and **GitHub Actions CI** requirements from the project specification.

---

## 1. Architecture & Project Roots

Deploy as **two separate Vercel projects** from the same GitHub repository (recommended to stay cleanly within Vercel's Python serverless bundle limits and isolate frontend/backend builds):

| Component | Vercel Root Directory | Framework / Runtime | Entrypoint / Output |
|---|---|---|---|
| **Backend API** | `backend` | Python (`@vercel/python`) | `backend/api/index.py` (`app.main:app`) |
| **Frontend SPA** | `frontend` | Vite (`npm run build`) | `frontend/dist` |

---

## 2. Database Setup (Supabase PostgreSQL + Transaction Pooler)

1. Create a project on **Supabase** (https://supabase.com) (PostgreSQL 16+).
2. Open **Project Settings → Database → Connection string** (or **Connect** modal) and select the **Transaction pooler** (Supavisor, **port `6543`**) for Vercel serverless runtime:
   ```text
   postgresql+psycopg2://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:6543/postgres?sslmode=require
   ```
   - *Driver & SQLAlchemy compatibility*: The backend uses `SQLAlchemy` + `psycopg2-binary`. `backend/app/database.py` automatically normalizes `postgres://` or `postgresql://` to `postgresql+psycopg2://`, enforces `sslmode=require` for Supabase hosts, and switches to `NullPool` when running on Vercel (`VERCEL=1`) or connecting via `pooler.supabase.com` / port `6543` so connections are closed immediately after each request and pooled by Supavisor. `psycopg2` does not use server-side prepared statements by default, so it is compatible with Supavisor transaction mode out of the box.
3. **Schema Initialization & Existing Migrations**:
   - **Fresh Supabase database**: On first startup, `backend/app/main.py` runs `Base.metadata.create_all(bind=engine)`, which creates all 8 tables (`users`, `watchlists`, `saved_stocks`, `user_preferences`, `research_tasks`, `agent_results`, `source_documents`, `research_reports`) defined in `backend/app/models.py`.
   - **Recommended explicit initialization (before or outside serverless requests)**: Run `create_all` once from your local machine against Supabase's **Session pooler (port `5432`)** or **Direct connection** so DDL does not depend on a serverless cold start:
     ```bash
     DATABASE_URL="postgresql+psycopg2://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require" \
       python -c "from app import models; from app.database import Base, engine; Base.metadata.create_all(bind=engine)"
     ```
   - **Upgrading an older database** that already had `saved_stocks` without `watchlist_id`: Run the existing SQL migration script once against Supabase's **Session pooler (port `5432`)** (not the transaction pooler, as `migrate_watchlists.sql` executes a multi-statement `BEGIN; ... COMMIT;` DDL transaction):
     ```bash
     psql "postgresql://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require" -f backend/migrate_watchlists.sql
     ```
   - *Optional cold-start optimization*: After the schema is created in Supabase, you may set `RUN_DB_INIT=false` in Vercel Backend Environment Variables so `main.py` skips `Base.metadata.create_all` on every cold start.
   - *Note*: The project uses `Base.metadata.create_all` + `backend/migrate_watchlists.sql` (no Alembic).

---

## 3. Deploying the Backend (`backend/`) to Vercel

1. In Vercel, click **Add New → Project** and select your GitHub repository.
2. Set **Root Directory** to `backend`.
3. Vercel reads `backend/vercel.json` and `backend/.vercelignore`:
   - **Install Command**: `pip install -r requirements-vercel.txt` (excludes `notebook`, `ipykernel`, `pytest`, and `ml/data/*.csv` to stay under Vercel's **250 MB uncompressed** Python serverless limit).
   - **Entrypoint**: `backend/api/index.py` exposing `app`.
4. Add **Environment Variables** in the Vercel Backend Project settings (do not commit real secrets):

   | Variable | Example / Placeholder |
   |---|---|
   | `DATABASE_URL` | `postgresql+psycopg2://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:6543/postgres?sslmode=require` |
   | `SECRET_KEY` | `<LONG_RANDOM_HEX_SECRET>` |
   | `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` |
   | `CORS_ORIGINS` | `https://<YOUR_FRONTEND_PROJECT>.vercel.app` |
   | `RUN_DB_INIT` | `false` *(optional, after initial schema creation)* |

5. Deploy and verify `GET https://<YOUR_BACKEND_PROJECT>.vercel.app/` returns `{"status": "ok"}`.

---

## 4. Deploying the Frontend (`frontend/`) to Vercel

1. In Vercel, click **Add New → Project** and select the same GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Build settings (auto-detected by Vite):
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
   - **SPA Routing**: `frontend/vercel.json` rewrites all routes (`/(.*)`) to `/index.html` so refreshing `/dashboard`, `/market`, `/watchlist`, `/history`, or `/preferences` works cleanly.
4. Add **Environment Variables** in the Vercel Frontend Project settings:

   | Variable | Example / Placeholder |
   |---|---|
   | `VITE_API_URL` | `https://<YOUR_BACKEND_PROJECT>.vercel.app` |

5. Deploy, then copy the live frontend URL back into the backend's `CORS_ORIGINS` environment variable and redeploy the backend if needed.

---

## 5. Vercel Execution & Dependency Limits Check

- **Bundle Size (250 MB unzipped limit)**:
  - `backend/requirements-vercel.txt` removes Jupyter (`notebook`, `ipykernel`) and `pytest`, and `backend/.vercelignore` excludes `venv/`, `tests/`, and large `ml/data/*.csv` datasets while retaining the trained `.joblib` models in `backend/ml/models/`.
  - *Caveat*: Scientific Python packages (`pandas`, `numpy`, `scikit-learn`, `matplotlib`, `yfinance`, `langgraph`, `fpdf2`) are large; if the combined unzipped size exceeds Vercel's 250 MB limit on your plan, enable `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` (if supported) or host the FastAPI backend on **Render** / **Railway** / **Docker** while keeping the React frontend on Vercel.
- **Execution Timeout**:
  - `backend/vercel.json` sets `maxDuration: 60` (requires Fluid Compute or Pro; Hobby default is 10s).
  - Live evaluation (`backend/scripts/run_evaluation.py`) measured `1.46s`–`9.30s` per full 4-agent LangGraph run (`avg 3.87s`). Cold Yahoo Finance fetches near `9.3s` are close to a strict `10s` Hobby timeout; enabling Fluid Compute on Vercel gives up to `60s`.
- **Stateless Cache**:
  - The 5-minute in-memory cache (`_cache` in `market_data.py`) lives per warm serverless instance and is not shared across cold starts.

---

## 6. Docker & Docker Compose Requirements (Local / Container Hosting)

Per the original project document, containerized deployment uses:
- **`db`**: PostgreSQL 16+ with persistent volume and healthcheck (`pg_isready`).
- **`backend`**: Python 3.13 + `uvicorn app.main:app --host 0.0.0.0 --port 8000` reading `DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `CORS_ORIGINS`.
- **`frontend`**: Multi-stage Node 22 build (`npm run build`) served via Nginx (with SPA `try_files $uri /index.html;`) or Vite preview.

---

## 7. GitHub Actions CI Requirements

Per Milestone 4 / Module 10, a CI workflow (`.github/workflows/ci.yml`) on push/PR to `main` / `hamza` should run:
1. **Backend Job**: Python 3.13, `pip install -r backend/requirements.txt`, `pytest -v` (95 tests).
2. **Frontend Job**: Node 22, `npm ci`, `npm run build` (`vite build`).
