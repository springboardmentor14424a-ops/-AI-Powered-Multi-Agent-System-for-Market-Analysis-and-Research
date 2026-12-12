import math
import numpy as np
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

@app.get("/stocks/{symbol}/history")
def stock_history(
    symbol: str,
    period: str = Query(default="1mo")
):
    allowed_periods = ["1mo", "3mo", "6mo", "1y", "2y", "5y"]

    if period not in allowed_periods:
        raise HTTPException(
            status_code=400,
            detail="Invalid period"
        )

    result = get_historical_data(symbol, period)

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Historical data not found"
        )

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
def full_research(symbol: str):

    result = run_full_research(symbol)

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Research could not be completed"
        )

    cleaned_result = clean_non_finite_values(result)

    return cleaned_result