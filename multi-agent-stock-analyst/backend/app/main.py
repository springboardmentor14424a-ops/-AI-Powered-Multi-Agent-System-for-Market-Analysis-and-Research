from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import Base, engine
from app.models import User, Watchlist
from app.auth import router
from app.finance import router as finance_router
from app.watchlist import router as watchlist_router
from app.fundamental import router as fundamental_router
from app.agents.technical_analysis_agent import router as technical_router
from app.agents.news_sentiment_analysis import router as news_router
from app.agents.risk_analysis_agent import router as risk_router
from app.agents.supervisor_agent import router as supervisor_router
from app.agents.report_generation_agent import router as report_router
app = FastAPI(
    title="Multi-Agent Stock Analyst API"
)
app.include_router(fundamental_router)
app.include_router(technical_router)
app.include_router(news_router)
app.include_router(risk_router)
app.include_router(supervisor_router)
# Create database tables
Base.metadata.create_all(bind=engine)
# Allow React frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Register routes
app.include_router(router)
app.include_router(finance_router)
app.include_router(watchlist_router)
app.include_router(report_router)
@app.get("/")
def home():
    return {
        "message": "Stock Analyst API is running"
    }