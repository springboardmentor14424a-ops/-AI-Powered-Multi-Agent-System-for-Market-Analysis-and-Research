import type { Instrument, MarketCode } from '../../src/types/stockpilot.ts';

export const CANONICAL_INSTRUMENTS: Instrument[] = [
  // NSE (India)
  {
    ticker: 'RELIANCE',
    companyName: 'Reliance Industries Limited',
    exchange: 'NSE',
    providerSymbol: 'RELIANCE.NS',
    currency: 'INR',
    sector: 'Energy',
    industry: 'Oil & Gas Integrated',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'TCS',
    companyName: 'Tata Consultancy Services Limited',
    exchange: 'NSE',
    providerSymbol: 'TCS.NS',
    currency: 'INR',
    sector: 'Technology',
    industry: 'Information Technology Services',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'INFY',
    companyName: 'Infosys Limited',
    exchange: 'NSE',
    providerSymbol: 'INFY.NS',
    currency: 'INR',
    sector: 'Technology',
    industry: 'Information Technology Services',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'HDFCBANK',
    companyName: 'HDFC Bank Limited',
    exchange: 'NSE',
    providerSymbol: 'HDFCBANK.NS',
    currency: 'INR',
    sector: 'Financial Services',
    industry: 'Banks - Regional',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'ICICIBANK',
    companyName: 'ICICI Bank Limited',
    exchange: 'NSE',
    providerSymbol: 'ICICIBANK.NS',
    currency: 'INR',
    sector: 'Financial Services',
    industry: 'Banks - Regional',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'ITC',
    companyName: 'ITC Limited',
    exchange: 'NSE',
    providerSymbol: 'ITC.NS',
    currency: 'INR',
    sector: 'Consumer Defensive',
    industry: 'Tobacco & FMCG',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'WIPRO',
    companyName: 'Wipro Limited',
    exchange: 'NSE',
    providerSymbol: 'WIPRO.NS',
    currency: 'INR',
    sector: 'Technology',
    industry: 'Information Technology Services',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'SBIN',
    companyName: 'State Bank of India',
    exchange: 'NSE',
    providerSymbol: 'SBIN.NS',
    currency: 'INR',
    sector: 'Financial Services',
    industry: 'Banks - Regional',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'BHARTIARTL',
    companyName: 'Bharti Airtel Limited',
    exchange: 'NSE',
    providerSymbol: 'BHARTIARTL.NS',
    currency: 'INR',
    sector: 'Communication Services',
    industry: 'Telecom Services',
    provider: 'stockpilot-catalog',
  },
  // BSE (India)
  {
    ticker: 'RELIANCE',
    companyName: 'Reliance Industries Limited',
    exchange: 'BSE',
    providerSymbol: 'RELIANCE.BO',
    currency: 'INR',
    sector: 'Energy',
    industry: 'Oil & Gas Integrated',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'TCS',
    companyName: 'Tata Consultancy Services Limited',
    exchange: 'BSE',
    providerSymbol: 'TCS.BO',
    currency: 'INR',
    sector: 'Technology',
    industry: 'Information Technology Services',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'INFY',
    companyName: 'Infosys Limited',
    exchange: 'BSE',
    providerSymbol: 'INFY.BO',
    currency: 'INR',
    sector: 'Technology',
    industry: 'Information Technology Services',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'HDFCBANK',
    companyName: 'HDFC Bank Limited',
    exchange: 'BSE',
    providerSymbol: 'HDFCBANK.BO',
    currency: 'INR',
    sector: 'Financial Services',
    industry: 'Banks - Regional',
    provider: 'stockpilot-catalog',
  },
  // NASDAQ (US)
  {
    ticker: 'AAPL',
    companyName: 'Apple Inc.',
    exchange: 'NASDAQ',
    providerSymbol: 'AAPL',
    currency: 'USD',
    sector: 'Technology',
    industry: 'Consumer Electronics',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'MSFT',
    companyName: 'Microsoft Corporation',
    exchange: 'NASDAQ',
    providerSymbol: 'MSFT',
    currency: 'USD',
    sector: 'Technology',
    industry: 'Software - Infrastructure',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'GOOGL',
    companyName: 'Alphabet Inc.',
    exchange: 'NASDAQ',
    providerSymbol: 'GOOGL',
    currency: 'USD',
    sector: 'Communication Services',
    industry: 'Internet Content & Information',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'NVDA',
    companyName: 'NVIDIA Corporation',
    exchange: 'NASDAQ',
    providerSymbol: 'NVDA',
    currency: 'USD',
    sector: 'Technology',
    industry: 'Semiconductors',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'AMZN',
    companyName: 'Amazon.com, Inc.',
    exchange: 'NASDAQ',
    providerSymbol: 'AMZN',
    currency: 'USD',
    sector: 'Consumer Cyclical',
    industry: 'Internet Retail',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'TSLA',
    companyName: 'Tesla, Inc.',
    exchange: 'NASDAQ',
    providerSymbol: 'TSLA',
    currency: 'USD',
    sector: 'Consumer Cyclical',
    industry: 'Auto Manufacturers',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'META',
    companyName: 'Meta Platforms, Inc.',
    exchange: 'NASDAQ',
    providerSymbol: 'META',
    currency: 'USD',
    sector: 'Communication Services',
    industry: 'Internet Content & Information',
    provider: 'stockpilot-catalog',
  },
  // NYSE (US)
  {
    ticker: 'JPM',
    companyName: 'JPMorgan Chase & Co.',
    exchange: 'NYSE',
    providerSymbol: 'JPM',
    currency: 'USD',
    sector: 'Financial Services',
    industry: 'Banks - Diversified',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'V',
    companyName: 'Visa Inc.',
    exchange: 'NYSE',
    providerSymbol: 'V',
    currency: 'USD',
    sector: 'Financial Services',
    industry: 'Credit Services',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'WMT',
    companyName: 'Walmart Inc.',
    exchange: 'NYSE',
    providerSymbol: 'WMT',
    currency: 'USD',
    sector: 'Consumer Defensive',
    industry: 'Discount Stores',
    provider: 'stockpilot-catalog',
  },
  {
    ticker: 'JNJ',
    companyName: 'Johnson & Johnson',
    exchange: 'NYSE',
    providerSymbol: 'JNJ',
    currency: 'USD',
    sector: 'Healthcare',
    industry: 'Drug Manufacturers',
    provider: 'stockpilot-catalog',
  },
];

