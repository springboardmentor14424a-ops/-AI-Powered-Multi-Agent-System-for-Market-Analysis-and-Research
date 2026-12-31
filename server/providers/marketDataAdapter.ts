import type {
  AnalysisPeriod,
  CompanyFinancials,
  Instrument,
  OhlcvBar,
  OhlcvValidationSummary,
} from '../../src/types/stockpilot.ts';
import { validateAndNormalizeOhlcv, type RawOhlcvInput } from '../analytics/ohlcvValidator.ts';

interface CacheEntry<T> {
  value: T;
  cachedAtMs: number;
}

const CACHE_TTL_MS = Number(process.env.STOCKPILOT_CACHE_TTL_SECONDS ?? 900) * 1000;
const marketCache = new Map<string, CacheEntry<MarketHistoryPayload>>();
const financialsCache = new Map<string, CacheEntry<CompanyFinancials>>();

export interface MarketHistoryPayload {
  bars: OhlcvBar[];
  validation: OhlcvValidationSummary;
  currency: string;
  exchangeTimezone: string;
}

function periodToYahooRange(period: AnalysisPeriod): { range: string; tradingDays: number } {
  switch (period) {
    case '1M':
      return { range: '1mo', tradingDays: 22 };
    case '3M':
      return { range: '3mo', tradingDays: 65 };
    case '6M':
      return { range: '6mo', tradingDays: 130 };
    case '1Y':
      return { range: '1y', tradingDays: 252 };
    case '5Y':
      return { range: '5y', tradingDays: 1260 };
  }
}

