from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.database import Base, engine
import app.models  # noqa: F401 - register all ORM models before create_all
from app.routers import auth, stocks, user_stocks, agents

settings = get_settings()

# Ensure all database tables (including research_history) exist
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="StockMind AI",
    version="2.0.0",
    description="Multi-Agent Stock Research Analyst with LangGraph Supervisor, Financial Ratios, Technical Indicators, Sentiment, Risk & Report Generation.",
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds production HTTP security headers (HSTS, X-Frame-Options, X-Content-Type-Options)."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if settings.ENABLE_HTTPS_REDIRECT or settings.ENVIRONMENT.lower() == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


app.add_middleware(SecurityHeadersMiddleware)

if settings.ENABLE_HTTPS_REDIRECT:
    app.add_middleware(HTTPSRedirectMiddleware)

trusted_hosts = settings.get_trusted_hosts_list()
if trusted_hosts and "*" not in trusted_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(stocks.router)
app.include_router(user_stocks.router)
app.include_router(agents.router)


@app.get("/")
def root():
    return {
        "message": "StockMind AI API is running",
        "version": "2.0.0",
        "environment": settings.ENVIRONMENT,
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/ready")
def health_ready():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "https_redirect": settings.ENABLE_HTTPS_REDIRECT,
    }
