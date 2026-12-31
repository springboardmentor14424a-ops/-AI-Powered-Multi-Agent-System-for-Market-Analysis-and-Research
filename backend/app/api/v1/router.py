from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import secrets
import time
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from ...analytics.financial_math import validate_and_normalize_ohlcv
from ...core.config import settings
from ...core.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    create_access_token,
    decode_access_token,
    hash_password,
    normalize_email,
    verify_password,
)
from ...db.session import SessionLocal, get_db
from ...models.tables import (
    AgentResult,
    ImportedDataset,
    InstrumentRecord,
    ResearchReport,
    ResearchTask,
    SavedStock,
    TaskEvent,
    User,
    UserPreference,
    UserSession,
)
from ...providers.market_provider import (
    fetch_financial_statements,
    fetch_market_history,
    normalize_ticker_for_exchange,
    search_instruments,
)
from ...schemas.contracts import (
    CreateResearchTaskRequest,
    LoginRequest,
    PreferencesUpdateRequest,
    RegisterRequest,
    SaveDatasetRequest,
    WatchlistAddRequest,
)
from ...services.report_export import format_report_markdown, format_report_pdf_bytes
from ...workers.durable_worker import worker_instance

router = APIRouter(prefix="/api/v1", tags=["stockpilot-v1"])

_RATE_LIMIT_BUCKETS: dict[str, list[float]] = {}


def _enforce_rate_limit(request: Request, max_hits: int, window_seconds: int = 60) -> None:
    ip = request.client.host if request.client else "unknown"
    key = f"{request.url.path}:{ip}"
    now = time.monotonic()
    hits = [t for t in _RATE_LIMIT_BUCKETS.get(key, []) if now - t < window_seconds]
    if len(hits) >= max_hits:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
        )
    hits.append(now)
    _RATE_LIMIT_BUCKETS[key] = hits


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _set_session_cookies(response: Response, access_token: str, csrf_token: str) -> None:
    is_secure = settings.cookie_secure
    samesite = "none" if is_secure else "lax"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=is_secure,
        samesite=samesite,
        path="/",
        max_age=settings.session_ttl_seconds,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=is_secure,
        samesite=samesite,
        path="/",
        max_age=settings.session_ttl_seconds,
    )


def _clear_session_cookies(response: Response) -> None:
    is_secure = settings.cookie_secure
    samesite = "none" if is_secure else "lax"
    response.delete_cookie(SESSION_COOKIE_NAME, path="/", secure=is_secure, samesite=samesite)
    response.delete_cookie(CSRF_COOKIE_NAME, path="/", secure=is_secure, samesite=samesite)


def _build_user_profile(user: User, prefs: UserPreference | None) -> dict[str, Any]:
    return {
        "uid": user.user_id,
        "fullName": user.full_name,
        "email": user.normalized_email,
        "preferredMarket": prefs.preferred_market if prefs else "NSE",
        "defaultPeriod": prefs.default_analysis_period if prefs else "1Y",
        "theme": prefs.theme if prefs else "light",
        "createdAt": user.created_at.isoformat() if user.created_at else None,
        "updatedAt": (prefs.updated_at if prefs else user.updated_at).isoformat(),
    }


def get_current_auth(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, str]:
    auth_header = request.headers.get("authorization", "")
    bearer_token = auth_header[7:].strip() if auth_header.startswith("Bearer ") else ""
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    token = bearer_token or cookie_token
    used_cookie = bool(not bearer_token and cookie_token)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized: Missing authentication token.",
        )

    if used_cookie and request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
        csrf_header = request.headers.get("x-csrf-token", "")
        if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed.",
            )

    claims = decode_access_token(token)
    if not claims:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized: Invalid or expired authentication token.",
        )

    session_id = str(claims["jti"])
    user_id = str(claims["sub"])
    sess = db.get(UserSession, session_id)
    now = _utcnow()
    if sess is None or sess.user_id != user_id or sess.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or revoked. Please sign in again.",
        )
    exp = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or inactive.",
        )
    return user, session_id


