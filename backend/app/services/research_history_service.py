"""
Research History Persistence Service.
Stores and retrieves consolidated multi-agent research runs in PostgreSQL (`research_history`).
"""

from typing import List, Optional
import json
import logging
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models.research_history import ResearchHistory
from app.schemas.agent_schemas import MultiAgentSummaryResponse, ResearchHistoryItem

logger = logging.getLogger(__name__)


def save_research_record(
    db: Session,
    result: MultiAgentSummaryResponse,
    user_id: Optional[int] = None,
) -> Optional[int]:
    """
    Persists a completed LangGraph multi-agent synthesis & report to PostgreSQL.
    Returns the newly created ResearchHistory ID or None on error.
    """
    try:
        # Exclude heavy Plotly JSON blob from snapshot while retaining all analytical outputs
        snapshot_json = result.model_dump_json(exclude={"technical": {"chart_json"}})

        val_score = result.validation_report.validation_score if result.validation_report else 100.0
        conflict_cnt = result.validation_report.conflict_count if result.validation_report else 0
        md_report = result.generated_report.markdown_report if result.generated_report else result.investment_memo
        target_1w = result.weekly_prediction.predicted_price_1w if result.weekly_prediction else None
        cur_price = (
            result.fundamental.current_price
            if result.fundamental.current_price is not None
            else result.technical.current_price
        )

        record = ResearchHistory(
            user_id=user_id,
            symbol=result.symbol,
            company_name=result.fundamental.company_name or result.symbol,
            composite_verdict=result.composite_verdict,
            composite_score=result.composite_score,
            risk_adjusted_conviction=result.risk_adjusted_conviction,
            risk_level=result.risk.risk_level,
            current_price=cur_price,
            target_price_1w=target_1w,
            validation_score=val_score,
            conflict_count=conflict_cnt,
            executive_summary=result.executive_summary,
            report_json=snapshot_json,
            markdown_report=md_report,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record.id
    except Exception as exc:
        logger.warning(f"Failed to persist research history for {result.symbol}: {exc}")
        db.rollback()
        return None


def list_research_history(
    db: Session,
    user_id: Optional[int] = None,
    limit: int = 25,
) -> List[ResearchHistoryItem]:
    query = db.query(ResearchHistory)
    if user_id is not None:
        query = query.filter((ResearchHistory.user_id == user_id) | (ResearchHistory.user_id.is_(None)))
    rows = query.order_by(desc(ResearchHistory.created_at)).limit(limit).all()

    return [
        ResearchHistoryItem(
            id=row.id,
            symbol=row.symbol,
            company_name=row.company_name,
            composite_verdict=row.composite_verdict,
            composite_score=row.composite_score,
            risk_adjusted_conviction=row.risk_adjusted_conviction,
            risk_level=row.risk_level,
            current_price=row.current_price,
            target_price_1w=row.target_price_1w,
            validation_score=row.validation_score,
            conflict_count=row.conflict_count,
            executive_summary=row.executive_summary,
            created_at=row.created_at.isoformat() if row.created_at else "",
        )
        for row in rows
    ]


def get_research_record(
    db: Session,
    history_id: int,
    user_id: Optional[int] = None,
) -> Optional[MultiAgentSummaryResponse]:
    row = db.query(ResearchHistory).filter(ResearchHistory.id == history_id).first()
    if row is None:
        return None
    if row.user_id is not None and user_id is not None and row.user_id != user_id:
        return None

    data = json.loads(row.report_json)
    data["history_id"] = row.id
    return MultiAgentSummaryResponse.model_validate(data)


def delete_research_record(
    db: Session,
    history_id: int,
    user_id: Optional[int] = None,
) -> bool:
    row = db.query(ResearchHistory).filter(ResearchHistory.id == history_id).first()
    if row is None:
        return False
    if row.user_id is not None and user_id is not None and row.user_id != user_id:
        return False
    db.delete(row)
    db.commit()
    return True
