export type Market = "NSE" | "BSE" | "US";

export interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  csrf_token: string;
}

export interface UserPreferences {
  default_market: Market;
  analysis_period: string;
  risk_tolerance: "low" | "medium" | "high";
  dark_mode: boolean;
  enable_email_alerts: boolean;
}

export interface StockSearchResult {
  ticker: string;
  company_name: string;
  market: Market;
  sector?: string;
  industry?: string;
}

export interface PricePoint {
  date: string;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number;
  volume: number;
  flag?: string;
}

export interface Provenance {
  source: string;
  retrieved_at: string | null;
  from_cache: boolean;
}

export interface QualityCheck {
  id: string;
  label: string;
  passed: boolean;
  severity: "error" | "warning";
  detail: string;
  examples: string[];
}

export interface QualityReport {
  status: "ok" | "warnings" | "errors";
  rows: number;
  first_date: string;
  last_date: string;
  checks: QualityCheck[];
}

export interface PriceHistoryResponse {
  ticker: string;
  market: Market;
  period: string;
  rows: PricePoint[];
  provenance: Provenance;
  quality: QualityReport;
}

export interface CompanyProfile {
  ticker: string;
  market: Market;
  company_name: string;
  sector: string;
  industry: string;
  country: string;
  description: string;
  market_cap: number | null;
  pe_ratio: number | null;
  dividend_yield: number | null;
  fifty_two_week_high: number | null;
  fifty_two_week_low: number | null;
  current_price?: number | null;
  day_high?: number | null;
  day_low?: number | null;
  volume?: number | null;
  provenance: Provenance;
}

export interface FinancialStatementRow {
  period: string;
  revenue: number | null;
  cost_of_revenue: number | null;
  gross_profit: number | null;
  operating_income: number | null;
  net_income: number | null;
  total_assets: number | null;
  total_liabilities: number | null;
  total_equity: number | null;
  operating_cash_flow: number | null;
  capital_expenditure: number | null;
  free_cash_flow: number | null;
}

export interface FinancialsResponse {
  ticker: string;
  market: Market;
  frequency: "annual" | "quarterly";
  fiscal_currency: string;
  rows: FinancialStatementRow[];
  provenance: Provenance;
}

export interface KeyRatio {
  id: string;
  name: string;
  value: number | null;
  unit: string;
  category: "valuation" | "profitability" | "solvency" | "liquidity" | "per_share";
  formula: string;
  explanation: string;
  status: "healthy" | "warning" | "caution" | "neutral" | "not_available";
}

export interface TrendPeriodValue {
  period: string;
  value: number | null;
}

export interface HistoricalTrend {
  id: string;
  name: string;
  unit: string;
  trend_status: "improving" | "declining" | "stable" | "insufficient_data";
  values: TrendPeriodValue[];
  explanation: string;
}

export interface PeerMetricComparison {
  id: string;
  name: string;
  company_value: number | null;
  peer_median: number | null;
  unit: string;
  status: "superior" | "inferior" | "inline" | "unknown";
  explanation: string;
}

export interface PeerComparison {
  category: string;
  company_ticker: string;
  peer_tickers: string[];
  metrics: PeerMetricComparison[];
  missing_peers: Array<{ ticker: string; name: string }>;
}

export interface AccountingInconsistency {
  check_id: string;
  severity: "warning" | "error";
  title: string;
  explanation: string;
  affected_periods: string[];
}

export interface FundamentalAnalysis {
  ticker: string;
  market: Market;
  company_name: string;
  fiscal_currency: string;
  ratios: KeyRatio[];
  historical_trends: HistoricalTrend[];
  peer_comparison: PeerComparison | null;
  inconsistencies: AccountingInconsistency[];
  notes: string[];
  generated_at: string;
}

export interface WatchlistItem {
  id: number;
  ticker: string;
  market: Market;
  company_name: string;
  added_at: string;
  notes?: string;
  latest_price?: number | null;
  change_percent?: number | null;
}

export type AgentSignal = "STRONG_BUY" | "BUY" | "NEUTRAL" | "SELL" | "STRONG_SELL" | "HIGH_RISK" | "MODERATE_RISK" | "LOW_RISK";

export interface AgentResult {
  agent_name: string;
  title: string;
  signal: AgentSignal;
  confidence: number;
  summary: string;
  key_points: string[];
  metrics: Record<string, any>;
  created_at: string;
}

export type TaskStatus = "pending" | "processing" | "completed" | "failed" | "cancelled";

export interface ResearchTask {
  id: string;
  user_id: number;
  ticker: string;
  market: Market;
  company_name: string;
  analysis_period: string;
  status: TaskStatus;
  progress: number;
  status_message?: string;
  created_at: string;
  updated_at: string;
  completed_at?: string;
  error_message?: string;
  agents?: AgentResult[];
  consensus?: {
    recommendation: string;
    confidence: number;
    target_price_upside?: number;
    risk_rating: string;
  };
}

export type ActiveNavTab = "research" | "watchlist" | "agents" | "settings";

export type TechnicalIndicator = "SMA 20" | "SMA 50" | "SMA 200" | "EMA 12" | "EMA 26" | "EMA 50" | "RSI (14)" | "MACD";
