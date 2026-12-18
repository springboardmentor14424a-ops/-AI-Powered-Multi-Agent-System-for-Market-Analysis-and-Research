
import datetime
import logging
import os
import re
import math
from typing import Optional

from dotenv import load_dotenv



import yfinance as yf
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

# Load environment variables BEFORE importing application modules
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

import auth
import database
import models
import schemas



# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

APP_NAME = "Multi-Agent Stock Research Analyst"

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")

# Configure this environment variable with comma-separated
# frontend origins, e.g. http://localhost:5173
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    ).split(",")
    if origin.strip()
]

app = FastAPI(
    title=APP_NAME,
    description="Backend API for stock research, market data and user workspaces.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# ---------------------------------------------------------
# DATABASE INITIALIZATION
# ---------------------------------------------------------

@app.on_event("startup")
def initialize_database():
    """
    Create database tables that do not already exist.

    For a production deployment, use Alembic migrations
    instead of relying on create_all().
    """
    models.Base.metadata.create_all(bind=database.engine)
    logger.info("Database initialized successfully.")


# ---------------------------------------------------------
# CONSTANTS AND HELPERS
# ---------------------------------------------------------

ALLOWED_MARKETS = {"NSE", "BSE", "US"}

ALLOWED_PERIODS = {
    "1mo",
    "3mo",
    "6mo",
    "1y",
    "2y",
    "5y",
    "10y",
    "ytd",
    "max",
}

TICKER_PATTERN = re.compile(r"^[A-Za-z0-9.^=_-]{1,20}$")


def get_or_create_preferences(
    db: Session,
    user_id: int
):
    preferences = (
        db.query(models.UserPreference)
        .filter(models.UserPreference.user_id == user_id)
        .first()
    )

    if preferences is None:
        preferences = models.UserPreference(user_id=user_id)
        db.add(preferences)
        db.commit()
        db.refresh(preferences)

    return preferences

def normalize_ticker(ticker: str, market: str) -> str:
    """
    Convert a user-entered ticker into a Yahoo Finance symbol.

    NSE: RELIANCE -> RELIANCE.NS
    BSE: RELIANCE -> RELIANCE.BO
    US:  AAPL -> AAPL
    """

    ticker = ticker.strip().upper()
    market = market.strip().upper()

    if not ticker or not TICKER_PATTERN.fullmatch(ticker):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid stock ticker."
        )

    if market not in ALLOWED_MARKETS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported market. Choose NSE, BSE or US."
        )

    if market == "NSE":
        if ticker.endswith(".BO"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A BSE ticker cannot be used with the NSE market."
            )
        if not ticker.endswith(".NS"):
            ticker += ".NS"

    elif market == "BSE":
        if ticker.endswith(".NS"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An NSE ticker cannot be used with the BSE market."
            )
        if not ticker.endswith(".BO"):
            ticker += ".BO"

    return ticker


def update_task_status(
    db: Session,
    task,
    task_status: str,
    completed: bool = False
):
    """Update and persist the status of a research task."""

    task.status = task_status

    if completed:
        task.completed_at = datetime.datetime.now(datetime.timezone.utc)

    db.commit()


def serialize_financial_statement(statement):
    """Convert a yfinance financial statement into JSON-safe records."""

    if statement is None or statement.empty:
        return []

    records = []

    for period in statement.columns:
        metrics = {}

        for metric, value in statement[period].items():
            try:
                numeric_value = float(value)

                metrics[str(metric)] = (
                    numeric_value
                    if math.isfinite(numeric_value)
                    else None
                )

            except (TypeError, ValueError, OverflowError):
                metrics[str(metric)] = (
                    None if value is None else str(value)
                )

        if any(value is not None for value in metrics.values()):
            records.append({
                "period_end": period.strftime("%Y-%m-%d"),
                "metrics": metrics
            })

    return records


def serialize_company_profile(info):
    """Extract useful company profile fields from yfinance."""

    profile_fields = [
        "longName",
        "symbol",
        "sector",
        "industry",
        "country",
        "website",
        "currency",
        "marketCap",
        "enterpriseValue",
        "trailingPE",
        "forwardPE",
        "priceToBook",
        "beta",
        "dividendYield",
        "fullTimeEmployees",
        "longBusinessSummary"
    ]

    profile = {}

    for field in profile_fields:
        value = info.get(field)

        if value is None:
            profile[field] = None

        elif isinstance(value, (str, bool)):
            profile[field] = value

        else:
            try:
                numeric_value = float(value)

                profile[field] = (
                    int(numeric_value)
                    if math.isfinite(numeric_value)
                    and numeric_value.is_integer()
                    else numeric_value
                    if math.isfinite(numeric_value)
                    else None
                )

            except (TypeError, ValueError, OverflowError):
                profile[field] = str(value)

    return profile


# ---------------------------------------------------------
# GENERAL / HEALTH ENDPOINTS
# ---------------------------------------------------------

