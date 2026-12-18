import yfinance as yf
import pandas as pd
import numpy as np
from typing import Optional, List, Dict, Any

from app.fundamental_analysis_agent import run_fundamental_analysis
from app.news_sentiment_agent import run_news_sentiment_analysis
from app.technical_analysis_agent import TechnicalAnalysisAgent
from app.risk_analysis_agent import run_risk_analysis
import traceback
from unittest import result
from fastapi import HTTPException, Query, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError

from app.schemas import (LoginRequest, TokenResponse)
from app.security import (
    verify_password,
    create_access_token,
    SECRET_KEY,
    ALGORITHM
)
from fastapi.responses import FileResponse

from app.supervisor_agent import run_supervisor_research

from app.report_download_service import (
    create_pdf_report,
    register_report,
    get_owned_report
)

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import (Base, engine, get_db)
from app.models import (User, ResearchTask, SavedStock, UserPreferences)
from app.schemas import (UserRegister, UserResponse, ResearchTaskCreate, ResearchTaskResponse, ResearchReportResponse, StockSearchResult, SavedStockCreate, SavedStockResponse, UserPreferencesResponse, UserPreferencesCreate, StockMarketDataResponse)
from app.security import (hash_password, SECRET_KEY, ALGORITHM)
from app.yahoo_data_service import (get_stock_data, get_stock_list, search_stocks, get_stock_by_ticker, validate_stock_for_market, get_company_profile, get_data_retrieval_metadata, validate_historical_data)
from app.research_service import (
    start_research,
    complete_research,
    fail_research
)

app = FastAPI(title="Stock Research Analyst API")

technical_agent = TechnicalAnalysisAgent()

# Allow React frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create database tables
Base.metadata.create_all(bind=engine)


@app.get("/")
def home():
    return {"message": "Stock Research Analyst API is running"}


@app.post("/register", response_model=UserResponse, status_code=201)
def register_user(
    user: UserRegister,
    db: Session = Depends(get_db)
):
    full_name = user.full_name.strip()
    email = str(user.email).lower()

    if len(full_name) < 2:
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid full name"
        )

    if user.password != user.confirm_password:
        raise HTTPException(
            status_code=400,
            detail="Passwords do not match"
        )

    if len(user.password.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=400,
            detail="Password must not exceed 72 bytes"
        )

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email is already registered"
        )

    hashed_password = hash_password(user.password)

    new_user = User(
        full_name=full_name,
        email=email,
        hashed_password=hashed_password
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

        return new_user

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Email is already registered"
        )

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Registration failed. Please try again."
        )


# JWT authentication
bearer_scheme = HTTPBearer(auto_error=False)


