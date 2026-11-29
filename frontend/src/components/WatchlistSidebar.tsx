import React from "react";
import { IconStar, IconTrash } from "./Icons";
import type { Market, StockSearchResult, WatchlistItem } from "../types";

interface WatchlistSidebarProps {
  watchlist: WatchlistItem[];
  recentSearches: StockSearchResult[];
  onSelectStock: (stock: StockSearchResult) => void;
  onRemoveFromWatchlist: (ticker: string, market: Market) => void;
  onClearRecentSearches: () => void;
  loading?: boolean;
}

export function WatchlistSidebar({
  watchlist,
  recentSearches,
  onSelectStock,
  onRemoveFromWatchlist,
  onClearRecentSearches,
  loading = false,
}: WatchlistSidebarProps) {
  return (
    <aside className="watchlist-sidebar-panel">
      {/* Watchlist Section */}
      <div className="panel-box watchlist-box">
        <div className="panel-box-header">
          <div className="header-left">
            <IconStar size={18} fill="#f59e0b" stroke="#f59e0b" className="header-star" />
            <h3 className="panel-title">Saved Watchlist</h3>
          </div>
          <span className="panel-count-pill">{watchlist.length}</span>
        </div>

        {watchlist.length === 0 ? (
          <div className="empty-panel-body">
            <p className="empty-hint">No saved securities yet.</p>
            <span className="empty-subhint">Click the star icon on any stock header to monitor.</span>
          </div>
        ) : (
          <ul className="watchlist-items-list">
            {watchlist.map((item) => {
              const isPositive = (item.change_percent ?? 0) >= 0;
              const sym = item.market === "US" ? "$" : "₹";
              return (
                <li
                  key={`${item.market}:${item.ticker}`}
                  className="watchlist-row"
                  onClick={() =>
                    onSelectStock({
                      ticker: item.ticker,
                      market: item.market,
                      company_name: item.company_name,
                    })
                  }
                >
                  <div className="watchlist-row-info">
                    <div className="watchlist-ticker-line">
                      <span className="item-ticker">{item.ticker}</span>
                      <span className={`item-market-tag market-${item.market.toLowerCase()}`}>
                        {item.market}
                      </span>
                    </div>
                    <span className="item-name">{item.company_name}</span>
                  </div>

                  <div className="watchlist-row-pricing">
                    {item.latest_price != null && (
                      <span className="item-price">
                        {sym}{item.latest_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </span>
                    )}
                    {item.change_percent != null && (
                      <span className={`item-change ${isPositive ? "up" : "down"}`}>
                        {isPositive ? "+" : ""}{item.change_percent.toFixed(2)}%
                      </span>
                    )}
                  </div>

                  <button
                    type="button"
                    className="item-delete-btn"
                    title="Remove from watchlist"
                    aria-label={`Remove ${item.ticker} from watchlist`}
                    onClick={(e) => {
                      e.stopPropagation();
                      onRemoveFromWatchlist(item.ticker, item.market);
                    }}
                  >
                    <IconTrash size={14} />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Recent Searches Section */}
      <div className="panel-box recents-box">
        <div className="panel-box-header">
          <div className="header-left">
            <span className="recents-clock-icon">🕒</span>
            <h3 className="panel-title">Recent Searches</h3>
          </div>
          {recentSearches.length > 0 && (
            <button
              type="button"
              className="recents-clear-btn"
              onClick={onClearRecentSearches}
            >
              Clear
            </button>
          )}
        </div>

        {recentSearches.length === 0 ? (
          <p className="empty-hint">Your recent searches will appear here.</p>
        ) : (
          <div className="recent-chips-container">
            {recentSearches.map((stock) => (
              <button
                key={`${stock.market}:${stock.ticker}`}
                type="button"
                className="recent-chip-btn"
                onClick={() => onSelectStock(stock)}
                title={stock.company_name}
              >
                <span className="chip-ticker">{stock.ticker}</span>
                <span className="chip-market">{stock.market}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
}
