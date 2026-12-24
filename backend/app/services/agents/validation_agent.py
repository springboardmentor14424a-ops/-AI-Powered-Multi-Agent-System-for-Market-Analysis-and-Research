"""
Agent Output Validation & Cross-Agent Conflict Detection Engine.
Validates each specialized agent's output (bounds, completeness, internal consistency)
and identifies conflicting findings across Fundamental, Technical, News & Sentiment,
Risk, and 1-Week Forecast agents.
"""

from typing import List, Optional, Dict, Any
import math
from app.schemas.agent_schemas import (
    FundamentalAnalysisResponse,
    TechnicalAnalysisResponse,
    NewsSentimentResponse,
    RiskAnalysisResponse,
    WeeklyPredictionSummary,
    AgentValidationCheck,
    ConflictingFinding,
    AgentOutputValidationReport,
)


def _is_finite(val: Optional[float]) -> bool:
    return val is not None and not math.isnan(float(val)) and not math.isinf(float(val))


def _validate_fundamental(fundamental: FundamentalAnalysisResponse) -> AgentValidationCheck:
    if fundamental.availability_status == "Unavailable":
        return AgentValidationCheck(
            agent_name="Fundamental Analysis Agent",
            is_valid=False,
            completeness_score=0.0,
            validated_metrics_count=0,
            warnings=[
                f"Agent marked Unavailable: {fundamental.unavailable_reason or 'Financial data retrieval failed.'} No synthetic metrics fabricated."
            ],
        )

    warnings: List[str] = []
    ratios_dict = {
        "pe_ratio": fundamental.ratios.pe_ratio,
        "eps": fundamental.ratios.eps,
        "roe": fundamental.ratios.roe,
        "debt_to_equity": fundamental.ratios.debt_to_equity,
        "current_ratio": fundamental.ratios.current_ratio,
        "net_profit_margin": fundamental.ratios.net_profit_margin,
        "roa": fundamental.ratios.roa,
    }
    present_ratios = sum(1 for v in ratios_dict.values() if _is_finite(v))
    present_raw = sum(
        1 for v in [fundamental.revenue, fundamental.net_income, fundamental.total_debt]
        if _is_finite(v)
    )
    total_checked = 10
    validated_count = present_ratios + present_raw

    for name, val in ratios_dict.items():
        if val is None:
            warnings.append(f"Missing or non-meaningful ratio: {name}.")
        elif not _is_finite(val):
            warnings.append(f"Non-finite ratio detected: {name}.")

    is_valid = True
    if not (0.0 <= fundamental.financial_health_score <= 100.0):
        warnings.append(f"Financial health score out of bounds [0, 100]: {fundamental.financial_health_score}")
        is_valid = False
    if present_ratios == 0:
        warnings.append("No financial ratios could be extracted from statements.")
        is_valid = False
    if not fundamental.strengths and not fundamental.weaknesses:
        warnings.append("Neither strengths nor weaknesses were identified despite ratio inputs.")

    completeness = round((validated_count / float(total_checked)) * 100.0, 1)
    return AgentValidationCheck(
        agent_name="Fundamental Analysis Agent",
        is_valid=is_valid,
        completeness_score=completeness,
        validated_metrics_count=validated_count,
        warnings=warnings,
    )