# USER LOGIN
@app.post("/login", response_model=TokenResponse)
def login_user(
    user: LoginRequest,
    db: Session = Depends(get_db)
):
    email = str(user.email).lower()

    # Find registered user
    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    # Check whether email exists
    if not existing_user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    # bcrypt supports a maximum of 72 password bytes
    if len(user.password.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    # Verify entered password
    if not verify_password(
        user.password,
        existing_user.hashed_password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    # Generate JWT token
    access_token = create_access_token(
    user_id=existing_user.id
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "message": "Login successful"
    }


# GET LOGGED-IN USER DETAILS

@app.get("/me")
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db)
):
    # Check whether token was supplied
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Please login first"
        )

    token = credentials.credentials

    try:
        # Verify token signature and expiry
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

        user_id = int(user_id)

    except (JWTError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    # Find authenticated user using their ID
    current_user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return {
        "id": current_user.id,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "message": "Authenticated successfully"
    }


bearer_scheme = HTTPBearer(auto_error=False)


def get_authenticated_user(
    credentials: HTTPAuthorizationCredentials = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Please login first"
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )

        user_id = int(user_id)

    except (JWTError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return user




@app.post(
    "/research",
    response_model=ResearchTaskResponse,
    status_code=201
)
def create_research_task(
    research: ResearchTaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    # 1. Validate stock ticker and market
    try:
        validate_stock_for_market(
            research.stock_ticker,
            research.market
        )
    except (ValueError, FileNotFoundError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    # 2. Create a task for the logged-in user
    new_task = ResearchTask(
        user_id=current_user.id,
        company_name=research.company_name.strip(),
        stock_ticker=research.stock_ticker.strip().upper(),
        market=research.market.strip().upper(),
        analysis_period=research.analysis_period.strip(),
        status="Pending"
    )

    try:
        db.add(new_task)
        db.commit()
        db.refresh(new_task)

        task_id = new_task.id

        # 3. Update status to Processing
        start_research(db, task_id)

        # 4. Load and analyse Yahoo Finance dataset
        result = get_stock_data(
            ticker=new_task.stock_ticker,
            analysis_period=new_task.analysis_period
        )

        # 5. Prepare analysis summary
        analysis_summary = "\n".join([
            "YAHOO FINANCE HISTORICAL STOCK ANALYSIS",
            "=" * 45,
            f"Company: {new_task.company_name}",
            f"Ticker: {result['ticker']}",
            f"Market: {new_task.market}",
            f"Analysis Period: {result['analysis_period']}",
            f"Data Start: {result['data_start_date']}",
            f"Data End: {result['data_end_date']}",
            f"Records Analysed: {result['records_count']}",
            f"Starting Price: {result['starting_price']}",
            f"Ending Price: {result['ending_price']}",
            f"Highest Price: {result['highest_price']}",
            f"Lowest Price: {result['lowest_price']}",
            f"Average Price: {result['average_price']}",
            f"Average Volume: {result['average_volume']}",
            f"Price Change: {result['price_change']}",
            f"Percentage Change: {result['percentage_change']}%"
        ])

        # 6. Save analysis and mark task Completed
        complete_research(
            db,
            task_id,
            analysis_summary
        )

        db.refresh(new_task)
        return new_task

    except Exception as error:
        db.rollback()

        try:
            fail_research(
                db,
                new_task.id,
                str(error)
            )
            db.refresh(new_task)
            return new_task

        except Exception:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Unable to process research task"
            )
@app.get(
    "/research",
    response_model=list[ResearchTaskResponse]
)
def get_research_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    tasks = db.query(ResearchTask).filter(
        ResearchTask.user_id == current_user.id
    ).order_by(
        ResearchTask.research_date.desc()
    ).all()

    return tasks


@app.get(
    "/research/{task_id}/report",
    response_model=ResearchReportResponse
)
def get_research_report(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    task = db.query(ResearchTask).filter(
        ResearchTask.id == task_id,
        ResearchTask.user_id == current_user.id
    ).first()

    if not task:
        raise HTTPException(
            status_code=404,
            detail="Research task not found"
        )

    if task.status != "Completed" or not task.report_content:
        raise HTTPException(
            status_code=409,
            detail="Research report is not available yet"
        )

    return {
        "id": task.id,
        "company_name": task.company_name,
        "stock_ticker": task.stock_ticker,
        "status": task.status,
        "report_content": task.report_content
    }


# ==========================================
# MODULE 5: SAVED STOCKS AND WATCHLIST
# ==========================================


# 1. Search stocks by company name or ticker
@app.get(
    "/stocks/search",
    response_model=list[StockSearchResult]
)
def search_stock_api(
    q: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    if not q.strip():
        raise HTTPException(
            status_code=400,
            detail="Please enter a company name or ticker."
        )

    try:
        results = search_stocks(q)
        return results

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Stock search failed: {str(error)}"
        )

@app.get(
    "/stocks/{ticker}/market-data",
    response_model=StockMarketDataResponse
)
def stock_market_data(
    ticker: str,
    analysis_period: str = "3 Months",
    current_user: User = Depends(get_authenticated_user)
):
    try:
        print(f"Fetching market data for: {ticker}", flush=True)
        print(f"Analysis period: {analysis_period}", flush=True)

        result = get_stock_data(
            ticker,
            analysis_period
        )

        print("Market data fetched successfully!", flush=True)
        result["earliest_available_date"] = result.get("data_start_date")
        result["latest_available_date"] = result.get("data_end_date")

        return result

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        print("\n--- MARKET DATA ERROR ---")
        traceback.print_exc()
        print("------------------------\n")

        raise HTTPException(
            status_code=500,
            detail=f"Market data error: {str(error)}"
        )


# 2. Add a stock to the logged-in user's watchlist
@app.post(
    "/watchlist",
    response_model=SavedStockResponse,
    status_code=201
)
def add_to_watchlist(
    stock: SavedStockCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    ticker = stock.stock_ticker.strip().upper()

    stock_info = get_stock_by_ticker(ticker)

    if not stock_info:
        raise HTTPException(
            status_code=404,
            detail="Stock not found in the available dataset."
        )

    existing_stock = db.query(SavedStock).filter(
        SavedStock.user_id == current_user.id,
        SavedStock.stock_ticker == ticker
    ).first()

    if existing_stock:
        raise HTTPException(
            status_code=409,
            detail="This stock is already in your watchlist."
        )

    new_stock = SavedStock(
        user_id=current_user.id,
        company_name=stock_info["company_name"],
        stock_ticker=ticker
    )

    try:
        db.add(new_stock)
        db.commit()
        db.refresh(new_stock)

        return new_stock

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This stock is already in your watchlist."
        )

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to save stock."
        )


# 3. View only the logged-in user's saved stocks
@app.get(
    "/watchlist",
    response_model=list[SavedStockResponse]
)
def get_watchlist(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    return (
        db.query(SavedStock)
        .filter(SavedStock.user_id == current_user.id)
        .order_by(SavedStock.saved_date.desc())
        .all()
    )


# 4. Remove a stock from the logged-in user's watchlist
@app.delete("/watchlist/{ticker}")
def remove_from_watchlist(
    ticker: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    ticker = ticker.strip().upper()

    saved_stock = db.query(SavedStock).filter(
        SavedStock.user_id == current_user.id,
        SavedStock.stock_ticker == ticker
    ).first()

    if not saved_stock:
        raise HTTPException(
            status_code=404,
            detail="Stock not found in your watchlist."
        )

    db.delete(saved_stock)
    db.commit()

    return {
        "message": f"{ticker} removed from your watchlist."
    }


# ==========================================
# MODULE 6: USER PREFERENCES
# ==========================================


# 1. Get logged-in user's preferences
@app.get(
    "/preferences",
    response_model=UserPreferencesResponse
)
def get_user_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    preferences = db.query(UserPreferences).filter(
        UserPreferences.user_id == current_user.id
    ).first()

    # Create default preferences for a new user
    if not preferences:
        preferences = UserPreferences(
            user_id=current_user.id,
            market="NASDAQ",
            analysis_period="3 Months"
        )

        db.add(preferences)
        db.commit()
        db.refresh(preferences)

    return preferences


# 2. Save or update logged-in user's preferences
@app.put(
    "/preferences",
    response_model=UserPreferencesResponse
)
def save_user_preferences(
    preference_data: UserPreferencesCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user)
):
    preferences = db.query(UserPreferences).filter(
        UserPreferences.user_id == current_user.id
    ).first()

    if preferences:
        preferences.market = preference_data.market
        preferences.analysis_period = preference_data.analysis_period
    else:
        preferences = UserPreferences(
            user_id=current_user.id,
            market=preference_data.market,
            analysis_period=preference_data.analysis_period
        )
        db.add(preferences)

    db.commit()
    db.refresh(preferences)

    return preferences


@app.get("/stocks/{ticker}/profile")
def company_profile_api(
    ticker: str,
    current_user: User = Depends(get_authenticated_user)
):
    try:
        return get_company_profile(ticker)

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=502,
            detail=str(error)
        )


def clean_financial_data(data):

    if data is None or data.empty:
        return {}

    result = {}

    for column in data.columns:

        column_name = str(column)
        result[column_name] = {}

        for index, value in data[column].items():

            row_name = str(index)

            if pd.isna(value):
                cleaned_value = None

            elif isinstance(value, (np.integer,)):
                cleaned_value = int(value)

            elif isinstance(value, (np.floating,)):
                cleaned_value = float(value)

            elif isinstance(value, (int, float)):
                cleaned_value = value

            else:
                cleaned_value = str(value)

            result[column_name][row_name] = cleaned_value

    return result


@app.get("/stocks/{ticker}/financial-statements")
def financial_statements_api(
    ticker: str,
    current_user: User = Depends(get_authenticated_user)
):
    try:
        ticker = ticker.strip().upper()

        if not ticker:
            raise HTTPException(
                status_code=400,
                detail="Ticker symbol is required."
            )

        stock = yf.Ticker(ticker)

        income_statement = stock.financials
        balance_sheet = stock.balance_sheet
        cash_flow = stock.cashflow

        if (
            (income_statement is None or income_statement.empty)
            and (balance_sheet is None or balance_sheet.empty)
            and (cash_flow is None or cash_flow.empty)
        ):
            raise HTTPException(
                status_code=404,
                detail=f"No financial statements available for {ticker}."
            )

        return {
            "ticker": ticker,
            "income_statement": clean_financial_data(income_statement),
            "balance_sheet": clean_financial_data(balance_sheet),
            "cash_flow": clean_financial_data(cash_flow),
            "data_source": "Yahoo Finance",
            "retrieved_at": pd.Timestamp.now().isoformat()
        }

    except HTTPException:
        raise

    except Exception as error:
        print("FINANCIAL STATEMENT ERROR:", repr(error), flush=True)
        traceback.print_exc()

        raise HTTPException(
            status_code=502,
            detail=f"Unable to retrieve financial statements for {ticker}: {str(error)}"
        )


@app.get("/stocks/{ticker}/data-source")
def data_source_api(
    ticker: str,
    analysis_period: str = "3 Months",
    current_user: User = Depends(get_authenticated_user)
):
    try:
        return get_data_retrieval_metadata(
            ticker,
            analysis_period
        )

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@app.get("/stocks/{ticker}/validate-data")
def validate_stock_data_api(
    ticker: str,
    current_user: User = Depends(get_authenticated_user)
):
    try:
        return validate_historical_data(ticker)

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@app.get("/stocks/{ticker}/market-validation")
def stock_market_validation_api(
    ticker: str,
    market: str,
    current_user: User = Depends(get_authenticated_user)
):
    try:

        result = validate_stock_for_market(
            ticker,
            market
        )

        return {
            "ticker": ticker.upper(),
            "market": market.upper(),
            "valid": result
        }

    except FileNotFoundError as error:

        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )




# FUNDAMENTAL ANALYSIS
@app.get("/stocks/{ticker}/fundamental-analysis")
def get_fundamental_analysis(
    ticker: str,
    peers: str = Query(default="", description="Comma-separated peer ticker symbols"),
    current_user: User = Depends(get_authenticated_user)
):
    """Run fundamental analysis for a company and optional user-supplied peers."""
    try:
        ticker = ticker.strip().upper()
        if not ticker:
            raise HTTPException(
                status_code=400,
                detail="Ticker symbol is required."
            )

        peer_tickers = [
            symbol.strip().upper()
            for symbol in peers.split(",")
            if symbol.strip()
        ]

        return run_fundamental_analysis(
            ticker=ticker,
            peer_tickers=peer_tickers
        )

    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(
            status_code=502,
            detail=str(error)
        )
    except Exception as error:
        print("FUNDAMENTAL ANALYSIS ERROR:", repr(error), flush=True)
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Fundamental analysis failed for {ticker}: {str(error)}"
        )


@app.get("/stocks/{ticker}/technical-analysis")
def get_technical_analysis(
    ticker: str,
    period: str = "1y",
    interval: str = "1d"
):
    try:

        allowed_periods = [
            "1mo", "3mo", "6mo", "1y",
            "2y", "5y", "10y", "max"
        ]

        allowed_intervals = [
            "1d", "1wk", "1mo"
        ]

        if period not in allowed_periods:
            raise HTTPException(
                status_code=400,
                detail="Invalid historical period."
            )

        if interval not in allowed_intervals:
            raise HTTPException(
                status_code=400,
                detail="Invalid historical interval."
            )

        result = technical_agent.analyze_stock(
            ticker=ticker,
            period=period,
            interval=interval
        )

        return result

    except ValueError as e:

        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=f"Technical analysis failed: {str(e)}"
        )


