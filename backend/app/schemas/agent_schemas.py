from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from pydantic import BaseModel, Field, field_validator
import re


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_symbol(v: str) -> str:
    cleaned = v.strip().upper()
    if not cleaned:
        raise ValueError("Stock symbol cannot be empty.")
    if not re.match(r"^[A-Z0-9\.\-\^]+$", cleaned):
        raise ValueError(f"Invalid stock symbol format: '{cleaned}'.")
    return cleaned


class AgentSymbolQuery(BaseModel):
    symbol: str = Field(..., description="Stock ticker symbol (e.g., AAPL, MSFT, TSLA)")

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        return _normalize_symbol(v)


# =====================================================================
# 1. Fundamental Analysis Schemas
# =====================================================================

class FundamentalRatios(BaseModel):
    pe_ratio: Optional[float] = None
    eps: Optional[float] = None
    roe: Optional[float] = None
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    net_profit_margin: Optional[float] = None
    roa: Optional[float] = None


class FundamentalAnalysisResponse(BaseModel):
    symbol: str
    company_name: Optional[str] = None
    current_price: Optional[float] = None
    revenue: Optional[float] = None
    net_income: Optional[float] = None
    eps: Optional[float] = None
    total_debt: Optional[float] = None
    ratios: FundamentalRatios
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    financial_health_score: float = Field(..., ge=0, le=100)
    financial_health_summary: str
    ai_generated_report: str
    availability_status: str = "Available"  # "Available" | "Unavailable"
    unavailable_reason: Optional[str] = None
    timestamp: str = Field(default_factory=_utcnow_iso)


# =====================================================================
# 2. Technical Analysis Schemas
# =====================================================================

class TechnicalIndicatorsSummary(BaseModel):
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    ema_12: Optional[float] = None
    ema_26: Optional[float] = None
    ema_50: Optional[float] = None
    rsi_14: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None


class TechnicalAnalysisResponse(BaseModel):
    symbol: str
    current_price: float
    indicators: TechnicalIndicatorsSummary
    bullish_signals: List[str] = Field(default_factory=list)
    bearish_signals: List[str] = Field(default_factory=list)
    neutral_signals: List[str] = Field(default_factory=list)
    overall_signal: str  # "Strong Buy", "Buy", "Neutral", "Sell", "Strong Sell" | "Unavailable"
    signal_score: float = Field(..., ge=-100, le=100)  # -100 (Extremely Bearish) to +100 (Extremely Bullish)
    summary: str
    chart_json: Optional[Dict[str, Any]] = None
    availability_status: str = "Available"  # "Available" | "Unavailable"
    unavailable_reason: Optional[str] = None
    timestamp: str = Field(default_factory=_utcnow_iso)


# =====================================================================
# 3. News & Sentiment Schemas
# =====================================================================

class NewsArticle(BaseModel):
    headline: str
    description: Optional[str] = None
    source: str
    published_at: str
    url: str
    sentiment: str  # "Positive", "Negative", "Neutral"
    sentiment_score: float  # -1.0 to 1.0
    summary: Optional[str] = None


class NewsSentimentResponse(BaseModel):
    symbol: str
    articles: List[NewsArticle] = Field(default_factory=list)
    overall_sentiment: str  # "Positive", "Negative", "Neutral"
    overall_score: float  # -1.0 to 1.0
    positive_count: int = 0
    negative_count: int = 0
    neutral_count: int = 0
    executive_summary: str
    availability_status: str = "Available"  # "Available" | "Unavailable"
    unavailable_reason: Optional[str] = None
    timestamp: str = Field(default_factory=_utcnow_iso)


# =====================================================================
# 4. Risk Analysis Schemas
# =====================================================================

class RiskAnalysisResponse(BaseModel):
    symbol: str
    volatility_annualized: float = Field(..., description="Annualized volatility in percentage (e.g. 25.4%)")
    beta: Optional[float] = Field(None, description="Beta relative to S&P 500 (SPY)")
    max_drawdown: float = Field(..., description="Maximum peak-to-trough drop in percentage (e.g. -18.2%)")
    standard_deviation_daily: float = Field(..., description="Daily return standard deviation in percentage")
    standard_deviation_annualized: float = Field(..., description="Annualized standard deviation in percentage")
    risk_score: float = Field(..., ge=0, le=100, description="Composite risk score from 0 (very safe) to 100 (extreme risk)")
    risk_level: str  # "Low", "Moderate", "High"
    market_risks: List[str] = Field(default_factory=list)
    summary: str
    availability_status: str = "Available"  # "Available" | "Unavailable"
    unavailable_reason: Optional[str] = None
    timestamp: str = Field(default_factory=_utcnow_iso)


