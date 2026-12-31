from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1.router import router as v1_router
from .core.config import settings
from .workers.durable_worker import run_worker_forever, worker_instance


@asynccontextmanager
async def lifespan(_app: FastAPI):
    worker_task: asyncio.Task[None] | None = None
    if os.getenv("STOCKPILOT_EMBEDDED_WORKER", "true").lower() == "true":
        worker_task = asyncio.create_task(run_worker_forever())
    try:
        yield
    finally:
        if worker_task is not None:
            worker_instance.stop()
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="StockPilot Multi-Agent Research API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.include_router(v1_router)
