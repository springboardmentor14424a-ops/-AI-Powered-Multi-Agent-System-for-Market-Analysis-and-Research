import math
import numbers
import numpy as np
import pandas as pd
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import engine, Base, get_db
from app import models
from app.schemas import UserRegister, UserResponse
from app.auth import hash_password,verify_password,create_access_token

from fastapi.security import OAuth2PasswordBearer,OAuth2PasswordRequestForm
from jose import jwt, JWTError
from app.auth import SECRET_KEY, ALGORITHM

from fastapi import Query
from app.stock_service import (
    search_stock,
    get_stock_price,
    get_historical_data
)

from app.fundamental_agent import analyze_fundamentals
from app.news_agent import analyze_news
Base.metadata.create_all(bind=engine)
from app.technical_agent import analyze_technical
app = FastAPI(
    title="Multi-Agent Stock Research Analyst",
    description="Backend API for stock research and user management",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
from app.risk_agent import analyze_risk
from app.supervisor_agent import run_full_research

@app.get("/")
def home():
    return {
        "message": "Welcome to Multi-Agent Stock Research Analyst!",
        "status": "Backend is running successfully"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/db-check")
def database_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"database": "PostgreSQL connected successfully!"}
    except Exception as e:
        return {"database": "Connection failed", "error": str(e)}


@app.post("/register", response_model=UserResponse, status_code=201)
def register_user(user: UserRegister, db: Session = Depends(get_db)):

    existing_user = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    new_user = models.User(
        full_name=user.full_name,
        email=user.email,
        hashed_password=hash_password(user.password)
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user

@app.post("/login")
def login_user(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    existing_user = db.query(models.User).filter(
        models.User.email == form_data.username
    ).first()

    if not existing_user or not verify_password(
        form_data.password, existing_user.hashed_password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    access_token = create_access_token(existing_user.id)

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")
def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=401,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise credentials_exception

    except JWTError:
        raise credentials_exception

    current_user = db.query(models.User).filter(
        models.User.id == int(user_id)
    ).first()

    if current_user is None:
        raise credentials_exception

    return current_user
@app.get("/users/me", response_model=UserResponse)
def read_current_user(
    current_user: models.User = Depends(get_current_user)
):
    return current_user
# MODULE: SAVED STOCKS / WATCHLIST

# SAVE A STOCK
@app.post("/saved-stocks")
def save_stock(
    symbol: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    symbol = symbol.strip().upper()

    if not symbol:
        raise HTTPException(
            status_code=400,
            detail="Stock symbol cannot be empty"
        )

    existing = db.query(models.SavedStock).filter(
        models.SavedStock.user_id == current_user.id,
        models.SavedStock.symbol == symbol
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Stock already saved"
        )

    saved_stock = models.SavedStock(
        user_id=current_user.id,
        symbol=symbol
    )

    db.add(saved_stock)
    db.commit()
    db.refresh(saved_stock)

    return {
        "message": "Stock saved successfully",
        "id": saved_stock.id,
        "symbol": saved_stock.symbol
    }


# GET SAVED STOCKS
@app.get("/saved-stocks")
def get_saved_stocks(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    stocks = db.query(models.SavedStock).filter(
        models.SavedStock.user_id == current_user.id
    ).order_by(
        models.SavedStock.created_at.desc()
    ).all()

    return {
        "total": len(stocks),
        "saved_stocks": [
            {
                "id": stock.id,
                "symbol": stock.symbol,
                "created_at": stock.created_at
            }
            for stock in stocks
        ]
    }


# DELETE A SAVED STOCK
@app.delete("/saved-stocks/{stock_id}")
def delete_saved_stock(
    stock_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    stock = db.query(models.SavedStock).filter(
        models.SavedStock.id == stock_id,
        models.SavedStock.user_id == current_user.id
    ).first()

    if not stock:
        raise HTTPException(
            status_code=404,
            detail="Saved stock not found"
        )

    db.delete(stock)
    db.commit()

    return {
        "message": "Stock removed successfully"
    }
# MODULE 2: STOCK SEARCH

@app.get("/stocks/search")
def stock_search(query: str):
    results = search_stock(query)

    if not results:
        raise HTTPException(
            status_code=404,
            detail="No stocks found"
        )

    return {
        "query": query,
        "results": results
    }


# GET CURRENT STOCK PRICE

@app.get("/stocks/{symbol}/price")
def stock_price(symbol: str):
    result = get_stock_price(symbol)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Stock data not found"
        )

    return result


# GET HISTORICAL STOCK DATA
def clean_json_data(data):
    """Replace NaN and infinite values with None."""

    if isinstance(data, dict):
        return {
            key: clean_json_data(value)
            for key, value in data.items()
        }

    elif isinstance(data, (list, tuple)):
        return [
            clean_json_data(value)
            for value in data
        ]

    elif isinstance(data, numbers.Real):
        if not math.isfinite(float(data)):
            return None

        return data

    return data


@app.get("/stocks/{symbol}/history")
def stock_history(
    symbol: str,
    period: str = Query(default="1mo")
):
    allowed_periods = [
        "1mo", "3mo", "6mo", "1y", "2y", "5y"
    ]

    if period not in allowed_periods:
        raise HTTPException(
            status_code=400,
            detail="Invalid period"
        )

    result = get_historical_data(symbol, period)

    if result is None or len(result) == 0:
        raise HTTPException(
            status_code=404,
            detail="Historical data not found"
        )

    # Clean NaN and infinite values
    result = clean_json_data(result)

    return {
        "symbol": symbol.upper(),
        "period": period,
        "history": result
    }
# MODULE 3: FUNDAMENTAL ANALYSIS AGENT

@app.get("/agents/fundamental/{symbol}")
def fundamental_analysis(symbol: str):

    result = analyze_fundamentals(symbol)

    if "error" in result:
        raise HTTPException(
            status_code=404,
            detail=result["error"]
        )

    return result
# TECHNICAL ANALYSIS AGENT

@app.get("/agents/technical/{symbol}")
def technical_analysis(symbol: str):

    result = analyze_technical(symbol)

    if "error" in result:
        raise HTTPException(
            status_code=404,
            detail=result["error"]
        )

    return result
@app.get("/agents/news/{symbol}")
def news_analysis(symbol: str):
    result = analyze_news(symbol)

    if "error" in result:
        raise HTTPException(
            status_code=404,
            detail=result["error"]
        )

    return result
@app.get("/agents/risk/{symbol}")
def risk_analysis(symbol: str):
    result = analyze_risk(symbol)

    if "error" in result:
        raise HTTPException(
            status_code=404,
            detail=result["error"]
        )

    return result
# MODULE 4: SUPERVISOR AGENT
def clean_non_finite_values(data):
    if isinstance(data, dict):
        return {
            key: clean_non_finite_values(value)
            for key, value in data.items()
        }

    elif isinstance(data, (list, tuple)):
        return [
            clean_non_finite_values(value)
            for value in data
        ]

    elif isinstance(data, np.ndarray):
        return clean_non_finite_values(data.tolist())

    elif isinstance(data, np.generic):
        return clean_non_finite_values(data.item())

    elif isinstance(data, float):
        if not math.isfinite(data):
            return None

    return data
@app.get("/agents/research/{symbol}")
def full_research(
    symbol: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    import yfinance as yf

    symbol = symbol.strip().upper()

    # Validate stock symbol before starting research
    try:
        stock = yf.Ticker(symbol)
        history = stock.history(period="5d")

        if history.empty:
            raise HTTPException(
                status_code=404,
                detail=f"Stock symbol '{symbol}' was not found. Please enter a valid stock symbol."
            )

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Unable to validate the stock symbol right now. Please try again later."
        )

    # Run the four research agents
    result = run_full_research(symbol)

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Research could not be completed."
        )

    cleaned_result = clean_non_finite_values(result)

    new_report = models.ResearchReport(
        user_id=current_user.id,
        symbol=symbol,
        research_score=cleaned_result.get("research_score"),
        report_data=cleaned_result
    )

    db.add(new_report)
    db.commit()

    return cleaned_result
    # RESEARCH HISTORY
@app.get("/research-history")
def get_research_history(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    from datetime import datetime, timezone

    reports = (
        db.query(models.ResearchReport)
        .filter(
            models.ResearchReport.user_id == current_user.id
        )
        .order_by(
            models.ResearchReport.created_at.desc().nullslast()
        )
        .all()
    )

    total_analyses = len(reports)

    scores = [
        report.research_score
        for report in reports
        if report.research_score is not None
    ]

    average_score = (
        round(sum(scores) / len(scores), 2)
        if scores else None
    )

    history = []

    for report in reports:

        created_at = report.created_at

        if created_at is None:
            created_at = datetime.now(timezone.utc)

        history.append({
            "id": report.id,
            "symbol": report.symbol,
            "research_score": report.research_score,
            "created_at": created_at.isoformat(),
            "report_data": report.report_data
        })

    return {
        "total_analyses": total_analyses,
        "average_score": average_score,
        "history": history
    }