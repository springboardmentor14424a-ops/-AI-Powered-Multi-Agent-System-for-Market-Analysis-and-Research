import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["Health"])
logger = logging.getLogger(__name__)


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class DatabaseHealth(Health):
    database: Literal["connected"] = "connected"


@router.get("")
def health() -> Health:
    return Health()


@router.get("/db", responses={503: {"description": "PostgreSQL unavailable"}})
def database_health(db: Annotated[Session, Depends(get_db)]) -> DatabaseHealth:
    try:
        if db.scalar(text("SELECT 1")) == 1:
            return DatabaseHealth()
    except SQLAlchemyError:
        logger.warning("PostgreSQL health query failed")
    raise HTTPException(503, "Database unavailable")