def _validate_technical(technical: TechnicalAnalysisResponse) -> AgentValidationCheck:
    if technical.availability_status == "Unavailable":
        return AgentValidationCheck(
            agent_name="Technical Analysis Agent",
            is_valid=False,
            completeness_score=0.0,
            validated_metrics_count=0,
            warnings=[
                f"Agent marked Unavailable: {technical.unavailable_reason or 'Historical price data retrieval failed.'} No synthetic indicators fabricated."
            ],
        )

    warnings: List[str] = []
    ind = technical.indicators
    fields = [
        ind.sma_20, ind.sma_50, ind.sma_200,
        ind.ema_12, ind.ema_26, ind.ema_50,
        ind.rsi_14, ind.macd, ind.macd_signal, ind.macd_hist,
    ]
    present = sum(1 for v in fields if _is_finite(v))

    is_valid = True
    if technical.current_price <= 0 or not _is_finite(technical.current_price):
        warnings.append(f"Invalid current_price: {technical.current_price}")
        is_valid = False
    if not (-100.0 <= technical.signal_score <= 100.0):
        warnings.append(f"signal_score out of range [-100, 100]: {technical.signal_score}")
        is_valid = False
    if ind.rsi_14 is not None and not (0.0 <= ind.rsi_14 <= 100.0):
        warnings.append(f"RSI(14) out of valid range [0, 100]: {ind.rsi_14}")
        is_valid = False

    # Consistency check between signal_score and overall_signal label
    if technical.signal_score >= 15 and technical.overall_signal in ("Sell", "Strong Sell"):
        warnings.append(f"Inconsistent label '{technical.overall_signal}' for positive score {technical.signal_score}.")
        is_valid = False
    elif technical.signal_score <= -15 and technical.overall_signal in ("Buy", "Strong Buy"):
        warnings.append(f"Inconsistent label '{technical.overall_signal}' for negative score {technical.signal_score}.")
        is_valid = False

    if not technical.chart_json:
        warnings.append("Interactive Plotly technical chart JSON payload is missing.")

    completeness = round((present / 10.0) * 100.0, 1)
    return AgentValidationCheck(
        agent_name="Technical Analysis Agent",
        is_valid=is_valid,
        completeness_score=completeness,
        validated_metrics_count=present,
        warnings=warnings,
    )


def _validate_news_sentiment(news: NewsSentimentResponse) -> AgentValidationCheck:
    if news.availability_status == "Unavailable":
        return AgentValidationCheck(
            agent_name="News & Sentiment Agent",
            is_valid=False,
            completeness_score=0.0,
            validated_metrics_count=0,
            warnings=[
                f"Agent marked Unavailable: {news.unavailable_reason or 'Relevant financial news retrieval failed.'} No synthetic news fabricated."
            ],
        )

    warnings: List[str] = []
    is_valid = True

    if not (-1.0 <= news.overall_score <= 1.0):
        warnings.append(f"overall_score out of range [-1, 1]: {news.overall_score}")
        is_valid = False

    expected_total = news.positive_count + news.negative_count + news.neutral_count
    if expected_total != len(news.articles):
        warnings.append(
            f"Sentiment count sum ({expected_total}) does not match article count ({len(news.articles)})."
        )
        is_valid = False

    if news.overall_score >= 0.15 and news.overall_sentiment != "Positive":
        warnings.append("Sentiment label inconsistent with positive overall_score.")
    elif news.overall_score <= -0.15 and news.overall_sentiment != "Negative":
        warnings.append("Sentiment label inconsistent with negative overall_score.")

    valid_articles = 0
    for idx, art in enumerate(news.articles):
        if art.headline and art.source and art.url and art.published_at:
            valid_articles += 1
        else:
            warnings.append(f"Article #{idx + 1} missing required metadata (source/url/date).")

    if len(news.articles) == 0:
        warnings.append("No recent news articles returned from Finnhub/market feeds.")
        completeness = 40.0
    else:
        completeness = round((valid_articles / float(len(news.articles))) * 100.0, 1)

    return AgentValidationCheck(
        agent_name="News & Sentiment Agent",
        is_valid=is_valid,
        completeness_score=completeness,
        validated_metrics_count=valid_articles,
        warnings=warnings,
    )


