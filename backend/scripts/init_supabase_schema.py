"""One-time Supabase schema initializer using existing SQLAlchemy models.

Reads DATABASE_URL strictly from the process environment (never from backend/.env)
so the local database cannot be modified by mistake. Requires a Supabase host and
recommends the Session Pooler (port 5432) for DDL execution.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import create_engine, inspect, text

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _normalize_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


def main() -> int:
    raw_url = os.environ.get("DATABASE_URL", "").strip()
    if not raw_url:
        print(
            "ERROR: DATABASE_URL is not set in the current shell environment.\n"
            "Set it privately in PowerShell before running this script (do not edit backend/.env).",
            file=sys.stderr,
        )
        return 1

    normalized_url = _normalize_url(raw_url)
    parsed = urlparse(normalized_url)
    host = (parsed.hostname or "").lower()
    port = parsed.port or 5432
    db_name = (parsed.path or "").lstrip("/") or "(unknown)"

    if not host or host in {"localhost", "127.0.0.1", "::1"}:
        print(
            f"ABORTED: Refusing to run against local host '{host or '(empty)'}'. "
            "Your local database was not modified.",
            file=sys.stderr,
        )
        return 1

    if "supabase.com" not in host and "supabase.co" not in host:
        print(
            f"ABORTED: Host '{host}' does not look like a Supabase host. "
            "Verify your Supabase Session Pooler connection string.",
            file=sys.stderr,
        )
        return 1

    if port == 6543:
        print(
            f"ABORTED: Port 6543 is the Supabase Transaction Pooler. "
            "Use the Session Pooler (port 5432) for one-time schema initialization.",
            file=sys.stderr,
        )
        return 1

    print(f"Target verified (sanitized): host={host}, port={port}, database={db_name}")

    connect_args = {}
    if "sslmode=" not in normalized_url:
        connect_args["sslmode"] = "require"

    engine = create_engine(normalized_url, connect_args=connect_args)

    # Import models after env check so app.database never falls back to backend/.env
    from app import models  # noqa: F401
    from app.database import Base

    expected_tables = sorted(Base.metadata.tables.keys())

    with engine.connect() as conn:
        row = conn.execute(text("SELECT current_database(), version()")).fetchone()
        inspector = inspect(conn)
        existing_before = sorted(inspector.get_table_names(schema="public"))
        print(f"Connected to remote database='{row[0]}' ({row[1].split(',')[0]})")
        print(f"Existing public tables before init ({len(existing_before)}): {existing_before}")

    print("Creating tables from SQLAlchemy Base.metadata...")
    Base.metadata.create_all(bind=engine)

    with engine.connect() as conn:
        inspector = inspect(conn)
        existing_after = sorted(inspector.get_table_names(schema="public"))

    missing = [t for t in expected_tables if t not in existing_after]
    print(f"Public tables after init ({len(existing_after)}): {existing_after}")

    if missing:
        print(f"ERROR: Missing expected tables: {missing}", file=sys.stderr)
        return 1

    print(f"SUCCESS: Verified all {len(expected_tables)} SQLAlchemy tables exist on Supabase.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