@app.get("/")
def root():
    return {
        "message": f"{APP_NAME} API is running.",
        "version": "1.0.0"
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }


# ---------------------------------------------------------
# AUTHENTICATION
# ---------------------------------------------------------

@app.post(
    "/api/auth/register",
    status_code=status.HTTP_201_CREATED
)
def register_user(
    user_data: schemas.UserRegister,
    db: Session = Depends(database.get_db)
):
    if user_data.password != user_data.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passwords do not match."
        )

    existing_user = (
        db.query(models.User)
        .filter(models.User.email == user_data.email)
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )

    try:
        new_user = models.User(
            full_name=user_data.full_name,
            email=user_data.email,
            password_hash=auth.hash_password(user_data.password)
        )

        db.add(new_user)
        db.flush()

        preferences = models.UserPreference(
            user_id=new_user.user_id
        )

        db.add(preferences)
        db.commit()
        db.refresh(new_user)

        return {
            "message": "User registered successfully."
        }

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error during user registration.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to register your account."
        )


@app.post(
    "/api/auth/login",
    response_model=schemas.TokenResponse
)
def login_user(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(database.get_db)
):
    user = (
        db.query(models.User)
        .filter(models.User.email == form_data.username)
        .first()
    )

    if (
    not user
    or not user.password_hash
    or not auth.verify_password(
        form_data.password,
        user.password_hash
    )
):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = auth.create_access_token(
        data={"user_id": user.user_id}
    )

    return {
    "access_token": token,
    "token_type": "bearer",
    "email": user.email,
    "full_name": user.full_name
}

@app.post("/api/auth/google")
def google_login(
    payload: schemas.GoogleAuthRequest,
    db: Session = Depends(database.get_db)
):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google sign-in is not configured."
        )

    # 1. Verify the credential with Google
    try:
        google_user = id_token.verify_oauth2_token(
            payload.credential,
            google_requests.Request(),
            GOOGLE_CLIENT_ID
        )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google credential."
        )

    # 2. Extract and validate Google's account details
    google_sub = google_user.get("sub")
    email = (google_user.get("email") or "").strip().lower()
    full_name = (google_user.get("name") or "").strip()

    if (
        not google_sub
        or not email
        or google_user.get("email_verified") is not True
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email could not be verified."
        )

    try:
        # 3. Look for an account already linked to this Google identity
        user = (
            db.query(models.User)
            .filter(models.User.google_sub == google_sub)
            .first()
        )

        # 4. If not linked, check whether this email already has an account
        if user is None:
            user = (
                db.query(models.User)
                .filter(models.User.email == email)
                .first()
            )

            if user:
                if user.google_sub and user.google_sub != google_sub:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This email is linked to another Google account."
                    )

                # Link the verified Google identity to the existing account
                user.google_sub = google_sub

            else:
                # 5. Create a new Google-only account
                user = models.User(
                    full_name=full_name or email.split("@")[0],
                    email=email,
                    password_hash=None,
                    google_sub=google_sub
                )

                db.add(user)
                db.flush()

                db.add(
                    models.UserPreference(
                        user_id=user.user_id
                    )
                )

        # 6. Save account changes
        db.commit()
        db.refresh(user)

        # 7. Issue the same JWT format used by password login
        token = auth.create_access_token(
            data={"user_id": user.user_id}
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "email": user.email,
            "full_name": user.full_name
        }

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        logger.exception("Google account creation or linking conflict.")

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to link this Google account. Please try again."
        )

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error during Google authentication.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to complete Google sign-in."
        )


# ---------------------------------------------------------
# USER WORKSPACE / PREFERENCES
# ---------------------------------------------------------

@app.get("/api/workspace/preferences")
def get_preferences(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    return get_or_create_preferences(
        db,
        current_user.user_id
    )


@app.put("/api/workspace/preferences")
def update_preferences(
    pref_data: schemas.PreferenceUpdate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    preferences = get_or_create_preferences(
        db,
        current_user.user_id
    )

    preferences.preferred_market = pref_data.preferred_market.upper()
    preferences.default_period = pref_data.default_period

    try:
        db.commit()
        db.refresh(preferences)

        return {
    "message": "Preferences updated successfully.",
    "preferred_market": preferences.preferred_market,
    "default_period": preferences.default_period
}

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to update user preferences.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update preferences."
        )


@app.get("/api/workspace/history")
def get_research_history(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    history = (
        db.query(models.ResearchTask)
        .filter(models.ResearchTask.user_id == current_user.user_id)
        .order_by(models.ResearchTask.created_at.desc())
        .all()
    )

    return history


# ---------------------------------------------------------
# WATCHLIST
# ---------------------------------------------------------

@app.get(
    "/api/watchlists",
    response_model=list[schemas.WatchlistResponse]
)
def get_all_watchlists(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    return (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.user_id == current_user.user_id
        )
        .order_by(models.Watchlist.created_at.asc())
        .all()
    )


@app.post(
    "/api/watchlists",
    response_model=schemas.WatchlistResponse,
    status_code=status.HTTP_201_CREATED
)
def create_watchlist(
    watchlist_data: schemas.WatchlistCreate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    name = watchlist_data.name.strip()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Watchlist name cannot be empty."
        )

    existing_watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.user_id == current_user.user_id,
            models.Watchlist.name == name
        )
        .first()
    )

    if existing_watchlist:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A watchlist with this name already exists."
        )

    new_watchlist = models.Watchlist(
        user_id=current_user.user_id,
        name=name
    )

    try:
        db.add(new_watchlist)
        db.commit()
        db.refresh(new_watchlist)

        return new_watchlist

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to create watchlist.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create watchlist."
        )