function seededRandom(seedStr: string): () => number {
  let h = 2166136261;
  for (let i = 0; i < seedStr.length; i += 1) {
    h ^= seedStr.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return () => {
    h += 0x6d2b79f5;
    let t = Math.imul(h ^ (h >>> 15), 1 | h);
    t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function generateDemoMarketHistory(
  instrument: Instrument,
  period: AnalysisPeriod,
): MarketHistoryPayload {
  const { tradingDays } = periodToYahooRange(period);
  const rand = seededRandom(`${instrument.exchange}:${instrument.ticker}:${period}`);
  const isInr = instrument.currency === 'INR';
  let price = isInr ? 1450 + rand() * 1400 : 120 + rand() * 240;
  const drift = 0.00035;
  const dailyVol = 0.0155;

  const bars: RawOhlcvInput[] = [];
  const endDate = new Date('2026-12-08T00:00:00Z');
  const dates: string[] = [];
  const cursor = new Date(endDate);
  while (dates.length < tradingDays) {
    const day = cursor.getUTCDay();
    if (day !== 0 && day !== 6) {
      dates.push(cursor.toISOString().slice(0, 10));
    }
    cursor.setUTCDate(cursor.getUTCDate() - 1);
  }
  dates.reverse();

  for (const date of dates) {
    const shock = (rand() - 0.49) * 2.2 * dailyVol;
    const open = price;
    const close = Math.max(10, open * (1 + drift + shock));
    const spread = Math.abs(close - open) + open * (0.004 + rand() * 0.012);
    const high = Math.max(open, close) + spread * 0.5;
    const low = Math.max(5, Math.min(open, close) - spread * 0.45);
    const volume = Math.round((isInr ? 1_800_000 : 8_500_000) * (0.65 + rand() * 0.9));
    bars.push({
      date,
      open: Number(open.toFixed(2)),
      high: Number(high.toFixed(2)),
      low: Number(low.toFixed(2)),
      close: Number(close.toFixed(2)),
      adjClose: Number(close.toFixed(2)),
      volume,
    });
    price = close;
  }

  const { bars: cleanBars, summary } = validateAndNormalizeOhlcv(bars, {
    provider: 'stockpilot-offline-demo',
    provenance: 'demo_sample',
    priceBasis: 'adjusted',
  });

  return {
    bars: cleanBars,
    validation: summary,
    currency: instrument.currency,
    exchangeTimezone: isInr ? 'Asia/Kolkata' : 'America/New_York',
  };
}

export function generateDemoFinancials(
  instrument: Instrument,
  latestPrice: number | null,
): CompanyFinancials {
  const isInr = instrument.currency === 'INR';
  const rand = seededRandom(`fin:${instrument.exchange}:${instrument.ticker}`);
  const scale = isInr ? 1e9 : 1e9;
  const revenue = Math.round((48 + rand() * 190) * scale);
  const revenuePrior = Math.round(revenue * (0.86 + rand() * 0.1));
  const netMargin = 0.11 + rand() * 0.14;
  const netIncome = Math.round(revenue * netMargin);
  const netIncomePrior = Math.round(revenuePrior * (netMargin - 0.012));
  const shares = Math.round((600 + rand() * 2400) * 1e6);
  const equity = Math.round(revenue * (0.65 + rand() * 0.4));
  const equityPrior = Math.round(equity * 0.91);
  const totalDebt = Math.round(equity * (0.22 + rand() * 0.45));
  const fcf = Math.round(netIncome * (0.82 + rand() * 0.25));
  const price = latestPrice ?? (isInr ? 1850 : 210);
  const eps = Number((netIncome / shares).toFixed(2));
  const bvps = Number((equity / shares).toFixed(2));

  return {
    provider: 'stockpilot-offline-demo',
    retrievedAt: new Date().toISOString(),
    currency: instrument.currency,
    reportingPeriod: 'FY2025-26 (Sample Demo)',
    asOfDate: '2026-09-30',
    currentPrice: price,
    marketCap: Math.round(price * shares),
    sharesOutstanding: shares,
    revenue,
    revenuePrior,
    netIncome,
    netIncomePrior,
    eps,
    bookValuePerShare: bvps,
    shareholdersEquity: equity,
    shareholdersEquityPrior: equityPrior,
    totalDebt,
    freeCashFlow: fcf,
    operatingMarginPct: Number(((netMargin + 0.045) * 100).toFixed(2)),
    netMarginPct: Number((netMargin * 100).toFixed(2)),
    sector: instrument.sector ?? 'Technology',
    industry: instrument.industry ?? 'Enterprise Solutions',
    description: `${instrument.companyName} (${instrument.exchange}: ${instrument.ticker}) sample profile for Offline Demo verification. Figures in this demo profile are deterministic educational fixtures and not live audited filings.`,
    peers: [
      {
        ticker: isInr ? 'PEER1.NS' : 'PEER1',
        companyName: 'Sector Benchmark A (Demo)',
        peRatio: 24.4,
        pbRatio: 4.1,
        roePct: 18.6,
      },
      {
        ticker: isInr ? 'PEER2.NS' : 'PEER2',
        companyName: 'Sector Benchmark B (Demo)',
        peRatio: 19.8,
        pbRatio: 3.2,
        roePct: 15.2,
      },
    ],
    dataGaps: ['Offline Demo Mode active: financial figures are synthetic sample fixtures for testing.'],
  };
}

export async function fetchMarketHistory(
  instrument: Instrument,
  period: AnalysisPeriod,
  mode: 'live' | 'demo',
  forceRefresh = false,
): Promise<MarketHistoryPayload> {
  if (mode === 'demo') {
    return generateDemoMarketHistory(instrument, period);
  }

  const cacheKey = `${instrument.providerSymbol}:${period}`;
  const cached = marketCache.get(cacheKey);
  if (!forceRefresh && cached && Date.now() - cached.cachedAtMs < CACHE_TTL_MS) {
    return {
      ...cached.value,
      validation: {
        ...cached.value.validation,
        provenance: 'cached',
      },
    };
  }

  const { range } = periodToYahooRange(period);
  const url = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(
    instrument.providerSymbol,
  )}?range=${range}&interval=1d&events=div,splits`;

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 9000);

  let response: Response;
  try {
    response = await fetch(url, {
      signal: controller.signal,
      headers: {
        'User-Agent': 'StockPilot-Research-Client/2.0',
        Accept: 'application/json',
      },
    });
  } finally {
    clearTimeout(timeout);
  }

  if (!response.ok) {
    throw new Error(`Market data provider returned HTTP ${response.status} for ${instrument.providerSymbol}.`);
  }

  const json = (await response.json()) as {
    chart?: {
      error?: { description?: string } | null;
      result?: Array<{
        meta?: {
          currency?: string;
          exchangeTimezoneName?: string;
        };
        timestamp?: number[];
        indicators?: {
          quote?: Array<{
            open?: Array<number | null>;
            high?: Array<number | null>;
            low?: Array<number | null>;
            close?: Array<number | null>;
            volume?: Array<number | null>;
          }>;
          adjclose?: Array<{
            adjclose?: Array<number | null>;
          }>;
        };
      }>;
    };
  };

  if (json.chart?.error) {
    throw new Error(json.chart.error.description || `Provider rejected symbol ${instrument.providerSymbol}.`);
  }

  const result = json.chart?.result?.[0];
  const timestamps = result?.timestamp ?? [];
  const quote = result?.indicators?.quote?.[0];
  const adj = result?.indicators?.adjclose?.[0]?.adjclose;

  if (!result || timestamps.length === 0 || !quote) {
    throw new Error(`No historical OHLCV bars returned by provider for ${instrument.providerSymbol}.`);
  }

  const rawRows: RawOhlcvInput[] = timestamps.map((ts, idx) => ({
    date: new Date(ts * 1000).toISOString().slice(0, 10),
    open: quote.open?.[idx],
    high: quote.high?.[idx],
    low: quote.low?.[idx],
    close: quote.close?.[idx],
    adjClose: adj?.[idx],
    volume: quote.volume?.[idx],
  }));

  const { bars, summary } = validateAndNormalizeOhlcv(rawRows, {
    provider: 'yahoo-finance-v8-chart',
    provenance: 'provider_fetched',
    priceBasis: adj ? 'adjusted' : 'unadjusted',
  });

  if (!summary.isValid) {
    throw new Error(`OHLCV validation failed for ${instrument.providerSymbol}: ${summary.errors.join(' ')}`);
  }

  const payload: MarketHistoryPayload = {
    bars,
    validation: summary,
    currency: result.meta?.currency || instrument.currency,
    exchangeTimezone: result.meta?.exchangeTimezoneName || 'UTC',
  };

  marketCache.set(cacheKey, { value: payload, cachedAtMs: Date.now() });
  return payload;
}

const YAHOO_BROWSER_UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
let yahooSessionCache: { cookie: string; crumb: string; fetchedAtMs: number } | null = null;

async function getYahooSession(forceRefresh = false): Promise<{ cookie: string; crumb: string }> {
  if (!forceRefresh && yahooSessionCache && Date.now() - yahooSessionCache.fetchedAtMs < 30 * 60_000) {
    return { cookie: yahooSessionCache.cookie, crumb: yahooSessionCache.crumb };
  }

  const c1 = new AbortController();
  const t1 = setTimeout(() => c1.abort(), 6000);
  let cookieHeader = '';
  try {
    const r1 = await fetch('https://fc.yahoo.com', {
      signal: c1.signal,
      headers: { 'User-Agent': YAHOO_BROWSER_UA },
      redirect: 'manual',
    });
    const rawCookies =
      typeof r1.headers.getSetCookie === 'function'
        ? r1.headers.getSetCookie()
        : r1.headers.get('set-cookie')
          ? [r1.headers.get('set-cookie') as string]
          : [];
    cookieHeader = rawCookies.map((c) => c.split(';')[0]).filter(Boolean).join('; ');
  } finally {
    clearTimeout(t1);
  }

  const c2 = new AbortController();
  const t2 = setTimeout(() => c2.abort(), 6000);
  let crumb = '';
  try {
    const r2 = await fetch('https://query1.finance.yahoo.com/v1/test/getcrumb', {
      signal: c2.signal,
      headers: {
        'User-Agent': YAHOO_BROWSER_UA,
        ...(cookieHeader ? { Cookie: cookieHeader } : {}),
      },
    });
    if (!r2.ok) {
      throw new Error(`Yahoo crumb endpoint returned HTTP ${r2.status}.`);
    }
    crumb = (await r2.text()).trim();
  } finally {
    clearTimeout(t2);
  }

  if (!crumb) {
    throw new Error('Empty Yahoo Finance session crumb.');
  }

  yahooSessionCache = { cookie: cookieHeader, crumb, fetchedAtMs: Date.now() };
  return { cookie: cookieHeader, crumb };
}

export async function fetchCompanyFinancials(
  instrument: Instrument,
  latestClose: number | null,
  mode: 'live' | 'demo',
): Promise<CompanyFinancials> {
  if (mode === 'demo') {
    return generateDemoFinancials(instrument, latestClose);
  }

  const cacheKey = instrument.providerSymbol;
  const cached = financialsCache.get(cacheKey);
  if (cached && Date.now() - cached.cachedAtMs < CACHE_TTL_MS) {
    return cached.value;
  }

  const retrievedAt = new Date().toISOString();
  const baseGaps: string[] = [];

  try {
    const modules = [
      'assetProfile',
      'summaryDetail',
      'defaultKeyStatistics',
      'financialData',
      'incomeStatementHistory',
      'balanceSheetHistory',
    ].join(',');

    const requestSummary = async (forceCrumb: boolean): Promise<Response> => {
      const session = await getYahooSession(forceCrumb);
      const url = `https://query1.finance.yahoo.com/v10/finance/quoteSummary/${encodeURIComponent(
        instrument.providerSymbol,
      )}?modules=${modules}&crumb=${encodeURIComponent(session.crumb)}`;

      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 8000);
      try {
        return await fetch(url, {
          signal: controller.signal,
          headers: {
            'User-Agent': YAHOO_BROWSER_UA,
            Accept: 'application/json',
            ...(session.cookie ? { Cookie: session.cookie } : {}),
          },
        });
      } finally {
        clearTimeout(timeout);
      }
    };

    let resp = await requestSummary(false);
    if (resp.status === 401) {
      resp = await requestSummary(true);
    }

    if (!resp.ok) {
      throw new Error(`Financial statements provider returned HTTP ${resp.status}.`);
    }

    const data = (await resp.json()) as {
      quoteSummary?: {
        result?: Array<Record<string, any>>;
      };
    };

    const summary = data.quoteSummary?.result?.[0];
    if (!summary) {
      throw new Error('Empty quoteSummary payload from provider.');
    }

    const profile = summary.assetProfile ?? {};
    const fin = summary.financialData ?? {};
    const stats = summary.defaultKeyStatistics ?? {};
    const detail = summary.summaryDetail ?? {};
    const incomeStmts = summary.incomeStatementHistory?.incomeStatementHistory ?? [];
    const balanceStmts = summary.balanceSheetHistory?.balanceSheetStatements ?? [];

    const latestInc = incomeStmts[0] ?? {};
    const priorInc = incomeStmts[1] ?? {};
    const latestBal = balanceStmts[0] ?? {};
    const priorBal = balanceStmts[1] ?? {};

    const num = (node: any): number | null =>
      node && typeof node.raw === 'number' && Number.isFinite(node.raw) ? node.raw : null;

    const currentPrice = num(fin.currentPrice) ?? latestClose;
    const revenue = num(fin.totalRevenue) ?? num(latestInc.totalRevenue);
    const revenuePrior = num(priorInc.totalRevenue);
    const netIncome = num(stats.netIncomeToCommon) ?? num(latestInc.netIncome);
    const netIncomePrior = num(priorInc.netIncome);
    const eps = num(stats.trailingEps);
    const bvps = num(stats.bookValue);
    const equity = num(latestBal.totalStockholderEquity);
    const equityPrior = num(priorBal.totalStockholderEquity);
    const totalDebt = num(fin.totalDebt);
    const fcf = num(fin.freeCashflow);
    const shares = num(stats.sharesOutstanding);
    const marketCap = num(detail.marketCap) ?? (currentPrice && shares ? currentPrice * shares : null);

    if (revenue === null) baseGaps.push('Revenue figure unavailable from provider.');
    if (eps === null) baseGaps.push('Trailing EPS unavailable from provider.');
    if (bvps === null) baseGaps.push('Book value per share unavailable from provider.');
    if (equity === null) baseGaps.push('Balance sheet stockholders equity unavailable.');

    const payload: CompanyFinancials = {
      provider: 'yahoo-finance-quoteSummary',
      retrievedAt,
      currency: fin.financialCurrency || instrument.currency,
      reportingPeriod: latestInc.endDate?.fmt ? `FY ending ${latestInc.endDate.fmt}` : 'Trailing Twelve Months',
      asOfDate: latestInc.endDate?.fmt ?? retrievedAt.slice(0, 10),
      currentPrice,
      marketCap,
      sharesOutstanding: shares,
      revenue,
      revenuePrior,
      netIncome,
      netIncomePrior,
      eps,
      bookValuePerShare: bvps,
      shareholdersEquity: equity,
      shareholdersEquityPrior: equityPrior,
      totalDebt,
      freeCashFlow: fcf,
      operatingMarginPct: num(fin.operatingMargins) !== null ? Number(((num(fin.operatingMargins) as number) * 100).toFixed(2)) : null,
      netMarginPct: num(fin.profitMargins) !== null ? Number(((num(fin.profitMargins) as number) * 100).toFixed(2)) : null,
      sector: profile.sector ?? instrument.sector ?? null,
      industry: profile.industry ?? instrument.industry ?? null,
      description: profile.longBusinessSummary ?? null,
      dataGaps: baseGaps,
    };

    financialsCache.set(cacheKey, { value: payload, cachedAtMs: Date.now() });
    return payload;
  } catch (err) {
    // Do NOT fabricate financial numbers when provider fails — return explicit unavailability
    return {
      provider: 'yahoo-finance-quoteSummary',
      retrievedAt,
      currency: instrument.currency,
      reportingPeriod: null,
      asOfDate: null,
      currentPrice: latestClose,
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
      sector: instrument.sector ?? null,
      industry: instrument.industry ?? null,
      description: null,
      dataGaps: [
        `Financial statements unavailable from upstream provider (${err instanceof Error ? err.message : 'request failed'}).`,
      ],
    };
  }
}
