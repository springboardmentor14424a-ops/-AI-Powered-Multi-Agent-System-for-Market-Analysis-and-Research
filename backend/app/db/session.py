import logging
from collections.abc import Iterator

from fastapi import HTTPException, Request
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings

logger = logging.getLogger(__name__)


def configure_sessions(settings: Settings) -> sessionmaker[Session] | None:
    if not settings.database_url:
        return None
    try:
        url = make_url(settings.database_url.get_secret_value())
        if url.drivername not in {"postgresql", "postgresql+psycopg"}:
            raise ValueError("Unsupported driver")
        engine = create_engine(
            url.set(drivername="postgresql+psycopg"),
            pool_pre_ping=True,
            connect_args={"connect_timeout": 5},
            hide_parameters=True,
        )
        return sessionmaker(engine, expire_on_commit=False)
    except (SQLAlchemyError, ValueError, TypeError):
        logger.warning("Invalid PostgreSQL configuration")
        return None


def get_db(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    if factory is None:
        raise HTTPException(503, "Database configuration unavailable")
    with factory() as session:
        yield session
