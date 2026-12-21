import json

from fastapi import Request, Response
from sqlalchemy.orm import Session

import supervisor
from main import app
from database import engine
from report_store import router, SavedReport

app.include_router(router)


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
