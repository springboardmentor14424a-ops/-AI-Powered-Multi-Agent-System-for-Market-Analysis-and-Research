import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import NullPool

load_dotenv()


def _normalize_database_url(url: str) -> str:
    """Normalize Postgres URL schemes for SQLAlchemy 2.x + psycopg2."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def _is_serverless_or_pooler(url: str) -> bool:
    """Detect Vercel serverless runtime or Supabase transaction pooler."""
    return bool(
        os.getenv("VERCEL")
        or ":6543/" in url
        or "pooler.supabase.com" in url
    )


RAW_DATABASE_URL = os.getenv("DATABASE_URL")
if not RAW_DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. Check backend/.env")

DATABASE_URL = _normalize_database_url(RAW_DATABASE_URL)

engine_kwargs = {}
if DATABASE_URL.startswith("postgresql+psycopg2://"):
    if ("supabase.co" in DATABASE_URL or "supabase.com" in DATABASE_URL) and "sslmode=" not in DATABASE_URL:
        engine_kwargs["connect_args"] = {"sslmode": "require"}

    if _is_serverless_or_pooler(DATABASE_URL):
        # Delegate connection pooling to Supavisor on Vercel / transaction pooler
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs["pool_pre_ping"] = True

engine = create_engine(DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()