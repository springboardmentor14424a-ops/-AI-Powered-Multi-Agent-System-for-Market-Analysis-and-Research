import math

import numpy as np
import pandas as pd
import pytest

import helpers
from app.agents import technical as technical_agent
from app.analysis.technical import (
    TECHNICAL_DISCLAIMER,
    analyze_technical,
    build_chart_rows,
    compute_ema,
    compute_historical_volatility,
    compute_macd,
    compute_rsi,
    compute_sma,
)
from app.data.prices import PriceData


def _price_data(closes: np.ndarray | list[float], symbol: str = "SYNTH") -> PriceData:
    arr = np.asarray(closes, dtype=float)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=len(arr))
    df = pd.DataFrame(
        {
            "open": arr,
            "high": arr * 1.005,
            "low": arr * 0.995,
            "close": arr,
            "volume": 1_000_000.0,
        },
        index=idx,
    )
    return PriceData(df, symbol, "synthetic")


def test_sma_and_ema_calculations():
    s = pd.Series(np.arange(1.0, 61.0))
    sma20 = compute_sma(s, 20)
    assert math.isnan(sma20.iloc[18])
    assert sma20.iloc[19] == pytest.approx(10.5)
    assert sma20.iloc[-1] == pytest.approx(50.5)

    ema12 = compute_ema(s, 12)
    assert math.isnan(ema12.iloc[10])
    assert ema12.iloc[-1] > sma20.iloc[-1]  # rising series -> shorter EMA responds faster


def test_rsi_bounds_and_monotonic_extremes():
    rising = pd.Series(np.linspace(100.0, 200.0, 40))
    falling = pd.Series(np.linspace(200.0, 100.0, 40))
    rsi_up = compute_rsi(rising, 14)
    rsi_dn = compute_rsi(falling, 14)
    assert rsi_up.iloc[-1] == pytest.approx(100.0)
    assert rsi_dn.iloc[-1] == pytest.approx(0.0, abs=1e-9)

    mixed = helpers.make_prices(n=200).frame["close"]
    rsi_m = compute_rsi(mixed, 14).dropna()
    assert ((rsi_m >= 0) & (rsi_m <= 100)).all()


def test_macd_matches_ema12_minus_ema26():
    close = helpers.trend_prices(up=True, n=250).frame["close"]
    macd, signal, hist = compute_macd(close)
    expected_macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    assert macd.iloc[-1] == pytest.approx(expected_macd.iloc[-1])
    assert hist.iloc[-1] == pytest.approx(macd.iloc[-1] - signal.iloc[-1])
    assert hist.iloc[-1] > 0


def test_historical_volatility_matches_known_sigma():
    # daily sigma 0.02 -> annualised ~ 0.02 * sqrt(252) = 31.7%
    prices = helpers.make_prices(sigma=0.02, drift=0.0, n=600, seed=7)
    ta = analyze_technical(prices, 365, market="NASDAQ", ticker="TEST", period_label="1 year")
    vol = ta.volatility["period_annual_volatility"]
    assert vol == pytest.approx(0.02 * math.sqrt(252), abs=0.04)
    assert ta.volatility["regime"] in {"Moderate", "Elevated"}

    rolling20 = compute_historical_volatility(prices.frame["close"], 20).dropna()
    assert len(rolling20) == 600 - 20
    assert (rolling20 > 0).all()


def test_upward_downward_and_mixed_signals_classification():
    up_ta = analyze_technical(helpers.trend_prices(up=True), 365, market="NASDAQ", ticker="UP")
    assert up_ta.trend_signal == "Upward trend"
    assert up_ta.stance == "Bullish"
    assert "upward trend" in up_ta.explanation.lower()

    down_ta = analyze_technical(helpers.trend_prices(up=False), 365, market="NASDAQ", ticker="DN")
    assert down_ta.trend_signal == "Downward trend"
    assert down_ta.stance == "Bearish"
    assert "downward trend" in down_ta.explanation.lower()

    # Construct a mixed-signal series: strong 250-day rally followed by a sharp 35-day pullback
    rally = np.linspace(100.0, 180.0, 250)
    pullback = np.linspace(180.0, 152.0, 35)
    mixed_prices = _price_data(np.concatenate([rally, pullback]), symbol="MIX")
    mix_ta = analyze_technical(mixed_prices, 365, market="NASDAQ", ticker="MIX")
    assert mix_ta.trend_signal == "Mixed signals"
    assert "mixed signals" in mix_ta.explanation.lower()


