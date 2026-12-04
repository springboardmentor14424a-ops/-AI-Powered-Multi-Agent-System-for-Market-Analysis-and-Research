import React, { useEffect, useRef, useState } from "react";
import { IconSearch } from "./Icons";
import { marketApi } from "../api";
import type { Market, StockSearchResult } from "../types";

interface StockSearchProps {
  onSelectStock: (stock: StockSearchResult) => void;
  selectedStock?: StockSearchResult | null;
}

export function StockSearch({ onSelectStock, selectedStock }: StockSearchProps) {
  const [query, setQuery] = useState("");
  const [market, setMarket] = useState<string>("ALL");
  const [results, setResults] = useState<StockSearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const wrapperRef = useRef<HTMLDivElement>(null);

  // Close suggestions when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // Debounced search query
  useEffect(() => {
    const term = query.trim();
    if (!term) {
      setResults([]);
      setOpen(false);
      return;
    }

    let isSubscribed = true;
    setLoading(true);

    const timeout = setTimeout(async () => {
      try {
        const data = await marketApi.search(term, market);
        if (isSubscribed) {
          setResults(data);
          setOpen(true);
          setSelectedIndex(-1);
        }
      } catch (err) {
        if (isSubscribed) setResults([]);
      } finally {
        if (isSubscribed) setLoading(false);
      }
    }, 250);

    return () => {
      isSubscribed = false;
      clearTimeout(timeout);
    };
  }, [query, market]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (!open || results.length === 0) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev < results.length - 1 ? prev + 1 : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev > 0 ? prev - 1 : results.length - 1));
    } else if (e.key === "Enter" && selectedIndex >= 0) {
      e.preventDefault();
      const stock = results[selectedIndex];
      onSelectStock(stock);
      setOpen(false);
      setQuery("");
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const handleSelect = (stock: StockSearchResult) => {
    onSelectStock(stock);
    setOpen(false);
    setQuery("");
  };

  return (
    <div className="stock-search-container" ref={wrapperRef}>
      <div className="search-input-wrapper">
        <IconSearch size={18} className="search-icon" />
        <input
          type="text"
          className="search-input"
          placeholder="Search stocks by ticker or company name (e.g. NVDA, RELIANCE, TCS, AAPL)..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onFocus={() => {
            if (results.length > 0) setOpen(true);
          }}
          onKeyDown={handleKeyDown}
        />
        {loading && <div className="search-spinner" />}

        <div className="search-market-select-wrap">
          <select
            className="search-market-select"
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            aria-label="Filter market"
          >
            <option value="ALL">All Markets</option>
            <option value="NSE">NSE (India)</option>
            <option value="BSE">BSE (India)</option>
            <option value="NASDAQ">NASDAQ (US)</option>
            <option value="NYSE">NYSE (US)</option>
          </select>
        </div>
      </div>

      {open && results.length > 0 && (
        <ul className="search-dropdown-menu" role="listbox">
          {results.map((item, index) => {
            const isHighlighted = index === selectedIndex;
            return (
              <li
                key={`${item.market}:${item.ticker}`}
                role="option"
                aria-selected={isHighlighted}
                className={`search-dropdown-item ${isHighlighted ? "highlighted" : ""}`}
                onClick={() => handleSelect(item)}
                onMouseEnter={() => setSelectedIndex(index)}
              >
                <div className="search-item-info">
                  <span className="search-item-name">{item.company_name}</span>
                  <div className="search-item-tags">
                    <span className="search-item-ticker">{item.ticker}</span>
                    <span className={`search-item-market-badge market-${item.market.toLowerCase()}`}>
                      {item.market}
                    </span>
                    {item.sector && <span className="search-item-sector">{item.sector}</span>}
                  </div>
                </div>
                <div className="search-item-arrow">→</div>
              </li>
            );
          })}
        </ul>
      )}

      {open && query.trim() && !loading && results.length === 0 && (
        <div className="search-dropdown-menu empty-state">
          <p>No matching stocks found for "{query}". Try searching by symbol or official name.</p>
        </div>
      )}
    </div>
  );
}
