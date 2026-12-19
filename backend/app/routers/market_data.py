"""Stock search and market data (Module 2): search, OHLCV history, company profile,
financial statements, with sources, retrieval times and data-quality checks."""
import logging

import pandas as pd

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import DataRetrieval, User
from ..schemas import AnalysisPeriod, Market, normalise_ticker
from ..stocks import PERIOD_DAYS, find_stock, provider_symbol, search_stocks
from ..agents import risk as risk_agent
from ..data import DataUnavailable, company, macro as macro_data, prices, validation
from ..data.search import live_search

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/market", tags=["market data"])


def _ticker(market: str, raw: str) -> str:
    try:
        return normalise_ticker(market, raw)
    except ValueError as e:
        raise HTTPException(422, str(e))


def _unavailable(e: DataUnavailable):
    return HTTPException(503, f"{e}")


def _record(db: Session, user: User, market, ticker, dataset, source, retrieved_at, from_cache, rows=None, quality=None):
    """Remember what was served. Same dataset retrieved at the same moment is stored once."""
    dup = db.scalar(
        select(DataRetrieval.id).where(
            DataRetrieval.user_id == user.id, DataRetrieval.market == market,
            DataRetrieval.ticker == ticker, DataRetrieval.dataset == dataset,
            DataRetrieval.retrieved_at == retrieved_at,
        )
    )
    if dup is not None:
        return
    db.add(DataRetrieval(user_id=user.id, market=market, ticker=ticker, dataset=dataset,
                         source=source[:200], retrieved_at=retrieved_at, from_cache=from_cache,
                         rows=rows, quality_status=quality))
    db.commit()


@router.get("/search")
def search(
    q: str = Query(min_length=1, max_length=50),
    market: Market | None = None,
    user: User = Depends(get_current_user),
):
    """Find companies by name or ticker: the built-in list first, then Yahoo Finance search."""
    results = [{**s, "source": "Built-in stock list"} for s in search_stocks(q, market)]
    seen = {(s["market"], s["ticker"]) for s in results}
    if len(results) < 10:
        for s in live_search(q, market):
            if (s["market"], s["ticker"]) not in seen:
                results.append({**s, "source": "Yahoo Finance search"})
                seen.add((s["market"], s["ticker"]))
    return results[:10]


