// Typed API Client for FastAPI backend with Cookie Auth and CSRF Protection
import type {
  CompanyProfile,
  DataRetrievalLogItem,
  FinancialsResponse,
  FundamentalAnalysis,
  Market,
  NewsSentimentResponse,
  PriceHistoryResponse,
  ResearchChartResponse,
  ResearchTask,
  RiskAnalysisResponse,
  StockSearchResult,
  TechnicalAnalysisResponse,
  UserPreferences,
  WatchlistItem,
} from "./types";

const BASE = import.meta.env.VITE_API_URL ?? "";

let csrfToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const setCsrfToken = (token: string | null): void => {
  csrfToken = token ?? null;
};

export const setUnauthorizedHandler = (fn: (() => void) | null): void => {
  onUnauthorized = fn;
};

export class ApiError extends Error {
  status: number;
  fieldErrors: Record<string, string>;

  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
    Object.setPrototypeOf(this, ApiError.prototype);
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE" | "PATCH";
  body?: any;
}

export async function api<T = any>(path: string, { method = "GET", body }: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (method !== "GET" && csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  let res: Response;
  try {
    res = await fetch(`${BASE}/api${path}`, {
      method,
      headers,
      credentials: "include",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Unable to connect to the backend server. Please verify the backend is running.", 0);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const data = await res.json().catch(() => null);

  if (!res.ok) {
    const message =
      typeof data?.detail === "string"
        ? data.detail
        : typeof data?.message === "string"
        ? data.message
        : data === null && res.status >= 500
        ? "Unable to reach the backend API on port 8000. Please verify the FastAPI server is running."
        : "An unexpected error occurred. Please try again.";

    if (res.status === 401 && !path.startsWith("/auth/") && onUnauthorized) {
      onUnauthorized();
    }
    throw new ApiError(message, res.status, data?.errors ?? {});
  }

  return data as T;
}

// Market Data API
export const marketApi = {
  search: (q: string, market?: string): Promise<StockSearchResult[]> => {
    const params = new URLSearchParams({ q });
    if (market && market !== "ALL") params.set("market", market);
    return api<StockSearchResult[]>(`/market/search?${params.toString()}`);
  },

  getPrices: (market: Market, ticker: string, period = "1 year"): Promise<PriceHistoryResponse> => {
    const params = new URLSearchParams({ period });
    return api<PriceHistoryResponse>(`/market/${market}/${encodeURIComponent(ticker)}/prices?${params.toString()}`);
  },

  getProfile: async (market: Market, ticker: string): Promise<CompanyProfile> => {
    const res = await api<any>(`/market/${market}/${encodeURIComponent(ticker)}/profile`);
    const p = res?.profile || {};
    return {
      ticker: res.ticker,
      market: res.market,
      symbol: res.symbol,
      company_name: p.name || res.ticker,
      sector: p.sector ?? null,
      industry: p.industry ?? null,
      country: p.country ?? null,
      city: p.city ?? null,
      website: p.website ?? null,
      employees: p.employees ?? null,
      currency: p.currency ?? null,
      exchange: p.exchange ?? null,
      market_cap: p.market_cap ?? null,
      summary: p.summary ?? null,
      provenance: res.provenance,
      notes: res.notes ?? [],
    };
  },

  getFinancials: (market: Market, ticker: string): Promise<FinancialsResponse> => {
    return api<FinancialsResponse>(`/market/${market}/${encodeURIComponent(ticker)}/financials`);
  },

  getFundamentals: async (market: Market, ticker: string): Promise<FundamentalAnalysis> => {
    const res = await api<any>(`/market/${market}/${encodeURIComponent(ticker)}/fundamentals`);
    const analysis = res?.analysis || {};
    return {
      ...analysis,
      market: res.market ?? analysis.market,
      ticker: res.ticker ?? analysis.ticker,
      company_name: res.company_name ?? analysis.company_name,
      notes: [...(analysis.notes ?? []), ...(res.notes ?? [])],
      provenance: res.provenance,
    };
  },

  getTechnical: (market: Market, ticker: string, period = "1 year"): Promise<TechnicalAnalysisResponse> => {
    const params = new URLSearchParams({ period });
    return api<TechnicalAnalysisResponse>(`/market/${market}/${encodeURIComponent(ticker)}/technical?${params.toString()}`);
  },

  getNews: (market: Market, ticker: string, period = "6 months"): Promise<NewsSentimentResponse> => {
    const params = new URLSearchParams({ period });
    return api<NewsSentimentResponse>(`/market/${market}/${encodeURIComponent(ticker)}/news?${params.toString()}`);
  },

  getRisk: (market: Market, ticker: string, period = "1 year"): Promise<RiskAnalysisResponse> => {
    const params = new URLSearchParams({ period });
    return api<RiskAnalysisResponse>(`/market/${market}/${encodeURIComponent(ticker)}/risk?${params.toString()}`);
  },

  getRetrievals: (limit = 50): Promise<DataRetrievalLogItem[]> => {
    return api<DataRetrievalLogItem[]>(`/market/retrievals?limit=${limit}`);
  },
};

// Watchlist API
export const watchlistApi = {
  list: (): Promise<WatchlistItem[]> => {
    return api<WatchlistItem[]>("/watchlist");
  },

  add: (item: { ticker: string; market: Market }): Promise<WatchlistItem> => {
    return api<WatchlistItem>("/watchlist", {
      method: "POST",
      body: { ticker: item.ticker, market: item.market },
    });
  },

  remove: (id: number): Promise<void> => {
    return api<void>(`/watchlist/${id}`, {
      method: "DELETE",
    });
  },
};

// Research Agent Tasks API
export const researchApi = {
  list: (): Promise<ResearchTask[]> => {
    return api<ResearchTask[]>("/research");
  },

  get: (id: number): Promise<ResearchTask> => {
    return api<ResearchTask>(`/research/${id}`);
  },

  chart: (id: number): Promise<ResearchChartResponse> => {
    return api<ResearchChartResponse>(`/research/${id}/chart`);
  },

  downloadUrl: (id: number, format: "txt" | "md" = "txt"): string => {
    return `${BASE}/api/research/${id}/download?format=${format}`;
  },

  create: (payload: {
    company_name: string;
    ticker: string;
    market: Market;
    analysis_period: string;
    research_goal?: string;
    max_retries?: number;
    demo_mode?: "live" | "recoverable_price_glitch" | "missing_news_feed";
  }): Promise<ResearchTask> => {
    return api<ResearchTask>("/research", {
      method: "POST",
      body: payload,
    });
  },

  orchestrate: (payload: {
    prompt: string;
    ticker_override?: string;
    market_override?: Market;
    period_override?: string;
    max_retries?: number;
    demo_mode?: "live" | "recoverable_price_glitch" | "missing_news_feed";
    save_history?: boolean;
  }): Promise<ResearchTask> => {
    return api<ResearchTask>("/research/orchestrate", {
      method: "POST",
      body: payload,
    });
  },
};

// User Preferences API
export const preferencesApi = {
  get: (): Promise<UserPreferences> => {
    return api<UserPreferences>("/preferences");
  },

  update: (prefs: UserPreferences): Promise<UserPreferences> => {
    return api<UserPreferences>("/preferences", {
      method: "PUT",
      body: prefs,
    });
  },
};
