"""Research workflow: collects and analyses the market data for a task (Modules 2 to 4).

For each research task this fetches price history for the user's chosen period, the company
profile and financial statements, records every data source with its retrieval timestamp, and
saves a data report. The analysis agents (later modules) plug in after this collection step.
"""
import logging
from datetime import datetime, timezone

from . import analysis, database, fundamentals, market_data, technical
from .market_support import MARKETS
from .models import ResearchTask
from .report_builder import build_report
from .sources import date_to_datetime, record_fundamentals_sources, record_source_safe
from .stock_catalog import provider_symbol

logger = logging.getLogger(__name__)


def _collect(db, task: ResearchTask) -> None:
    symbol = provider_symbol(task.ticker, task.market)
    sources: list[dict] = []
    limitations: list[str] = []

    def record(data_type, retrieved_at, publication_time=None, record_count=None, period=None):
        sources.append(
            record_source_safe(
                db, user_id=task.user_id, task_id=task.task_id, ticker=task.ticker, market=task.market,
                data_type=data_type, retrieved_at=retrieved_at, publication_time=publication_time,
                record_count=record_count, period=period,
            )
        )

    # 1) prices for the period the user selected (a failure here fails the task)
    rows, retrieved_at, _ = market_data.get_history_with_meta(symbol, task.analysis_period)
    record("price_history", retrieved_at, date_to_datetime(rows[-1]["date"]), len(rows), task.analysis_period)

    # 2) company profile + statements (optional: report what is available, note what is not)
    fund = None
    analysis_result = None
    try:
        fund, f_retrieved, _ = fundamentals.get_fundamentals(symbol, "annual")
        sources.extend(
            record_fundamentals_sources(
                db, user_id=task.user_id, task_id=task.task_id, ticker=task.ticker, market=task.market,
                result=fund, retrieved_at=f_retrieved,
            )
        )
        for item in fund["unavailable"]:
            label = fundamentals.SECTION_LABELS.get(item["section"], item["section"])
            limitations.append(f"{label} unavailable: {item['reason']}")
        try:
            analysis_result = analysis.analyze_company(fund, rows[-1]["close"])  # ratios, stability, history, quality
        except Exception as exc:  # an analysis problem must not fail data collection
            logger.exception("Analysis failed for task %s", task.task_id)
            limitations.append(f"Fundamental analysis could not be computed: {str(exc)[:200]}")
    except market_data.MarketDataError as exc:
        limitations.append(f"Company profile and financial statements could not be retrieved: {exc}")

    # 3) technical indicators (optional, like the fundamentals): SMA, EMA, RSI, MACD, volatility
    technical_result = None
    try:
        tp = technical.fetch_period_for(task.analysis_period)  # extra history so SMA200 etc. are warmed up
        trows = rows
        if tp != task.analysis_period:
            trows, t_retrieved, _ = market_data.get_history_with_meta(symbol, tp)
            record("price_history", t_retrieved, date_to_datetime(trows[-1]["date"]), len(trows), tp)
        technical_result = technical.analyze(trows, task.analysis_period)
    except Exception as exc:  # technical analysis must not fail data collection
        logger.warning("Technical analysis failed for task %s (%s)", task.task_id, exc)
        limitations.append(f"Technical analysis unavailable: {str(exc)[:200]}")

    if MARKETS[task.market]["delayed"]:
        limitations.append(
            f"{task.market} prices from Yahoo Finance are delayed ({MARKETS[task.market]['data_delay']})."
        )

    task.report = build_report(
        {"company_name": task.company_name, "ticker": task.ticker, "market": task.market,
         "analysis_period": task.analysis_period, "provider_symbol": symbol},
        rows, fund, limitations, sources, analysis_result, technical_result,
    )


def run_research_workflow(task_id: int) -> None:
    db = database.SessionLocal()
    try:
        task = db.get(ResearchTask, task_id)
        if task is None:
            return
        task.status = "Processing"
        task.started_at = datetime.now(timezone.utc)
        db.commit()

        try:
            _collect(db, task)
            task.status = "Completed"
        except market_data.NoDataError:
            db.rollback()
            task.status = "Failed"
            task.error_message = f"Yahoo Finance has no price data for {task.ticker} ({task.market}) in this period."
        except market_data.MarketDataError as exc:
            db.rollback()
            task.status = "Failed"
            task.error_message = f"Could not retrieve market data from Yahoo Finance: {str(exc)[:300]}"
        except Exception as exc:  # record unexpected failures clearly
            logger.exception("Research task %s failed", task_id)
            db.rollback()
            task.status = "Failed"
            task.error_message = f"Unexpected error: {str(exc)[:300]}"
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()