@app.get(
    "/api/watchlists/{watchlist_id}/stocks",
    response_model=list[schemas.SavedStockResponse]
)
def get_watchlist_stocks(
    watchlist_id: int,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.watchlist_id == watchlist_id,
            models.Watchlist.user_id == current_user.user_id
        )
        .first()
    )

    if not watchlist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist not found."
        )

    return (
        db.query(models.SavedStock)
        .filter(
            models.SavedStock.watchlist_id == watchlist_id
        )
        .order_by(models.SavedStock.ticker.asc())
        .all()
    )

@app.post(
    "/api/watchlists/{watchlist_id}/stocks",
    status_code=status.HTTP_201_CREATED
)
def add_stock_to_named_watchlist(
    watchlist_id: int,
    stock: schemas.WatchlistAdd,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.watchlist_id == watchlist_id,
            models.Watchlist.user_id == current_user.user_id
        )
        .first()
    )

    if not watchlist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist not found."
        )

    ticker = stock.ticker.strip().upper()

    if not ticker or not TICKER_PATTERN.fullmatch(ticker):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid stock ticker."
        )

    new_stock = models.SavedStock(
        watchlist_id=watchlist_id,
        ticker=ticker
    )

    try:
        db.add(new_stock)
        db.commit()

        return {
            "message": f"{ticker} added to '{watchlist.name}' successfully."
        }

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This stock is already in this watchlist."
        )

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to add stock to named watchlist.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to add stock to watchlist."
        )


@app.delete("/api/watchlists/{watchlist_id}/stocks/{ticker}")
def remove_stock_from_named_watchlist(
    watchlist_id: int,
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.watchlist_id == watchlist_id,
            models.Watchlist.user_id == current_user.user_id
        )
        .first()
    )

    if not watchlist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist not found."
        )

    ticker = ticker.strip().upper()

    stock_item = (
        db.query(models.SavedStock)
        .filter(
            models.SavedStock.watchlist_id == watchlist_id,
            models.SavedStock.ticker == ticker
        )
        .first()
    )

    if not stock_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stock not found in this watchlist."
        )

    try:
        db.delete(stock_item)
        db.commit()

        return {
            "message": f"{ticker} removed from '{watchlist.name}' successfully."
        }

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to remove stock from named watchlist.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to remove stock from watchlist."
        )

@app.put(
    "/api/watchlists/{watchlist_id}",
    response_model=schemas.WatchlistResponse
)
def rename_watchlist(
    watchlist_id: int,
    watchlist_data: schemas.WatchlistCreate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.watchlist_id == watchlist_id,
            models.Watchlist.user_id == current_user.user_id
        )
        .first()
    )

    if not watchlist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist not found."
        )

    if watchlist.name == "My Watchlist":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The default watchlist cannot be renamed."
        )

    name = watchlist_data.name.strip()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Watchlist name cannot be empty."
        )

    duplicate = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.user_id == current_user.user_id,
            models.Watchlist.name == name,
            models.Watchlist.watchlist_id != watchlist_id
        )
        .first()
    )

    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A watchlist with this name already exists."
        )

    try:
        watchlist.name = name
        db.commit()
        db.refresh(watchlist)
        return watchlist

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to rename watchlist.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to rename watchlist."
        )


@app.delete("/api/watchlists/{watchlist_id}")
def delete_watchlist(
    watchlist_id: int,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.watchlist_id == watchlist_id,
            models.Watchlist.user_id == current_user.user_id
        )
        .first()
    )

    if not watchlist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist not found."
        )

    if watchlist.name == "My Watchlist":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The default watchlist cannot be deleted."
        )

    try:
        db.delete(watchlist)
        db.commit()

        return {
            "message": "Watchlist deleted successfully."
        }

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to delete watchlist.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete watchlist."
        )

@app.get("/api/watchlist")
def get_watchlist(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    default_watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.user_id == current_user.user_id,
            models.Watchlist.name == "My Watchlist"
        )
        .first()
    )

    if not default_watchlist:
        return []

    return (
        db.query(models.SavedStock)
        .filter(
            models.SavedStock.watchlist_id
            == default_watchlist.watchlist_id
        )
        .order_by(models.SavedStock.ticker.asc())
        .all()
    )


