export type MarketCode = 'NSE' | 'BSE' | 'NASDAQ' | 'NYSE';
export type AnalysisPeriod = '1M' | '3M' | '6M' | '1Y' | '5Y';
export type DataSourceMode = 'live' | 'demo' | 'csv_import';
export type ClaimType = 'source_fact' | 'calculated_metric' | 'ai_interpretation';
export type TaskStatus = 'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'cancelled';
export type AgentName = 'fundamental' | 'technical' | 'news' | 'risk';
export type AgentStatus = 'pending' | 'running' | 'completed' | 'unavailable' | 'failed';
export type ThemeMode = 'light' | 'dark';

export interface UserProfile {
  uid: string;
  fullName: string;
  email: string;
  preferredMarket: MarketCode;
  defaultPeriod: AnalysisPeriod;
  theme: ThemeMode;
  createdAt?: unknown;
  updatedAt?: unknown;
}

export interface Instrument {
  ticker: string;
  companyName: string;
  exchange: MarketCode;
  providerSymbol: string;
  currency: string;
  sector?: string;
  industry?: string;
  description?: string;
  provider: string;
}

export interface WatchlistItem {
  id: string;
  userId: string;
  ticker: string;
  companyName: string;
  exchange: MarketCode;
  providerSymbol: string;
  currency: string;
  createdAt?: unknown;
}

export interface OhlcvBar {
  date: string; // YYYY-MM-DD
  open: number;
  high: number;
  low: number;
  close: number;
  adjClose?: number;
  volume: number;
}

export interface OhlcvValidationSummary {
  isValid: boolean;
  totalRows: number;
  validRows: number;
  duplicateDatesRemoved: number;
  invalidRowsDropped: number;
  missingSessionsEstimated: number;
  warnings: string[];
  errors: string[];
  dateFrom: string;
  dateTo: string;
  priceBasis: 'adjusted' | 'unadjusted' | 'mixed';
  provenance: 'provider_fetched' | 'user_imported' | 'demo_sample' | 'cached';
  retrievedAt: string;
  provider: string;
  isStale: boolean;
}

export interface MarketHistoryResponse {
  symbol: string;
  period: AnalysisPeriod;
  bars: OhlcvBar[];
  validation: OhlcvValidationSummary;
  currency: string;
  exchangeTimezone: string;
}

export interface FinancialStatementCell {
  raw?: number | string | null;
  formatted?: string | null;
  currencyCode?: string | null;
  [key: string]: unknown;
}

export interface FinancialStatementRow {
  periodEnd: string | null;
  values: Record<string, FinancialStatementCell | null>;
}

export type FinancialStatementName =
  | 'incomeStatement'
  | 'balanceSheet'
  | 'cashFlow';

export interface FinancialStatementsResponse {
  provider: string;
  retrievedAt: string;
  providerSymbol: string;
  currency: string;
  period: 'annual' | 'quarterly';
  statements: Record<FinancialStatementName, FinancialStatementRow[]>;
  unavailableStatements: FinancialStatementName[];
  warnings: string[];
}

export interface CompanyFinancials {
  provider: string;
  retrievedAt: string;
  currency: string;
  reportingPeriod: string | null;
  asOfDate: string | null;
  currentPrice: number | null;
  marketCap: number | null;
  sharesOutstanding: number | null;
  revenue: number | null;
  revenuePrior: number | null;
  netIncome: number | null;
  netIncomePrior: number | null;
  eps: number | null;
  bookValuePerShare: number | null;
  shareholdersEquity: number | null;
  shareholdersEquityPrior: number | null;
  totalDebt: number | null;
  freeCashFlow: number | null;
  operatingMarginPct: number | null;
  netMarginPct: number | null;
  sector: string | null;
  industry: string | null;
  description: string | null;
  peers?: Array<{
    ticker: string;
    companyName: string;
    peRatio: number | null;
    pbRatio: number | null;
    roePct: number | null;
  }>;
  dataGaps: string[];
}

export interface CalculatedMetric {
  name: string;
  value: number | null;
  formatted: string;
  unit: string;
  formulaVersion: string;
  formula: string;
  status: 'computed' | 'unavailable' | 'not_meaningful';
  reason?: string;
  asOfDate?: string | null;
  inputs?: Record<string, string | number | null>;
}

export interface AgentFinding {
  id: string;
  claimType: ClaimType;
  statement: string;
  evidenceRef: string;
  sourceUrl?: string;
  timestamp?: string | null;
  confidence?: 'high' | 'medium' | 'low';
}

