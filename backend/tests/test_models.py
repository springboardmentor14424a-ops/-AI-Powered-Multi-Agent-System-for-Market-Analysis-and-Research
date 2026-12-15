import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    AgentResult, Base, Market, ResearchReport, ResearchTask, SavedStock,
    SourceDocument, User,
)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys = ON")
        Base.metadata.create_all(connection)
    with Session(engine) as session:
        yield session
    engine.dispose()


def user():
    return User(email="analyst@example.test", password_hash="test-only")


def test_research_graph_and_cascade(db):
    owner = user()
    task = ResearchTask(user=owner, ticker="ABC", market=Market.NSE, requested_period="1y")
    task.agent_results.append(AgentResult(agent_name="risk", output_json={"flags": []}))
    task.source_documents.append(SourceDocument(
        source_type="filing", title="Annual report", source_url="https://example.test/report"
    ))
    task.reports.append(ResearchReport(report_content="Summary"))
    owner.saved_stocks.append(SavedStock(ticker="ABC", market=Market.NSE))
    db.add(owner)
    db.commit()
    db.expunge_all()
    owner = db.scalars(select(User)).one()
    task, = owner.research_tasks
    assert task.user is owner and task.created_at and task.completed_at is None
    assert task.status == task.agent_results[0].status == "pending"
    assert task.agent_results[0].output_json == {"flags": []}
    assert task.source_documents[0].retrieved_at
    assert task.reports[0].task is task
    assert owner.saved_stocks[0].user is owner
    db.expunge_all()
    db.delete(db.scalars(select(User)).one())
    db.commit()
    for table in Base.metadata.tables.values():
        assert db.scalar(select(func.count()).select_from(table)) == 0


def test_watchlist_uniqueness_includes_market(db):
    owner = user()
    owner.saved_stocks = [SavedStock(ticker="ABC", market=m) for m in Market]
    db.add(owner)
    db.commit()
    assert {stock.market for stock in owner.saved_stocks} == set(Market)
    owner.saved_stocks.append(SavedStock(ticker="ABC", market=Market.BSE))
    with pytest.raises(IntegrityError):
        db.flush()


@pytest.mark.parametrize("table, extra_col, extra_value", [
    ("research_tasks", ", requested_period", ", '1y'"),
    ("saved_stocks", "", ""),
])
def test_invalid_exchange_rejected_by_database(db, table, extra_col, extra_value):
    owner = user()
    db.add(owner)
    db.flush()
    with pytest.raises(IntegrityError, match="market_check"):
        db.execute(text(
            f"INSERT INTO {table} (user_id, ticker, market{extra_col}) "
            f"VALUES (:uid, 'ABC', 'UNKNOWN'{extra_value})"
        ), {"uid": owner.user_id})
