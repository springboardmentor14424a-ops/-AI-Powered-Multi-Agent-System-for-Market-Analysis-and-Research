import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import fundamental_analysis
import marketdata
import news_analysis
import models
import schemas
import technical_analysis
from database import Base, engine, get_db
from security import create_token, get_current_user, hash_password, verify_password


# Your Google Web Client ID (ends in .apps.googleusercontent.com). Not the Client Secret.
GOOGLE_CLIENT_ID = "976269515974-hs9c7r1c4sfuicu48qb9l2cm9bkefeev.apps.googleusercontent.com"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)  # creates the tables if they don't exist
    yield


app = FastAPI(title="Multi-Agent Stock Research Analyst", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---------- Registration and login ----------
@app.post("/api/auth/register", status_code=201)
def register(body: schemas.RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This email is already registered.")
    user = models.User(
        full_name=body.full_name,
        email=email,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This email is already registered.")
    return {"message": "Registration successful. Please sign in."}


@app.post("/api/auth/login", response_model=schemas.TokenOut)
def login(body: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(models.User).where(models.User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")
    return schemas.TokenOut(access_token=create_token(user.user_id))


# ---------- Continue with Google ----------
class GoogleLoginIn(BaseModel):
    credential: str


@app.post("/api/auth/google", response_model=schemas.TokenOut)
def google_login(body: GoogleLoginIn, db: Session = Depends(get_db)):
    try:
        info = google_id_token.verify_oauth2_token(
            body.credential,
            google_requests.Request(),
            GOOGLE_CLIENT_ID,
            clock_skew_in_seconds=10,
        )
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google sign-in failed.")

    if not info.get("email_verified"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google email is not verified.")

    email = info["email"].lower()
    user = db.scalar(select(models.User).where(models.User.email == email))
    if user is None:  # first Google sign-in, so create the account
        user = models.User(
            full_name=info.get("name") or email.split("@")[0],
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    return schemas.TokenOut(access_token=create_token(user.user_id))


# ---------- Protected endpoints (a valid token is required) ----------
@app.get("/api/me", response_model=schemas.UserOut)
def me(user: models.User = Depends(get_current_user)):
    return user


@app.put("/api/me/preferences", response_model=schemas.UserOut)
def save_preferences(
    body: schemas.PreferencesIn,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.preferred_market = body.preferred_market
    user.default_period = body.default_period
    db.commit()
    db.refresh(user)
    return user


@app.get("/api/watchlist", response_model=list[schemas.SavedStockOut])
def get_watchlist(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(models.SavedStock).where(models.SavedStock.user_id == user.user_id)
    return db.scalars(q.order_by(models.SavedStock.created_at.desc())).all()


# ---------- Module 4 extra: future estimates for the whole watchlist ----------
def _watchlist_company(ticker: str, market: str):
    """Runs the technical agent for one watchlist stock and keeps only what the
    comparison chart needs: the last 60 days of prices, the 1-week and 1-month
    estimate lines, the latest signal and the estimate at the end of each horizon."""
    symbol = marketdata.normalize_ticker(ticker, market)
    result = technical_analysis.run_technical_agent(symbol, "6mo")
    if result.get("status") != "ok":
        raise ValueError(result.get("error", "Technical analysis failed."))

    estimates = result["future_estimate"]
    week, month = estimates.get("1w"), estimates.get("1m")
    if not week or not month:
        raise ValueError("Not enough price history for a future estimate.")

    rows = result["chart_data"][-60:]
    latest = result["indicators"]["latest_close"]
    est_week = week["points"][-1]["estimate"]
    est_month = month["points"][-1]["estimate"]

    return {
        "ticker": symbol,
        "latest_close": latest,
        "last_date": rows[-1]["date"],
        "rsi14": result["indicators"]["rsi14"],
        "overall_signal": result["technical_conditions"]["overall_signal"],
        "history": [{"date": r["date"], "close": r["close"]} for r in rows],
        "future": {
            "1w": [{"date": p["date"], "estimate": p["estimate"]} for p in week["points"]],
            "1m": [{"date": p["date"], "estimate": p["estimate"]} for p in month["points"]],
        },
        "estimate_1w": est_week,
        "estimate_1m": est_month,
        "change_1w_pct": round((est_week / latest - 1) * 100, 2),
        "change_1m_pct": round((est_month / latest - 1) * 100, 2),
    }


@app.get("/api/watchlist/forecast")
def watchlist_forecast(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Future estimates for the logged-in user's watchlist (up to 8 stocks),
    so they can be shown together on one comparison chart."""
    q = select(models.SavedStock).where(models.SavedStock.user_id == user.user_id)
    saved = db.scalars(q.order_by(models.SavedStock.created_at.desc())).all()[:8]
    tickers = [s.ticker for s in saved]
    market = user.preferred_market

    def load(ticker):
        # One stock failing must not break the others.
        try:
            return {"company": _watchlist_company(ticker, market)}
        except Exception as exc:
            return {"ticker": ticker, "error": str(exc)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(load, tickers))

    return {
        "companies": [r["company"] for r in results if "company" in r],
        "skipped": [{"ticker": r["ticker"], "reason": r["error"]} for r in results if "error" in r],
        "disclaimer": technical_analysis.FUTURE_DISCLAIMER,
    }


@app.post("/api/watchlist", response_model=schemas.SavedStockOut, status_code=201)
def add_to_watchlist(
    body: schemas.StockIn,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exists = db.scalar(
        select(models.SavedStock).where(
            models.SavedStock.user_id == user.user_id, models.SavedStock.ticker == body.ticker
        )
    )
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{body.ticker} is already in your watchlist.")
    item = models.SavedStock(user_id=user.user_id, ticker=body.ticker)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@app.delete("/api/watchlist/{saved_stock_id}", status_code=204)
def remove_from_watchlist(
    saved_stock_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(models.SavedStock, saved_stock_id)
    # Only the owner may delete: the owner comes from the token, not from the browser.
    if item is None or item.user_id != user.user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Stock not found.")
    db.delete(item)
    db.commit()


@app.post("/api/research-tasks", response_model=schemas.ResearchTaskOut, status_code=201)
def start_research(
    body: schemas.TaskIn,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Creates a research task for the logged-in user."""
    task = models.ResearchTask(
        user_id=user.user_id,  # taken from the verified token, never from the browser
        ticker=marketdata.normalize_ticker(body.ticker, body.market),
        market=body.market,
        requested_period=body.period,
        status="Pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@app.get("/api/research-history", response_model=list[schemas.ResearchTaskOut])
def research_history(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(models.ResearchTask).where(models.ResearchTask.user_id == user.user_id)
    return db.scalars(q.order_by(models.ResearchTask.created_at.desc())).all()


# ---------- Point 2: stock search and market data (Yahoo Finance) ----------
@app.get("/api/stocks/search")
def stock_search(
    q: str = Query(min_length=2, max_length=60),
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
):
    try:
        return marketdata.search_stocks(q, market)
    except marketdata.MarketDataError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))


@app.get("/api/stocks/{ticker}/history")
def stock_history(
    ticker: str,
    period: schemas.Period = "1Y",
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    symbol = marketdata.normalize_ticker(ticker, market or "")
    try:
        data = marketdata.get_history(symbol, period)
    except marketdata.MarketDataError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))

    if not data["from_cache"]:
        # Record where the data came from and when it was retrieved.
        db.add(models.SourceDocument(
            source_type="market_data",
            title=f"Price history (OHLCV): {symbol}, {period}",
            source_url=data["source"]["url"],
            content_hash=marketdata.content_hash(data),
        ))
        db.commit()
    return data


@app.get("/api/stocks/{ticker}/profile")
def stock_profile(
    ticker: str,
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
):
    symbol = marketdata.normalize_ticker(ticker, market or "")
    try:
        return marketdata.get_profile(symbol)
    except marketdata.MarketDataError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))


@app.get("/api/stocks/{ticker}/financials")
def stock_financials(
    ticker: str,
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    symbol = marketdata.normalize_ticker(ticker, market or "")
    try:
        data = marketdata.get_financials(symbol)
    except marketdata.MarketDataError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))

    if not data["from_cache"]:
        # Record where the data came from and when it was retrieved.
        db.add(models.SourceDocument(
            source_type="financial_statements",
            title=f"Financial statements: {symbol}",
            source_url=data["source"]["url"],
            content_hash=marketdata.content_hash(data),
        ))
        db.commit()
    return data


# ---------- Module 3: Fundamental Analysis Agent ----------
@app.get("/api/stocks/{ticker}/fundamental-analysis")
def stock_fundamental_analysis(
    ticker: str,
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = stock_financials(ticker, market, user, db)
    symbol = marketdata.normalize_ticker(ticker, market or "")
    return fundamental_analysis.run_fundamental_agent(data, symbol)


# ---------- Module 4: Technical Analysis Agent ----------
@app.get("/api/stocks/{ticker}/technical-analysis")
def stock_technical_analysis(
    ticker: str,
    period: str = Query("6mo", pattern="^(6mo|1y|2y)$"),
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
):
    symbol = marketdata.normalize_ticker(ticker, market or "")
    result = technical_analysis.run_technical_agent(symbol, period)
    if result.get("status") != "ok":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, result.get("error", "Technical analysis failed."))
    return result


# ---------- Module 5: News and Sentiment Analysis Agent ----------
@app.get("/api/stocks/{ticker}/news-analysis")
def stock_news_analysis(
    ticker: str,
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
):
    symbol = marketdata.normalize_ticker(ticker, market or "")
    try:
        return news_analysis.run_news_agent(symbol)
    except Exception as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"News analysis failed: {exc}")


# ---------- Module 6: Risk Analysis Agent ----------
import risk_analysis


@app.get("/api/stocks/{ticker}/risk-analysis")
def stock_risk_analysis(
    ticker: str,
    market: schemas.Market | None = None,
    user: models.User = Depends(get_current_user),
):
    symbol = marketdata.normalize_ticker(ticker, market or "")
    try:
        return risk_analysis.run_risk_agent(symbol)
    except Exception as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Risk analysis failed: {exc}")


# ---------- Module 7: Supervisor Agent ----------
import supervisor
from datetime import datetime, timezone
from fastapi.encoders import jsonable_encoder
from sqlalchemy import JSON, Column, DateTime, Integer, String, delete


class SupervisorResult(Base):
    __tablename__ = "supervisor_results"
    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, index=True)
    agent = Column(String(30))
    status = Column(String(20))
    details = Column(JSON)
    saved_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


PROGRESS = {}  # task id -> what each agent is doing right now


@app.get("/api/research-tasks/{task_id}/progress")
def research_progress(
    task_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.get(models.ResearchTask, task_id)
    if task is None or task.user_id != user.user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research task not found.")
    return {"agents": PROGRESS.get(task_id, [])}


@app.post("/api/research-tasks/{task_id}/run")
def run_research_task(
    task_id: int,
    question: str = "",
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.get(models.ResearchTask, task_id)
    # Only the owner may run it: the owner comes from the token, not from the browser.
    if task is None or task.user_id != user.user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research task not found.")

    task.status = "Running"
    db.commit()
    PROGRESS[task_id] = []
    try:
        output = supervisor.run_supervisor(
            task.ticker, task.market, question,
            on_progress=lambda rows: PROGRESS.update({task_id: rows}),
        )
    except Exception as exc:
        task.status = "Failed"
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Supervisor failed: {exc}")

    # Save one row per agent (replacing any rows from an earlier run of this task)
    db.execute(delete(SupervisorResult).where(SupervisorResult.task_id == task_id))
    for name, section in output["report"]["sections"].items():
        db.add(SupervisorResult(
            task_id=task_id,
            agent=name,
            status=section["status"],
            details=jsonable_encoder(section),
        ))

    overall = output["report"]["overall_status"]
    task.status = "Incomplete" if overall == "Completed with gaps" else overall
    db.commit()
    return output
