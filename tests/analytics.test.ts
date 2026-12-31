import { describe, expect, it } from 'vitest';
import { computeFundamentalMetrics } from '../server/analytics/fundamentalMath.ts';
import { runWalkForwardMlBaseline } from '../server/analytics/mlBaseline.ts';
import { validateAndNormalizeOhlcv } from '../server/analytics/ohlcvValidator.ts';
import {
  buildTechnicalAnalysis,
  computeEma,
  computeHistoricalVolatility,
  computeMacd,
  computeMaxDrawdown,
  computeRsi,
  computeSma,
} from '../server/analytics/technicalMath.ts';
import type { CompanyFinancials, OhlcvBar } from '../src/types/stockpilot.ts';

function generateSyntheticBars(count: number, drift = 0.002): OhlcvBar[] {
  const bars: OhlcvBar[] = [];
  let price = 100;
  const start = new Date('2025-01-01T00:00:00Z');
  for (let i = 0; i < count; i += 1) {
    const d = new Date(start.getTime() + i * 24 * 60 * 60 * 1000);
    const wave = Math.sin(i * 0.35) * 0.008;
    const close = Number((price * (1 + drift + wave)).toFixed(2));
    const open = Number(price.toFixed(2));
    const high = Number((Math.max(open, close) * 1.01).toFixed(2));
    const low = Number((Math.min(open, close) * 0.99).toFixed(2));
    bars.push({
      date: d.toISOString().slice(0, 10),
      open,
      high,
      low,
      close,
      volume: 100000 + i * 500,
    });
    price = close;
  }
  return bars;
}

describe('OHLCV Validation Engine', () => {
  it('sorts chronologically, removes duplicate dates, and drops invalid/negative rows', () => {
    const { bars, summary } = validateAndNormalizeOhlcv(
      [
        { date: '2026-02-03', open: 102, high: 105, low: 101, close: 104, volume: 1200 },
        { date: '2026-02-01', open: 100, high: 103, low: 99, close: 101, volume: 1000 },
        { date: '2026-02-01', open: 100, high: 104, low: 99, close: 102, volume: 1100 }, // duplicate
        { date: '2026-02-02', open: -5, high: 102, low: 98, close: 100, volume: 900 }, // non-positive price
        { date: '2026-02-04', open: 104, high: 100, low: 105, close: 103, volume: 800 }, // high < low
        { date: '2026-02-05', open: 104, high: 106, low: 103, close: 105, volume: null },
      ],
      {
        provider: 'test-provider',
        provenance: 'user_imported',
        retrievedAt: '2026-02-05T00:00:00Z',
      },
    );

    expect(summary.isValid).toBe(true);
    expect(bars.map((b) => b.date)).toEqual(['2026-02-01', '2026-02-03']);
    expect(bars[0].close).toBe(102);
    expect(summary.duplicateDatesRemoved).toBe(1);
    expect(summary.invalidRowsDropped).toBe(3);
  });

  it('preserves explicitly reported zero volume', () => {
    const { bars, summary } = validateAndNormalizeOhlcv(
      [
        { date: '2026-02-01', open: 100, high: 102, low: 99, close: 101, volume: 0 },
        { date: '2026-02-02', open: 101, high: 103, low: 100, close: 102, volume: 0 },
      ],
      { provider: 'test-provider', provenance: 'user_imported' },
    );
    expect(summary.isValid).toBe(true);
    expect(bars.map((bar) => bar.volume)).toEqual([0, 0]);
  });

  it('flags stale provider_fetched market series', () => {
    const { summary } = validateAndNormalizeOhlcv(
      [
        { date: '2024-01-01', open: 100, high: 102, low: 99, close: 101, volume: 500 },
        { date: '2024-01-02', open: 101, high: 103, low: 100, close: 102, volume: 600 },
      ],
      {
        provider: 'yahoo-finance',
        provenance: 'provider_fetched',
        retrievedAt: '2026-03-01T00:00:00Z',
      },
    );

    expect(summary.isStale).toBe(true);
    expect(summary.warnings.some((w) => w.includes('days old'))).toBe(true);
  });
});