def test_predefined_conditions_golden_death_cross_and_rsi_extremes():
    # Golden cross: long decline (220 days) then steady rally (80 days) so SMA50 crosses above SMA200
    decline = np.linspace(180.0, 100.0, 220)
    rebound = np.linspace(100.0, 155.0, 80)
    golden_ta = analyze_technical(_price_data(np.concatenate([decline, rebound])), 365)
    conds = {c.id: c for c in golden_ta.conditions}
    assert conds["sma_50_200_cross"].status == "bullish"
    assert "Golden Cross" in conds["sma_50_200_cross"].signal
    assert conds["rsi_14_state"].signal == "Overbought (RSI > 70)"
    assert conds["ema_12_26_cross"].status == "bullish"

    # Death cross: long rally (220 days) then sharp drop (80 days) so SMA50 crosses below SMA200
    rally = np.linspace(100.0, 180.0, 220)
    selloff = np.linspace(180.0, 115.0, 80)
    death_ta = analyze_technical(_price_data(np.concatenate([rally, selloff])), 365)
    dconds = {c.id: c for c in death_ta.conditions}
    assert dconds["sma_50_200_cross"].status == "bearish"
    assert "Death Cross" in dconds["sma_50_200_cross"].signal
    assert dconds["rsi_14_state"].signal == "Oversold (RSI < 30)"


def test_technical_disclaimer_and_minimum_history():
    p = helpers.trend_prices(up=True)
    ta = analyze_technical(p, 365)
    assert ta.disclaimer == TECHNICAL_DISCLAIMER
    assert TECHNICAL_DISCLAIMER in ta.summary_points

    res = technical_agent.analyze(p, 365, market="NASDAQ", ticker="TREND", period_label="1 year")
    assert TECHNICAL_DISCLAIMER in res.points
    assert res.metrics["trend_signal"] == "Upward trend"
    assert res.metrics["ema12"] is not None and res.metrics["historical_volatility"] is not None

    with pytest.raises(ValueError, match="at least 60"):
        analyze_technical(helpers.make_prices(n=30), 30)


def test_build_chart_rows_warms_up_indicators_over_full_history():
    p = helpers.make_prices(n=400)
    rows, window_df = build_chart_rows(p, 30)
    assert len(rows) == len(window_df)
    assert len(rows) < 400
    first = rows[0]
    for key in ("sma20", "sma50", "sma200", "ema12", "ema26", "ema50", "rsi", "macd", "macd_signal", "macd_hist", "volatility20"):
        assert first[key] is not None


def test_technical_endpoint_direct():
    from app.database import SessionLocal, init_db
    from app.models import DataRetrieval, User
    from app.routers.market_data import technical_analysis

    init_db()
    with SessionLocal() as db:
        user = User(full_name="Tech User", email="tech_direct@example.com", password_hash=None)
        db.add(user)
        db.commit()
        db.refresh(user)

        res = technical_analysis(market="NSE", ticker="TCS", period="6 months", user=user, db=db)
        assert res["market"] == "NSE"
        assert res["ticker"] == "TCS"
        assert res["company_name"] == "Tata Consultancy Services Limited"
        assert res["period"] == "6 months"

        analysis = res["analysis"]
        assert analysis["trend_signal"] in {"Upward trend", "Downward trend", "Mixed signals"}
        assert analysis["disclaimer"] == TECHNICAL_DISCLAIMER
        assert len(analysis["conditions"]) >= 7
        assert analysis["indicators"]["ema12"] is not None
        assert analysis["volatility"]["period_annual_volatility"] is not None

        last_row = res["rows"][-1]
        assert {"sma20", "sma50", "sma200", "ema12", "ema26", "ema50", "rsi", "macd", "macd_signal", "macd_hist", "volatility20"} <= set(last_row)

        logged = db.query(DataRetrieval).filter_by(user_id=user.id, dataset="technical").one()
        assert logged.ticker == "TCS"