# =====================================================================
# 5. Agent Output Validation & Conflict Detection Schemas
# =====================================================================

class AgentValidationCheck(BaseModel):
    agent_name: str
    is_valid: bool
    completeness_score: float = Field(..., ge=0, le=100)
    validated_metrics_count: int = 0
    warnings: List[str] = Field(default_factory=list)


class ConflictingFinding(BaseModel):
    conflict_id: str
    agents_involved: List[str] = Field(default_factory=list)
    severity: str  # "High" | "Moderate" | "Low"
    title: str
    description: str
    resolution: str


class AgentOutputValidationReport(BaseModel):
    symbol: str
    overall_valid: bool
    validation_score: float = Field(..., ge=0, le=100)
    checks: List[AgentValidationCheck] = Field(default_factory=list)
    conflicting_findings: List[ConflictingFinding] = Field(default_factory=list)
    conflict_count: int = 0
    summary: str
    timestamp: str = Field(default_factory=_utcnow_iso)


# =====================================================================
# 6. Report Generation Agent Schemas
# =====================================================================

class InvestmentReportSection(BaseModel):
    section_key: str = ""
    title: str
    content: str
    factual_data: List[str] = Field(default_factory=list)
    calculated_metrics: List[str] = Field(default_factory=list)
    ai_interpretations: List[str] = Field(default_factory=list)
    availability_status: str = "Available"


class ReportSourceLink(BaseModel):
    title: str
    source: str
    url: str
    published_at: Optional[str] = None
    retrieved_at: Optional[str] = None
    category: str = "Market News"  # "Financial Data" | "Market Benchmark" | "Market News"


class ResearchHistoryItem(BaseModel):
    id: int
    symbol: str
    company_name: Optional[str] = None
    composite_verdict: str
    composite_score: float
    risk_adjusted_conviction: float
    risk_level: str
    current_price: Optional[float] = None
    target_price_1w: Optional[float] = None
    validation_score: float
    conflict_count: int
    executive_summary: str
    created_at: str


class ReportGenerationResponse(BaseModel):
    symbol: str
    company_name: str
    report_title: str
    generated_at: str = Field(default_factory=_utcnow_iso)
    rating: str
    composite_score: float = Field(..., ge=0, le=100)
    risk_adjusted_conviction: float = Field(..., ge=0, le=100)
    risk_level: str
    current_price: Optional[float] = None
    target_price_1w: Optional[float] = None
    expected_change_1w_pct: Optional[float] = None
    company_overview: Dict[str, Any] = Field(default_factory=dict)
    agent_timestamps: Dict[str, str] = Field(default_factory=dict)
    epistemic_legend: Dict[str, str] = Field(
        default_factory=lambda: {
            "factual_data": "Verified raw inputs retrieved from market data feeds, financial statements, and news publishers.",
            "calculated_metrics": "Deterministic mathematical indicators, ratios, volatility statistics, and weighted composite scores.",
            "ai_interpretations": "AI-synthesized analytical narratives, qualitative strengths/weaknesses, conflict resolutions, and outlook.",
        }
    )
    executive_summary: str
    sections: List[InvestmentReportSection] = Field(default_factory=list)
    key_highlights: List[str] = Field(default_factory=list)
    key_risks: List[str] = Field(default_factory=list)
    source_links: List[ReportSourceLink] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)
    validation_report: AgentOutputValidationReport
    markdown_report: str
    html_report: str
    disclaimer: str = (
        "Disclaimer: This report is generated autonomously for informational and educational research purposes "
        "using historical and live market data. It does not constitute personalized financial or investment advice."
    )
    timestamp: str = Field(default_factory=_utcnow_iso)


class ReportExportRequest(BaseModel):
    report: ReportGenerationResponse
    format: str = Field("pdf", pattern="^(md|html|pdf)$")


