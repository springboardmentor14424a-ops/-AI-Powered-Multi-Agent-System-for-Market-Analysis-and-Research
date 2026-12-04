import React from "react";
import { IconChevronLeft, IconChevronRight, IconSearch, IconStar, IconTrash } from "./Icons";
import type { StockSearchResult, WatchlistItem } from "../types";

interface WatchlistSidebarProps {
  isOpen: boolean;
  onToggleOpen: () => void;
  watchlist: WatchlistItem[];
  searchHistoryCount: number;
  onOpenSearchHistory: () => void;
  onSelectStock: (stock: StockSearchResult) => void;
  onRemoveFromWatchlist: (id: number) => void;
}

export function WatchlistSidebar({
  isOpen,
  onToggleOpen,
  watchlist,
  searchHistoryCount,
  onOpenSearchHistory,
  onSelectStock,
  onRemoveFromWatchlist,
}: WatchlistSidebarProps) {
  return (
    <div className={`watchlist-drawer-shell ${isOpen ? "open" : "collapsed"}`}>
      <button
        type="button"
        className="watchlist-edge-toggle"
        onClick={onToggleOpen}
        aria-expanded={isOpen}
        aria-label={isOpen ? "Close Watchlist panel" : "Open Watchlist panel"}
        title={isOpen ? "Slide panel closed" : "Open Watchlist panel"}
      >
        {isOpen ? <IconChevronRight size={16} /> : <IconChevronLeft size={16} />}
      </button>

      <aside className="watchlist-sidebar-panel" aria-hidden={!isOpen}>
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
              <span className="empty-subhint">Search a stock and click the star icon to monitor it here.</span>
            </div>
          ) : (
            <ul className="watchlist-items-list">
              {watchlist.map((item) => (
                <li
                  key={item.id}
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

                  <button
                    type="button"
                    className="item-delete-btn"
                    title="Remove from watchlist"
                    aria-label={`Remove ${item.ticker} from watchlist`}
                    onClick={(e) => {
                      e.stopPropagation();
                      onRemoveFromWatchlist(item.id);
                    }}
                  >
                    <IconTrash size={14} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Shortcut to Dedicated Search History Section */}
        <div className="panel-box recents-box">
          <div className="panel-box-header">
            <div className="header-left">
              <IconSearch size={16} className="header-star" />
              <h3 className="panel-title">Search History</h3>
            </div>
            <span className="panel-count-pill">{searchHistoryCount}</span>
          </div>
          <p className="empty-subhint">
            All searched companies are logged in the dedicated Search History section.
          </p>
          <button
            type="button"
            className="btn-open-history-section"
            onClick={onOpenSearchHistory}
          >
            Open Search History →
          </button>
        </div>
      </aside>
    </div>
  );
}