@app.post(
    "/api/watchlist",
    status_code=status.HTTP_201_CREATED
)
def add_to_watchlist(
    stock: schemas.WatchlistAdd,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    ticker = stock.ticker.strip().upper()

    if not ticker or not TICKER_PATTERN.fullmatch(ticker):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid stock ticker."
        )

    default_watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.user_id == current_user.user_id,
            models.Watchlist.name == "My Watchlist"
        )
        .first()
    )

    if not default_watchlist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Default watchlist not found."
        )

    duplicate = (
        db.query(models.SavedStock)
        .filter(
            models.SavedStock.watchlist_id
            == default_watchlist.watchlist_id,
            models.SavedStock.ticker == ticker
        )
        .first()
    )

    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This stock is already in your watchlist."
        )

    new_stock = models.SavedStock(
        watchlist_id=default_watchlist.watchlist_id,
        ticker=ticker
    )

    try:
        db.add(new_stock)
        db.commit()
        db.refresh(new_stock)

        return {
            "message": f"{ticker} added to your watchlist successfully."
        }

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This stock is already in your watchlist."
        )

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to add stock to watchlist.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update your watchlist."
        )

@app.delete("/api/watchlist/{ticker}")
def remove_from_watchlist(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    ticker = ticker.strip().upper()

    default_watchlist = (
        db.query(models.Watchlist)
        .filter(
            models.Watchlist.user_id == current_user.user_id,
            models.Watchlist.name == "My Watchlist"
        )
        .first()
    )

    if not default_watchlist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Default watchlist not found."
        )

    stock_item = (
        db.query(models.SavedStock)
        .filter(
            models.SavedStock.watchlist_id
            == default_watchlist.watchlist_id,
            models.SavedStock.ticker == ticker
        )
        .first()
    )

    if not stock_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stock not found in your watchlist."
        )

    try:
        db.delete(stock_item)
        db.commit()

        return {
            "message": "Stock removed from your watchlist successfully."
        }

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to remove stock from watchlist.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update your watchlist."
        )



# ---------------------------------------------------------
# STOCK NOTES
# ---------------------------------------------------------

@app.post(
    "/api/notes",
    response_model=schemas.StockNoteResponse,
    status_code=status.HTTP_201_CREATED
)
def create_stock_note(
    note_data: schemas.StockNoteCreate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    ticker = normalize_ticker(
        note_data.ticker,
        note_data.market
    )

    content = note_data.content.strip()

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Note content cannot be empty."
        )

    new_note = models.StockNote(
        user_id=current_user.user_id,
        ticker=ticker,
        market=note_data.market,
        content=content
    )

    try:
        db.add(new_note)
        db.commit()
        db.refresh(new_note)

        return new_note

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to create stock note.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save stock note."
        )


@app.get(
    "/api/notes/{ticker}",
    response_model=list[schemas.StockNoteResponse]
)
def get_stock_notes(
    ticker: str,
    market: schemas.MarketType,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    normalized_ticker = normalize_ticker(ticker, market)

    return (
        db.query(models.StockNote)
        .filter(
            models.StockNote.user_id == current_user.user_id,
            models.StockNote.ticker == normalized_ticker,
            models.StockNote.market == market
        )
        .order_by(models.StockNote.updated_at.desc())
        .all()
    )


@app.put(
    "/api/notes/{note_id}",
    response_model=schemas.StockNoteResponse
)
def update_stock_note(
    note_id: int,
    note_data: schemas.StockNoteUpdate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    note = (
        db.query(models.StockNote)
        .filter(
            models.StockNote.note_id == note_id,
            models.StockNote.user_id == current_user.user_id
        )
        .first()
    )

    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stock note not found."
        )

    content = note_data.content.strip()

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Note content cannot be empty."
        )

    try:
        note.content = content

        db.commit()
        db.refresh(note)

        return note

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to update stock note.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update stock note."
        )


@app.delete("/api/notes/{note_id}")
def delete_stock_note(
    note_id: int,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    note = (
        db.query(models.StockNote)
        .filter(
            models.StockNote.note_id == note_id,
            models.StockNote.user_id == current_user.user_id
        )
        .first()
    )

    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stock note not found."
        )

    try:
        db.delete(note)
        db.commit()

        return {
            "message": "Stock note deleted successfully."
        }

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to delete stock note.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete stock note."
        )


# ---------------------------------------------------------
# MARKET DATA / STOCK SEARCH
# ---------------------------------------------------------

