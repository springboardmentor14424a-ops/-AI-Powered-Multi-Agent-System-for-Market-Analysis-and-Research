import json
import logging
import os
import time

from fastapi import Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import supervisor
from main import app
from database import engine
from report_store import router, SavedReport

app.include_router(router)

# Keep a record of every request in app.log
logger = logging.getLogger("stock_research")
logger.setLevel(logging.INFO)
for handler in (logging.StreamHandler(), logging.FileHandler("app.log")):
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)

# If there is no price AND no financial data, don't trust news or risk results
original_run = supervisor.run_supervisor


def checked_run(*args, **kwargs):
    output = original_run(*args, **kwargs)
    report = output["report"]
    sections = report["sections"]
    if sections["technical"]["status"] != "ok" and sections["fundamental"]["status"] != "ok":
        reason = "No price or financial data was found for this ticker."
        for name in ("news", "risk"):
            sections[name]["status"] = "unavailable"
            sections[name]["reason"] = reason
            sections[name].pop("result", None)
        report["conflicting_findings"] = []
        output["log"].append(f"News and risk results were set aside. {reason}")
    return output


supervisor.run_supervisor = checked_run


# After a successful research run, keep a copy of the full report
@app.middleware("http")
async def keep_report(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    is_run = (request.method == "POST" and path.startswith("/api/research-tasks/")
              and path.endswith("/run"))
    if not is_run or response.status_code != 200:
        return response

    body = b"".join([chunk async for chunk in response.body_iterator])
    task_id = int(path.split("/")[-2])
    with Session(engine) as db:
        db.merge(SavedReport(task_id=task_id, content=json.loads(body)))
        db.commit()
    return Response(content=body, status_code=200, headers=dict(response.headers))


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("%s %s failed", request.method, request.url.path)
        raise
    logger.info("%s %s -> %s in %.2fs", request.method, request.url.path,
                response.status_code, time.time() - start)
    return response


# Only these websites may call the backend. Online addresses go in ALLOWED_ORIGINS.
local = ["http://localhost:5173", "http://127.0.0.1:5173"]
online = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=local + online,
                   allow_methods=["*"], allow_headers=["*"])