export function mapYahooExchange(yahooExch: string | undefined, symbol: string): MarketCode | null {
  const code = (yahooExch ?? '').toUpperCase();
  if (code === 'NSI' || code === 'NSE' || symbol.endsWith('.NS')) return 'NSE';
  if (code === 'BSE' || code === 'BOM' || symbol.endsWith('.BO')) return 'BSE';
  if (code === 'NMS' || code === 'NGM' || code === 'NCM' || code === 'NASDAQ') return 'NASDAQ';
  if (code === 'NYQ' || code === 'NYSE' || code === 'ASE') return 'NYSE';
  return null;
}

export function normalizeTickerForExchange(rawTicker: string, exchange: MarketCode): {
  localTicker: string;
  providerSymbol: string;
  currency: string;
} {
  const clean = rawTicker.trim().toUpperCase().replace(/\.(NS|BO)$/, '');
  if (exchange === 'NSE') {
    return { localTicker: clean, providerSymbol: `${clean}.NS`, currency: 'INR' };
  }
  if (exchange === 'BSE') {
    return { localTicker: clean, providerSymbol: `${clean}.BO`, currency: 'INR' };
  }
  return { localTicker: clean, providerSymbol: clean, currency: 'USD' };
}

export async function searchInstruments(
  query: string,
  marketFilter?: MarketCode | 'ALL',
): Promise<{ results: Instrument[]; provider: string; warning?: string }> {
  const q = query.trim().toLowerCase();
  const localMatches = CANONICAL_INSTRUMENTS.filter((inst) => {
    const marketOk = !marketFilter || marketFilter === 'ALL' || inst.exchange === marketFilter;
    if (!marketOk) return false;
    if (!q) return true;
    return (
      inst.ticker.toLowerCase().includes(q) ||
      inst.companyName.toLowerCase().includes(q) ||
      inst.providerSymbol.toLowerCase().includes(q)
    );
  });

  if (!q) {
    return { results: localMatches.slice(0, 20), provider: 'stockpilot-catalog' };
  }

  // Augment with live Yahoo Finance search API when query is non-empty
  try {
    const url = `https://query1.finance.yahoo.com/v1/finance/search?q=${encodeURIComponent(
      query.trim(),
    )}&quotesCount=12&newsCount=0&enableFuzzyQuery=true`;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    const resp = await fetch(url, {
      signal: controller.signal,
      headers: {
        'User-Agent': 'StockPilot-Research-Client/2.0',
        Accept: 'application/json',
      },
    });
    clearTimeout(timer);

    if (resp.ok) {
      const data = (await resp.json()) as {
        quotes?: Array<{
          symbol?: string;
          shortname?: string;
          longname?: string;
          exchange?: string;
          quoteType?: string;
          sector?: string;
          industry?: string;
        }>;
      };
      const merged = new Map<string, Instrument>();
      for (const item of localMatches) {
        merged.set(`${item.exchange}:${item.ticker}`, item);
      }
      for (const quote of data.quotes ?? []) {
        if (!quote.symbol || quote.quoteType !== 'EQUITY') continue;
        const exchange = mapYahooExchange(quote.exchange, quote.symbol);
        if (!exchange) continue;
        if (marketFilter && marketFilter !== 'ALL' && exchange !== marketFilter) continue;
        const localTicker = quote.symbol.replace(/\.(NS|BO)$/i, '').toUpperCase();
        const key = `${exchange}:${localTicker}`;
        if (!merged.has(key)) {
          merged.set(key, {
            ticker: localTicker,
            companyName: quote.longname || quote.shortname || localTicker,
            exchange,
            providerSymbol: quote.symbol.toUpperCase(),
            currency: exchange === 'NSE' || exchange === 'BSE' ? 'INR' : 'USD',
            sector: quote.sector,
            industry: quote.industry,
            provider: 'yahoo-finance-search',
          });
        }
      }
      return {
        results: Array.from(merged.values()).slice(0, 20),
        provider: 'yahoo-finance-search + stockpilot-catalog',
      };
    }
  } catch {
    // Fall back gracefully to canonical catalog without blocking search
  }

  return {
    results: localMatches.slice(0, 20),
    provider: 'stockpilot-catalog',
    warning: 'Live directory lookup unavailable; showing verified canonical instruments.',
  };
}
