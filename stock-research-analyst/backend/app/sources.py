"""Record data sources and retrieval timestamps (Module 2, point 5)."""
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import SourceDocument
from .stock_catalog import provider_symbol

logger = logging.getLogger(__name__)

SOURCE_NAME = "Yahoo Finance (via yfinance)"

# data_type -> (human label, Yahoo Finance page)
DATA_TYPES = {
    "price_history": ("historical prices (OHLCV)", "history"),
    "company_profile": ("company profile", "profile"),
    "income_statement": ("income statement", "financials"),
    "balance_sheet": ("balance sheet", "balance-sheet"),
    "cash_flow": ("cash flow statement", "cash-flow"),
}


def source_info(data_type: str, ticker: str, market: str) -> tuple[str, str]:
    """(title, url) describing the Yahoo Finance page the data comes from."""
    symbol = provider_symbol(ticker, market)
    label, page = DATA_TYPES[data_type]
    return f"{SOURCE_NAME}: {symbol} {label}", f"https://finance.yahoo.com/quote/{symbol}/{page}/"


def date_to_datetime(date_str: str | None) -> datetime | None:
    """'2026-11-19' -> aware UTC datetime (None if missing/invalid)."""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def record_source_safe(
    db: Session,
    *,
    user_id: int,
    ticker: str,
    market: str,
    data_type: str,
    retrieved_at: datetime,
    publication_time: datetime | None = None,
    record_count: int | None = None,
    period: str | None = None,
    task_id: int | None = None,
) -> dict:
    """Save one source record (once per distinct retrieval) and return its description.

    Never raises: a problem while recording must not break the data the user asked for.
    """
    title, url = source_info(data_type, ticker, market)
    retrieved_at = retrieved_at.replace(microsecond=0)
    info = {"data_type": data_type, "title": title, "url": url, "retrieved_at": retrieved_at}
    try:
        exists = db.scalar(
            select(SourceDocument.source_id).where(
                SourceDocument.user_id == user_id,
                SourceDocument.task_id == task_id,
                SourceDocument.ticker == ticker,
                SourceDocument.market == market,
                SourceDocument.data_type == data_type,
                SourceDocument.period == period,
                SourceDocument.retrieved_at == retrieved_at,
            )
        )
        if exists is None:
            db.add(
                SourceDocument(
                    user_id=user_id, task_id=task_id, ticker=ticker, market=market, data_type=data_type,
                    source_title=title, source_url=url, publication_time=publication_time,
                    retrieved_at=retrieved_at, record_count=record_count, period=period,
                )
            )
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Could not record data source (%s)", exc)
    return info


def record_fundamentals_sources(
    db: Session, *, user_id: int, ticker: str, market: str, result: dict, retrieved_at: datetime, task_id: int | None = None
) -> list[dict]:
    """Record one source row per available fundamentals section (profile + each statement)."""
    infos = []
    available = {"company_profile": result["profile"], **result["statements"]}
    for section, value in available.items():
        if value is None:
            continue
        is_profile = section == "company_profile"
        infos.append(
            record_source_safe(
                db, user_id=user_id, task_id=task_id, ticker=ticker, market=market, data_type=section,
                retrieved_at=retrieved_at,
                publication_time=None if is_profile else date_to_datetime(value["periods"][0]),
                record_count=None if is_profile else len(value["rows"]),
            )
        )
    return infos
