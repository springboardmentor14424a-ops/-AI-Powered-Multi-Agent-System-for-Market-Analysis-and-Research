const DEFAULT_API_BASE = "http://127.0.0.1:8000";

function getApiBaseUrl() {
  const envUrl =
    typeof import.meta !== "undefined" && import.meta.env
      ? import.meta.env.VITE_API_URL
      : "";
  return (envUrl || DEFAULT_API_BASE).replace(/\/+$/, "");
}

function getAuthHeaders() {
  const headers = { Accept: "application/json" };
  try {
    const token =
      localStorage.getItem("token") || localStorage.getItem("access_token");
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  } catch {
    // Ignore storage access errors in restricted contexts
  }
  return headers;
}

function buildUrl(path, params = null) {
  const base = getApiBaseUrl();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${base}${normalizedPath}`);

  if (params && typeof params === "object") {
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && String(value).trim() !== "") {
        url.searchParams.set(key, String(value).trim());
      }
    });
  }

  return url.toString();
}

export function normalizeTickerInput(rawInput) {
  return String(rawInput || "")
    .trim()
    .toUpperCase()
    .replace(/\s+/g, " ");
}

export function stripExchangeSuffix(symbol) {
  return normalizeTickerInput(symbol).replace(/\.(NS|BO)$/i, "");
}

export async function searchMarketCompanies(query, marketOrOpts = {}) {
  const cleaned = normalizeTickerInput(query);
  if (!cleaned) return [];

  const opts =
    typeof marketOrOpts === "string"
      ? { market: marketOrOpts, limit: 8 }
      : marketOrOpts || {};

  const url = buildUrl("/api/market/search", {
    q: cleaned,
    market: opts.market || undefined,
    limit: opts.limit ?? 8,
  });

  const response = await fetch(url, {
    method: "GET",
    credentials: "include",
    headers: getAuthHeaders(),
  });

  if (!response.ok) {
    const errorPayload = await response.json().catch(() => ({}));
    throw new Error(errorPayload.detail || `Company search failed (${response.status}).`);
  }

  const data = await response.json();
  if (Array.isArray(data)) return data;
  return Array.isArray(data.results) ? data.results : [];
}

export async function resolveResearchPayload({
  rawQuery,
  raw_ticker,
  ticker,
  selectedResult = null,
  activeMarket,
  market,
  period = "6mo",
  riskTolerance = "Moderate",
} = {}) {
  const effectiveMarket = normalizeTickerInput(activeMarket || market || "NSE");

  // If the user explicitly clicked a search result item, trust its ticker and market
  if (selectedResult && (selectedResult.ticker || selectedResult.symbol)) {
    const chosenSym = selectedResult.ticker || selectedResult.symbol;
    return {
      ticker: stripExchangeSuffix(chosenSym),
      market: normalizeTickerInput(selectedResult.market || selectedResult.exchange || effectiveMarket),
      period,
      riskTolerance,
    };
  }

  const inputCandidate = rawQuery ?? raw_ticker ?? ticker ?? "";
  const cleaned = normalizeTickerInput(inputCandidate);
  if (!cleaned) {
    throw new Error("Enter a company name or ticker symbol before running research.");
  }

  let resolvedTicker = stripExchangeSuffix(cleaned);
  let resolvedMarket = effectiveMarket;

  // Resolve company names (e.g. "Reliance Industries" or "Microsoft") via search
  const looksLikePlainTicker = /^[A-Z0-9.-]{1,15}$/.test(cleaned) && !cleaned.includes(" ");
  if (!looksLikePlainTicker) {
    const matches = await searchMarketCompanies(cleaned, {
      market: resolvedMarket,
      limit: 6,
    });
    const preferredMatch =
      matches.find((item) => {
        const itemMkt = normalizeTickerInput(item.market || item.exchange);
        return itemMkt === resolvedMarket || itemMkt.includes(resolvedMarket);
      }) || matches[0];

    const matchedSym = preferredMatch?.ticker || preferredMatch?.symbol;
    if (!matchedSym) {
      throw new Error(
        `No matching ticker found for "${inputCandidate}". Pick a matching company from search suggestions.`
      );
    }

    resolvedTicker = stripExchangeSuffix(matchedSym);
    resolvedMarket = normalizeTickerInput(
      preferredMatch.market || preferredMatch.exchange || resolvedMarket
    );
  }

  return {
    ticker: resolvedTicker,
    market: resolvedMarket,
    period,
    riskTolerance,
  };
}

export async function runStockResearch(params = {}) {
  const payload = await resolveResearchPayload(params);

  const url = buildUrl("/api/research/run");
  const response = await fetch(url, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...getAuthHeaders(),
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorPayload = await response.json().catch(() => ({}));
    throw new Error(errorPayload.detail || `Research run failed (${response.status}).`);
  }

  const result = await response.json();
  return {
    ...result,
    resolvedPayload: payload,
  };
}