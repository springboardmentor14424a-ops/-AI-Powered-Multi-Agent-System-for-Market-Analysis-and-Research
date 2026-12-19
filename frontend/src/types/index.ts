export type Market = "NSE" | "BSE" | "NASDAQ" | "NYSE" | "US";

export interface User {
  id: number;
  email: string;
  full_name: string;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  csrf_token: string | null;
}

export interface UserPreferences {
  market: Market;
  analysis_period: string;
}

export interface StockSearchResult {
  ticker: string;
  company_name: string;
  market: Market;
  provider_symbol?: string;
  source?: string;
  sector?: string;
  industry?: string;
}

export interface SearchHistoryEntry extends StockSearchResult {
  searched_at: string;
}

export interface PricePoint {
  date: string;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number;
  volume: number | null;
  flag?: string | null;
}

export interface Provenance {
  source: string;
  retrieved_at: string | null;
  from_cache: boolean;
  symbol?: string;
  rows?: number;
  first_date?: string | null;
  last_date?: string | null;
}

export interface QualityCheck {
  id: string;
  label: string;
  passed: boolean;
  severity: "error" | "warning";
  count: number;
  detail: string;
  examples: string[];
}

export interface QualityReport {
  status: "ok" | "warnings" | "errors";
  rows: number;
  first_date: string | null;
  last_date: string | null;
  checks: QualityCheck[];
}

export interface PriceHistoryResponse {
  ticker: string;
  market: Market;
  company_name?: string | null;
  period: string;
  rows: PricePoint[];
  provenance: Provenance;
  quality: QualityReport;
}

export interface CompanyProfile {
  ticker: string;
  market: Market;
  symbol: string;
  company_name: string;
  sector: string | null;
  industry: string | null;
  country: string | null;
  city: string | null;
  website: string | null;
  employees: number | null;
  currency: string | null;
  exchange: string | null;
  market_cap: number | null;
  summary: string | null;
  provenance: Provenance;
  notes: string[];
}

export interface StatementSheet {
  periods: string[];
  rows: Array<{
    item: string;
    values: Array<number | null>;
  }>;
}

export interface FinancialsResponse {
  market: Market;
  ticker: string;
  statements: {
    income_statement?: StatementSheet;
    balance_sheet?: StatementSheet;
    cash_flow?: StatementSheet;
  };
  provenance: Provenance;
  notes: string[];
}

export interface KeyRatio {
  name: string;
  category: string;
  value: number | null;
  formatted: string;
  formula: string;
  description: string;
}

export interface HistoricalTrend {
  metric: string;
  category: string;
  periods: string[];
  values: Array<number | null>;
  trend: "improving" | "declining" | "stable" | "insufficient_data";
  change_yoy: number | null;
  formula: string;
}

export interface PeerComparisonRow {
  metric: string;
  label: string;
  company_value: number | null;
  peer_median: number | null;
  difference: number | null;
  status: "favorable" | "unfavorable" | "in_line";
  explanation: string;
}

export interface PeerGroupItem {
  market: string;
  ticker: string;
  name: string;
  trailing_pe: number | null;
  price_to_book: number | null;
  net_margin: number | null;
  roe: number | null;
  debt_to_equity: number | null;
  revenue_growth: number | null;
}

export interface PeerComparison {
  peer_group: PeerGroupItem[];
  medians: Record<string, number>;
  comparisons: PeerComparisonRow[];
  missing_peers: Array<{ market?: string; ticker: string; name: string; reason?: string }>;
}

export interface FundamentalDataQualityIssue {
  type: string;
  severity: "warning" | "error" | "info";
  message: string;
}

export interface FundamentalAnalysis {
  market: Market;
  ticker: string;
  company_name: string;
  as_of: string | null;
  score: number;
  stance: "Bullish" | "Neutral" | "Bearish" | string;
  ratios: KeyRatio[];
  historical_trends: HistoricalTrend[];
  peer_comparison: PeerComparison;
  data_quality: FundamentalDataQualityIssue[];
  summary_points: string[];
  sources: string[];
  notes: string[];
  headline_metrics: Record<string, any>;
  provenance?: { source: string; as_of?: string | null; symbol?: string };
}

