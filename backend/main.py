import json
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
import yfinance as yf

from ml_predictor import predict_stock_trend
from fundamental_agent import run_fundamental_analysis
from technical_agent import run_technical_analysis
from forecast_agent import run_price_forecast
from news_sentiment_agent import run_news_sentiment_analysis
from risk_analysis_agent import run_risk_analysis
from supervisor_agent import run_supervisor_research
from report_generator import build_structured_report, render_markdown_report, render_pdf_report
from langgraph_agent import run_langgraph_for_watchlist, run_langgraph_for_company
from database import get_db
import models
import market_data
from security import hash_password, verify_password, create_access_token, verify_token

# Create FastAPI application
app = FastAPI(title="Multi-Agent Stock Research Analyst")

# Enable CORS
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


@app.get("/")
def home():
    return {"message": "Welcome to Multi-Agent Stock Research Analyst API!"}


class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    confirm_password: str


@app.post("/register")
def register_user(user: RegisterRequest, db: Session = Depends(get_db)):
    if user.password != user.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    existing_user = db.query(models.User).filter(models.User.email == user.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = hash_password(user.password)
    new_user = models.User(full_name=user.full_name, email=str(user.email), password_hash=hashed_password)

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": "User registered successfully!",
        "user_id": new_user.user_id,
        "full_name": new_user.full_name,
        "email": new_user.email
    }


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@app.post("/login")
def login_user(user_credentials: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == user_credentials.email).first()
    if not user or not verify_password(user_credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = create_access_token(data={"sub": str(user.user_id)})

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "message": "Login successful!",
        "user": {
            "user_id": user.user_id,
            "full_name": user.full_name,
            "email": user.email
        }
    }


# --- DASHBOARD & PREFERENCES ENDPOINTS ---