def _validate_risk(risk: RiskAnalysisResponse) -> AgentValidationCheck:
    if risk.availability_status == "Unavailable":
        return AgentValidationCheck(
            agent_name="Risk Analysis Agent",
            is_valid=False,
            completeness_score=0.0,
            validated_metrics_count=0,
            warnings=[
                f"Agent marked Unavailable: {risk.unavailable_reason or 'Volatility and risk metrics could not be retrieved.'} No synthetic risk numbers fabricated."
            ],
        )

    warnings: List[str] = []
    is_valid = True

    metrics = [
        risk.volatility_annualized,
        risk.max_drawdown,
        risk.standard_deviation_daily,
        risk.standard_deviation_annualized,
        risk.risk_score,
        risk.beta,
    ]
    present = sum(1 for v in metrics if _is_finite(v))

    if not (0.0 <= risk.risk_score <= 100.0):
        warnings.append(f"risk_score out of bounds [0, 100]: {risk.risk_score}")
        is_valid = False
    if risk.volatility_annualized < 0:
        warnings.append(f"Negative volatility_annualized: {risk.volatility_annualized}")
        is_valid = False
    if risk.max_drawdown > 0:
        warnings.append(f"max_drawdown should be <= 0, got {risk.max_drawdown}")
        is_valid = False
    if risk.beta is None:
        warnings.append("Market Beta relative to SPY could not be computed.")

    # Consistency check between risk_score and risk_level
    if risk.risk_score >= 65.0 and risk.risk_level != "High":
        warnings.append(f"Risk level '{risk.risk_level}' inconsistent with score {risk.risk_score}.")
    elif risk.risk_score < 40.0 and risk.risk_level != "Low":
        warnings.append(f"Risk level '{risk.risk_level}' inconsistent with score {risk.risk_score}.")

    completeness = round((present / 6.0) * 100.0, 1)
    return AgentValidationCheck(
        agent_name="Risk Analysis Agent",
        is_valid=is_valid,
        completeness_score=completeness,
        validated_metrics_count=present,
        warnings=warnings,
    )