export interface WatchlistItem {
  id: number;
  ticker: string;
  market: Market;
  company_name: string;
  created_at: string;
}

export interface DataRetrievalLogItem {
  id: number;
  market: string;
  ticker: string;
  dataset: string;
  source: string;
  retrieved_at: string | null;
  from_cache: boolean;
  rows: number | null;
  quality_status: string | null;
  logged_at: string | null;
}

export type TaskStatus = "pending" | "processing" | "completed" | "failed";

export interface SupervisorUnderstoodRequest {
  company_name: string;
  ticker: string;
  market: string;
  analysis_period: string;
  days: number;
  user_query: string;
  intent: string;
  focus_agents: string[];
  key_questions: string[];
}

export interface SupervisorRetryEvent {
  step_id: string;
  agent: string;
  attempt: number;
  max_retries: number;
  reason: string;
  outcome: "retrying" | "recovered" | "exhausted";
  timestamp: string;
}

export interface SupervisorIncompleteOutput {
  step_id: string;
  agent: string;
  status: "failed_retrieval" | "incomplete_output";
  reason: string;
  missing_fields: string[];
  handled_by: string;
}

export interface SupervisorConflictFinding {
  severity: string;
  agents: string[];
  title: string;
  detail: string;
}

export interface SupervisorPlanStep {
  step_id: string;
  title: string;
  assigned_agent: string;
  objective: string;
  required?: boolean;
  attempts?: number;
  max_attempts?: number;
  status: "pending" | "in_progress" | "retrying" | "completed" | "skipped" | "failed";
  started_at?: string | null;
  completed_at?: string | null;
  output_summary?: string | null;
}

export interface SupervisorAgentOutput {
  agent: string;
  status: "completed" | "unavailable";
  attempts?: number;
  score: number | null;
  label: string;
  summary_points: string[];
  warnings: string[];
  sources: string[];
  incomplete_fields?: string[];
  validated: boolean;
  validation_issues: string[];
}

export interface SupervisorValidationCheck {
  id: string;
  label: string;
  passed: boolean;
  detail: string;
}

export interface SupervisorValidationReport {
  passed: boolean;
  overall_status: "valid" | "partial_valid" | "failed";
  overall_score: number | null;
  confidence: string;
  verdict: string;
  final_report_triggered?: boolean;
  trigger_reason?: string;
  checks: SupervisorValidationCheck[];
  validated_at: string;
}

export interface SupervisorOrchestration {
  graph_engine: string;
  current_step: string;
  progress_pct: number;
  max_retries?: number;
  demo_mode?: string;
  understood_request?: SupervisorUnderstoodRequest | null;
  plan: SupervisorPlanStep[];
  agent_outputs: Record<string, SupervisorAgentOutput>;
  retry_log?: SupervisorRetryEvent[];
  incomplete_outputs?: SupervisorIncompleteOutput[];
  conflicts?: SupervisorConflictFinding[];
  validation?: SupervisorValidationReport | null;
  error?: string | null;
}

export interface ResearchTask {
  id: number;
  ticker: string;
  market: Market;
  company_name: string;
  analysis_period: string;
  research_goal?: string | null;
  status: TaskStatus;
  error?: string | null;
  report?: string | null;
  orchestration?: SupervisorOrchestration | null;
  created_at: string;
  completed_at?: string | null;
}

export interface ResearchChartResponse {
  symbol: string;
  source: string;
  retrieved_at: string | null;
  period: string;
  rows: TechnicalChartPoint[];
  ml_probabilities?: MLProbabilities | null;
  ml_trajectory?: MLTrajectory | null;
  summary: {
    start_date: string;
    end_date: string;
    first_close: number | null;
    last_close: number | null;
    period_return: number | null;
    high: number | null;
    low: number | null;
  };
}

export type ActiveNavTab = "research" | "watchlist" | "history" | "agents" | "settings";

export type AgentWorkspaceTab = "overview" | "technical" | "fundamentals" | "risk" | "sentiment" | "data";