# MODULE 5: NEWS AND SENTIMENT ANALYSIS
@app.get("/stocks/{ticker}/news-sentiment")
def get_news_sentiment(
    ticker: str,
    limit: int = Query(default=20, ge=1, le=50),
    include_official_filings: bool = Query(default=True),
    current_user: User = Depends(get_authenticated_user)
):
    """Retrieve recent financial news and official SEC filings, then classify sentiment/events."""
    try:
        return run_news_sentiment_analysis(
            ticker=ticker,
            limit=limit,
            include_official_filings=include_official_filings
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        print("NEWS SENTIMENT ERROR:", repr(error), flush=True)
        traceback.print_exc()
        raise HTTPException(
            status_code=502,
            detail=f"News and sentiment analysis failed for {ticker}: {str(error)}"
        )

# ==========================================
# MODULE 6: RISK ANALYSIS AGENT
# ==========================================

@app.post("/stocks/{ticker}/risk-analysis")
def risk_analysis_endpoint(
    ticker: str,
    analysis_period: str = Query(default="1 Year"),
    current_user: User = Depends(get_authenticated_user)
):
    """
    Run Module 6 using the existing historical-data, fundamental,
    technical and news agents. Individual agent failures are reported
    as data-quality gaps rather than silently replaced with fake values.
    """
    symbol = ticker.strip().upper()
    if not symbol:
        raise HTTPException(status_code=400, detail="Ticker symbol is required.")

    allowed_periods = ["1 Month", "3 Months", "6 Months", "1 Year", "5 Years"]
    if analysis_period not in allowed_periods:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid analysis period. Choose one of: {', '.join(allowed_periods)}"
        )

    agent_errors = {}
    historical = {}
    fundamental = {}
    technical = {}
    news = {}
    benchmark = None

    # Historical prices: use the project's existing local Yahoo dataset service.
    try:
        historical = get_stock_data(symbol, analysis_period)
    except Exception as error:
        agent_errors["historical_data"] = str(error)

    # Fundamental Analysis Agent.
    try:
        fundamental = run_fundamental_analysis(ticker=symbol)
    except Exception as error:
        agent_errors["fundamental_analysis"] = str(error)

    # Technical Analysis Agent uses Yahoo Finance history.
    period_map = {
        "1 Month": "1mo",
        "3 Months": "3mo",
        "6 Months": "6mo",
        "1 Year": "1y",
        "5 Years": "5y"
    }
    try:
        technical = technical_agent.analyze_stock(
            ticker=symbol,
            period=period_map[analysis_period],
            interval="1d"
        )
    except Exception as error:
        agent_errors["technical_analysis"] = str(error)

    # News and Sentiment Agent.
    try:
        news = run_news_sentiment_analysis(
            ticker=symbol,
            limit=20,
            include_official_filings=True
        )
    except Exception as error:
        agent_errors["news_analysis"] = str(error)

    # Attempt to retrieve SPY benchmark data over the same date range.
    try:
        rows = historical.get("historical_data", []) if isinstance(historical, dict) else []
        if rows:
            import pandas as pd
            frame = pd.DataFrame(rows)
            date_col = next((c for c in frame.columns if str(c).lower() in ("date", "datetime")), None)
            if date_col:
                dates = pd.to_datetime(frame[date_col], errors="coerce").dropna()
                if not dates.empty:
                    benchmark_frame = yf.download(
                        "SPY",
                        start=dates.min().strftime("%Y-%m-%d"),
                        end=(dates.max() + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                        auto_adjust=True,
                        progress=False,
                        threads=False
                    )
                    if not benchmark_frame.empty:
                        close = benchmark_frame["Close"]
                        if isinstance(close, pd.DataFrame):
                            close = close.iloc[:, 0]
                        benchmark = [
                            {"date": str(index.date()), "close": float(value)}
                            for index, value in close.dropna().items()
                        ]
    except Exception as error:
        agent_errors["benchmark_data"] = str(error)

    # Sector monitoring prompts are contextual, not claims of live sector research.
    sector = ""
    try:
        sector = str(fundamental.get("company", {}).get("sector") or "").lower()
    except Exception:
        pass

    sector_risks = []
    if "technology" in sector or "communication" in sector:
        sector_risks = [
            "Technology competition and product-cycle sensitivity",
            "Cybersecurity, privacy and data-protection exposure",
            "Regulatory and antitrust scrutiny"
        ]
    elif "consumer" in sector or "retail" in sector or "cyclical" in sector:
        sector_risks = [
            "Consumer-demand and discretionary-spending sensitivity",
            "Competitive pricing and operating-margin pressure",
            "Supply-chain and inventory exposure"
        ]
    elif "financial" in sector:
        sector_risks = [
            "Credit quality and default-cycle sensitivity",
            "Interest-rate and liquidity exposure",
            "Regulatory and capital-requirement changes"
        ]
    elif "health" in sector:
        sector_risks = [
            "Regulatory approval and reimbursement uncertainty",
            "Product liability and litigation exposure",
            "Research, development and patent-cycle risk"
        ]

    try:
        result = run_risk_analysis(
            ticker=symbol,
            historical_data=historical,
            fundamental_analysis=fundamental,
            technical_analysis=technical,
            news_analysis=news,
            sector_risks=sector_risks,
            benchmark_data=benchmark,
            source_metadata={
                "analysis_period": analysis_period,
                "data_start_date": historical.get("data_start_date") if isinstance(historical, dict) else None,
                "data_end_date": historical.get("data_end_date") if isinstance(historical, dict) else None,
                "market": historical.get("market") if isinstance(historical, dict) else None,
                "agent_errors": agent_errors
            }
        )
        result["agent_errors"] = agent_errors
        return result
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        print("RISK ANALYSIS ERROR:", repr(error), flush=True)
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Risk analysis failed for {symbol}: {str(error)}"
        )