def detect_conflicting_findings(
    fundamental: FundamentalAnalysisResponse,
    technical: TechnicalAnalysisResponse,
    news: NewsSentimentResponse,
    risk: RiskAnalysisResponse,
    weekly_prediction: Optional[WeeklyPredictionSummary] = None,
) -> List[ConflictingFinding]:
    """
    Systematically identifies cross-agent contradictions and assigns severity and resolution guidance.
    """
    conflicts: List[ConflictingFinding] = []
    f_avail = fundamental.availability_status != "Unavailable"
    t_avail = technical.availability_status != "Unavailable"
    n_avail = news.availability_status != "Unavailable"
    r_avail = risk.availability_status != "Unavailable"

    f_score = fundamental.financial_health_score
    t_score = technical.signal_score
    n_score = news.overall_score
    pe = fundamental.ratios.pe_ratio

    # 1. Fundamental vs Technical Divergence
    if f_avail and t_avail and f_score >= 65.0 and t_score <= -15.0:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-FUND-TECH-BEAR",
            agents_involved=["Fundamental Analysis Agent", "Technical Analysis Agent"],
            severity="High",
            title="Strong Fundamentals vs. Bearish Technical Trend",
            description=(
                f"Fundamental health is strong ({f_score:.1f}/100), yet technical indicators signal "
                f"'{technical.overall_signal}' (score: {t_score:+.0f})."
            ),
            resolution=(
                "Avoid aggressive lump-sum buying against downward price momentum; stage long-term accumulation "
                "near major moving average support or wait for bullish MACD/RSI confirmation."
            ),
        ))
    elif f_avail and t_avail and f_score < 45.0 and t_score >= 25.0:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-TECH-FUND-WEAK",
            agents_involved=["Technical Analysis Agent", "Fundamental Analysis Agent"],
            severity="High",
            title="Bullish Price Momentum vs. Weak Fundamentals",
            description=(
                f"Technical posture is bullish ('{technical.overall_signal}', {t_score:+.0f}) despite "
                f"vulnerable fundamental metrics (Health Score: {f_score:.1f}/100)."
            ),
            resolution=(
                "Treat upside moves as tactical momentum rather than structural value; enforce tight trailing stops."
            ),
        ))

    # 2. Quality vs Valuation Tension
    if f_avail and pe is not None and pe > 32.0 and f_score >= 65.0:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-QUAL-VALUATION",
            agents_involved=["Fundamental Analysis Agent"],
            severity="Moderate",
            title="High Profitability vs. Premium Valuation Multiple",
            description=(
                f"Strong balance sheet quality (Health: {f_score:.1f}/100) is paired with an elevated "
                f"P/E valuation multiple ({pe:.1f}x), compressing forward margin of safety."
            ),
            resolution=(
                "Require sustained earnings beats or entry on technical pullbacks rather than chasing extended highs."
            ),
        ))
    elif f_avail and pe is not None and 0 < pe < 14.0 and (fundamental.ratios.roe or 0.0) < 5.0:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-VALUE-TRAP",
            agents_involved=["Fundamental Analysis Agent"],
            severity="Moderate",
            title="Low P/E Valuation vs. Subdued Capital Efficiency",
            description=(
                f"Stock trades at a cheap P/E ({pe:.1f}x) but generates low ROE ({fundamental.ratios.roe}%), "
                f"signaling potential value-trap dynamics."
            ),
            resolution=(
                "Verify forward revenue catalysts before treating the low earnings multiple as a discount."
            ),
        ))

    # 3. Fundamentals vs News Sentiment Conflict
    if f_avail and n_avail and f_score >= 60.0 and n_score <= -0.15:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-FUND-NEWS-NEG",
            agents_involved=["Fundamental Analysis Agent", "News & Sentiment Agent"],
            severity="Moderate",
            title="Solid Financials vs. Negative News Sentiment",
            description=(
                f"Media coverage skews negative (Sentiment Score: {n_score:+.2f}, {news.negative_count} negative articles) "
                f"while balance sheet fundamentals remain solid ({f_score:.1f}/100)."
            ),
            resolution=(
                "Distinguish transitory headline noise from structural regulatory or earnings risks before sizing up."
            ),
        ))
    elif f_avail and n_avail and f_score < 50.0 and n_score >= 0.20:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-NEWS-FUND-WEAK",
            agents_involved=["News & Sentiment Agent", "Fundamental Analysis Agent"],
            severity="Moderate",
            title="Optimistic Headlines vs. Fragile Fundamentals",
            description=(
                f"News sentiment is positive ({n_score:+.2f}), contrasting with subdued financial health ({f_score:.1f}/100)."
            ),
            resolution=(
                "Discount media optimism until quarterly filings confirm margin and cash-flow improvement."
            ),
        ))

    # 4. Technical Bullishness vs High Volatility/Risk
    if t_avail and r_avail and t_score >= 20.0 and (risk.risk_level == "High" or risk.max_drawdown <= -30.0):
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-TECH-RISK-HIGH",
            agents_involved=["Technical Analysis Agent", "Risk Analysis Agent"],
            severity="High",
            title="Bullish Technical Signal Amidst High Volatility Risk",
            description=(
                f"Technical setup is bullish ({technical.overall_signal}) under a {risk.risk_level} Risk regime "
                f"(Volatility: {risk.volatility_annualized:.1f}%, Max Drawdown: {risk.max_drawdown:.1f}%)."
            ),
            resolution=(
                "Scale position size down proportionally to elevated volatility and widen stop-loss buffers."
            ),
        ))

    # 5. Technical vs News Sentiment Divergence
    if t_avail and n_avail and t_score >= 25.0 and n_score <= -0.20:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-TECH-NEWS-DIV",
            agents_involved=["Technical Analysis Agent", "News & Sentiment Agent"],
            severity="Low",
            title="Technical Uptrend Diverging from Bearish Press",
            description=(
                f"Price indicators remain bullish ({t_score:+.0f}) even as recent news flow leans negative ({n_score:+.2f})."
            ),
            resolution=(
                "Watch for breakout failure or rising volume reversals if negative headlines escalate."
            ),
        ))
    elif t_avail and n_avail and t_score <= -25.0 and n_score >= 0.25:
        conflicts.append(ConflictingFinding(
            conflict_id="CONF-NEWS-TECH-DIV",
            agents_involved=["News & Sentiment Agent", "Technical Analysis Agent"],
            severity="Low",
            title="Positive Media Tone Despite Weak Technicals",
            description=(
                f"Positive press coverage ({n_score:+.2f}) has not yet translated into positive price momentum ({t_score:+.0f})."
            ),
            resolution=(
                "Wait for price to cross above its 20-day SMA before acting on positive news catalysts."
            ),
        ))

    # 6. 1-Week Forecast vs Risk/Technical Consistency
    if weekly_prediction is not None and r_avail:
        if weekly_prediction.expected_change_pct >= 1.5 and risk.risk_level == "High":
            conflicts.append(ConflictingFinding(
                conflict_id="CONF-FORECAST-RISK",
                agents_involved=["1-Week Forecast Model", "Risk Analysis Agent"],
                severity="Moderate",
                title="Upside 1-Week Forecast Within High-Volatility Band",
                description=(
                    f"1-week forecast projects {weekly_prediction.expected_change_pct:+.2f}% upside, "
                    f"but 80% volatility range spans ${weekly_prediction.expected_range_low:.2f}–${weekly_prediction.expected_range_high:.2f}."
                ),
                resolution=(
                    "Use options/hedging or partial sizing given wide short-term statistical dispersion."
                ),
            ))

    return conflicts