export interface NewsArticleItem {
  id: string;
  headline: string;
  publisher: string;
  url: string;
  publishedAt: string | null;
  retrievedAt: string;
  ticker: string;
  summary: string;
  sentiment: 'positive' | 'negative' | 'neutral' | 'uncertain';
  rationale: string;
  relevance: 'high' | 'medium' | 'low';
  contentHash: string;
  isDuplicate?: boolean;
}

export interface TechnicalChartPoint {
  date: string;
  close: number;
  volume: number;
  sma20: number | null;
  sma50: number | null;
  ema12: number | null;
  ema26: number | null;
  rsi14: number | null;
  macd: number | null;
  macdSignal: number | null;
  macdHist: number | null;
  drawdownPct: number | null;
}

export interface MlBaselineResult {
  status: 'executed' | 'unavailable';
  reason?: string;
  modelName: string;
  targetDefinition: string;
  trainSamples: number;
  testSamples: number;
  accuracy: number | null;
  baselineUpRate: number | null;
  precision: number | null;
  recall: number | null;
  featureNames: string[];
  limitations: string[];
  nonPredictiveNotice: string;
}

export interface AgentStructuredOutput {
  agentName: AgentName;
  status: AgentStatus;
  summary: string;
  trendBias?: 'bullish' | 'bearish' | 'mixed' | 'neutral' | 'unavailable';
  metrics: CalculatedMetric[];
  findings: AgentFinding[];
  positiveFactors: string[];
  negativeFactors: string[];
  dataGaps: string[];
  warnings: string[];
  limitations: string[];
  errorMessage?: string;
  retryCount: number;
  durationMs: number;
  chartSeries?: TechnicalChartPoint[];
  newsItems?: NewsArticleItem[];
  mlBaseline?: MlBaselineResult;
}

export interface CrossAgentConflict {
  id: string;
  title: string;
  agentsInvolved: AgentName[];
  severity: 'high' | 'medium' | 'low';
  description: string;
  evidenceA: string;
  evidenceB: string;
}

export interface SourceDocumentRef {
  sourceId?: string;
  title: string;
  provider: string;
  url?: string;
  publishedAt?: string | null;
  retrievedAt: string;
  sourceType: 'market_data' | 'financials' | 'news_rss' | 'user_csv' | 'demo_sample';
  contentHash?: string;
}

export interface ConsolidatedReport {
  version: number;
  status: 'final' | 'partial';
  title: string;
  generatedAt: string;
  taskId: string;
  instrument: Instrument;
  period: AnalysisPeriod;
  dataSourceMode: DataSourceMode;
  validationSummary: OhlcvValidationSummary;
  executiveSummary: string;
  companyOverview: {
    summary: string;
    sector: string | null;
    industry: string | null;
    marketCapFormatted: string;
    currency: string;
    provenanceNote: string;
  };
  historicalPriceSummary: {
    latestClose: number | null;
    periodReturnPct: number | null;
    periodHigh: number | null;
    periodLow: number | null;
    avgDailyVolume: number | null;
    observations: number;
    dateFrom: string;
    dateTo: string;
  };
  fundamentalSection: AgentStructuredOutput;
  technicalSection: AgentStructuredOutput;
  newsSection: AgentStructuredOutput;
  riskSection: AgentStructuredOutput;
  conflicts: CrossAgentConflict[];
  missingInformation: string[];
  scenarios: {
    bull: string;
    base: string;
    bear: string;
  };
  uncertaintyAndLimitations: string[];
  sources: SourceDocumentRef[];
  methodologyNotes: string[];
  disclaimer: string;
  priceSeries: TechnicalChartPoint[];
}

export interface ResearchTaskRecord {
  id: string;
  userId: string;
  ticker: string;
  companyName: string;
  exchange: MarketCode;
  providerSymbol: string;
  currency: string;
  period: AnalysisPeriod;
  dataSourceMode: DataSourceMode;
  status: TaskStatus;
  idempotencyKey: string;
  agentStatuses: Record<AgentName | 'report', AgentStatus>;
  errorSummary: string;
  durationMs: number;
  createdAt?: unknown;
  updatedAt?: unknown;
  completedAt?: unknown;
}

export interface ImportedDatasetRecord {
  id: string;
  userId: string;
  fileName: string;
  ticker: string;
  companyName: string;
  exchange: MarketCode;
  currency: string;
  rowCount: number;
  dateFrom: string;
  dateTo: string;
  validationSummary: OhlcvValidationSummary;
  rows: OhlcvBar[];
  createdAt?: unknown;
}
