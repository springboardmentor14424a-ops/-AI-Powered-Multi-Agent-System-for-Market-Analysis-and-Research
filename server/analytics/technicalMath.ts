import type {
  CalculatedMetric,
  OhlcvBar,
  TechnicalChartPoint,
} from '../../src/types/stockpilot.ts';

export function computeSma(values: number[], period: number): Array<number | null> {
  if (period <= 0) throw new Error('SMA period must be positive.');
  const result: Array<number | null> = new Array(values.length).fill(null);
  if (values.length < period) return result;
  let windowSum = 0;
  for (let i = 0; i < values.length; i += 1) {
    windowSum += values[i];
    if (i >= period) {
      windowSum -= values[i - period];
    }
    if (i >= period - 1) {
      result[i] = Number((windowSum / period).toFixed(4));
    }
  }
  return result;
}

export function computeEma(values: number[], span: number): Array<number | null> {
  if (span <= 0) throw new Error('EMA span must be positive.');
  const result: Array<number | null> = new Array(values.length).fill(null);
  if (values.length < span) return result;
  const alpha = 2 / (span + 1);
  // Standard SMA seed for first EMA observation
  let seedSum = 0;
  for (let i = 0; i < span; i += 1) {
    seedSum += values[i];
  }
  let prevEma = seedSum / span;
  result[span - 1] = Number(prevEma.toFixed(4));
  for (let i = span; i < values.length; i += 1) {
    prevEma = values[i] * alpha + prevEma * (1 - alpha);
    result[i] = Number(prevEma.toFixed(4));
  }
  return result;
}

export function computeRsi(closes: number[], period = 14): Array<number | null> {
  const result: Array<number | null> = new Array(closes.length).fill(null);
  if (closes.length <= period) return result;

  let gainSum = 0;
  let lossSum = 0;
  for (let i = 1; i <= period; i += 1) {
    const diff = closes[i] - closes[i - 1];
    if (diff >= 0) gainSum += diff;
    else lossSum += Math.abs(diff);
  }

  let avgGain = gainSum / period;
  let avgLoss = lossSum / period;

  const calcRsi = (g: number, l: number): number => {
    if (l === 0 && g === 0) return 50;
    if (l === 0) return 100;
    if (g === 0) return 0;
    const rs = g / l;
    return 100 - 100 / (1 + rs);
  };

  result[period] = Number(calcRsi(avgGain, avgLoss).toFixed(2));

  for (let i = period + 1; i < closes.length; i += 1) {
    const diff = closes[i] - closes[i - 1];
    const gain = diff > 0 ? diff : 0;
    const loss = diff < 0 ? Math.abs(diff) : 0;
    avgGain = (avgGain * (period - 1) + gain) / period;
    avgLoss = (avgLoss * (period - 1) + loss) / period;
    result[i] = Number(calcRsi(avgGain, avgLoss).toFixed(2));
  }

  return result;
}

export function computeMacd(
  closes: number[],
  fast = 12,
  slow = 26,
  signal = 9,
): {
  macd: Array<number | null>;
  signal: Array<number | null>;
  histogram: Array<number | null>;
} {
  const emaFast = computeEma(closes, fast);
  const emaSlow = computeEma(closes, slow);
  const macdLine: Array<number | null> = closes.map((_, idx) => {
    const f = emaFast[idx];
    const s = emaSlow[idx];
    if (f === null || s === null) return null;
    return Number((f - s).toFixed(4));
  });

  const validMacdValues: number[] = [];
  const validIndices: number[] = [];
  macdLine.forEach((v, idx) => {
    if (v !== null) {
      validMacdValues.push(v);
      validIndices.push(idx);
    }
  });

  const signalLine: Array<number | null> = new Array(closes.length).fill(null);
  const histogram: Array<number | null> = new Array(closes.length).fill(null);

  if (validMacdValues.length >= signal) {
    const sigValues = computeEma(validMacdValues, signal);
    sigValues.forEach((sigVal, i) => {
      const origIdx = validIndices[i];
      if (sigVal !== null && macdLine[origIdx] !== null) {
        signalLine[origIdx] = sigVal;
        histogram[origIdx] = Number(((macdLine[origIdx] as number) - sigVal).toFixed(4));
      }
    });
  }

  return { macd: macdLine, signal: signalLine, histogram };
}

export function computeHistoricalVolatility(closes: number[], annualizationFactor = 252): number | null {
  if (closes.length < 3) return null;
  const logReturns: number[] = [];
  for (let i = 1; i < closes.length; i += 1) {
    if (closes[i - 1] > 0 && closes[i] > 0) {
      logReturns.push(Math.log(closes[i] / closes[i - 1]));
    }
  }
  if (logReturns.length < 2) return null;
  const mean = logReturns.reduce((acc, v) => acc + v, 0) / logReturns.length;
  // Sample standard deviation (ddof = 1)
  const variance =
    logReturns.reduce((acc, v) => acc + (v - mean) ** 2, 0) / (logReturns.length - 1);
  const stdDev = Math.sqrt(variance);
  return Number((stdDev * Math.sqrt(annualizationFactor) * 100).toFixed(2));
}