def validate_agent_outputs_and_conflicts(
    symbol: str,
    fundamental: FundamentalAnalysisResponse,
    technical: TechnicalAnalysisResponse,
    news_sentiment: NewsSentimentResponse,
    risk: RiskAnalysisResponse,
    weekly_prediction: Optional[WeeklyPredictionSummary] = None,
) -> AgentOutputValidationReport:
    """
    Runs full validation checks across all 4 agent outputs plus cross-agent conflict detection.
    """
    checks = [
        _validate_fundamental(fundamental),
        _validate_technical(technical),
        _validate_news_sentiment(news_sentiment),
        _validate_risk(risk),
    ]

    overall_valid = all(c.is_valid for c in checks)
    avg_completeness = sum(c.completeness_score for c in checks) / float(len(checks))
    conflicts = detect_conflicting_findings(
        fundamental=fundamental,
        technical=technical,
        news=news_sentiment,
        risk=risk,
        weekly_prediction=weekly_prediction,
    )

    high_conflicts = sum(1 for c in conflicts if c.severity == "High")
    mod_conflicts = sum(1 for c in conflicts if c.severity == "Moderate")

    validation_score = round(
        max(0.0, min(100.0, avg_completeness - (0.0 if overall_valid else 20.0))),
        1,
    )

    if len(conflicts) == 0:
        conflict_note = "Zero cross-agent contradictions detected; all analytical dimensions are aligned."
    else:
        conflict_note = (
            f"Identified {len(conflicts)} cross-agent conflicting finding(s) "
            f"({high_conflicts} High, {mod_conflicts} Moderate, {len(conflicts) - high_conflicts - mod_conflicts} Low)."
        )

    status_word = "PASSED" if overall_valid else "PASSED WITH WARNINGS"
    summary = (
        f"Validation {status_word} for {symbol} (Integrity & Completeness Score: {validation_score}/100). "
        f"{conflict_note}"
    )

    return AgentOutputValidationReport(
        symbol=symbol,
        overall_valid=overall_valid,
        validation_score=validation_score,
        checks=checks,
        conflicting_findings=conflicts,
        conflict_count=len(conflicts),
        summary=summary,
    )
