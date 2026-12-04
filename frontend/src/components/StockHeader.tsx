import React from "react";
import { IconStar, IconTrendingDown, IconTrendingUp } from "./Icons";
import type { CompanyProfile, Market, PricePoint, TechnicalAnalysis } from "../types";

interface StockHeaderProps {
  profile: CompanyProfile | null;
  ticker: string;
  market: Market;
  companyName: string;
  priceRows?: PricePoint[];
  technicalAnalysis?: TechnicalAnalysis | null;
  isWatchlisted: boolean;
  onToggleWatchlist: () => void;
  watchlistLoading?: boolean;
}

export function formatCurrency(amount: number | null | undefined, market: Market, decimals = 2): string {
  if (amount == null || isNaN(amount)) return "—";
  const sym = market === "US" || market === "NASDAQ" || market === "NYSE" ? "$" : "₹";
  return `${sym}${amount.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;
}

export function formatCompact(amount: number | null | undefined, market: Market): string {
  if (amount == null || isNaN(amount)) return "—";
  const sym = market === "US" || market === "NASDAQ" || market === "NYSE" ? "$" : "₹";
  const formatted = Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(amount);
  return `${sym}${formatted}`;
}

export function StockHeader({
  profile,
  ticker,
  market,
  companyName,
  priceRows = [],
  technicalAnalysis = null,
  isWatchlisted,
  onToggleWatchlist,
  watchlistLoading = false,
}: StockHeaderProps) {
  const latestRow = priceRows.length > 0 ? priceRows[priceRows.length - 1] : null;
  const prevRow = priceRows.length > 1 ? priceRows[priceRows.length - 2] : null;

  const currentPrice = latestRow?.close ?? technicalAnalysis?.indicators.last_close ?? null;
  const dayHigh = latestRow?.high ?? null;
  const dayLow = latestRow?.low ?? null;
  const volume = latestRow?.volume ?? null;
  const marketCap = profile?.market_cap ?? null;
  const high52w = technicalAnalysis?.trend_metrics.high_52w ?? technicalAnalysis?.trend_metrics.period_high ?? null;
  const low52w = technicalAnalysis?.trend_metrics.low_52w ?? technicalAnalysis?.trend_metrics.period_low ?? null;

  const dayChange =
    currentPrice != null && prevRow?.close != null ? currentPrice - prevRow.close : null;
  const changePercent =
    dayChange != null && prevRow?.close ? (dayChange / prevRow.close) * 100 : null;
  const isPositive = (changePercent ?? 0) >= 0;
  const sym = market === "US" || market === "NASDAQ" || market === "NYSE" ? "$" : "₹";

  return (
    <div className="stock-hero-banner">
      <div className="stock-hero-main-row">
        {/* Left Side: Ticker, Name, Market Badge, Watchlist Button */}
        <div className="stock-identity-group">
          <div className="stock-title-row">
            <h2 className="stock-ticker-title">{ticker}</h2>
            <button
              type="button"
              className={`watchlist-star-btn ${isWatchlisted ? "active" : ""}`}
              onClick={onToggleWatchlist}
              disabled={watchlistLoading}
              title={isWatchlisted ? "Remove from watchlist" : "Add to watchlist"}
              aria-label="Toggle Watchlist"
            >
              <IconStar
                size={20}
                fill={isWatchlisted ? "#10b981" : "none"}
                className={isWatchlisted ? "star-active" : "star-inactive"}
              />
            </button>
            <span className={`market-tag market-${market.toLowerCase()}`}>{market}</span>
          </div>

          <div className="stock-subtitle-row">
            <span className="stock-company-name">{profile?.company_name || companyName}</span>
            {profile?.sector && <span className="stock-sector-pill">{profile.sector}</span>}
            {profile?.industry && <span className="stock-sector-pill">{profile.industry}</span>}
            {profile?.country && <span className="stock-sector-pill">{profile.country}</span>}
          </div>
        </div>

        {/* Right Side: Big Price & Change Indicator */}
        <div className="stock-price-group">
          <div className="stock-current-price">{formatCurrency(currentPrice, market)}</div>
          {changePercent != null && (
            <div className={`price-change-pill ${isPositive ? "positive" : "negative"}`}>
              {isPositive ? <IconTrendingUp size={16} /> : <IconTrendingDown size={16} />}
              <span>
                {isPositive ? "+" : ""}
                {dayChange != null ? `${sym}${dayChange.toFixed(2)}` : ""} ({isPositive ? "+" : ""}
                {changePercent.toFixed(2)}%)
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Metrics Bar */}
      <div className="stock-metrics-bar">
        <div className="metric-cell">
          <span className="metric-label">Market Cap</span>
          <span className="metric-value">{formatCompact(marketCap, market)}</span>
        </div>

        <div className="metric-cell">
          <span className="metric-label">Latest Volume</span>
          <span className="metric-value">
            {volume != null
              ? Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(volume)
              : "—"}
          </span>
        </div>

        <div className="metric-cell">
          <span className="metric-label">Session High</span>
          <span className="metric-value">{formatCurrency(dayHigh, market)}</span>
        </div>

        <div className="metric-cell">
          <span className="metric-label">Session Low</span>
          <span className="metric-value">{formatCurrency(dayLow, market)}</span>
        </div>

        <div className="metric-cell">
          <span className="metric-label">52W Range</span>
          <span className="metric-value">
            {formatCurrency(low52w, market)} - {formatCurrency(high52w, market)}
          </span>
        </div>
      </div>
    </div>
  );
}