def test_research_chart_direct_includes_ema_and_volatility():
    from app.database import SessionLocal, init_db
    from app.models import COMPLETED, ResearchTask, User
    from app.routers.research import research_chart

    init_db()
    with SessionLocal() as db:
        user = User(full_name="Chart User", email="chart_direct@example.com", password_hash=None)
        db.add(user)
        db.commit()
        db.refresh(user)

        task = ResearchTask(
            user_id=user.id,
            company_name="Tata Consultancy Services",
            ticker="TCS",
            market="NSE",
            analysis_period="6 months",
            status=COMPLETED,
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        chart = research_chart(task_id=task.id, user=user, db=db)
        row = chart["rows"][-1]
        assert {
            "date", "open", "high", "low", "close", "volume",
            "sma20", "sma50", "sma200", "ema12", "ema26", "ema50",
            "rsi", "macd", "macd_signal", "macd_hist", "volatility20",
        } <= set(row)
        assert "ml_trajectory" in chart and len(chart["ml_trajectory"]["points"]) == 20
        assert "ml_probabilities" in chart


def test_ml_probabilities_and_future_trajectory():
    p = helpers.make_prices(n=300, drift=0.001, sigma=0.015, seed=11)
    ta = analyze_technical(p, 365, market="NASDAQ", ticker="TEST")
    assert ta.indicators["atr14"] is not None and ta.indicators["atr14"] > 0

    mp = ta.ml_probabilities
    assert pytest.approx(mp["downward"] + mp["mixed"] + mp["upward"], abs=1e-2) == 1.0
    assert mp["training_samples"] > 100

    mt = ta.ml_trajectory
    assert mt["horizon_days"] == 20
    assert len(mt["points"]) == 20
    last_date = p.last_date.strftime("%Y-%m-%d")
    assert mt["points"][0]["date"] > last_date
    for pt in mt["points"]:
        assert pt["lower_band"] <= pt["predicted_close"] <= pt["upper_band"]


def test_download_research_report_txt_and_md():
    from fastapi import HTTPException

    from app.database import SessionLocal, init_db
    from app.models import COMPLETED, PENDING, ResearchTask, User
    from app.routers.research import download_research

    init_db()
    with SessionLocal() as db:
        owner = User(full_name="Owner", email="dl_owner@example.com", password_hash=None)
        other = User(full_name="Other", email="dl_other@example.com", password_hash=None)
        db.add_all([owner, other])
        db.commit()
        db.refresh(owner)
        db.refresh(other)

        done_task = ResearchTask(
            user_id=owner.id,
            company_name="Tata Consultancy Services",
            ticker="TCS",
            market="NSE",
            analysis_period="6 months",
            status=COMPLETED,
            report="RESEARCH REPORT: Tata Consultancy Services (TCS)\nOVERALL VIEW: Mixed / neutral",
        )
        pending_task = ResearchTask(
            user_id=owner.id,
            company_name="Apple Inc.",
            ticker="AAPL",
            market="NASDAQ",
            analysis_period="1 year",
            status=PENDING,
        )
        db.add_all([done_task, pending_task])
        db.commit()
        db.refresh(done_task)
        db.refresh(pending_task)

        txt_resp = download_research(task_id=done_task.id, format="txt", user=owner, db=db)
        assert "attachment;" in txt_resp.headers["content-disposition"]
        assert f"TCS_research_report_{done_task.id}.txt" in txt_resp.headers["content-disposition"]
        assert b"RESEARCH REPORT: Tata Consultancy Services (TCS)" in txt_resp.body

        md_resp = download_research(task_id=done_task.id, format="md", user=owner, db=db)
        assert f"TCS_research_report_{done_task.id}.md" in md_resp.headers["content-disposition"]
        assert b"# Tata Consultancy Services (TCS)" in md_resp.body

        with pytest.raises(HTTPException) as exc_other:
            download_research(task_id=done_task.id, format="txt", user=other, db=db)
        assert exc_other.value.status_code == 404

        with pytest.raises(HTTPException) as exc_pending:
            download_research(task_id=pending_task.id, format="txt", user=owner, db=db)
        assert exc_pending.value.status_code == 409