@router.get("/{market}/{ticker}/prices")
def price_history(
    market: Market,
    ticker: str,
    period: AnalysisPeriod = "1 year",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticker = _ticker(market, ticker)
    days = PERIOD_DAYS[period]
    try:
        data = prices.get_prices(market, ticker, days)
    except DataUnavailable as e:
        raise _unavailable(e)

    frame = data.frame[data.frame.index >= data.frame.index[-1] - pd.Timedelta(days=days)]
    quality = validation.validate_prices(frame, data.cleaning)
    flagged = quality.pop("flagged")

    rows = []
    for d, r in frame.iterrows():
        key = d.strftime("%Y-%m-%d")
        rows.append({
            "date": key,
            "open": _round(r["open"]), "high": _round(r["high"]),
            "low": _round(r["low"]), "close": _round(r["close"]),
            "volume": None if r["volume"] != r["volume"] else int(r["volume"]),
            "flag": flagged.get(key),
        })
    stock = find_stock(market, ticker)
    provenance = {
        "source": data.source, "symbol": data.symbol, "retrieved_at": data.retrieved_at,
        "from_cache": data.from_cache, "rows": len(rows),
        "first_date": quality["first_date"], "last_date": quality["last_date"],
    }
    _record(db, user, market, ticker, "prices", data.source, data.retrieved_at, data.from_cache,
            len(rows), quality["status"])
    return {
        "market": market, "ticker": ticker, "company_name": stock["company_name"] if stock else None,
        "period": period, "provenance": provenance, "quality": quality, "rows": rows,
    }


@router.get("/{market}/{ticker}/technical")
def technical_analysis(
    market: Market,
    ticker: str,
    period: AnalysisPeriod = "1 year",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Historical price trend, SMA/EMA/RSI/MACD indicators, historical volatility,
    predefined technical condition flags, and chart series."""
    from ..analysis.technical import MIN_REQUIRED_DAYS, analyze_technical, build_chart_rows

    ticker = _ticker(market, ticker)
    days = PERIOD_DAYS[period]
    try:
        data = prices.get_prices(market, ticker, days)
    except DataUnavailable as e:
        raise _unavailable(e)

    if len(data.frame["close"]) < MIN_REQUIRED_DAYS:
        raise HTTPException(
            422,
            f"Only {len(data.frame['close'])} days of price history are available for {ticker}; "
            f"at least {MIN_REQUIRED_DAYS} days are required for technical indicator analysis.",
        )

    analysis = analyze_technical(data, days, market=market, ticker=ticker, period_label=period)
    rows, window_df = build_chart_rows(data, days)
    quality = validation.validate_prices(window_df, data.cleaning)
    flagged = quality.pop("flagged")
    for row in rows:
        row["flag"] = flagged.get(row["date"])

    stock = find_stock(market, ticker)
    provenance = {
        "source": data.source,
        "symbol": data.symbol,
        "retrieved_at": data.retrieved_at,
        "from_cache": data.from_cache,
        "rows": len(rows),
        "first_date": quality["first_date"],
        "last_date": quality["last_date"],
    }
    _record(
        db,
        user,
        market,
        ticker,
        "technical",
        data.source,
        data.retrieved_at,
        data.from_cache,
        len(rows),
        quality["status"],
    )
    return {
        "market": market,
        "ticker": ticker,
        "company_name": stock["company_name"] if stock else ticker,
        "period": period,
        "analysis": analysis.to_dict(),
        "rows": rows,
        "provenance": provenance,
        "quality": quality,
    }


def _round(x):
    return None if x != x else round(float(x), 4)


@router.get("/{market}/{ticker}/profile")
def profile(market: Market, ticker: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ticker = _ticker(market, ticker)
    try:
        c = company.get_profile(market, ticker)
    except DataUnavailable as e:
        raise _unavailable(e)
    _record(db, user, market, ticker, "profile", c.source, c.retrieved_at, c.from_cache)
    return {"market": market, "ticker": ticker, "symbol": provider_symbol(market, ticker),
            "profile": c.payload, "provenance": _prov(c), "notes": c.notes}


@router.get("/{market}/{ticker}/financials")
def financials(market: Market, ticker: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ticker = _ticker(market, ticker)
    try:
        c = company.get_statements(market, ticker)
    except DataUnavailable as e:
        raise _unavailable(e)
    _record(db, user, market, ticker, "financials", c.source, c.retrieved_at, c.from_cache)
    return {"market": market, "ticker": ticker, "statements": c.payload,
            "provenance": _prov(c), "notes": c.notes}


@router.get("/{market}/{ticker}/fundamentals")
def fundamentals(market: Market, ticker: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The full fundamental analysis used by the Fundamentals agent:
    financial ratios, multi-year trend comparison, peer benchmarking, and data-quality checks."""
    ticker = _ticker(market, ticker)
    from ..analysis.fundamentals import analyze_fundamentals
    from ..data import fundamentals as fund_data

    try:
        f = fund_data.get_fundamentals(market, ticker)
    except DataUnavailable as e:
        raise _unavailable(e)

    stmts = None
    try:
        c = company.get_statements(market, ticker)
        stmts = c.payload
    except Exception:
        pass

    prof = None
    try:
        p = company.get_profile(market, ticker)
        prof = p.payload
    except Exception:
        pass

    analysis = analyze_fundamentals(market, ticker, statements=stmts, headline=f, profile=prof)

    _record(db, user, market, ticker, "fundamentals", f.source, f.as_of or "now", False,
            quality="ok" if not analysis.data_quality else "warnings")
    stock = find_stock(market, ticker)
    return {
        "market": market,
        "ticker": ticker,
        "company_name": stock["company_name"] if stock else ticker,
        "analysis": analysis.to_dict(),
        "provenance": {"source": f.source, "as_of": f.as_of, "symbol": provider_symbol(market, ticker)},
        "notes": analysis.notes,
    }


@router.get("/{market}/{ticker}/news")
def news_sentiment(
    market: Market,
    ticker: str,
    period: AnalysisPeriod = "6 months",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve recent financial news and official announcements, classify sentiment,
    summarize corporate events (earnings, acquisitions, regulatory), and flag conflicts."""
    from ..analysis.news_sentiment import analyze_news_sentiment
    from ..data import news as news_data

    ticker = _ticker(market, ticker)
    days = PERIOD_DAYS[period]
    stock = find_stock(market, ticker)
    company_name = stock["company_name"] if stock else ticker
    if not stock:
        try:
            prof = company.get_profile(market, ticker)
            company_name = prof.payload.get("name") or company_name
        except Exception:
            pass

    try:
        nd = news_data.get_news(market, ticker, company_name)
    except DataUnavailable as e:
        raise _unavailable(e)

    try:
        analysis = analyze_news_sentiment(
            nd,
            days,
            market=market,
            ticker=ticker,
            company_name=company_name,
            period_label=period,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    source_summary = "; ".join(nd.sources) if nd.sources else "News feeds"
    _record(
        db,
        user,
        market,
        ticker,
        "news",
        source_summary,
        analysis.date_range.get("end"),
        False,
        rows=analysis.counts["total"],
        quality="warnings" if analysis.conflicts_and_uncertainties else "ok",
    )
    return {
        "market": market,
        "ticker": ticker,
        "company_name": company_name,
        "period": period,
        "analysis": analysis.to_dict(),
        "provenance": {
            "source": source_summary,
            "symbol": provider_symbol(market, ticker),
            "date_range": analysis.date_range,
        },
        "notes": analysis.warnings,
    }


@router.get("/{market}/{ticker}/risk")
def risk_analysis(
    market: Market,
    ticker: str,
    period: AnalysisPeriod = "1 year",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Volatility, max drawdown, 1-day 95% Value-at-Risk, beta vs benchmark,
    financial & sector risks, cross-agent conflicts, data gaps, scenarios, and reliability."""
    from ..analysis.fundamentals import analyze_fundamentals
    from ..analysis.news_sentiment import analyze_news_sentiment
    from ..analysis.risk import analyze_risk
    from ..analysis.technical import MIN_REQUIRED_DAYS, analyze_technical
    from ..data import fundamentals as fund_data
    from ..data import news as news_data

    ticker = _ticker(market, ticker)
    days = PERIOD_DAYS[period]
    try:
        data = prices.get_prices(market, ticker, days)
    except DataUnavailable as e:
        raise _unavailable(e)

    notes: list[str] = []
    try:
        benchmark = prices.get_benchmark(market, days)
    except DataUnavailable as e:
        benchmark = None
        notes.append(f"Market index unavailable, so beta was skipped ({e}).")

    try:
        vol_index = macro_data.get_volatility_index(market)
    except DataUnavailable as e:
        vol_index = None
        notes.append(f"Volatility index unavailable ({e}).")

    stock = find_stock(market, ticker)
    company_name = stock["company_name"] if stock else ticker
    prof_payload = None
    try:
        prof_payload = company.get_profile(market, ticker).payload
        company_name = prof_payload.get("name") or company_name
    except Exception:
        pass

    # Cross-agent signals (gracefully optional; missing items are surfaced as data_gaps)
    tech_dict = None
    try:
        if len(data.frame["close"]) >= MIN_REQUIRED_DAYS:
            tech_dict = analyze_technical(
                data, days, market=market, ticker=ticker, period_label=period
            ).to_dict()
    except Exception as e:
        log.info("Technical summary skipped in risk endpoint for %s %s: %s", market, ticker, e)

    fund_dict = None
    try:
        f_head = fund_data.get_fundamentals(market, ticker)
        stmts = None
        try:
            stmts = company.get_statements(market, ticker).payload
        except Exception:
            pass
        fund_dict = analyze_fundamentals(
            market, ticker, statements=stmts, headline=f_head, profile=prof_payload
        ).to_dict()
    except Exception as e:
        log.info("Fundamentals summary skipped in risk endpoint for %s %s: %s", market, ticker, e)

    news_dict = None
    try:
        nd = news_data.get_news(market, ticker, company_name)
        news_dict = analyze_news_sentiment(
            nd, days, market=market, ticker=ticker, company_name=company_name, period_label=period
        ).to_dict()
    except Exception as e:
        log.info("News summary skipped in risk endpoint for %s %s: %s", market, ticker, e)

    result = analyze_risk(
        data,
        days,
        benchmark=benchmark,
        vol_index=vol_index,
        notes=notes,
        profile=prof_payload,
        fundamentals_analysis=fund_dict,
        technical_analysis=tech_dict,
        news_analysis=news_dict,
        period_label=period,
    )

    _record(
        db,
        user,
        market,
        ticker,
        "risk",
        data.source,
        data.retrieved_at,
        data.from_cache,
        quality="warnings" if (result.warnings or result.cross_agent_conflicts) else "ok",
    )
    return {
        "market": market,
        "ticker": ticker,
        "company_name": company_name,
        "period": period,
        "analysis": result.to_dict(),
        "provenance": _prov(data),
        "notes": result.warnings,
    }



def _prov(c) -> dict:
    return {"source": c.source, "retrieved_at": c.retrieved_at, "from_cache": c.from_cache}


@router.get("/retrievals")
def my_retrievals(limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """The logged-in user's own data-retrieval log, newest first."""
    rows = db.scalars(
        select(DataRetrieval).where(DataRetrieval.user_id == user.id)
        .order_by(DataRetrieval.created_at.desc(), DataRetrieval.id.desc()).limit(limit)
    ).all()
    return [
        {"id": r.id, "market": r.market, "ticker": r.ticker, "dataset": r.dataset, "source": r.source,
         "retrieved_at": r.retrieved_at, "from_cache": r.from_cache, "rows": r.rows,
         "quality_status": r.quality_status, "logged_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows
    ]
