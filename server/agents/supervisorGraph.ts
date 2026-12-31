import { ThinkingLevel, Type } from '@google/genai';
import type {
  AgentName,
  AgentStatus,
  AgentStructuredOutput,
  AnalysisPeriod,
  CompanyFinancials,
  ConsolidatedReport,
  CrossAgentConflict,
  DataSourceMode,
  Instrument,
  NewsArticleItem,
  OhlcvBar,
  OhlcvValidationSummary,
  SourceDocumentRef,
  TaskStatus,
} from '../../src/types/stockpilot.ts';
import { validateAndNormalizeOhlcv } from '../analytics/ohlcvValidator.ts';
import {
  fetchCompanyFinancials,
  fetchMarketHistory,
} from '../providers/marketDataAdapter.ts';
import { fetchPermittedNews } from '../providers/newsAdapter.ts';
import { generateStructuredJson, isGeminiConfigured } from './geminiClient.ts';
import {
  runFundamentalAgent,
  runNewsAgent,
  runRiskAgent,
  runTechnicalAgent,
} from './specialistAgents.ts';

export interface ResearchGraphState {
  taskId: string;
  userId: string;
  instrument: Instrument;
  period: AnalysisPeriod;
  dataSourceMode: DataSourceMode;
  customBars?: OhlcvBar[];
  forceRefresh?: boolean;
  status: TaskStatus;
  agentStatuses: Record<AgentName | 'report', AgentStatus>;
  bars: OhlcvBar[];
  validation?: OhlcvValidationSummary;
  financials?: CompanyFinancials;
  newsItems: NewsArticleItem[];
  newsProvider: string;
  newsWarnings: string[];
  agentResults: Partial<Record<AgentName, AgentStructuredOutput>>;
  conflicts: CrossAgentConflict[];
  scenarios?: { bull: string; base: string; bear: string };
  report?: ConsolidatedReport;
  retryCounts: Record<string, number>;
  errorSummary: string;
  startedAtMs: number;
}

export type StateProgressCallback = (state: ResearchGraphState, eventMessage: string) => void;

async function runWithBoundedRetry<T>(
  label: string,
  fn: () => Promise<T>,
  maxRetries: number,
  retryCounts: Record<string, number>,
): Promise<T> {
  let lastErr: unknown;
  for (let attempt = 0; attempt <= maxRetries; attempt += 1) {
    retryCounts[label] = attempt;
    try {
      return await fn();
    } catch (err) {
      lastErr = err;
      if (attempt < maxRetries) {
        await new Promise((r) => setTimeout(r, 350 * (attempt + 1)));
      }
    }
  }
  throw lastErr instanceof Error ? lastErr : new Error(String(lastErr));
}

function formatMarketCap(cap: number | null, ccy: string): string {
  if (cap === null || !Number.isFinite(cap)) return 'Unavailable';
  if (cap >= 1e12) return `${ccy} ${(cap / 1e12).toFixed(2)}T`;
  if (cap >= 1e9) return `${ccy} ${(cap / 1e9).toFixed(2)}B`;
  if (cap >= 1e6) return `${ccy} ${(cap / 1e6).toFixed(2)}M`;
  return `${ccy} ${cap.toLocaleString('en-US')}`;
}

/**
 * LangGraph-patterned Supervisor Graph Orchestrator.
 * Executes explicit state transitions across collection, parallel specialist nodes,
 * conflict detection, partial-report gating, and consolidated report persistence.
 */
