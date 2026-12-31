from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import secrets

try:
    from dotenv import load_dotenv

    _BACKEND_DIR = Path(__file__).resolve().parents[2]
    _ROOT_DIR = _BACKEND_DIR.parent
    load_dotenv(_BACKEND_DIR / ".env", override=False)
    load_dotenv(_ROOT_DIR / ".env", override=False)
except ImportError:
    pass


_RUNTIME_JWT_FALLBACK = secrets.token_hex(32)
_PLACEHOLDER_SECRETS = {
    "replace_with_a_random_32_plus_char_secret",
    "replace-with-a-random-secret-at-least-32-characters",
    "replace_with_a_strong_random_secret_min_32_chars",
}


def _normalize_database_url(raw: str | None) -> str:
    url = (raw or "").strip()
    if not url:
        return "postgresql+psycopg://postgres:postgres@localhost:5432/stockpilot"
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _resolve_jwt_secret() -> str:
    configured = os.getenv("JWT_SECRET_KEY", "").strip()
    if len(configured) >= 16 and configured not in _PLACEHOLDER_SECRETS:
        return configured
    return _RUNTIME_JWT_FALLBACK


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: _normalize_database_url(os.getenv("DATABASE_URL"))
    )
    jwt_secret_key: str = field(default_factory=_resolve_jwt_secret)
    jwt_algorithm: str = "HS256"
    session_ttl_seconds: int = 86_400
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(
        default_factory=lambda: os.getenv("STOCKPILOT_GEMINI_MODEL", "gemini-2.5-flash").strip()
    )
    lease_seconds: int = field(
        default_factory=lambda: int(os.getenv("STOCKPILOT_LEASE_SECONDS", "30"))
    )
    max_retries: int = field(
        default_factory=lambda: int(os.getenv("STOCKPILOT_MAX_RETRIES", "2"))
    )
    agent_timeout_ms: int = field(
        default_factory=lambda: int(os.getenv("STOCKPILOT_AGENT_TIMEOUT_MS", "25000"))
    )
    cookie_secure: bool = field(
        default_factory=lambda: os.getenv("COOKIE_SECURE", "false").lower() == "true"
    )
    allowed_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv(
                "ALLOWED_ORIGINS",
                "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173",
            ).split(",")
            if o.strip()
        ]
    )


settings = Settings()