export type TechnicalIndicator =
  | "SMA 20"
  | "SMA 50"
  | "SMA 200"
  | "EMA 12"
  | "EMA 26"
  | "EMA 50"
  | "ML Trajectory"
  | "RSI (14)"
  | "MACD"
  | "Volatility (20D)";

export interface MLProbabilities {
  downward: number;
  mixed: number;
  upward: number;
  horizon_days: number;
  training_samples: number;
  model: string;
}

export interface MLTrajectoryPoint {
  step: number;
  date: string;
  predicted_close: number;
  upper_band: number;
  lower_band: number;
}

export interface MLTrajectory {
  horizon_days: number;
  training_samples: number;
  model: string;
  last_actual_date: string;
  last_actual_close: number;
  projected_end_close: number;
  projected_return: number;
  points: MLTrajectoryPoint[];
  disclaimer: string;
}

export interface TechnicalCondition {
  id: string;
  name: string;
  indicator: string;
  status: "bullish" | "bearish" | "neutral" | "info";
  signal: string;
  summary: string;
  value_text?: string | null;
}

export interface TechnicalIndicatorSnapshot {
  last_close: number | null;
  sma20: number | null;
  sma50: number | null;
  sma200: number | null;
  ema12: number | null;
  ema26: number | null;
  ema50: number | null;
  rsi14: number | null;
  macd: number | null;
  macd_signal: number | null;
  macd_hist: number | null;
  atr14?: number | null;
}

export interface TechnicalTrendMetrics {
  start_date: string;
  end_date: string;
  first_close: number | null;
  last_close: number | null;
  period_return: number | null;
  period_high: number | null;
  period_low: number | null;
  high_52w: number | null;
  low_52w: number | null;
  range_position: number | null;
  annualised_trend_slope: number | null;
  positive_days_share: number | null;
  trading_sessions: number;
}

export interface TechnicalVolatilitySummary {
  period_annual_volatility: number | null;
  rolling_20d_volatility: number | null;
  rolling_60d_volatility: number | null;
  regime: string;
  description: string;
}

export interface TechnicalAnalysis {
  market: string;
  ticker: string;
  symbol: string;
  period: string;
  as_of: string;
  trend_signal: "Upward trend" | "Downward trend" | "Mixed signals" | string;
  score: number;
  stance: "Bullish" | "Bearish" | "Neutral" | string;
  explanation: string;
  disclaimer: string;
  indicators: TechnicalIndicatorSnapshot;
  trend_metrics: TechnicalTrendMetrics;
  volatility: TechnicalVolatilitySummary;
  ml_probabilities?: MLProbabilities;
  ml_trajectory?: MLTrajectory;
  conditions: TechnicalCondition[];
  summary_points: string[];
  warnings: string[];
}

export interface TechnicalChartPoint extends PricePoint {
  sma20?: number | null;
  sma50?: number | null;
  sma200?: number | null;
  ema12?: number | null;
  ema26?: number | null;
  ema50?: number | null;
  rsi?: number | null;
  macd?: number | null;
  macd_signal?: number | null;
  macd_hist?: number | null;
  volatility20?: number | null;
}

export interface TechnicalAnalysisResponse {
  market: Market;
  ticker: string;
  company_name: string;
  period: string;
  analysis: TechnicalAnalysis;
  rows: TechnicalChartPoint[];
  provenance: Provenance;
  quality: QualityReport;
}

export interface NewsArticleItem {
  title: string;
  date: string;
  publisher: string;
  url: string;
  sentiment: "positive" | "negative" | "neutral";
  score: number;
  category: "earnings" | "acquisition" | "regulatory" | "leadership_ops" | "market_commentary" | string;
  category_label: string;
  is_official: boolean;
  uncertain: boolean;
  summary: string;
}

export interface CorporateEventItem {
  category: string;
  category_label: string;
  title: string;
  date: string;
  publisher: string;
  url: string;
  is_official: boolean;
  sentiment: "positive" | "negative" | "neutral";
  score: number;
  summary: string;
  investor_impact: string;
}