export function computeMaxDrawdown(bars: OhlcvBar[]): {
  maxDrawdownPct: number | null;
  peakDate: string | null;
  troughDate: string | null;
  series: Array<number | null>;
} {
  if (bars.length < 2) {
    return {
      maxDrawdownPct: null,
      peakDate: null,
      troughDate: null,
      series: bars.map(() => null),
    };
  }
  let peakPrice = bars[0].close;
  let peakDate = bars[0].date;
  let maxDd = 0;
  let bestPeakDate = bars[0].date;
  let bestTroughDate = bars[0].date;

  const series: number[] = [];
  for (const bar of bars) {
    if (bar.close > peakPrice) {
      peakPrice = bar.close;
      peakDate = bar.date;
    }
    const ddPct = ((bar.close - peakPrice) / peakPrice) * 100;
    series.push(Number(ddPct.toFixed(2)));
    if (ddPct < maxDd) {
      maxDd = ddPct;
      bestPeakDate = peakDate;
      bestTroughDate = bar.date;
    }
  }

  return {
    maxDrawdownPct: Number(maxDd.toFixed(2)),
    peakDate: bestPeakDate,
    troughDate: bestTroughDate,
    series,
  };
}

export function buildTechnicalAnalysis(bars: OhlcvBar[]): {
  chartSeries: TechnicalChartPoint[];
  metrics: CalculatedMetric[];
  trendBias: 'bullish' | 'bearish' | 'mixed' | 'unavailable';
  dataGaps: string[];
  signals: string[];
} {
  if (bars.length < 2) {
    return {
      chartSeries: [],
      metrics: [],
      trendBias: 'unavailable',
      dataGaps: ['Insufficient historical OHLCV bars to compute technical indicators.'],
      signals: [],
    };
  }

  const closes = bars.map((b) => b.close);
  const sma20 = computeSma(closes, 20);
  const sma50 = computeSma(closes, 50);
  const ema12 = computeEma(closes, 12);
  const ema26 = computeEma(closes, 26);
  const rsi14 = computeRsi(closes, 14);
  const macd = computeMacd(closes, 12, 26, 9);
  const drawdown = computeMaxDrawdown(bars);
  const histVol = computeHistoricalVolatility(closes, 252);

  const chartSeries: TechnicalChartPoint[] = bars.map((bar, i) => ({
    date: bar.date,
    close: bar.close,
    volume: bar.volume,
    sma20: sma20[i],
    sma50: sma50[i],
    ema12: ema12[i],
    ema26: ema26[i],
    rsi14: rsi14[i],
    macd: macd.macd[i],
    macdSignal: macd.signal[i],
    macdHist: macd.histogram[i],
    drawdownPct: drawdown.series[i],
  }));

  const latestIdx = bars.length - 1;
  const latestClose = closes[latestIdx];
  const firstClose = closes[0];
  const periodReturn = ((latestClose - firstClose) / firstClose) * 100;
  const asOfDate = bars[latestIdx].date;

  const latestSma20 = sma20[latestIdx];
  const latestSma50 = sma50[latestIdx];
  const latestEma12 = ema12[latestIdx];
  const latestEma26 = ema26[latestIdx];
  const latestRsi = rsi14[latestIdx];
  const latestMacd = macd.macd[latestIdx];
  const latestMacdSig = macd.signal[latestIdx];

  const dataGaps: string[] = [];
  const metrics: CalculatedMetric[] = [
    {
      name: 'Period Cumulative Return',
      value: Number(periodReturn.toFixed(2)),
      formatted: `${periodReturn >= 0 ? '+' : ''}${periodReturn.toFixed(2)}%`,
      unit: '%',
      formulaVersion: 'technical-v1.0',
      formula: '((lastClose - firstClose) / firstClose) * 100',
      status: 'computed',
      asOfDate,
      inputs: { firstClose, lastClose: latestClose },
    },
  ];

  const addIndicatorMetric = (
    name: string,
    val: number | null,
    unit: string,
    formula: string,
    minBars: number,
  ) => {
    if (val === null) {
      dataGaps.push(`${name} unavailable: requires at least ${minBars} trading sessions (got ${bars.length}).`);
      metrics.push({
        name,
        value: null,
        formatted: 'Unavailable',
        unit,
        formulaVersion: 'technical-v1.0',
        formula,
        status: 'unavailable',
        reason: `Requires >= ${minBars} sessions; dataset has ${bars.length}.`,
        asOfDate,
      });
    } else {
      metrics.push({
        name,
        value: Number(val.toFixed(2)),
        formatted: unit === '%' ? `${val.toFixed(2)}%` : `${val.toFixed(2)}`,
        unit,
        formulaVersion: 'technical-v1.0',
        formula,
        status: 'computed',
        asOfDate,
      });
    }
  };

  addIndicatorMetric('SMA (20)', latestSma20, 'price', 'mean(close[-20:])', 20);
  addIndicatorMetric('SMA (50)', latestSma50, 'price', 'mean(close[-50:])', 50);
  addIndicatorMetric('EMA (12)', latestEma12, 'price', 'EMA(close, span=12, sma_seed)', 12);
  addIndicatorMetric('EMA (26)', latestEma26, 'price', 'EMA(close, span=26, sma_seed)', 26);
  addIndicatorMetric('RSI (14)', latestRsi, 'index', 'Wilder RSI(14)', 15);
  addIndicatorMetric('MACD Line (12,26)', latestMacd, 'spread', 'EMA(12) - EMA(26)', 26);
  addIndicatorMetric('MACD Signal (9)', latestMacdSig, 'spread', 'EMA(MACD, span=9)', 34);
  addIndicatorMetric(
    'Annualized Volatility',
    histVol,
    '%',
    'stdev_sample(log_returns) * sqrt(252) * 100',
    3,
  );

  // Support / Resistance (20-day swing low/high)
  if (bars.length >= 20) {
    const recent20 = bars.slice(-20);
    const support20 = Math.min(...recent20.map((b) => b.low));
    const resistance20 = Math.max(...recent20.map((b) => b.high));
    metrics.push(
      {
        name: '20-Session Support (Swing Low)',
        value: Number(support20.toFixed(2)),
        formatted: support20.toFixed(2),
        unit: 'price',
        formulaVersion: 'technical-v1.0',
        formula: 'min(low[-20:])',
        status: 'computed',
        asOfDate,
      },
      {
        name: '20-Session Resistance (Swing High)',
        value: Number(resistance20.toFixed(2)),
        formatted: resistance20.toFixed(2),
        unit: 'price',
        formulaVersion: 'technical-v1.0',
        formula: 'max(high[-20:])',
        status: 'computed',
        asOfDate,
      },
    );
  }

  // Rule-based trend classification (historical conditions, non-predictive)
  let bullishVotes = 0;
  let bearishVotes = 0;
  const signals: string[] = [];

  if (latestSma20 !== null) {
    if (latestClose > latestSma20) {
      bullishVotes += 1;
      signals.push(`Close (${latestClose.toFixed(2)}) is above 20-day SMA (${latestSma20.toFixed(2)}).`);
    } else {
      bearishVotes += 1;
      signals.push(`Close (${latestClose.toFixed(2)}) is below 20-day SMA (${latestSma20.toFixed(2)}).`);
    }
  }

  if (latestSma20 !== null && latestSma50 !== null) {
    if (latestSma20 > latestSma50) {
      bullishVotes += 1;
      signals.push(`20-day SMA (${latestSma20.toFixed(2)}) exceeds 50-day SMA (${latestSma50.toFixed(2)}).`);
    } else {
      bearishVotes += 1;
      signals.push(`20-day SMA (${latestSma20.toFixed(2)}) trails 50-day SMA (${latestSma50.toFixed(2)}).`);
    }
  }

  if (latestMacd !== null && latestMacdSig !== null) {
    if (latestMacd > latestMacdSig) {
      bullishVotes += 1;
      signals.push(`MACD (${latestMacd.toFixed(2)}) is above its 9-day signal line (${latestMacdSig.toFixed(2)}).`);
    } else {
      bearishVotes += 1;
      signals.push(`MACD (${latestMacd.toFixed(2)}) is below its 9-day signal line (${latestMacdSig.toFixed(2)}).`);
    }
  }

  if (latestRsi !== null) {
    if (latestRsi >= 70) {
      signals.push(`RSI(14) at ${latestRsi.toFixed(1)} indicates historically overbought momentum.`);
    } else if (latestRsi <= 30) {
      signals.push(`RSI(14) at ${latestRsi.toFixed(1)} indicates historically oversold momentum.`);
    } else if (latestRsi > 52) {
      bullishVotes += 1;
      signals.push(`RSI(14) at ${latestRsi.toFixed(1)} sits in neutral-positive territory.`);
    } else if (latestRsi < 48) {
      bearishVotes += 1;
      signals.push(`RSI(14) at ${latestRsi.toFixed(1)} sits in neutral-soft territory.`);
    } else {
      signals.push(`RSI(14) at ${latestRsi.toFixed(1)} is neutral.`);
    }
  }

  let trendBias: 'bullish' | 'bearish' | 'mixed' | 'unavailable' = 'mixed';
  if (bullishVotes > bearishVotes + 1) trendBias = 'bullish';
  else if (bearishVotes > bullishVotes + 1) trendBias = 'bearish';
  else if (bullishVotes === 0 && bearishVotes === 0) trendBias = 'mixed';
  else if (bullishVotes > bearishVotes && bearishVotes === 0) trendBias = 'bullish';
  else if (bearishVotes > bullishVotes && bullishVotes === 0) trendBias = 'bearish';

  return {
    chartSeries,
    metrics,
    trendBias,
    dataGaps,
    signals,
  };
}