def _upsert_instrument(
    db: Session,
    *,
    ticker: str,
    company_name: str,
    exchange: str,
    provider_symbol: str,
    currency: str,
    sector: str | None = None,
    industry: str | None = None,
    provider: str = "stockpilot-catalog",
) -> InstrumentRecord:
    norm = normalize_ticker_for_exchange(ticker, exchange)
    existing = db.scalar(
        select(InstrumentRecord).where(
            InstrumentRecord.exchange_code == exchange,
            InstrumentRecord.ticker == norm["localTicker"],
            InstrumentRecord.provider == provider,
        )
    )
    if existing is not None:
        return existing

    inst = InstrumentRecord(
        canonical_name=company_name,
        exchange_code=exchange,
        ticker=norm["localTicker"],
        provider_symbol=provider_symbol or norm["providerSymbol"],
        currency=(currency or norm["currency"]).upper(),
        sector=sector,
        industry=industry,
        provider=provider,
    )
    db.add(inst)
    db.flush()
    return inst


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(text("SELECT 1"))
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    return {
        "status": "ok",
        "service": "stockpilot-fastapi",
        "databaseDialect": dialect,
        "workerId": worker_instance.worker_id,
        "aiConfigured": bool(settings.gemini_api_key),
        "aiModel": settings.gemini_model,
        "supportedMarkets": ["NSE", "BSE", "NASDAQ", "NYSE"],
        "timestamp": _utcnow().isoformat(),
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _enforce_rate_limit(request, max_hits=20)
    email = normalize_email(payload.email)
    existing = db.scalar(select(User).where(User.normalized_email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    now = _utcnow()
    user = User(
        full_name=payload.fullName.strip(),
        normalized_email=email,
        password_hash=hash_password(payload.password),
        auth_provider="local",
        is_active=True,
    )
    db.add(user)
    db.flush()

    prefs = UserPreference(
        user_id=user.user_id,
        preferred_market="NSE",
        default_analysis_period="1Y",
        theme="light",
    )
    db.add(prefs)

    session_id = f"sess_{uuid.uuid4().hex[:24]}"
    expires_at = now + timedelta(seconds=settings.session_ttl_seconds)
    db.add(UserSession(
        session_id=session_id,
        user_id=user.user_id,
        expires_at=expires_at,
    ))
    db.commit()
    db.refresh(user)

    access_token = create_access_token(user_id=user.user_id, email=email, session_id=session_id)
    csrf_token = secrets.token_urlsafe(24)
    _set_session_cookies(response, access_token, csrf_token)

    return {
        "user": _build_user_profile(user, prefs),
        "accessToken": access_token,
        "csrfToken": csrf_token,
        "expiresAt": expires_at.isoformat(),
    }


@router.post("/auth/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _enforce_rate_limit(request, max_hits=30)
    email = normalize_email(payload.email)
    user = db.scalar(select(User).where(User.normalized_email == email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    now = _utcnow()
    session_id = f"sess_{uuid.uuid4().hex[:24]}"
    expires_at = now + timedelta(seconds=settings.session_ttl_seconds)
    db.add(UserSession(session_id=session_id, user_id=user.user_id, expires_at=expires_at))
    db.commit()

    prefs = db.get(UserPreference, user.user_id)
    access_token = create_access_token(user_id=user.user_id, email=email, session_id=session_id)
    csrf_token = secrets.token_urlsafe(24)
    _set_session_cookies(response, access_token, csrf_token)

    return {
        "user": _build_user_profile(user, prefs),
        "accessToken": access_token,
        "csrfToken": csrf_token,
        "expiresAt": expires_at.isoformat(),
    }


@router.post("/auth/logout")
def logout(
    response: Response,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    _, session_id = auth
    sess = db.get(UserSession, session_id)
    if sess is not None:
        sess.revoked_at = _utcnow()
        db.commit()
    _clear_session_cookies(response)
    return {"ok": True}




@router.get("/auth/me")
def get_me(
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    prefs = db.get(UserPreference, user.user_id)
    return {"user": _build_user_profile(user, prefs)}


@router.get("/preferences")
def get_preferences(
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    prefs = db.get(UserPreference, user.user_id)
    return {"preferences": _build_user_profile(user, prefs)}


@router.put("/preferences")
def update_preferences(
    payload: PreferencesUpdateRequest,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    if payload.fullName:
        user.full_name = payload.fullName.strip()

    prefs = db.get(UserPreference, user.user_id)
    if prefs is None:
        prefs = UserPreference(
            user_id=user.user_id,
            preferred_market=payload.preferredMarket,
            default_analysis_period=payload.defaultPeriod,
            theme=payload.theme or "light",
        )
        db.add(prefs)
    else:
        prefs.preferred_market = payload.preferredMarket
        prefs.default_analysis_period = payload.defaultPeriod
        if payload.theme:
            prefs.theme = payload.theme
    db.commit()
    db.refresh(user)
    db.refresh(prefs)
    return {"preferences": _build_user_profile(user, prefs)}


@router.get("/instruments/search")
async def instrument_search(
    request: Request,
    q: str = "",
    market: str = "ALL",
    _: tuple[User, str] = Depends(get_current_auth),
) -> dict[str, Any]:
    _enforce_rate_limit(request, max_hits=40)
    mkt = market.strip().upper() or "ALL"
    if mkt not in {"NSE", "BSE", "NASDAQ", "NYSE", "ALL"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid market filter. Expected NSE, BSE, NASDAQ, NYSE, or ALL.",
        )
    return await search_instruments(q, mkt)


@router.get("/watchlist")
def list_watchlist(
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    rows = db.execute(
        select(SavedStock, InstrumentRecord)
        .join(InstrumentRecord, SavedStock.instrument_id == InstrumentRecord.instrument_id)
        .where(SavedStock.user_id == user.user_id)
        .order_by(SavedStock.created_at.desc())
    ).all()
    items = [
        {
            "id": saved.saved_stock_id,
            "userId": saved.user_id,
            "ticker": inst.ticker,
            "companyName": inst.canonical_name,
            "exchange": inst.exchange_code,
            "providerSymbol": inst.provider_symbol,
            "currency": inst.currency,
            "createdAt": saved.created_at.isoformat(),
        }
        for saved, inst in rows
    ]
    return {"items": items}




@router.get("/watchlist/{saved_stock_id}/market-history")
async def get_watchlist_market_history(
    saved_stock_id: str,
    request: Request,
    period: str = Query("1Y"),
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    _enforce_rate_limit(request, max_hits=20)

    period = period.strip().upper()
    if period not in {"1M", "3M", "6M", "1Y", "5Y"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported period. Use 1M, 3M, 6M, 1Y or 5Y.",
        )

    row = db.execute(
        select(SavedStock, InstrumentRecord)
        .join(InstrumentRecord, SavedStock.instrument_id == InstrumentRecord.instrument_id)
        .where(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == user.user_id,
        )
    ).first()

    if row is None:
        raise HTTPException(status_code=404, detail="Watchlist item not found.")

    _, inst = row
    instrument = {
        "ticker": inst.ticker,
        "companyName": inst.canonical_name,
        "exchange": inst.exchange_code,
        "providerSymbol": inst.provider_symbol,
        "currency": inst.currency,
        "sector": inst.sector,
        "industry": inst.industry,
    }

    try:
        data = await fetch_market_history(instrument, period, "live")
        return {
            **data,
            "symbol": inst.provider_symbol,
            "period": period,
        }
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Market history could not be retrieved from the data provider.",
        ) from None


@router.get("/watchlist/{saved_stock_id}/financial-statements")
async def get_watchlist_financial_statements(
    saved_stock_id: str,
    request: Request,
    period: str = Query("annual"),
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    _enforce_rate_limit(request, max_hits=20)

    period = period.strip().lower()
    if period not in {"annual", "quarterly"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported period. Use annual or quarterly.",
        )

    row = db.execute(
        select(SavedStock, InstrumentRecord)
        .join(InstrumentRecord, SavedStock.instrument_id == InstrumentRecord.instrument_id)
        .where(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == user.user_id,
        )
    ).first()

    if row is None:
        raise HTTPException(status_code=404, detail="Watchlist item not found.")

    _, inst = row
    instrument = {
        "ticker": inst.ticker,
        "companyName": inst.canonical_name,
        "exchange": inst.exchange_code,
        "providerSymbol": inst.provider_symbol,
        "currency": inst.currency,
        "sector": inst.sector,
        "industry": inst.industry,
    }

    try:
        return await fetch_financial_statements(instrument, period)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Financial statements could not be retrieved from the data provider.",
        ) from None


@router.post("/watchlist")
def add_watchlist(
    payload: WatchlistAddRequest,
    response: Response,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    norm = normalize_ticker_for_exchange(payload.ticker, payload.exchange)
    inst = _upsert_instrument(
        db,
        ticker=norm["localTicker"],
        company_name=payload.companyName.strip(),
        exchange=payload.exchange,
        provider_symbol=payload.providerSymbol or norm["providerSymbol"],
        currency=payload.currency or norm["currency"],
        sector=payload.sector,
        industry=payload.industry,
        provider=payload.provider or "stockpilot-catalog",
    )

    existing = db.scalar(
        select(SavedStock).where(
            SavedStock.user_id == user.user_id,
            SavedStock.instrument_id == inst.instrument_id,
        )
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        saved = existing
        deduplicated = True
    else:
        response.status_code = status.HTTP_201_CREATED
        saved = SavedStock(user_id=user.user_id, instrument_id=inst.instrument_id)
        db.add(saved)
        deduplicated = False

    db.commit()
    db.refresh(saved)
    return {
        "item": {
            "id": saved.saved_stock_id,
            "userId": saved.user_id,
            "ticker": inst.ticker,
            "companyName": inst.canonical_name,
            "exchange": inst.exchange_code,
            "providerSymbol": inst.provider_symbol,
            "currency": inst.currency,
            "createdAt": saved.created_at.isoformat(),
        },
        "deduplicated": deduplicated,
    }


@router.delete("/watchlist/{saved_stock_id}")
def delete_watchlist(
    saved_stock_id: str,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    user, _ = auth
    saved = db.scalar(
        select(SavedStock).where(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == user.user_id,
        )
    )
    if saved is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist item not found.")
    db.delete(saved)
    db.commit()
    return {"ok": True}


@router.post("/datasets/validate")
def validate_dataset(
    payload: dict[str, Any],
    request: Request,
    _: tuple[User, str] = Depends(get_current_auth),
) -> dict[str, Any]:
    _enforce_rate_limit(request, max_hits=20)
    rows = payload.get("rows")
    if not isinstance(rows, list) or len(rows) == 0 or len(rows) > 2500:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Dataset must contain between 1 and 2,500 rows.",
        )
    return validate_and_normalize_ohlcv(
        rows,
        provider="user-csv-import",
        provenance="user_imported",
    )


@router.get("/datasets")
def list_datasets(
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    rows = db.scalars(
        select(ImportedDataset)
        .where(ImportedDataset.user_id == user.user_id)
        .order_by(ImportedDataset.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": d.dataset_id,
                "userId": d.user_id,
                "fileName": d.file_name,
                "ticker": d.ticker,
                "companyName": d.company_name,
                "exchange": d.exchange,
                "currency": d.currency,
                "rowCount": d.row_count,
                "dateFrom": d.date_from,
                "dateTo": d.date_to,
                "validationSummary": d.validation_summary_json,
                "rows": d.rows_json,
                "createdAt": d.created_at.isoformat(),
            }
            for d in rows
        ]
    }


@router.post("/datasets", status_code=status.HTTP_201_CREATED)
def create_dataset(
    payload: SaveDatasetRequest,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    ds = ImportedDataset(
        user_id=user.user_id,
        file_name=payload.fileName.strip(),
        ticker=payload.ticker.strip().upper(),
        company_name=payload.companyName.strip(),
        exchange=payload.exchange,
        currency=payload.currency.strip().upper(),
        row_count=len(payload.rows),
        date_from=payload.dateFrom,
        date_to=payload.dateTo,
        validation_summary_json=payload.validationSummary,
        rows_json=[r.model_dump() for r in payload.rows],
    )
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return {
        "dataset": {
            "id": ds.dataset_id,
            "userId": ds.user_id,
            "fileName": ds.file_name,
            "ticker": ds.ticker,
            "companyName": ds.company_name,
            "exchange": ds.exchange,
            "currency": ds.currency,
            "rowCount": ds.row_count,
            "dateFrom": ds.date_from,
            "dateTo": ds.date_to,
            "validationSummary": ds.validation_summary_json,
            "rows": ds.rows_json,
            "createdAt": ds.created_at.isoformat(),
        }
    }


@router.delete("/datasets/{dataset_id}")
def delete_dataset(
    dataset_id: str,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    user, _ = auth
    ds = db.scalar(
        select(ImportedDataset).where(
            ImportedDataset.dataset_id == dataset_id,
            ImportedDataset.user_id == user.user_id,
        )
    )
    if ds is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Imported dataset not found.")
    db.delete(ds)
    db.commit()
    return {"ok": True}


@router.post("/research-tasks")
def create_research_task(
    payload: CreateResearchTaskRequest,
    request: Request,
    response: Response,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _enforce_rate_limit(request, max_hits=20)
    user, _ = auth
    idem = (payload.idempotencyKey or request.headers.get("idempotency-key") or str(uuid.uuid4())).strip()

    existing = db.scalar(
        select(ResearchTask).where(
            ResearchTask.user_id == user.user_id,
            ResearchTask.idempotency_key == idem,
            ResearchTask.deleted_at.is_(None),
        )
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return {
            "taskId": existing.task_id,
            "status": existing.status,
            "agentStatuses": existing.agent_statuses_json,
            "statusUrl": f"/api/v1/research-tasks/{existing.task_id}",
            "streamUrl": f"/api/v1/research-tasks/{existing.task_id}/stream",
            "deduplicated": True,
        }

    norm = normalize_ticker_for_exchange(payload.ticker, payload.exchange)
    provider_name = "stockpilot-offline-demo" if payload.dataSourceMode == "demo" else "yahoo-finance"
    inst = _upsert_instrument(
        db,
        ticker=norm["localTicker"],
        company_name=payload.companyName.strip(),
        exchange=payload.exchange,
        provider_symbol=payload.providerSymbol or norm["providerSymbol"],
        currency=payload.currency or norm["currency"],
        sector=payload.sector,
        industry=payload.industry,
        provider=provider_name,
    )

    initial_statuses = {
        "fundamental": "pending",
        "technical": "pending",
        "news": "pending",
        "risk": "pending",
        "report": "pending",
    }
    task = ResearchTask(
        user_id=user.user_id,
        instrument_id=inst.instrument_id,
        requested_period=payload.period,
        data_source_mode=payload.dataSourceMode,
        status="queued",
        idempotency_key=idem,
        agent_statuses_json=initial_statuses,
        custom_bars_json=[b.model_dump() for b in payload.customBars] if payload.customBars else None,
        force_refresh=payload.forceRefresh,
    )
    db.add(task)
    db.flush()
    db.add(TaskEvent(
        task_id=task.task_id,
        event_type="queued",
        status_from=None,
        status_to="queued",
        message=f"Research task queued for {inst.exchange_code}:{inst.ticker} ({payload.period}, {payload.dataSourceMode}).",
        metadata_json={},
    ))
    db.commit()
    db.refresh(task)

    response.status_code = status.HTTP_201_CREATED
    return {
        "taskId": task.task_id,
        "status": task.status,
        "agentStatuses": task.agent_statuses_json,
        "statusUrl": f"/api/v1/research-tasks/{task.task_id}",
        "streamUrl": f"/api/v1/research-tasks/{task.task_id}/stream",
        "deduplicated": False,
    }


@router.get("/research-tasks")
def list_research_tasks(
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    rows = db.execute(
        select(ResearchTask, InstrumentRecord)
        .join(InstrumentRecord, ResearchTask.instrument_id == InstrumentRecord.instrument_id)
        .where(
            ResearchTask.user_id == user.user_id,
            ResearchTask.deleted_at.is_(None),
        )
        .order_by(ResearchTask.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        {
            "id": t.task_id,
            "userId": t.user_id,
            "ticker": inst.ticker,
            "companyName": inst.canonical_name,
            "exchange": inst.exchange_code,
            "providerSymbol": inst.provider_symbol,
            "currency": inst.currency,
            "period": t.requested_period,
            "dataSourceMode": t.data_source_mode,
            "status": t.status,
            "idempotencyKey": t.idempotency_key,
            "agentStatuses": t.agent_statuses_json,
            "errorSummary": t.error_summary,
            "durationMs": t.duration_ms,
            "createdAt": t.created_at.isoformat(),
            "updatedAt": t.updated_at.isoformat(),
            "completedAt": t.completed_at.isoformat() if t.completed_at else None,
        }
        for t, inst in rows
    ]
    return {"items": items, "limit": limit, "offset": offset}


def _load_task_snapshot(db: Session, task_id: str, user_id: str) -> dict[str, Any] | None:
    task = db.scalar(
        select(ResearchTask).where(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == user_id,
            ResearchTask.deleted_at.is_(None),
        )
    )
    if task is None:
        return None

    events = db.scalars(
        select(TaskEvent)
        .where(TaskEvent.task_id == task_id)
        .order_by(TaskEvent.created_at.asc())
        .limit(40)
    ).all()
    agent_rows = db.scalars(
        select(AgentResult).where(AgentResult.task_id == task_id)
    ).all()
    latest_report = db.scalar(
        select(ResearchReport)
        .where(ResearchReport.task_id == task_id)
        .order_by(ResearchReport.version.desc())
        .limit(1)
    )

    return {
        "taskId": task.task_id,
        "status": task.status,
        "agentStatuses": task.agent_statuses_json,
        "errorSummary": task.error_summary,
        "durationMs": task.duration_ms,
        "events": [{"timestamp": e.created_at.isoformat(), "message": e.message} for e in events],
        "agentResults": {r.agent_name: r.output_json for r in agent_rows},
        "report": latest_report.report_content_json if latest_report else None,
    }


@router.get("/research-tasks/{task_id}")
def get_research_task(
    task_id: str,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    snap = _load_task_snapshot(db, task_id, user.user_id)
    if snap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")
    return snap


@router.get("/research-tasks/{task_id}/stream")
async def stream_research_task(
    task_id: str,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    user, _ = auth
    initial = _load_task_snapshot(db, task_id, user.user_id)
    if initial is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")

    async def event_generator():
        yield f"event: progress\ndata: {json.dumps(initial)}\n\n"
        if initial["status"] in {"completed", "partial", "failed", "cancelled"}:
            return
        last_signature = json.dumps([initial["status"], initial["agentStatuses"], len(initial["events"])])
        for _ in range(90):
            await asyncio.sleep(1.0)
            with SessionLocal() as poll_db:
                snap = _load_task_snapshot(poll_db, task_id, user.user_id)
            if snap is None:
                break
            sig = json.dumps([snap["status"], snap["agentStatuses"], len(snap["events"])])
            if sig != last_signature or snap["status"] in {"completed", "partial", "failed", "cancelled"}:
                last_signature = sig
                yield f"event: progress\ndata: {json.dumps(snap)}\n\n"
            if snap["status"] in {"completed", "partial", "failed", "cancelled"}:
                break

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.post("/research-tasks/{task_id}/cancel")
def cancel_research_task(
    task_id: str,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user, _ = auth
    task = db.scalar(
        select(ResearchTask).where(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == user.user_id,
            ResearchTask.deleted_at.is_(None),
        )
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")
    if task.status in {"completed", "partial", "failed", "cancelled"}:
        return {"taskId": task.task_id, "status": task.status}

    prev = task.status
    task.status = "cancelled"
    task.error_summary = "Cancellation requested by user."
    task.lease_owner = None
    task.lease_expires_at = None
    task.completed_at = _utcnow()
    db.add(TaskEvent(
        task_id=task.task_id,
        event_type="cancelled",
        status_from=prev,
        status_to="cancelled",
        message="Cancellation requested by user.",
        metadata_json={},
    ))
    db.commit()
    worker_instance.request_cancel(task_id)
    return {"taskId": task.task_id, "status": "cancelled"}


@router.delete("/research-tasks/{task_id}")
def delete_research_task(
    task_id: str,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    user, _ = auth
    task = db.scalar(
        select(ResearchTask).where(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == user.user_id,
            ResearchTask.deleted_at.is_(None),
        )
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")
    task.deleted_at = _utcnow()
    db.commit()
    return {"ok": True}


@router.get("/research-tasks/{task_id}/report")
def get_research_report(
    task_id: str,
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    row = db.execute(
        select(ResearchReport)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.task_id)
        .where(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == user.user_id,
            ResearchTask.deleted_at.is_(None),
        )
        .order_by(ResearchReport.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")
    return {
        "reportId": row.report_id,
        "version": row.version,
        "status": row.status,
        "createdAt": row.created_at.isoformat(),
        "report": row.report_content_json,
    }


@router.get("/research-reports/{report_id}/export")
def export_research_report(
    report_id: str,
    format: str = "json",
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    user, _ = auth
    row = db.execute(
        select(ResearchReport)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.task_id)
        .where(
            and_(
                ResearchTask.user_id == user.user_id,
                ResearchTask.deleted_at.is_(None),
                (ResearchReport.report_id == report_id) | (ResearchReport.task_id == report_id),
            )
        )
        .order_by(ResearchReport.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")

    report = row.report_content_json
    inst = report["instrument"]
    fmt = format.strip().lower()
    if fmt in {"md", "markdown"}:
        md = format_report_markdown(report)
        return Response(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="StockPilot_{inst["exchange"]}_{inst["ticker"]}_v{report["version"]}.md"'
            },
        )
    if fmt == "pdf":
        pdf_bytes = format_report_pdf_bytes(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="StockPilot_{inst["exchange"]}_{inst["ticker"]}_v{report["version"]}.pdf"'
            },
        )
    if fmt == "json":
        return Response(content=json.dumps(report), media_type="application/json")

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Unsupported export format. Use format=md, format=pdf, or format=json.",
    )