export interface NewsConflictItem {
  type: string;
  severity: "warning" | "info" | "error";
  title: string;
  detail: string;
  examples: string[];
}

export interface NewsSentimentAnalysis {
  market: string;
  ticker: string;
  company_name: string;
  period: string;
  date_range: { start: string; end: string };
  score: number;
  label: "Positive" | "Negative" | "Mixed" | string;
  scoring_method: string;
  counts: { total: number; positive: number; neutral: number; negative: number };
  event_counts: {
    earnings: number;
    acquisition: number;
    regulatory: number;
    leadership_ops: number;
    official_announcements: number;
  };
  articles: NewsArticleItem[];
  corporate_events: CorporateEventItem[];
  conflicts_and_uncertainties: NewsConflictItem[];
  summary_points: string[];
  sources: string[];
  warnings: string[];
  disclaimer: string;
}

export interface NewsSentimentResponse {
  market: Market;
  ticker: string;
  company_name: string;
  period: string;
  analysis: NewsSentimentAnalysis;
  provenance: { source: string; symbol: string; date_range: { start: string; end: string } };
  notes: string[];
}

export interface RiskMetrics {
  annual_volatility?: number;
  rolling_20d_volatility?: number;
  rolling_60d_volatility?: number;
  downside_deviation?: number;
  sharpe_ratio?: number;
  sortino_ratio?: number;
  max_drawdown?: number;
  peak_price?: number;
  trough_price?: number;
  drawdown_peak_date?: string;
  drawdown_trough_date?: string;
  current_drawdown?: number;
  var95_1d?: number;
  cvar95_1d?: number;
  worst_session?: { date: string; return: number };
  best_session?: { date: string; return: number };
  sector?: string | null;
  industry?: string | null;
  level?: string;
  last_close?: number;
  beta?: number;
  benchmark_symbol?: string;
  vol_index?: number;
  vol_index_name?: string;
  vol_index_as_of?: string;
  vol_index_percentile?: number;
}

export interface VolatilitySeriesPoint {
  date: string;
  vol20: number | null;
  vol60: number | null;
}

export interface DrawdownSeriesPoint {
  date: string;
  drawdown: number;
  close: number;
}

export interface DrawdownEpisode {
  peak_date: string;
  trough_date: string;
  recovery_date: string;
  drawdown: number;
}

export interface FinancialSectorRiskItem {
  category: string;
  severity: "high" | "moderate" | "low" | string;
  title: string;
  detail: string;
}

export interface CrossAgentConflictItem {
  severity: "high" | "moderate" | "info" | string;
  agents: string[];
  title: string;
  detail: string;
}

export interface MissingOutdatedItem {
  severity: "warning" | "error" | "info" | string;
  area: string;
  title: string;
  detail: string;
}

export interface RiskScenarioCase {
  name: string;
  probability_label: string;
  horizon_days: number;
  expected_return_low: number;
  expected_return_high: number;
  target_price_low: number | null;
  target_price_high: number | null;
  summary: string;
  drivers: string[];
}

export interface RiskReliability {
  grade: "High" | "Moderate" | "Low" | string;
  score: number;
  summary: string;
}

export interface RiskAnalysis {
  score: number | null;
  label: string;
  available: boolean;
  summary_points: string[];
  sources: string[];
  warnings: string[];
  metrics: RiskMetrics;
  financial_sector_risks: FinancialSectorRiskItem[];
  cross_agent_conflicts: CrossAgentConflictItem[];
  data_gaps: MissingOutdatedItem[];
  scenarios: RiskScenarioCase[];
  reliability?: RiskReliability;
  limitations: string[];
  volatility_series?: VolatilitySeriesPoint[];
  drawdown_series?: DrawdownSeriesPoint[];
  drawdown_episodes?: DrawdownEpisode[];
  disclaimer: string;
}

export interface RiskAnalysisResponse {
  market: Market;
  ticker: string;
  company_name: string;
  period: string;
  analysis: RiskAnalysis;
  provenance: Provenance;
  notes: string[];
}