@app.get("/api/market/compare")
def compare_stocks(
    tickers: str,
    market: str = "NSE",
    period: str = "1y",
    current_user: models.User = Depends(auth.get_current_user),
):
    """
    Compare 2–3 stocks in the same market.

    This endpoint does not create research tasks or history records.
    """

    market = market.strip().upper()
    period = period.strip().lower()

    if market not in ALLOWED_MARKETS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported market. Choose NSE, BSE or US."
        )

    if period not in ALLOWED_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported historical period."
        )

    ticker_list = [
        item.strip().upper()
        for item in tickers.split(",")
        if item.strip()
    ]

    if len(ticker_list) < 2 or len(ticker_list) > 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide between 2 and 3 stock tickers."
        )

    if len(set(ticker_list)) != len(ticker_list):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Duplicate stock tickers are not allowed."
        )

    results = []

    def find_metric(records, possible_names):
        """Find the newest available value for a financial metric."""

        for record in records:
            metrics = record.get("metrics", {})

            for name in possible_names:
                value = metrics.get(name)

                if isinstance(value, (int, float)):
                    return value

        return None

    for ticker in ticker_list:
        yahoo_ticker = normalize_ticker(ticker, market)

        try:
            stock = yf.Ticker(yahoo_ticker)

            history = stock.history(
                period=period,
                auto_adjust=False
            )

            if history is None or history.empty:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No historical market data found for {ticker}."
                )

            history = history.dropna(subset=["Close"])

            if history.empty:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No valid closing prices found for {ticker}."
                )

            price_history = [
                {
                    "date": index.strftime("%Y-%m-%d"),
                    "close": float(row["Close"])
                }
                for index, row in history.iterrows()
            ]

            latest_price = price_history[-1]["close"]

            previous_price = (
                price_history[-2]["close"]
                if len(price_history) > 1
                else None
            )

            price_change_percent = (
                (
                    (latest_price - previous_price)
                    / previous_price
                ) * 100
                if previous_price
                else None
            )

            try:
                company_info = stock.info or {}
            except Exception:
                company_info = {}

            profile = serialize_company_profile(company_info)

            try:
                income_statement = serialize_financial_statement(
                    stock.income_stmt
                )
            except Exception:
                income_statement = []

            try:
                balance_sheet = serialize_financial_statement(
                    stock.balance_sheet
                )
            except Exception:
                balance_sheet = []

            try:
                cash_flow = serialize_financial_statement(
                    stock.cashflow
                )
            except Exception:
                cash_flow = []

            revenue = find_metric(
                income_statement,
                ["Total Revenue", "Operating Revenue"]
            )

            net_income = find_metric(
                income_statement,
                ["Net Income", "Net Income Common Stockholders"]
            )

            total_debt = find_metric(
                balance_sheet,
                ["Total Debt", "Long Term Debt And Capital Lease Obligation"]
            )

            total_equity = find_metric(
                balance_sheet,
                [
                    "Stockholders Equity",
                    "Total Stockholder Equity",
                    "Total Equity Gross Minority Interest"
                ]
            )

            current_assets = find_metric(
                balance_sheet,
                ["Current Assets", "Total Current Assets"]
            )

            current_liabilities = find_metric(
                balance_sheet,
                ["Current Liabilities", "Total Current Liabilities"]
            )

            operating_cash_flow = find_metric(
                cash_flow,
                [
                    "Operating Cash Flow",
                    "Cash Flow From Continuing Operating Activities"
                ]
            )

            revenue_growth = None

            if len(income_statement) >= 2:
                latest_revenue = find_metric(
                    income_statement[:1],
                    ["Total Revenue", "Operating Revenue"]
                )

                previous_revenue = find_metric(
                    income_statement[1:2],
                    ["Total Revenue", "Operating Revenue"]
                )

                if latest_revenue is not None and previous_revenue:
                    revenue_growth = (
                        (
                            latest_revenue - previous_revenue
                        ) / abs(previous_revenue)
                    ) * 100

            profit_margin = (
                (net_income / revenue) * 100
                if net_income is not None and revenue
                else None
            )

            debt_to_equity = (
                total_debt / total_equity
                if total_debt is not None and total_equity
                else None
            )

            current_ratio = (
                current_assets / current_liabilities
                if current_assets is not None and current_liabilities
                else None
            )

            results.append({
                "ticker": ticker,
                "yahoo_ticker": yahoo_ticker,
                "company_name": (
    profile.get("longName")
    or ticker
),
"currency": profile.get("currency"),

# Format expected by the frontend
"price_summary": {
    "latest_price": latest_price,
    "previous_price": previous_price,
    "percentage_change": price_change_percent,
    "currency": profile.get("currency"),
},

"company_profile": profile,

"data_source": {
    "provider": "Yahoo Finance",
    "retrieved_at": datetime.datetime.now(
        datetime.timezone.utc
    ).isoformat(),
},

# Keep the original fields too
"price": latest_price,
                "price_change_percent": price_change_percent,
                "fifty_two_week_high": company_info.get(
                    "fiftyTwoWeekHigh"
                ),
                "fifty_two_week_low": company_info.get(
                    "fiftyTwoWeekLow"
                ),
                "market_cap": profile.get("marketCap"),
                "trailing_pe": profile.get("trailingPE"),
                "price_to_book": profile.get("priceToBook"),
                "revenue": revenue,
                "net_income": net_income,
                "profit_margin": profit_margin,
                "revenue_growth": revenue_growth,
                "debt_to_equity": debt_to_equity,
                "current_ratio": current_ratio,
                "operating_cash_flow": operating_cash_flow,
                "price_history": price_history,
            })

        except HTTPException:
            raise

        except Exception as exc:
            logger.exception(
                "Comparison data retrieval failed for %s",
                yahoo_ticker
            )

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Could not retrieve comparison data for {ticker}."
            ) from exc

    return {
        "market": market,
        "period": period,
        "stocks": results,
        "data_source": "Yahoo Finance",
        "retrieved_at": datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(),
    }