# ==========================================
# MODULE 7: SUPERVISOR AGENT + REPORT DOWNLOAD
# Add these imports near the top of main.py:
# from fastapi.responses import FileResponse
# from app.supervisor_agent import run_supervisor_research
# from app.report_download_service import create_pdf_report, register_report, get_owned_report
# ==========================================

@app.post("/supervisor/research")
def supervisor_research(
    payload: Dict[str, Any],
    current_user: User = Depends(get_authenticated_user)
):
    try:
        # LangGraph runs the plan, agent nodes, retries, validation and report assembly.
        report = run_supervisor_research(payload)
        report_id, filename = create_pdf_report(report)
        register_report(report_id, current_user.id, filename)
        return {
            "report_id": report_id,
            "filename": filename,
            "download_url": f"/supervisor/reports/{report_id}/download",
            "status": report["status"],
            "report": report
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        print("SUPERVISOR ERROR:", repr(error), flush=True)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Supervisor research failed: {str(error)}")


@app.get("/supervisor/reports/{report_id}/download")
def download_supervisor_report(
    report_id: str,
    current_user: User = Depends(get_authenticated_user)
):
    path = get_owned_report(report_id, current_user.id)
    if path is None:
        raise HTTPException(status_code=404, detail="Report not found or access denied.")
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=path.name
    )
