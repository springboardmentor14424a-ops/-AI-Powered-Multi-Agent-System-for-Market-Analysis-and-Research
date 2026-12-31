import type { CalculatedMetric, CompanyFinancials } from '../../src/types/stockpilot.ts';

function formatLargeCurrency(value: number, currency: string): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? '-' : '';
  if (abs >= 1e12) return `${sign}${currency} ${(abs / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${sign}${currency} ${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${sign}${currency} ${(abs / 1e6).toFixed(2)}M`;
  return `${sign}${currency} ${abs.toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
}

export function computeFundamentalMetrics(financials: CompanyFinancials): {
  metrics: CalculatedMetric[];
  dataGaps: string[];
} {
  const metrics: CalculatedMetric[] = [];
  const dataGaps = [...financials.dataGaps];
  const ccy = financials.currency || 'USD';
  const asOf = financials.asOfDate ?? financials.retrievedAt;

  // 1. P/E Ratio = Price / EPS (guarded for EPS <= 0 or missing)
  if (financials.currentPrice !== null && financials.eps !== null) {
    if (financials.eps <= 0) {
      metrics.push({
        name: 'P/E Ratio',
        value: null,
        formatted: 'Not Meaningful',
        unit: 'x',
        formulaVersion: 'fundamental-v1.0',
        formula: 'currentPrice / eps',
        status: 'not_meaningful',
        reason: `Trailing EPS is ${financials.eps <= 0 ? 'zero or negative' : 'unavailable'} (${financials.eps}), making P/E non-meaningful.`,
        asOfDate: asOf,
        inputs: { currentPrice: financials.currentPrice, eps: financials.eps },
      });
    } else {
      const pe = financials.currentPrice / financials.eps;
      metrics.push({
        name: 'P/E Ratio',
        value: Number(pe.toFixed(2)),
        formatted: `${pe.toFixed(2)}x`,
        unit: 'x',
        formulaVersion: 'fundamental-v1.0',
        formula: 'currentPrice / eps',
        status: 'computed',
        asOfDate: asOf,
        inputs: { currentPrice: financials.currentPrice, eps: financials.eps },
      });
    }
  } else {
    dataGaps.push('P/E Ratio unavailable: missing compatible price or EPS.');
    metrics.push({
      name: 'P/E Ratio',
      value: null,
      formatted: 'Unavailable',
      unit: 'x',
      formulaVersion: 'fundamental-v1.0',
      formula: 'currentPrice / eps',
      status: 'unavailable',
      reason: 'Missing currentPrice or EPS input.',
      asOfDate: asOf,
    });
  }

  // 2. P/B Ratio = Price / Book Value Per Share
  if (financials.currentPrice !== null && financials.bookValuePerShare !== null) {
    if (financials.bookValuePerShare <= 0) {
      metrics.push({
        name: 'P/B Ratio',
        value: null,
        formatted: 'Not Meaningful',
        unit: 'x',
        formulaVersion: 'fundamental-v1.0',
        formula: 'currentPrice / bookValuePerShare',
        status: 'not_meaningful',
        reason: `Book value per share is non-positive (${financials.bookValuePerShare}).`,
        asOfDate: asOf,
        inputs: { currentPrice: financials.currentPrice, bookValuePerShare: financials.bookValuePerShare },
      });
    } else {
      const pb = financials.currentPrice / financials.bookValuePerShare;
      metrics.push({
        name: 'P/B Ratio',
        value: Number(pb.toFixed(2)),
        formatted: `${pb.toFixed(2)}x`,
        unit: 'x',
        formulaVersion: 'fundamental-v1.0',
        formula: 'currentPrice / bookValuePerShare',
        status: 'computed',
        asOfDate: asOf,
        inputs: { currentPrice: financials.currentPrice, bookValuePerShare: financials.bookValuePerShare },
      });
    }
  } else {
    dataGaps.push('P/B Ratio unavailable: missing price or book value per share.');
    metrics.push({
      name: 'P/B Ratio',
      value: null,
      formatted: 'Unavailable',
      unit: 'x',
      formulaVersion: 'fundamental-v1.0',
      formula: 'currentPrice / bookValuePerShare',
      status: 'unavailable',
      reason: 'Missing currentPrice or bookValuePerShare.',
      asOfDate: asOf,
    });
  }

  // 3. ROE = Net Income / Average Shareholders Equity
  if (financials.netIncome !== null && financials.shareholdersEquity !== null) {
    const avgEquity =
      financials.shareholdersEquityPrior !== null
        ? (financials.shareholdersEquity + financials.shareholdersEquityPrior) / 2
        : financials.shareholdersEquity;
    if (avgEquity <= 0) {
      metrics.push({
        name: 'Return on Equity (ROE)',
        value: null,
        formatted: 'Not Meaningful',
        unit: '%',
        formulaVersion: 'fundamental-v1.0',
        formula: '(netIncome / averageShareholdersEquity) * 100',
        status: 'not_meaningful',
        reason: 'Average shareholders equity is zero or negative.',
        asOfDate: asOf,
      });
    } else {
      const roe = (financials.netIncome / avgEquity) * 100;
      metrics.push({
        name: 'Return on Equity (ROE)',
        value: Number(roe.toFixed(2)),
        formatted: `${roe.toFixed(2)}%`,
        unit: '%',
        formulaVersion: 'fundamental-v1.0',
        formula:
          financials.shareholdersEquityPrior !== null
            ? '(netIncome / ((equity + equityPrior) / 2)) * 100'
            : '(netIncome / endingEquity) * 100',
        status: 'computed',
        asOfDate: asOf,
        inputs: {
          netIncome: financials.netIncome,
          shareholdersEquity: financials.shareholdersEquity,
          shareholdersEquityPrior: financials.shareholdersEquityPrior,
        },
      });
    }
  } else {
    dataGaps.push('ROE unavailable: missing net income or shareholders equity.');
    metrics.push({
      name: 'Return on Equity (ROE)',
      value: null,
      formatted: 'Unavailable',
      unit: '%',
      formulaVersion: 'fundamental-v1.0',
      formula: '(netIncome / averageShareholdersEquity) * 100',
      status: 'unavailable',
      reason: 'Missing netIncome or shareholdersEquity.',
      asOfDate: asOf,
    });
  }

  // 4. Revenue Growth YoY
  if (financials.revenue !== null && financials.revenuePrior !== null && financials.revenuePrior > 0) {
    const revGrowth = ((financials.revenue - financials.revenuePrior) / financials.revenuePrior) * 100;
    metrics.push({
      name: 'Revenue Growth (YoY)',
      value: Number(revGrowth.toFixed(2)),
      formatted: `${revGrowth >= 0 ? '+' : ''}${revGrowth.toFixed(2)}%`,
      unit: '%',
      formulaVersion: 'fundamental-v1.0',
      formula: '((revenue - revenuePrior) / revenuePrior) * 100',
      status: 'computed',
      asOfDate: asOf,
      inputs: { revenue: financials.revenue, revenuePrior: financials.revenuePrior },
    });
  } else {
    dataGaps.push('Revenue Growth (YoY) unavailable: prior-period revenue missing.');
    metrics.push({
      name: 'Revenue Growth (YoY)',
      value: null,
      formatted: 'Unavailable',
      unit: '%',
      formulaVersion: 'fundamental-v1.0',
      formula: '((revenue - revenuePrior) / revenuePrior) * 100',
      status: 'unavailable',
      reason: 'Current or prior-period revenue unavailable.',
      asOfDate: asOf,
    });
  }

  // 5. Net Margin (%)
  if (financials.netIncome !== null && financials.revenue !== null && financials.revenue > 0) {
    const netMargin = (financials.netIncome / financials.revenue) * 100;
    metrics.push({
      name: 'Net Profit Margin',
      value: Number(netMargin.toFixed(2)),
      formatted: `${netMargin.toFixed(2)}%`,
      unit: '%',
      formulaVersion: 'fundamental-v1.0',
      formula: '(netIncome / revenue) * 100',
      status: 'computed',
      asOfDate: asOf,
      inputs: { netIncome: financials.netIncome, revenue: financials.revenue },
    });
  } else if (financials.netMarginPct !== null) {
    metrics.push({
      name: 'Net Profit Margin',
      value: Number(financials.netMarginPct.toFixed(2)),
      formatted: `${financials.netMarginPct.toFixed(2)}%`,
      unit: '%',
      formulaVersion: 'fundamental-v1.0',
      formula: 'providerReportedNetMarginPct',
      status: 'computed',
      asOfDate: asOf,
    });
  } else {
    metrics.push({
      name: 'Net Profit Margin',
      value: null,
      formatted: 'Unavailable',
      unit: '%',
      formulaVersion: 'fundamental-v1.0',
      formula: '(netIncome / revenue) * 100',
      status: 'unavailable',
      reason: 'Missing revenue or net income.',
      asOfDate: asOf,
    });
  }

  // 6. Debt-to-Equity Ratio
  if (financials.totalDebt !== null && financials.shareholdersEquity !== null) {
    if (financials.shareholdersEquity <= 0) {
      metrics.push({
        name: 'Debt-to-Equity',
        value: null,
        formatted: 'Not Meaningful',
        unit: 'x',
        formulaVersion: 'fundamental-v1.0',
        formula: 'totalDebt / shareholdersEquity',
        status: 'not_meaningful',
        reason: 'Shareholders equity is zero or negative.',
        asOfDate: asOf,
      });
    } else {
      const de = financials.totalDebt / financials.shareholdersEquity;
      metrics.push({
        name: 'Debt-to-Equity',
        value: Number(de.toFixed(2)),
        formatted: `${de.toFixed(2)}x`,
        unit: 'x',
        formulaVersion: 'fundamental-v1.0',
        formula: 'totalDebt / shareholdersEquity',
        status: 'computed',
        asOfDate: asOf,
        inputs: { totalDebt: financials.totalDebt, shareholdersEquity: financials.shareholdersEquity },
      });
    }
  } else {
    dataGaps.push('Debt-to-Equity unavailable: missing total debt or equity.');
    metrics.push({
      name: 'Debt-to-Equity',
      value: null,
      formatted: 'Unavailable',
      unit: 'x',
      formulaVersion: 'fundamental-v1.0',
      formula: 'totalDebt / shareholdersEquity',
      status: 'unavailable',
      reason: 'Missing totalDebt or shareholdersEquity.',
      asOfDate: asOf,
    });
  }

  // 7. Revenue (reported fact)
  if (financials.revenue !== null) {
    metrics.push({
      name: 'Annual / TTM Revenue',
      value: financials.revenue,
      formatted: formatLargeCurrency(financials.revenue, ccy),
      unit: ccy,
      formulaVersion: 'fundamental-v1.0',
      formula: 'reportedRevenue',
      status: 'computed',
      asOfDate: asOf,
    });
  }

  // 8. Free Cash Flow
  if (financials.freeCashFlow !== null) {
    metrics.push({
      name: 'Free Cash Flow',
      value: financials.freeCashFlow,
      formatted: formatLargeCurrency(financials.freeCashFlow, ccy),
      unit: ccy,
      formulaVersion: 'fundamental-v1.0',
      formula: 'reportedFreeCashFlow',
      status: 'computed',
      asOfDate: asOf,
    });
  }

  return {
    metrics,
    dataGaps: Array.from(new Set(dataGaps)),
  };
}
