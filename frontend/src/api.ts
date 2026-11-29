// Typed API Client for FastAPI backend with Cookie Auth and CSRF Protection
import type {
  AuthResponse,
  CompanyProfile,
  FinancialsResponse,
  FundamentalAnalysis,
  Market,
  PriceHistoryResponse,
  ResearchTask,
  StockSearchResult,
  User,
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
  } catch (err) {
    throw new ApiError("Unable to connect to the backend server. Please verify the backend is running.", 0);
  }

  const data = await res.json().catch(() => null);

  if (!res.ok) {
    const message =
      typeof data?.detail === "string"
        ? data.detail
        : typeof data?.message === "string"
        ? data.message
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

  getProfile: (market: Market, ticker: string): Promise<CompanyProfile> => {
    return api<CompanyProfile>(`/market/${market}/${encodeURIComponent(ticker)}/company`);
  },

  getFinancials: (market: Market, ticker: string, frequency = "annual"): Promise<FinancialsResponse> => {
    const params = new URLSearchParams({ frequency });
    return api<FinancialsResponse>(`/market/${market}/${encodeURIComponent(ticker)}/financials?${params.toString()}`);
  },

  getFundamentals: (market: Market, ticker: string): Promise<FundamentalAnalysis> => {
    return api<FundamentalAnalysis>(`/market/${market}/${encodeURIComponent(ticker)}/fundamentals`);
  },

  getRetrievals: (): Promise<any[]> => {
    return api<any[]>("/market/retrievals");
  },
};

// Watchlist API
export const watchlistApi = {
  list: (): Promise<WatchlistItem[]> => {
    return api<WatchlistItem[]>("/watchlist");
  },

  add: (item: { ticker: string; market: Market; company_name: string; notes?: string }): Promise<WatchlistItem> => {
    return api<WatchlistItem>("/watchlist", {
      method: "POST",
      body: item,
    });
  },

  remove: (ticker: string, market: Market): Promise<{ message: string }> => {
    return api<{ message: string }>(`/watchlist/${market}/${encodeURIComponent(ticker)}`, {
      method: "DELETE",
    });
  },
};

// Research Agent Tasks API
export const researchApi = {
  list: (): Promise<ResearchTask[]> => {
    return api<ResearchTask[]>("/research");
  },

  get: (id: string): Promise<ResearchTask> => {
    return api<ResearchTask>(`/research/${id}`);
  },

  create: (payload: {
    company_name: string;
    ticker: string;
    market: Market;
    analysis_period?: string;
  }): Promise<ResearchTask> => {
    return api<ResearchTask>("/research", {
      method: "POST",
      body: payload,
    });
  },

  cancel: (id: string): Promise<{ message: string }> => {
    return api<{ message: string }>(`/research/${id}/cancel`, {
      method: "POST",
    });
  },
};

// User Preferences API
export const preferencesApi = {
  get: (): Promise<UserPreferences> => {
    return api<UserPreferences>("/preferences");
  },

  update: (prefs: Partial<UserPreferences>): Promise<UserPreferences> => {
    return api<UserPreferences>("/preferences", {
      method: "PUT",
      body: prefs,
    });
  },
};