@app.get("/api/market/search")
def search_stock(
    ticker: str,
    market: str = "NSE",
    period: str = "1y",
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db)
):
    """
    Search for a stock and retrieve historical market data.

    Returns:
    - Research task ID
    - Ticker and company name
    - Historical OHLCV data (all available records)
    """

    market = market.strip().upper()
    period = period.strip().lower()

    if period not in ALLOWED_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Unsupported historical period. "
                "Choose 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd or max."
            )
        )

    yahoo_ticker = normalize_ticker(ticker, market)

    # Create a research task before retrieving market data.
    task = models.ResearchTask(
        user_id=current_user.user_id,
        ticker=yahoo_ticker,
        market=market,
        requested_period=period,
        status="PROCESSING"
    )

    try:
        db.add(task)
        db.commit()
        db.refresh(task)

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Could not create research task.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to start stock research."
        )

    try:
        stock = yf.Ticker(yahoo_ticker)

        history = stock.history(
            period=period,
            auto_adjust=False
        )

        if history.empty:
            update_task_status(db, task, "FAILED")

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"No historical market data was found for "
                    f"{yahoo_ticker}."
                )
            )

        required_columns = [
            "Open",
            "High",
            "Low",
            "Close",
            "Volume"
        ]

        missing_columns = [
            column
            for column in required_columns
            if column not in history.columns
        ]

        if missing_columns:
            update_task_status(db, task, "FAILED")

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The market data provider returned incomplete data."
            )

        # Track the original number of records.
        original_records = len(history)

        # Treat infinite values as missing.
        history[required_columns] = history[required_columns].replace(
            [float("inf"), float("-inf")],
            float("nan")
        )

        # 1. Remove records with missing OHLCV values.
        missing_records = int(
            history[required_columns].isna().any(axis=1).sum()
        )

        history = history.dropna(subset=required_columns)

        # 2. Remove duplicate trading dates, keeping the latest occurrence.
        duplicate_records = int(
            history.index.duplicated(keep="last").sum()
        )

        history = history.loc[~history.index.duplicated(keep="last")]

        # 3. Validate price relationships and trading volumes.
        invalid_price_mask = (
            (history["Open"] <= 0)
            | (history["High"] <= 0)
            | (history["Low"] <= 0)
            | (history["Close"] <= 0)
            | (history["Volume"] < 0)
            | (
                history["High"]
                < history[["Open", "Close", "Low"]].max(axis=1)
            )
            | (
                history["Low"]
                > history[["Open", "Close", "High"]].min(axis=1)
            )
        )

        invalid_records = int(invalid_price_mask.sum())

        history = history.loc[~invalid_price_mask]

        # 4. Ensure valid records remain.
        if history.empty:
            update_task_status(db, task, "FAILED")

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No valid historical price records were found."
            )

        # Summarize data quality.
        data_quality = {
            "original_records": original_records,
            "missing_records_removed": missing_records,
            "duplicate_records_removed": duplicate_records,
            "invalid_records_removed": invalid_records,
            "valid_records": len(history),
            "validation_status": "PASSED"
        }

        # Select the most recent 50 records.

        # Format historical records for the frontend.
        def format_history(dataframe):
            formatted = []

            for date, row in dataframe.iterrows():
                formatted.append({
                    "date": date.strftime("%Y-%m-%d"),
                    "open": round(float(row["Open"]), 2),
                    "high": round(float(row["High"]), 2),
                    "low": round(float(row["Low"]), 2),
                    "close": round(float(row["Close"]), 2),
                    "volume": int(row["Volume"])
                })

            return formatted

        chart_data = format_history(history)
        formatted_history = chart_data

        summary = {
            "first_date": history.index[0].strftime("%Y-%m-%d"),
            "latest_date": history.index[-1].strftime("%Y-%m-%d"),
            "total_records": len(history)
        }



        # Retrieve company profile information.
        company_info = {}

        try:
            company_info = stock.info or {}
        except Exception:
            logger.warning(
                "Could not retrieve company information for %s.",
                yahoo_ticker
            )

        company_profile = serialize_company_profile(company_info)

        company_name = (
            company_info.get("longName")
            or company_info.get("shortName")
            or yahoo_ticker
        )

        # Retrieve annual and quarterly financial statements.
        statement_attributes = {
            "annual_income_statement": "income_stmt",
            "annual_balance_sheet": "balance_sheet",
            "annual_cash_flow": "cashflow",
            "quarterly_income_statement": "quarterly_income_stmt",
            "quarterly_balance_sheet": "quarterly_balance_sheet",
            "quarterly_cash_flow": "quarterly_cashflow"
        }

        financial_statements = {}

        for dataset_name, attribute_name in statement_attributes.items():
            try:
                statement = getattr(stock, attribute_name)
                financial_statements[dataset_name] = (
                    serialize_financial_statement(statement)
                )

            except Exception:
                logger.warning(
                    "Could not retrieve %s for %s.",
                    dataset_name,
                    yahoo_ticker
                )
                financial_statements[dataset_name] = []

        # Record the data provider and retrieval timestamp.
        retrieved_at = datetime.datetime.now(
            datetime.timezone.utc
        )

        source_document = models.SourceDocument(
            task_id=task.task_id,
            source_type="MARKET_DATA",
            title=f"Yahoo Finance market data for {yahoo_ticker}",
            url=f"https://finance.yahoo.com/quote/{yahoo_ticker}/",
            publisher="Yahoo Finance",
            retrieved_at=retrieved_at,
            content_summary=(
                "Company profile, historical OHLCV prices "
                "and available annual and quarterly financial statements."
            ),
            metadata_json={
                "provider": "Yahoo Finance",
                "ticker": yahoo_ticker,
                "market": market,
                "requested_period": period,
                "retrieved_at": retrieved_at.isoformat(),
                "datasets": list(financial_statements.keys())
            }
        )

        db.add(source_document)

        update_task_status(
            db,
            task,
            "COMPLETED",
            completed=True
        )

        return {
            "task_id": task.task_id,
            "ticker": yahoo_ticker,
            "company_name": company_name,
            "market": market,
            "period": period,
            "summary": summary,
            "data_quality": data_quality,
            "chart_data": chart_data,
            "historical_data": formatted_history,
            "company_profile": company_profile,
            "financial_statements": financial_statements,
            "data_source": {
                "provider": "Yahoo Finance",
                "retrieved_at": retrieved_at.isoformat()
            }
        }


    except HTTPException:
        # Preserve intentional HTTP errors such as 422 and 502.
        raise

    except Exception:
        try:
            db.rollback()
            task.status = "FAILED"
            db.commit()
        except SQLAlchemyError:
            db.rollback()

        logger.exception(
            "Market data retrieval failed for %s.",
            yahoo_ticker
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Unable to retrieve stock data from the market "
                "data provider. Please try again later."
            )
        )

