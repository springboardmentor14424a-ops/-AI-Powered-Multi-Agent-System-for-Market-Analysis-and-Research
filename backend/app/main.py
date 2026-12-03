from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models
from .database import Base, engine
from .routers import auth, watchlist, preferences, research, stocks, fundamental, technical

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Multi-Agent Stock Research Analyst")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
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

@app.get("/")
def root():
    return {"status": "ok"}