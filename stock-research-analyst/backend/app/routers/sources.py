from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import SourceDocument, User
from ..schemas import Market, SourceDocumentOut

router = APIRouter(prefix="/sources", tags=["data sources"])


@router.get("", response_model=list[SourceDocumentOut])
def list_sources(
    ticker: str | None = Query(default=None, max_length=20),
    market: Market | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """The logged-in user's data-source records (what was retrieved, from where, and when)."""
    stmt = select(SourceDocument).where(SourceDocument.user_id == user.user_id)
    if ticker:
        stmt = stmt.where(SourceDocument.ticker == ticker.strip().upper())
    if market:
        stmt = stmt.where(SourceDocument.market == market)
    stmt = stmt.order_by(SourceDocument.retrieved_at.desc(), SourceDocument.source_id.desc()).limit(limit)
    return db.scalars(stmt).all()
