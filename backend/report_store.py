from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import JSON, Column, DateTime, Integer
from sqlalchemy.orm import Session

import models
from database import Base, get_db
from security import get_current_user

router = APIRouter()


class SavedReport(Base):
    __tablename__ = "saved_reports"
    task_id = Column(Integer, primary_key=True, autoincrement=False)
    content = Column(JSON)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def check_owner(task_id, user, db):
    task = db.get(models.ResearchTask, task_id)
    if task is None or task.user_id != user.user_id:
        raise HTTPException(404, "Research task not found.")


@router.post("/api/research-tasks/{task_id}/report")
def save_report(task_id: int, body: dict, user=Depends(get_current_user), db: Session = Depends(get_db)):
    check_owner(task_id, user, db)
    db.merge(SavedReport(task_id=task_id, content=body, created_at=datetime.now(timezone.utc)))
    db.commit()
    return {"saved": True}


@router.get("/api/research-tasks/{task_id}/report")
def get_report(task_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    check_owner(task_id, user, db)
    saved = db.get(SavedReport, task_id)
    if saved is None:
        raise HTTPException(404, "No saved report yet. Click Run research once.")
    return saved.content
