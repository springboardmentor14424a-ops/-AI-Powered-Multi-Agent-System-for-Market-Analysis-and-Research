from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.database import Base, engine
import app.models  # noqa: F401  <-- Ensures ALL models/tables are registered
from app.api import auth, workspace, research, market, agents

Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.PROJECT_NAME, version="1.0.0")

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    same_site="lax",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register all module routers
app.include_router(auth.router)
app.include_router(workspace.router)
app.include_router(research.router)
app.include_router(market.router)
app.include_router(agents.router)


@app.get("/")
def root():
    return {"status": "ok", "platform": settings.PROJECT_NAME}