# =====================================================================
# 7. Combined Multi-Agent & LangGraph Supervisor Synthesis Schema
# =====================================================================

class SupervisorTraceStep(BaseModel):
    step: int
    node: str
    role: str
    decision: str
    latency_ms: Optional[float] = None
    timestamp: str = Field(default_factory=_utcnow_iso)


class ParsedResearchRequest(BaseModel):
    raw_query: str
    resolved_symbol: str
    research_scope: str = "comprehensive"  # "comprehensive" | "focused"
    focus_areas: List[str] = Field(default_factory=list)
    intent_summary: str


class ResearchPlanStep(BaseModel):
    step_order: int
    task_id: str
    assigned_agent: str
    objective: str
    required: bool = True
    status: str = "pending"  # "pending" | "in_progress" | "retrying" | "completed" | "unavailable"
    attempts: int = 0
    max_retries: int = 2
    latency_ms: Optional[float] = None
    error_message: Optional[str] = None


class ResearchRequestInput(BaseModel):
    query: str = Field(..., min_length=1, description="Natural language research request or stock symbol")
    symbol: Optional[str] = Field(None, description="Optional explicit stock ticker symbol override")
    max_retries: int = Field(default=2, ge=0, le=5, description="Maximum retry attempts per failed agent step")


class ResearchPerformanceMetrics(BaseModel):
    total_latency_ms: float
    total_latency_sec: float
    node_latencies_ms: Dict[str, float] = Field(default_factory=dict)
    llm_calls: int = 0
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    execution_mode: str = "Hybrid Quantitative + Local ML (Deterministic Fallback)"


class SystemEvaluationCheck(BaseModel):
    metric: str
    passed: bool
    score_pct: float
    details: str


class SystemEvaluationReport(BaseModel):
    symbol: str
    calculation_accuracy_pct: float
    citation_quality_pct: float
    api_reliability_pct: float
    response_time_sec: float
    estimated_cost_usd: float
    node_latencies_ms: Dict[str, float] = Field(default_factory=dict)
    checks: List[SystemEvaluationCheck] = Field(default_factory=list)
    timestamp: str = Field(default_factory=_utcnow_iso)


class WeeklyForecastPoint(BaseModel):
    date: str
    type: str  # "historical" | "forecast"
    actual_price: Optional[float] = None
    predicted_price: Optional[float] = None
    upper_band: Optional[float] = None
    lower_band: Optional[float] = None


class WeeklyPredictionSummary(BaseModel):
    current_price: float
    predicted_price_1w: float
    expected_change_pct: float
    expected_range_low: float
    expected_range_high: float
    direction: str  # "Bullish" | "Neutral" | "Bearish"
    confidence_pct: float
    methodology: str
    forecast_series: List[WeeklyForecastPoint] = Field(default_factory=list)


class MultiAgentSummaryResponse(BaseModel):
    symbol: str
    fundamental: FundamentalAnalysisResponse
    technical: TechnicalAnalysisResponse
    news_sentiment: NewsSentimentResponse
    risk: RiskAnalysisResponse
    composite_verdict: str  # e.g., "Bullish Outperform", "Cautious Hold", etc.
    composite_score: float  # 0 to 100
    risk_adjusted_conviction: float = Field(default=50.0, ge=0, le=100)
    supervisor_engine: str = "LangGraph StateGraph Supervisor"
    parsed_request: Optional[ParsedResearchRequest] = None
    research_plan: List[ResearchPlanStep] = Field(default_factory=list)
    unavailable_agents: List[str] = Field(default_factory=list)
    execution_trace: List[SupervisorTraceStep] = Field(default_factory=list)
    detected_conflicts: List[str] = Field(default_factory=list)
    conflict_resolutions: List[str] = Field(default_factory=list)
    weekly_prediction: Optional[WeeklyPredictionSummary] = None
    validation_report: Optional[AgentOutputValidationReport] = None
    generated_report: Optional[ReportGenerationResponse] = None
    performance_metrics: Optional[ResearchPerformanceMetrics] = None
    history_id: Optional[int] = None
    investment_memo: str = ""
    executive_summary: str
    timestamp: str = Field(default_factory=_utcnow_iso)
