import React from "react";
import { IconStar, IconTrendingDown, IconTrendingUp } from "./Icons";
import type { CompanyProfile, Market } from "../types";

interface StockHeaderProps {
  profile: CompanyProfile | null;
  ticker: string;
  market: Market;
  companyName: string;
  isWatchlisted: boolean;
  onToggleWatchlist: () => void;
  watchlistLoading?: boolean;
}

export function formatCurrency(amount: number | null | undefined, market: Market, decimals = 2): string {
  if (amount == null || isNaN(amount)) return "—";
  const sym = market === "US" ? "$" : "₹";
  return `${sym}${amount.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;
}

export function formatCompact(amount: number | null | undefined, market: Market): string {
  if (amount == null || isNaN(amount)) return "—";
  const sym = market === "US" ? "$" : "₹";
  const formatted = Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(amount);
  return `${sym}${formatted}`;
}

export function StockHeader({
  profile,
  ticker,
  market,
  companyName,
  isWatchlisted,
  onToggleWatchlist,
  watchlistLoading = false,
}: StockHeaderProps) {
  const currentPrice = profile?.current_price ?? null;
  const dayHigh = profile?.day_high ?? profile?.fifty_two_week_high ?? null;
  const dayLow = profile?.day_low ?? profile?.fifty_two_week_low ?? null;
  const volume = profile?.volume ?? null;
  const marketCap = profile?.market_cap ?? null;

  // Calculate day change if we have price and day low/high or previous close
  // When day change is known or simulated from daily range:
  const dayChange = (dayHigh != null && dayLow != null && currentPrice != null)
    ? currentPrice - dayLow
    : null;
  const changePercent = dayChange != null && currentPrice != null && currentPrice > 0
    ? (dayChange / (currentPrice - dayChange)) * 100
    : null;

  const isPositive = (changePercent ?? 0) >= 0;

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
          </div>
        </div>

        {/* Right Side: Big Price & Change Indicator */}
        <div className="stock-price-group">
          <div className="stock-current-price">
            {formatCurrency(currentPrice, market)}
          </div>
          {changePercent != null && (
            <div className={`price-change-pill ${isPositive ? "positive" : "negative"}`}>
              {isPositive ? <IconTrendingUp size={16} /> : <IconTrendingDown size={16} />}
              <span>
                {isPositive ? "+" : ""}
                {dayChange != null ? (market === "US" ? `$${dayChange.toFixed(2)}` : `₹${dayChange.toFixed(2)}`) : ""}
                {" "}({isPositive ? "+" : ""}{changePercent.toFixed(2)}%)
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
          <span className="metric-label">Volume</span>
          <span className="metric-value">
            {volume ? Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(volume) : "—"}
          </span>
        </div>

        <div className="metric-cell">
          <span className="metric-label">Day High</span>
          <span className="metric-value">{formatCurrency(dayHigh, market)}</span>
        </div>

        <div className="metric-cell">
          <span className="metric-label">Day Low</span>
          <span className="metric-value">{formatCurrency(dayLow, market)}</span>
        </div>

        <div className="metric-cell">
          <span className="metric-label">52W Range</span>
          <span className="metric-value">
            {formatCurrency(profile?.fifty_two_week_low, market)} - {formatCurrency(profile?.fifty_two_week_high, market)}
          </span>
        </div>
      </div>
    </div>
  );
}