export async function executeSupervisorWorkflow(params: {
  initialState: ResearchGraphState;
  isCancelled: () => boolean;
  onProgress: StateProgressCallback;
}): Promise<ResearchGraphState> {
  const state = params.initialState;
  const maxRetries = Number(process.env.STOCKPILOT_MAX_RETRIES ?? 2);

  const emit = (msg: string) => {
    params.onProgress({ ...state, agentStatuses: { ...state.agentStatuses } }, msg);
  };

  try {
    state.status = 'running';
    emit(`Supervisor initialized workflow for ${state.instrument.exchange}:${state.instrument.ticker}`);

    // NODE 1: Market & Financial Data Collection + Validation
    if (params.isCancelled()) {
      state.status = 'cancelled';
      emit('Task cancelled prior to data collection.');
      return state;
    }

    if (state.dataSourceMode === 'csv_import') {
      if (!state.customBars || state.customBars.length < 2) {
        state.status = 'failed';
        state.errorSummary = 'User-imported CSV/Excel dataset contains fewer than 2 valid OHLCV bars.';
        emit(state.errorSummary);
        return state;
      }
      const normalized = validateAndNormalizeOhlcv(state.customBars, {
        provider: 'user-csv-import',
        provenance: 'user_imported',
        priceBasis: 'unadjusted',
      });
      state.bars = normalized.bars;
      state.validation = normalized.summary;
      state.financials = {
        provider: 'unavailable-in-csv-import',
        retrievedAt: new Date().toISOString(),
        currency: state.instrument.currency,
        reportingPeriod: null,
        asOfDate: normalized.summary.dateTo || null,
        currentPrice: normalized.bars[normalized.bars.length - 1]?.close ?? null,
        marketCap: null,
        sharesOutstanding: null,
        revenue: null,
        revenuePrior: null,
        netIncome: null,
        netIncomePrior: null,
        eps: null,
        bookValuePerShare: null,
        shareholdersEquity: null,
        shareholdersEquityPrior: null,
        totalDebt: null,
        freeCashFlow: null,
        operatingMarginPct: null,
        netMarginPct: null,
        sector: state.instrument.sector ?? null,
        industry: state.instrument.industry ?? null,
        description: null,
        dataGaps: [
          'CSV/Excel import supplies price/volume history only; financial statements are marked unavailable unless live provider lookup is selected.',
        ],
      };
      state.newsItems = [];
      state.newsProvider = 'unavailable-in-csv-import';
      state.newsWarnings = ['CSV import runs technical and risk price analytics without fabricating news.'];
      emit(`Validated ${state.bars.length} user-imported OHLCV sessions.`);
    } else {
      const mode = state.dataSourceMode === 'demo' ? 'demo' : 'live';
      emit(`Collecting OHLCV price history (${mode} mode)...`);

      const historyPayload = await runWithBoundedRetry(
        'market_history',
        () => fetchMarketHistory(state.instrument, state.period, mode, state.forceRefresh),
        maxRetries,
        state.retryCounts,
      );
      state.bars = historyPayload.bars;
      state.validation = historyPayload.validation;
      state.instrument.currency = historyPayload.currency;

      emit(`Validated ${state.bars.length} OHLCV sessions (${state.validation.dateFrom} to ${state.validation.dateTo}).`);

      const latestClose = state.bars[state.bars.length - 1]?.close ?? null;
      const [finResult, newsResult] = await Promise.all([
        fetchCompanyFinancials(state.instrument, latestClose, mode),
        fetchPermittedNews(state.instrument, mode),
      ]);
      state.financials = finResult;
      state.newsItems = newsResult.items;
      state.newsProvider = newsResult.provider;
      state.newsWarnings = newsResult.warnings;
    }

    if (params.isCancelled()) {
      state.status = 'cancelled';
      emit('Task cancelled after data collection.');
      return state;
    }

    // NODE 2: Parallel Dispatch of Independent Specialist Agents (Fundamental, Technical, News)
    state.agentStatuses.fundamental = 'running';
    state.agentStatuses.technical = 'running';
    state.agentStatuses.news = 'running';
    emit('Supervisor dispatched Fundamental, Technical, and News & Sentiment agents in parallel.');

    const [fundSettled, techSettled, newsSettled] = await Promise.allSettled([
      runWithBoundedRetry(
        'agent_fundamental',
        () =>
          runFundamentalAgent({
            instrument: state.instrument,
            financials: state.financials!,
            dataSourceMode: state.dataSourceMode,
          }),
        1,
        state.retryCounts,
      ),
      runWithBoundedRetry(
        'agent_technical',
        () =>
          runTechnicalAgent({
            instrument: state.instrument,
            bars: state.bars,
            validation: state.validation!,
            dataSourceMode: state.dataSourceMode,
          }),
        1,
        state.retryCounts,
      ),
      runWithBoundedRetry(
        'agent_news',
        () =>
          runNewsAgent({
            instrument: state.instrument,
            newsItems: state.newsItems,
            provider: state.newsProvider,
            providerWarnings: state.newsWarnings,
            dataSourceMode: state.dataSourceMode,
          }),
        1,
        state.retryCounts,
      ),
    ]);

    const makeFailedOutput = (agentName: AgentName, err: unknown): AgentStructuredOutput => ({
      agentName,
      status: 'failed',
      summary: `${agentName} agent failed after bounded retry: ${err instanceof Error ? err.message : 'execution error'}`,
      trendBias: 'unavailable',
      metrics: [],
      findings: [],
      positiveFactors: [],
      negativeFactors: [],
      dataGaps: [`${agentName} agent failed.`],
      warnings: [],
      limitations: [`${agentName} analysis unavailable due to execution failure.`],
      errorMessage: err instanceof Error ? err.message : String(err),
      retryCount: state.retryCounts[`agent_${agentName}`] ?? 0,
      durationMs: 0,
    });

    const fundamentalOutput =
      fundSettled.status === 'fulfilled'
        ? { ...fundSettled.value, retryCount: state.retryCounts.agent_fundamental ?? 0 }
        : makeFailedOutput('fundamental', fundSettled.reason);
    const technicalOutput =
      techSettled.status === 'fulfilled'
        ? { ...techSettled.value, retryCount: state.retryCounts.agent_technical ?? 0 }
        : makeFailedOutput('technical', techSettled.reason);
    const newsOutput =
      newsSettled.status === 'fulfilled'
        ? { ...newsSettled.value, retryCount: state.retryCounts.agent_news ?? 0 }
        : makeFailedOutput('news', newsSettled.reason);

    state.agentResults.fundamental = fundamentalOutput;
    state.agentResults.technical = technicalOutput;
    state.agentResults.news = newsOutput;
    state.agentStatuses.fundamental = fundamentalOutput.status;
    state.agentStatuses.technical = technicalOutput.status;
    state.agentStatuses.news = newsOutput.status;

    emit(
      `Specialists finished — Fundamental: ${fundamentalOutput.status}, Technical: ${technicalOutput.status}, News: ${newsOutput.status}.`,
    );

    if (params.isCancelled()) {
      state.status = 'cancelled';
      emit('Task cancelled before Risk synthesis.');
      return state;
    }

    // NODE 3: Risk Analysis & Cross-Agent Conflict Detection
    state.agentStatuses.risk = 'running';
    emit('Supervisor dispatched Risk Analysis Agent for drawdown and cross-agent conflict checks.');

    const riskResult = await runRiskAgent({
      instrument: state.instrument,
      bars: state.bars,
      validation: state.validation!,
      fundamentalOutput,
      technicalOutput,
      newsOutput,
      dataSourceMode: state.dataSourceMode,
    });

    state.agentResults.risk = riskResult.output;
    state.agentStatuses.risk = riskResult.output.status;
    state.conflicts = riskResult.conflicts;
    state.scenarios = riskResult.scenarios;

    // NODE 4: Partial-Report Gate & Consolidated Report Generation
    if (!state.validation?.isValid || technicalOutput.status === 'failed') {
      state.status = 'failed';
      state.agentStatuses.report = 'failed';
      state.errorSummary =
        'Minimum evidence gate failed: essential historical OHLCV data or technical computation failed.';
      emit(state.errorSummary);
      return state;
    }

    state.agentStatuses.report = 'running';
    emit('Supervisor compiling 12-section consolidated research report...');

    const allCompleted =
      fundamentalOutput.status === 'completed' &&
      technicalOutput.status === 'completed' &&
      newsOutput.status === 'completed' &&
      riskResult.output.status === 'completed';

    const reportStatus: 'final' | 'partial' = allCompleted ? 'final' : 'partial';

    const closes = state.bars.map((b) => b.close);
    const firstClose = closes[0];
    const lastClose = closes[closes.length - 1];
    const periodReturnPct = Number((((lastClose - firstClose) / firstClose) * 100).toFixed(2));
    const periodHigh = Math.max(...state.bars.map((b) => b.high));
    const periodLow = Math.min(...state.bars.map((b) => b.low));
    const avgDailyVolume = Math.round(
      state.bars.reduce((acc, b) => acc + b.volume, 0) / state.bars.length,
    );

    let executiveSummary = '';
    if (state.dataSourceMode === 'live' && isGeminiConfigured()) {
      try {
        const { data } = await generateStructuredJson<{ executiveSummary: string }>({
          systemInstruction:
            'You are the Report Generation Supervisor in StockPilot. Write a balanced, non-advisory executive summary synthesizing Fundamental, Technical, News, and Risk findings. Highlight conflicts and missing data explicitly. Never issue Buy/Sell calls or price targets.',
          userPrompt: `Instrument: ${state.instrument.companyName} (${state.instrument.exchange}: ${state.instrument.ticker})
Period: ${state.period} (${state.validation.dateFrom} to ${state.validation.dateTo}, Return: ${periodReturnPct}%)
Report Completeness: ${reportStatus}
Fundamental (${fundamentalOutput.status}): ${fundamentalOutput.summary}
Technical (${technicalOutput.status}): ${technicalOutput.summary}
News (${newsOutput.status}): ${newsOutput.summary}
Risk (${riskResult.output.status}): ${riskResult.output.summary}
Conflicts: ${state.conflicts.map((c) => c.title).join('; ') || 'None'}`,
          responseSchema: {
            type: Type.OBJECT,
            properties: {
              executiveSummary: { type: Type.STRING },
            },
            required: ['executiveSummary'],
          },
          thinkingLevel: ThinkingLevel.LOW,
        });
        executiveSummary = data.executiveSummary;
      } catch {
        // Graceful deterministic summary fallback
      }
    }

    if (!executiveSummary) {
      executiveSummary =
        `${state.instrument.companyName} (${state.instrument.exchange}: ${state.instrument.ticker}) posted a ${
          periodReturnPct >= 0 ? '+' : ''
        }${periodReturnPct}% cumulative price change from ${state.validation.dateFrom} to ${state.validation.dateTo}. ` +
        `Technical conditions appear ${technicalOutput.trendBias ?? 'mixed'}, fundamental status is ${
          fundamentalOutput.status
        }, news sentiment is ${newsOutput.status === 'completed' ? newsOutput.trendBias : 'unavailable'}, ` +
        `and ${state.conflicts.length} cross-agent conflict or coverage gap item(s) were flagged. ` +
        `This synthesis summarizes historical evidence and analytical interpretations without constituting investment advice.`;
    }

    const sources: SourceDocumentRef[] = [
      {
        title: `${state.instrument.ticker} Historical OHLCV Market Data`,
        provider: state.validation.provider,
        retrievedAt: state.validation.retrievedAt,
        sourceType:
          state.dataSourceMode === 'demo'
            ? 'demo_sample'
            : state.dataSourceMode === 'csv_import'
              ? 'user_csv'
              : 'market_data',
      },
      {
        title: `${state.instrument.companyName} Financial Statements & Profile`,
        provider: state.financials?.provider ?? 'unavailable',
        retrievedAt: state.financials?.retrievedAt ?? new Date().toISOString(),
        sourceType: state.dataSourceMode === 'demo' ? 'demo_sample' : 'financials',
      },
      ...(newsOutput.newsItems ?? []).map((n) => ({
        title: n.headline,
        provider: n.publisher,
        url: n.url,
        publishedAt: n.publishedAt,
        retrievedAt: n.retrievedAt,
        sourceType: (state.dataSourceMode === 'demo' ? 'demo_sample' : 'news_rss') as SourceDocumentRef['sourceType'],
        contentHash: n.contentHash,
      })),
    ];

    const missingInformation = Array.from(
      new Set([
        ...fundamentalOutput.dataGaps,
        ...technicalOutput.dataGaps,
        ...newsOutput.dataGaps,
        ...riskResult.output.dataGaps,
      ]),
    );

    const uncertaintyAndLimitations = Array.from(
      new Set([
        ...fundamentalOutput.limitations,
        ...technicalOutput.limitations,
        ...newsOutput.limitations,
        ...riskResult.output.limitations,
        ...(state.dataSourceMode === 'demo'
          ? ['OFFLINE DEMO MODE: Market prices, financial statements, and news headlines are deterministic demo fixtures for testing and education only.']
          : []),
      ]),
    );

    const report: ConsolidatedReport = {
      version: 1,
      status: reportStatus,
      title: `${state.instrument.companyName} (${state.instrument.exchange}: ${state.instrument.ticker}) — Multi-Agent Research Report`,
      generatedAt: new Date().toISOString(),
      taskId: state.taskId,
      instrument: state.instrument,
      period: state.period,
      dataSourceMode: state.dataSourceMode,
      validationSummary: state.validation,
      executiveSummary,
      companyOverview: {
        summary:
          state.financials?.description ||
          `${state.instrument.companyName} trades on ${state.instrument.exchange} under ticker ${state.instrument.ticker} (${state.instrument.currency}).`,
        sector: state.financials?.sector ?? state.instrument.sector ?? null,
        industry: state.financials?.industry ?? state.instrument.industry ?? null,
        marketCapFormatted: formatMarketCap(state.financials?.marketCap ?? null, state.instrument.currency),
        currency: state.instrument.currency,
        provenanceNote:
          state.dataSourceMode === 'demo'
            ? 'Demo Sample Fixture'
            : state.dataSourceMode === 'csv_import'
              ? 'User-Imported Historical Dataset'
              : `Provider-Fetched (${state.financials?.provider ?? 'yahoo-finance'})`,
      },
      historicalPriceSummary: {
        latestClose: lastClose,
        periodReturnPct,
        periodHigh,
        periodLow,
        avgDailyVolume,
        observations: state.bars.length,
        dateFrom: state.validation.dateFrom,
        dateTo: state.validation.dateTo,
      },
      fundamentalSection: fundamentalOutput,
      technicalSection: technicalOutput,
      newsSection: newsOutput,
      riskSection: riskResult.output,
      conflicts: state.conflicts,
      missingInformation,
      scenarios: state.scenarios,
      uncertaintyAndLimitations,
      sources,
      methodologyNotes: [
        'Orchestration: Typed state-graph supervisor running parallel specialist nodes (Fundamental, Technical, News) followed by Risk conflict synthesis and Report Gate.',
        'Calculations: Deterministic TypeScript math engine for P/E, P/B, ROE, SMA(20/50), EMA(12/26), Wilder RSI(14), MACD(12,26,9), Annualized Volatility (252d), and Maximum Drawdown.',
        'Claim Provenance: All claims are tagged as source_fact, calculated_metric, or ai_interpretation.',
        'Security: External news headlines/snippets are fenced as untrusted data to prevent prompt injection.',
      ],
      disclaimer:
        'RESEARCH & EDUCATIONAL USE ONLY: StockPilot is an analytical research workspace, not a licensed financial advisor, brokerage, or trading terminal. Outputs distinguish retrieved facts, deterministic calculations, and AI interpretations; none constitute buy/sell recommendations or guaranteed future performance.',
      priceSeries: technicalOutput.chartSeries ?? [],
    };

    state.report = report;
    state.agentStatuses.report = 'completed';
    state.status = reportStatus === 'final' ? 'completed' : 'partial';
    emit(`Report persisted (${reportStatus}). Workflow finished with status: ${state.status}.`);
    return state;
  } catch (err) {
    state.status = 'failed';
    state.agentStatuses.report = 'failed';
    state.errorSummary = err instanceof Error ? err.message : 'Unexpected workflow failure.';
    emit(`Workflow failed: ${state.errorSummary}`);
    return state;
  }
}