@app.get("/dashboard")
def get_dashboard(user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()

    return {
        "message": f"Welcome to your secure dashboard, {user.full_name}!",
        "user_id": user.user_id,
        "email": user.email,
        "preferred_market": user.preferred_market or "NASDAQ",
        "preferred_period": user.preferred_period or "1 Year",
        "status": "Authentication verified successfully"
    }


class PreferencesUpdate(BaseModel):
    preferred_market: str
    preferred_period: str


@app.put("/preferences")
def update_preferences(prefs: PreferencesUpdate, user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.preferred_market = prefs.preferred_market
    user.preferred_period = prefs.preferred_period
    db.commit()

    return {
        "message": "Preferences updated successfully",
        "preferred_market": user.preferred_market,
        "preferred_period": user.preferred_period
    }


# --- LEGACY SINGLE WATCHLIST ENDPOINTS ---

class WatchlistCreate(BaseModel):
    stock_symbol: str


@app.post("/watchlist")
def add_to_watchlist(item: WatchlistCreate, user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    new_item = models.Watchlist(user_id=user.user_id, stock_symbol=item.stock_symbol.upper())
    db.add(new_item)
    db.commit()
    db.refresh(new_item)

    return {
        "message": f"Successfully added {new_item.stock_symbol} to your watchlist!",
        "item": {
            "id": new_item.id,
            "stock_symbol": new_item.stock_symbol
        }
    }


@app.get("/watchlist")
def get_watchlist(user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    watchlist = db.query(models.Watchlist).filter(models.Watchlist.user_id == user_id).all()

    return {
        "watchlist": [
            {
                "id": item.id,
                "stock_symbol": item.stock_symbol,
                "added_at": item.added_at
            }
            for item in watchlist
        ]
    }


@app.delete("/watchlist/{item_id}")
def remove_from_watchlist(item_id: int, user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    item = db.query(models.Watchlist).filter(
        models.Watchlist.id == item_id,
        models.Watchlist.user_id == user_id
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Stock not found in your watchlist")

    db.delete(item)
    db.commit()

    return {"message": f"Successfully removed {item.stock_symbol} from watchlist"}


# --- YAHOO FINANCE ENDPOINT ---

@app.get("/stock/{symbol}")
def get_stock_data(symbol: str, user_id: int = Depends(verify_token)):
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period="1d")

        if hist.empty:
            raise HTTPException(status_code=404, detail=f"Could not find market data for {symbol}")

        current_price = hist['Close'].iloc[-1]

        info = ticker.info
        company_name = info.get("shortName", symbol)
        currency = info.get("currency", "USD")

        return {
            "symbol": symbol.upper(),
            "company_name": company_name,
            "current_price": round(current_price, 2),
            "currency": currency
        }

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error fetching data from Yahoo Finance: {str(e)}")


# --- RESEARCH HISTORY ENDPOINTS ---

class ResearchCreate(BaseModel):
    ticker: str


@app.post("/research/start")
def start_research_task(request: ResearchCreate, user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    new_task = models.ResearchTask(
        user_id=user.user_id,
        ticker=request.ticker.strip().upper(),
        market=user.preferred_market or "NSE",
        requested_period=user.preferred_period or "1 Year",
        status="Processing"
    )

    db.add(new_task)
    db.commit()
    db.refresh(new_task)

    try:
        result = run_langgraph_for_company(
            symbol=new_task.ticker,
            market=new_task.market,
            watchlist_name="Research Launch",
            horizon="1w"
        )
        new_task.status = "Completed"
        new_task.completed_at = datetime.utcnow()
        db.commit()
        db.refresh(new_task)
        company_tag = result.get("company_tag", "Completed")
    except Exception as e:
        new_task.status = "Failed"
        new_task.completed_at = datetime.utcnow()
        db.commit()
        db.refresh(new_task)
        company_tag = str(e)

    return {
        "message": f"Research {new_task.status.lower()} for {new_task.ticker}",
        "task": {
            "task_id": new_task.task_id,
            "ticker": new_task.ticker,
            "status": new_task.status,
            "company_tag": company_tag
        }
    }


@app.get("/research/history")
def get_research_history(user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    tasks = db.query(models.ResearchTask).filter(
        models.ResearchTask.user_id == user_id
    ).order_by(models.ResearchTask.created_at.desc()).all()

    return {
        "history": [
            {
                "task_id": task.task_id,
                "ticker": task.ticker,
                "market": task.market,
                "requested_period": task.requested_period,
                "status": task.status,
                "created_at": task.created_at
            }
            for task in tasks
        ]
    }


# --- MODULE 2: STOCK SEARCH & MARKET DATA ENDPOINTS ---

@app.get("/stocks/search")
def search_stock(query: str, user_id: int = Depends(verify_token)):
    if not query.strip():
        raise HTTPException(status_code=400, detail="Search query cannot be empty")
    return market_data.search_companies(query)


@app.get("/stocks/data/{symbol}")
def get_market_data(
    symbol: str,
    market: Optional[str] = None,
    period: Optional[str] = None,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    selected_market = market or (user.preferred_market if user else "NASDAQ") or "NASDAQ"
    selected_period = period or (user.preferred_period if user else "1 Year") or "1 Year"

    try:
        data = market_data.get_full_market_data(
            symbol=symbol,
            market=selected_market,
            period=selected_period
        )
        if not data["validation"]["is_valid"]:
            raise HTTPException(
                status_code=404,
                detail=f"No valid market data found for {symbol} on {selected_market}"
            )
        return data
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to retrieve market data: {str(e)}")


# --- MODULE 3: FUNDAMENTAL ANALYSIS & ML AGENT ENDPOINTS ---

@app.get("/agents/fundamental/{symbol}")
def get_fundamental_analysis(
    symbol: str,
    market: Optional[str] = None,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    selected_market = market or (user.preferred_market if user else "NASDAQ") or "NASDAQ"

    try:
        return run_fundamental_analysis(symbol=symbol, market=selected_market)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fundamental analysis failed: {str(e)}")


@app.get("/agents/ml-predict/{symbol}")
def get_ml_prediction(
    symbol: str,
    market: str = "NSE",
    user_id: int = Depends(verify_token)
):
    try:
        return predict_stock_trend(symbol, market)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ML prediction failed: {str(e)}")


# --- MODULE 4: TECHNICAL ANALYSIS AGENT ENDPOINT ---

@app.get("/agents/technical/{symbol}")
def get_technical_analysis(
    symbol: str,
    market: Optional[str] = None,
    period: str = "1y",
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    selected_market = market or (user.preferred_market if user else "NSE") or "NSE"

    try:
        return run_technical_analysis(
            symbol=symbol,
            market=selected_market,
            period=period
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Technical analysis failed: {str(e)}")


# --- MODULE 5: MULTI-WATCHLISTS, FORECASTING, LANGGRAPH & ALERTS ---

class WatchlistGroupCreate(BaseModel):
    name: str
    category: Optional[str] = None


class WatchlistCompanyCreate(BaseModel):
    stock_symbol: str
    market: str = "NSE"
    company_label: Optional[str] = None


@app.get("/watchlists")
def list_watchlist_groups(user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    groups = db.query(models.WatchlistGroup).filter(
        models.WatchlistGroup.user_id == user_id
    ).order_by(models.WatchlistGroup.created_at.desc()).all()

    return {
        "watchlists": [
            {
                "id": grp.id,
                "name": grp.name,
                "category": grp.category,
                "created_at": grp.created_at,
                "companies": [
                    {
                        "id": comp.id,
                        "stock_symbol": comp.stock_symbol,
                        "company_label": comp.company_label or comp.stock_symbol,
                        "market": comp.market,
                        "added_at": comp.added_at,
                    }
                    for comp in grp.companies
                ],
            }
            for grp in groups
        ]
    }


@app.post("/watchlists")
def create_watchlist_group(
    payload: WatchlistGroupCreate,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Watchlist name cannot be empty")

    existing = db.query(models.WatchlistGroup).filter(
        models.WatchlistGroup.user_id == user_id,
        models.WatchlistGroup.name == clean_name
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Watchlist '{clean_name}' already exists")

    new_group = models.WatchlistGroup(
        user_id=user_id,
        name=clean_name,
        category=(payload.category.strip() if payload.category else None)
    )
    db.add(new_group)
    db.commit()
    db.refresh(new_group)

    return {
        "message": f"Watchlist '{new_group.name}' created successfully",
        "watchlist": {
            "id": new_group.id,
            "name": new_group.name,
            "category": new_group.category,
            "created_at": new_group.created_at,
            "companies": []
        }
    }


@app.delete("/watchlists/{group_id}")
def delete_watchlist_group(
    group_id: int,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    group = db.query(models.WatchlistGroup).filter(
        models.WatchlistGroup.id == group_id,
        models.WatchlistGroup.user_id == user_id
    ).first()
    if not group:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    # Detach existing alerts from the group before deleting to preserve alert history
    db.query(models.GrowthAlert).filter(
        models.GrowthAlert.group_id == group_id,
        models.GrowthAlert.user_id == user_id
    ).update({models.GrowthAlert.group_id: None})

    name = group.name
    db.delete(group)
    db.commit()
    return {"message": f"Watchlist '{name}' deleted"}


@app.post("/watchlists/{group_id}/companies")
def add_company_to_watchlist_group(
    group_id: int,
    payload: WatchlistCompanyCreate,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    group = db.query(models.WatchlistGroup).filter(
        models.WatchlistGroup.id == group_id,
        models.WatchlistGroup.user_id == user_id
    ).first()
    if not group:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    clean_symbol = payload.stock_symbol.strip().upper()
    clean_market = payload.market.strip().upper() or "NSE"
    if not clean_symbol:
        raise HTTPException(status_code=400, detail="Stock symbol cannot be empty")

    duplicate = db.query(models.WatchlistCompany).filter(
        models.WatchlistCompany.group_id == group_id,
        models.WatchlistCompany.stock_symbol == clean_symbol,
        models.WatchlistCompany.market == clean_market
    ).first()
    if duplicate:
        raise HTTPException(
            status_code=400,
            detail=f"{clean_symbol} ({clean_market}) is already in '{group.name}'"
        )

    company = models.WatchlistCompany(
        group_id=group_id,
        user_id=user_id,
        stock_symbol=clean_symbol,
        market=clean_market,
        company_label=(payload.company_label.strip() if payload.company_label else clean_symbol)
    )
    db.add(company)
    db.commit()
    db.refresh(company)

    return {
        "message": f"Added {company.stock_symbol} to '{group.name}'",
        "company": {
            "id": company.id,
            "stock_symbol": company.stock_symbol,
            "company_label": company.company_label,
            "market": company.market,
            "added_at": company.added_at
        }
    }


@app.delete("/watchlists/{group_id}/companies/{company_id}")
def remove_company_from_watchlist_group(
    group_id: int,
    company_id: int,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    company = db.query(models.WatchlistCompany).filter(
        models.WatchlistCompany.id == company_id,
        models.WatchlistCompany.group_id == group_id,
        models.WatchlistCompany.user_id == user_id
    ).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found in this watchlist")

    sym = company.stock_symbol
    db.delete(company)
    db.commit()
    return {"message": f"Removed {sym} from watchlist"}


@app.get("/agents/forecast/{symbol}")
def get_price_forecast(
    symbol: str,
    market: str = "NSE",
    horizon: str = "1w",
    user_id: int = Depends(verify_token)
):
    try:
        return run_price_forecast(symbol=symbol, market=market, horizon=horizon)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Forecast failed: {str(e)}")


@app.get("/agents/langgraph/company/{symbol}")
def run_single_company_langgraph(
    symbol: str,
    market: str = "NSE",
    horizon: str = "1w",
    threshold: float = 2.0,
    watchlist_name: str = "Quick Scan",
    user_id: int = Depends(verify_token)
):
    try:
        return run_langgraph_for_company(
            symbol=symbol,
            market=market,
            watchlist_name=watchlist_name,
            horizon=horizon,
            alert_threshold_pct=threshold
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LangGraph execution failed: {str(e)}")


@app.post("/agents/langgraph/watchlist/{group_id}")
def analyze_watchlist_with_langgraph(
    group_id: int,
    horizon: str = "1w",
    threshold: float = 2.0,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    group = db.query(models.WatchlistGroup).filter(
        models.WatchlistGroup.id == group_id,
        models.WatchlistGroup.user_id == user_id
    ).first()
    if not group:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    if not group.companies:
        raise HTTPException(status_code=400, detail=f"Watchlist '{group.name}' has no companies yet")

    company_inputs = [
        {
            "symbol": c.stock_symbol,
            "market": c.market,
            "company_label": c.company_label if c.company_label != c.stock_symbol else None
        }
        for c in group.companies
    ]

    try:
        result = run_langgraph_for_watchlist(
            watchlist_name=group.name,
            companies=company_inputs,
            horizon=horizon,
            alert_threshold_pct=threshold
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LangGraph watchlist analysis failed: {str(e)}")

    # Persist triggered growth/risk alerts to database
    saved_alerts = []
    for alert in result["alerts"]:
        db_alert = models.GrowthAlert(
            user_id=user_id,
            group_id=group.id,
            watchlist_name=group.name,
            stock_symbol=alert["symbol"],
            company_label=alert["company_label"],
            market=alert["market"],
            horizon=alert["horizon"],
            current_price=alert["current_price"],
            predicted_price=alert["predicted_price"],
            expected_growth_pct=alert["expected_growth_pct"],
            alert_type=alert["alert_type"],
            company_tag=alert["company_tag"],
            message=alert["message"],
            is_read=False
        )
        db.add(db_alert)
        db.commit()
        db.refresh(db_alert)
        saved_alerts.append({
            "id": db_alert.id,
            "watchlist_name": db_alert.watchlist_name,
            "stock_symbol": db_alert.stock_symbol,
            "company_label": db_alert.company_label,
            "market": db_alert.market,
            "horizon": db_alert.horizon,
            "current_price": db_alert.current_price,
            "predicted_price": db_alert.predicted_price,
            "expected_growth_pct": db_alert.expected_growth_pct,
            "alert_type": db_alert.alert_type,
            "company_tag": db_alert.company_tag,
            "message": db_alert.message,
            "is_read": db_alert.is_read,
            "created_at": db_alert.created_at
        })

    result["saved_alerts"] = saved_alerts
    return result


@app.get("/alerts")
def get_growth_alerts(user_id: int = Depends(verify_token), db: Session = Depends(get_db)):
    alerts = db.query(models.GrowthAlert).filter(
        models.GrowthAlert.user_id == user_id
    ).order_by(models.GrowthAlert.created_at.desc()).limit(50).all()

    unread_count = sum(1 for a in alerts if not a.is_read)

    return {
        "unread_count": unread_count,
        "alerts": [
            {
                "id": a.id,
                "group_id": a.group_id,
                "watchlist_name": a.watchlist_name,
                "stock_symbol": a.stock_symbol,
                "company_label": a.company_label,
                "market": a.market,
                "horizon": a.horizon,
                "current_price": a.current_price,
                "predicted_price": a.predicted_price,
                "expected_growth_pct": a.expected_growth_pct,
                "alert_type": a.alert_type,
                "company_tag": a.company_tag,
                "message": a.message,
                "is_read": a.is_read,
                "created_at": a.created_at
            }
            for a in alerts
        ]
    }


@app.patch("/alerts/{alert_id}/read")
def mark_alert_as_read(
    alert_id: int,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    alert = db.query(models.GrowthAlert).filter(
        models.GrowthAlert.id == alert_id,
        models.GrowthAlert.user_id == user_id
    ).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")

    alert.is_read = True
    db.commit()
    return {"message": "Alert marked as read", "id": alert.id}


@app.patch("/alerts/read-all")
def mark_all_alerts_as_read(
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    db.query(models.GrowthAlert).filter(
        models.GrowthAlert.user_id == user_id,
        models.GrowthAlert.is_read == False
    ).update({models.GrowthAlert.is_read: True})
    db.commit()
    return {"message": "All alerts marked as read"}


@app.delete("/alerts/{alert_id}")
def delete_growth_alert(
    alert_id: int,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    alert = db.query(models.GrowthAlert).filter(
        models.GrowthAlert.id == alert_id,
        models.GrowthAlert.user_id == user_id
    ).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")

    db.delete(alert)
    db.commit()
    return {"message": "Alert deleted"}


# --- MODULE 5: NEWS & SENTIMENT ANALYSIS AGENT ENDPOINT ---

@app.get("/agents/news-sentiment/{symbol}")
def get_news_sentiment(
    symbol: str,
    market: Optional[str] = None,
    max_articles: int = 12,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    selected_market = market or (user.preferred_market if user else "NSE") or "NSE"

    try:
        return run_news_sentiment_analysis(
            symbol=symbol,
            market=selected_market,
            max_articles=max_articles
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"News sentiment analysis failed: {str(e)}")


# --- MODULE 6: RISK ANALYSIS AGENT ENDPOINT ---

@app.get("/agents/risk-analysis/{symbol}")
def get_risk_analysis(
    symbol: str,
    market: Optional[str] = None,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    selected_market = market or (user.preferred_market if user else "NSE") or "NSE"

    try:
        return run_risk_analysis(
            symbol=symbol,
            market=selected_market
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Risk analysis failed: {str(e)}")


# --- MODULE 7: SUPERVISOR AGENT ORCHESTRATION ENDPOINT ---

class SupervisorResearchRequest(BaseModel):
    symbol: str
    market: Optional[str] = None
    user_query: Optional[str] = ""
    horizon: str = "1w"
    max_retries: int = 2


@app.post("/agents/supervisor/research")
def run_supervisor_endpoint(
    req: SupervisorResearchRequest,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    selected_market = req.market or (user.preferred_market if user else "NSE") or "NSE"

    try:
        return run_supervisor_research(
            symbol=req.symbol,
            market=selected_market,
            user_query=req.user_query or "",
            horizon=req.horizon,
            max_retries=max(0, min(req.max_retries, 3))
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Supervisor orchestration failed: {str(e)}")


# --- MODULE 8: AI-POWERED RESEARCH REPORT GENERATION ENDPOINT ---

@app.get("/agents/report/{symbol}")
def generate_research_report(
    symbol: str,
    market: Optional[str] = None,
    horizon: str = "1w",
    format: str = "json",
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    selected_market = market or (user.preferred_market if user else "NSE") or "NSE"
    fmt = format.strip().lower()

    try:
        report = build_structured_report(
            symbol=symbol,
            market=selected_market,
            horizon=horizon
        )
        meta = report["metadata"]
        safe_sym = meta["symbol"]

        # Persist the consolidated report in DB for Module 9 Research History
        saved = models.SavedResearchReport(
            user_id=user_id,
            symbol=safe_sym,
            resolved_symbol=meta["resolved_symbol"],
            company_name=meta["company_name"],
            market=meta["market"],
            horizon=meta["horizon"],
            overall_stance=meta["overall_stance"],
            status="Completed",
            report_json=json.dumps(report, default=str),
        )
        db.add(saved)
        db.commit()
        db.refresh(saved)
        report["report_id"] = saved.id

        if fmt in ("md", "markdown"):
            md_content = render_markdown_report(report)
            return Response(
                content=md_content,
                media_type="text/markdown; charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="{safe_sym}_research_report.md"'
                }
            )

        if fmt == "pdf":
            pdf_bytes = render_pdf_report(report)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="{safe_sym}_research_report.pdf"'
                }
            )

        return report
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")


# --- MODULE 9: PREVIOUS RESEARCH REPORTS & HISTORY ENDPOINTS ---

@app.get("/reports/history")
def get_saved_reports_history(
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    reports = (
        db.query(models.SavedResearchReport)
        .filter(models.SavedResearchReport.user_id == user_id)
        .order_by(models.SavedResearchReport.created_at.desc())
        .limit(30)
        .all()
    )
    return {
        "reports": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "resolved_symbol": r.resolved_symbol,
                "company_name": r.company_name,
                "market": r.market,
                "horizon": r.horizon,
                "overall_stance": r.overall_stance,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in reports
        ]
    }


@app.get("/reports/{report_id}")
def get_saved_report_by_id(
    report_id: int,
    format: str = "json",
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    saved = (
        db.query(models.SavedResearchReport)
        .filter(
            models.SavedResearchReport.id == report_id,
            models.SavedResearchReport.user_id == user_id,
        )
        .first()
    )
    if not saved:
        raise HTTPException(status_code=404, detail="Saved research report not found")

    report = json.loads(saved.report_json)
    report["report_id"] = saved.id
    fmt = format.strip().lower()

    if fmt in ("md", "markdown"):
        md_content = render_markdown_report(report)
        return Response(
            content=md_content,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{saved.symbol}_report_{saved.id}.md"'
            }
        )

    if fmt == "pdf":
        pdf_bytes = render_pdf_report(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{saved.symbol}_report_{saved.id}.pdf"'
            }
        )

    return report


@app.delete("/reports/{report_id}")
def delete_saved_report(
    report_id: int,
    user_id: int = Depends(verify_token),
    db: Session = Depends(get_db)
):
    saved = (
        db.query(models.SavedResearchReport)
        .filter(
            models.SavedResearchReport.id == report_id,
            models.SavedResearchReport.user_id == user_id,
        )
        .first()
    )
    if not saved:
        raise HTTPException(status_code=404, detail="Saved research report not found")

    db.delete(saved)
    db.commit()
    return {"message": f"Deleted report #{report_id} for {saved.symbol}"} 