@app.get("/api/market/compare")
def compare_stocks(
    tickers: str,
    market: str = "NSE",
    period: str = "1y",
    current_user: models.User = Depends(auth.get_current_user)
):
    """
    Retrieve comparable market and financial data for 2–3 stocks.
    Does not create research history records.
    """

    market = market.strip().upper()
    period = period.strip().lower()

    if period not in ALLOWED_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported historical period."
        )

    requested_tickers = [
        item.strip()
        for item in tickers.split(",")
        if item.strip()
    ]

    if len(requested_tickers) not in (2, 3):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide exactly 2 or 3 stock tickers."
        )

    normalized_tickers = [
        normalize_ticker(ticker, market)
        for ticker in requested_tickers
    ]

    if len(set(normalized_tickers)) != len(normalized_tickers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select different stocks for comparison."
        )

    statement_attributes = {
        "annual_income_statement": "income_stmt",
        "annual_balance_sheet": "balance_sheet",
        "annual_cash_flow": "cashflow",
        "quarterly_income_statement": "quarterly_income_stmt",
        "quarterly_balance_sheet": "quarterly_balance_sheet",
        "quarterly_cash_flow": "quarterly_cashflow"
    }

    comparison_results = []

    for yahoo_ticker in normalized_tickers:
        try:
            stock = yf.Ticker(yahoo_ticker)

            history = stock.history(
                period=period,
                auto_adjust=False
            )

            if history.empty or "Close" not in history.columns:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"No historical price data found for {yahoo_ticker}."
                )

            history = history.replace(
                [float("inf"), float("-inf")],
                float("nan")
            )

            history = history.dropna(subset=["Close"])

            if history.empty:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"No valid closing prices found for {yahoo_ticker}."
                )

            price_history = []

            for date, row in history.iterrows():
                close = float(row["Close"])

                if math.isfinite(close):
                    price_history.append({
                        "date": date.strftime("%Y-%m-%d"),
                        "close": round(close, 2)
                    })

            if not price_history:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"No valid price records found for {yahoo_ticker}."
                )

            latest_price = price_history[-1]["close"]

            previous_price = (
                price_history[-2]["close"]
                if len(price_history) > 1
                else None
            )

            percentage_change = None

            if previous_price not in (None, 0):
                percentage_change = round(
                    (
                        (latest_price - previous_price)
                        / previous_price
                    ) * 100,
                    2
                )

            try:
                company_info = stock.info or {}
            except Exception:
                logger.warning(
                    "Could not retrieve company profile for %s.",
                    yahoo_ticker
                )
                company_info = {}

            company_profile = serialize_company_profile(company_info)

            company_name = (
                company_info.get("longName")
                or company_info.get("shortName")
                or yahoo_ticker
            )

            financial_statements = {}

            for dataset_name, attribute_name in statement_attributes.items():
                try:
                    statement = getattr(stock, attribute_name)

                    financial_statements[dataset_name] = (
                        serialize_financial_statement(statement)
                    )

                except Exception:
                    logger.warning(
                        "Could not retrieve %s for %s.",
                        dataset_name,
                        yahoo_ticker
                    )
                    financial_statements[dataset_name] = []

            comparison_results.append({
                "ticker": yahoo_ticker,
                "company_name": company_name,
                "market": market,
                "price_summary": {
                    "latest_price": latest_price,
                    "previous_price": previous_price,
                    "percentage_change": percentage_change,
                    "currency": company_profile.get("currency")
                },
                "price_history": price_history,
                "company_profile": company_profile,
                "financial_statements": financial_statements,
                "data_source": {
                    "provider": "Yahoo Finance",
                    "retrieved_at": datetime.datetime.now(
                        datetime.timezone.utc
                    ).isoformat()
                }
            })

        except HTTPException:
            raise

        except Exception:
            logger.exception(
                "Comparison data retrieval failed for %s.",
                yahoo_ticker
            )

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Unable to retrieve comparison data for {yahoo_ticker}."
            )

    return {
        "market": market,
        "period": period,
        "stocks": comparison_results,
        "stock_count": len(comparison_results),
        "data_source": "Yahoo Finance"
    }