describe('Fundamental Financial Ratios Engine', () => {
  const baseFinancials: CompanyFinancials = {
    provider: 'test-financials',
    retrievedAt: '2026-05-01T00:00:00Z',
    currency: 'INR',
    reportingPeriod: 'FY2026',
    asOfDate: '2026-03-31',
    currentPrice: 200,
    marketCap: 2000000000,
    sharesOutstanding: 10000000,
    revenue: 1200000,
    revenuePrior: 1000000,
    netIncome: 150000,
    netIncomePrior: 120000,
    eps: 10,
    bookValuePerShare: 50,
    shareholdersEquity: 500000,
    shareholdersEquityPrior: 400000,
    totalDebt: 250000,
    freeCashFlow: 90000,
    operatingMarginPct: 18,
    netMarginPct: 12.5,
    sector: 'Technology',
    industry: 'Software',
    description: 'Test issuer',
    dataGaps: [],
  };

  it('computes P/E, P/B, ROE with average equity, YoY Revenue Growth, Net Margin, and D/E deterministically', () => {
    const { metrics } = computeFundamentalMetrics(baseFinancials);
    const byName = new Map(metrics.map((m) => [m.name, m]));

    expect(byName.get('P/E Ratio')?.value).toBe(20);
    expect(byName.get('P/B Ratio')?.value).toBe(4);
    // avg equity = (500k + 400k)/2 = 450k; ROE = 150k/450k * 100 = 33.33%
    expect(byName.get('Return on Equity (ROE)')?.value).toBe(33.33);
    expect(byName.get('Revenue Growth (YoY)')?.value).toBe(20);
    expect(byName.get('Net Profit Margin')?.value).toBe(12.5);
    expect(byName.get('Debt-to-Equity')?.value).toBe(0.5);
  });

  it('guards zero/negative EPS and BVPS as not_meaningful and missing inputs as unavailable', () => {
    const { metrics, dataGaps } = computeFundamentalMetrics({
      ...baseFinancials,
      eps: -2.5,
      bookValuePerShare: 0,
      revenuePrior: null,
      totalDebt: null,
    });
    const byName = new Map(metrics.map((m) => [m.name, m]));

    expect(byName.get('P/E Ratio')?.status).toBe('not_meaningful');
    expect(byName.get('P/E Ratio')?.value).toBeNull();
    expect(byName.get('P/B Ratio')?.status).toBe('not_meaningful');
    expect(byName.get('Revenue Growth (YoY)')?.status).toBe('unavailable');
    expect(byName.get('Debt-to-Equity')?.status).toBe('unavailable');
    expect(dataGaps.length).toBeGreaterThanOrEqual(2);
  });
});

describe('Technical Indicators & Risk Math Engine', () => {
  it('calculates SMA, EMA, Wilder RSI, MACD, Volatility, and Max Drawdown accurately', () => {
    expect(computeSma([10, 20, 30, 40, 50], 3)).toEqual([null, null, 20, 30, 40]);

    const ema = computeEma([10, 12, 14, 16, 18], 3);
    expect(ema[0]).toBeNull();
    expect(ema[1]).toBeNull();
    expect(ema[2]).toBe(12); // SMA seed = (10+12+14)/3 = 12
    expect(ema[3]).toBe(14); // 16*0.5 + 12*0.5 = 14

    // Monotonically rising closes yield RSI(14) = 100
    const rising = Array.from({ length: 20 }, (_, i) => 100 + i);
    const rsiRising = computeRsi(rising, 14);
    expect(rsiRising[14]).toBe(100);
    expect(rsiRising[19]).toBe(100);

    // Monotonically falling closes yield RSI(14) = 0
    const falling = Array.from({ length: 20 }, (_, i) => 200 - i);
    const rsiFalling = computeRsi(falling, 14);
    expect(rsiFalling[19]).toBe(0);

    const dd = computeMaxDrawdown([
      { date: '2026-01-01', open: 100, high: 100, low: 100, close: 100, volume: 10 },
      { date: '2026-01-02', open: 120, high: 120, low: 120, close: 120, volume: 10 },
      { date: '2026-01-03', open: 90, high: 90, low: 90, close: 90, volume: 10 },
      { date: '2026-01-04', open: 110, high: 110, low: 110, close: 110, volume: 10 },
    ]);
    expect(dd.maxDrawdownPct).toBe(-25);
    expect(dd.peakDate).toBe('2026-01-02');
    expect(dd.troughDate).toBe('2026-01-03');

    const bars = generateSyntheticBars(80);
    const macd = computeMacd(bars.map((b) => b.close));
    expect(macd.macd[79]).not.toBeNull();
    expect(macd.signal[79]).not.toBeNull();

    const vol = computeHistoricalVolatility(bars.map((b) => b.close), 252);
    expect(vol).not.toBeNull();
    expect(vol!).toBeGreaterThan(0);

    const tech = buildTechnicalAnalysis(bars);
    expect(tech.chartSeries.length).toBe(80);
    expect(tech.metrics.find((m) => m.name === 'SMA (50)')?.status).toBe('computed');
  });
});

describe('Walk-Forward Logistic ML Baseline', () => {
  it('returns unavailable when fewer than 60 bars are supplied', () => {
    const res = runWalkForwardMlBaseline(generateSyntheticBars(45));
    expect(res.status).toBe('unavailable');
    expect(res.accuracy).toBeNull();
  });

  it('executes chronological 70/30 train/test evaluation with >= 60 bars and includes nonPredictiveNotice', () => {
    const res = runWalkForwardMlBaseline(generateSyntheticBars(120, 0.001));
    expect(res.status).toBe('executed');
    expect(res.trainSamples).toBeGreaterThan(0);
    expect(res.testSamples).toBeGreaterThan(0);
    expect(res.accuracy).not.toBeNull();
    expect(res.nonPredictiveNotice).toContain('not imply tradable forecasting power');
  });
});
