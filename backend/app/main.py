import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models
from .database import Base, engine
from .routers import auth, watchlist, preferences, research, stocks, fundamental, technical, forecast, news, risk

if os.getenv("RUN_DB_INIT", "true").lower() not in ("0", "false", "no"):
    Base.metadata.create_all(bind=engine)

app = FastAPI(title="Multi-Agent Stock Research Analyst")

default_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
extra_origins = [
    o.strip().rstrip("/")
    for o in os.getenv("CORS_ORIGINS", "").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(default_origins + extra_origins)),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(watchlist.router)
app.include_router(preferences.router)
app.include_router(research.router)
app.include_router(stocks.router)
app.include_router(fundamental.router)
app.include_router(technical.router)
app.include_router(forecast.router)
app.include_router(news.router)
app.include_router(risk.router)

@app.get("/")
def root():
    return {"status": "ok"}