from ml.fundamental_analysis.analysis import run_fundamental_analysis

@app.get("/api/fundamental/{ticker}")
def get_fundamental_analysis(ticker: str):
    try:
        return run_fundamental_analysis(ticker)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

from ml.technical_analysis.analysis import run_technical_analysis

@app.get("/api/technical/{ticker}")
def get_technical_analysis(ticker: str):
    try:
        return run_technical_analysis(ticker)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

from ml.sentiment_analysis.analysis import run_sentiment_analysis

@app.get("/api/sentiment/{ticker}")
def get_sentiment_analysis(ticker: str):
    try:
        return run_sentiment_analysis(ticker)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

from ml.risk_analysis.analysis import run_risk_analysis

@app.get("/api/risk/{ticker}")
def get_risk_analysis(ticker: str):
    try:
        return run_risk_analysis(ticker)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

from pydantic import BaseModel
from typing import List
from ml.technical_analysis.analysis import run_watchlist_technical_overlay

class WatchlistOverlayRequest(BaseModel):
    watchlist_name: str = "Watchlist"
    tickers: List[str]

@app.post("/api/technical/watchlist-overlay")
def post_watchlist_technical_overlay(payload: WatchlistOverlayRequest):
    try:
        return run_watchlist_technical_overlay(payload.tickers, payload.watchlist_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


import json
from fastapi.responses import Response
from ml.supervisor.graph import run_langgraph_supervisor, answer_stock_question, generate_report_pdf_bytes

class SupervisorQuestionRequest(BaseModel):
    question: str
    report: dict

@app.get("/api/report/{ticker}")
def get_supervisor_report(
    ticker: str,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    report = run_langgraph_supervisor(ticker)
    try:
        task = models.ResearchTask(
            user_id=current_user.user_id,
            ticker=report["ticker"],
            market=report["market"],
            requested_period="all-agents",
            status="COMPLETED",
            completed_at=models.utc_now(),
        )
        db.add(task)
        db.flush()

        for card in report.get("agent_cards", []):
            db.add(models.AgentResult(
                task_id=task.task_id,
                agent_type=card["agent"],
                status="COMPLETED",
                summary=card["summary"],
                result_data=json.loads(json.dumps(card, default=str)),
                completed_at=models.utc_now(),
            ))

        saved_rep = models.ResearchReport(
            task_id=task.task_id,
            title=f"{report['company_name']} ({report['ticker']}) Multi-Agent Research Report",
            executive_summary=report["executive_summary"],
            report_data=json.loads(json.dumps({k: v for k, v in report.items() if k != "raw_agents"}, default=str)),
        )
        db.add(saved_rep)
        db.commit()
        db.refresh(saved_rep)
        report["report_id"] = saved_rep.report_id
        report["task_id"] = task.task_id
    except Exception as db_err:
        print("PostgreSQL Report Save Error:", db_err)
        db.rollback()

    return report

@app.post("/api/report/ask")
def post_supervisor_question(payload: SupervisorQuestionRequest):
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="Please enter a question about the stock.")
    return answer_stock_question(payload.question, payload.report)

@app.post("/api/report/pdf")
def post_supervisor_pdf(report: dict):
    pdf_bytes = generate_report_pdf_bytes(report)
    tk = str(report.get("ticker", "STOCK")).upper()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{tk}_Research_Report.pdf"'},
    )

