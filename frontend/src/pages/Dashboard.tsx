import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { marketApi, preferencesApi, researchApi, watchlistApi } from "../api";
import { useAuth } from "../auth";
import { AgentConsoleView } from "../components/AgentConsoleView";
import { FundamentalTrends } from "../components/FundamentalTrends";
import { InteractiveChart } from "../components/InteractiveChart";
import { KeyRatiosGrid } from "../components/KeyRatiosGrid";
import { Sidebar } from "../components/Sidebar";
import { StockHeader } from "../components/StockHeader";
import { StockSearch } from "../components/StockSearch";
import { ThemeToggle } from "../components/ThemeToggle";
import { UserSettingsView } from "../components/UserSettingsView";
import { WatchlistSidebar } from "../components/WatchlistSidebar";
import type {
  ActiveNavTab,
  CompanyProfile,
  FundamentalAnalysis,
  Market,
  PriceHistoryResponse,
  ResearchTask,
  StockSearchResult,
  UserPreferences,
  WatchlistItem,
} from "../types";

const RECENT_SEARCHES_KEY = "stock_analyst_recent_searches_v1";

export default function Dashboard() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  // Navigation tab state
  const [activeTab, setActiveTab] = useState<ActiveNavTab>("research");

  // Selected stock state
  const [selectedStock, setSelectedStock] = useState<StockSearchResult>({
    ticker: "NVDA",
    market: "US",
    company_name: "NVIDIA Corporation",
  });

  // Selected period for historical price chart
  const [period, setPeriod] = useState<string>("1 year");

  // Live data states
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [pricesData, setPricesData] = useState<PriceHistoryResponse | null>(null);
  const [fundamentals, setFundamentals] = useState<FundamentalAnalysis | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [tasks, setTasks] = useState<ResearchTask[]>([]);
  const [preferences, setPreferences] = useState<UserPreferences | null>(null);

  // Loading states
  const [loadingStockData, setLoadingStockData] = useState(false);
  const [loadingPrices, setLoadingPrices] = useState(false);
  const [watchlistUpdating, setWatchlistUpdating] = useState(false);

  // Recent Searches state
  const [recentSearches, setRecentSearches] = useState<StockSearchResult[]>(() => {
    try {
      const saved = localStorage.getItem(RECENT_SEARCHES_KEY);
      if (saved) return JSON.parse(saved);
    } catch {}
    return [
      { ticker: "NVDA", market: "US", company_name: "NVIDIA Corporation" },
      { ticker: "TCS", market: "NSE", company_name: "Tata Consultancy Services" },
      { ticker: "RELIANCE", market: "BSE", company_name: "Reliance Industries Ltd" },
    ];
  });

  // Load Initial User Watchlist & Preferences
  const loadWatchlist = useCallback(async () => {
    try {
      const items = await watchlistApi.list();
      setWatchlist(items);
    } catch {}
  }, []);

  const loadTasks = useCallback(async () => {
    try {
      const items = await researchApi.list();
      setTasks(items);
    } catch {}
  }, []);

  const loadPreferences = useCallback(async () => {
    try {
      const prefs = await preferencesApi.get();
      setPreferences(prefs);
    } catch {}
  }, []);

  useEffect(() => {
    loadWatchlist();
    loadTasks();
    loadPreferences();
  }, [loadWatchlist, loadTasks, loadPreferences]);

  // Periodic poll for research tasks while any task is active
  const hasActiveTasks = tasks.some((t) => t.status === "pending" || t.status === "processing");
  useEffect(() => {
    if (!hasActiveTasks) return;
    const interval = setInterval(loadTasks, 2500);
    return () => clearInterval(interval);
  }, [hasActiveTasks, loadTasks]);

  // Load stock details whenever selectedStock changes
  useEffect(() => {
    let isSubscribed = true;
    setLoadingStockData(true);

    const { market, ticker } = selectedStock;

    // Fetch Profile and Fundamentals concurrently
    Promise.allSettled([
      marketApi.getProfile(market, ticker),
      marketApi.getFundamentals(market, ticker),
    ]).then(([profileRes, fundamentalsRes]) => {
      if (!isSubscribed) return;
      if (profileRes.status === "fulfilled") {
        setProfile(profileRes.value);
      } else {
        setProfile(null);
      }

      if (fundamentalsRes.status === "fulfilled") {
        setFundamentals(fundamentalsRes.value);
      } else {
        setFundamentals(null);
      }
      setLoadingStockData(false);
    });

    return () => {
      isSubscribed = false;
    };
  }, [selectedStock.ticker, selectedStock.market]);

  // Load price chart data when selectedStock or period changes
  useEffect(() => {
    let isSubscribed = true;
    setLoadingPrices(true);

    marketApi
      .getPrices(selectedStock.market, selectedStock.ticker, period)
      .then((data) => {
        if (isSubscribed) {
          setPricesData(data);
          setLoadingPrices(false);
        }
      })
      .catch(() => {
        if (isSubscribed) {
          setPricesData(null);
          setLoadingPrices(false);
        }
      });

    return () => {
      isSubscribed = false;
    };
  }, [selectedStock.ticker, selectedStock.market, period]);

  // Stock selection handler
  const handleSelectStock = (stock: StockSearchResult) => {
    setSelectedStock(stock);
    if (activeTab !== "research") {
      setActiveTab("research");
    }

    // Add to recent searches (deduplicated, max 6 items)
    setRecentSearches((prev) => {
      const filtered = prev.filter(
        (s) => !(s.ticker.toUpperCase() === stock.ticker.toUpperCase() && s.market === stock.market)
      );
      const updated = [stock, ...filtered].slice(0, 6);
      try {
        localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify(updated));
      } catch {}
      return updated;
    });
  };

  const handleClearRecentSearches = () => {
    setRecentSearches([]);
    try {
      localStorage.removeItem(RECENT_SEARCHES_KEY);
    } catch {}
  };

  // Watchlist Toggle
  const isWatchlisted = watchlist.some(
    (item) =>
      item.ticker.toUpperCase() === selectedStock.ticker.toUpperCase() &&
      item.market === selectedStock.market
  );

  const handleToggleWatchlist = async () => {
    setWatchlistUpdating(true);
    try {
      if (isWatchlisted) {
        await watchlistApi.remove(selectedStock.ticker, selectedStock.market);
        setWatchlist((prev) =>
          prev.filter(
            (item) =>
              !(
                item.ticker.toUpperCase() === selectedStock.ticker.toUpperCase() &&
                item.market === selectedStock.market
              )
          )
        );
      } else {
        const added = await watchlistApi.add({
          ticker: selectedStock.ticker,
          market: selectedStock.market,
          company_name: profile?.company_name || selectedStock.company_name,
        });
        setWatchlist((prev) => [added, ...prev]);
      }
    } catch (err: any) {
      alert(err.message || "Failed to update watchlist.");
    } finally {
      setWatchlistUpdating(false);
    }
  };

  const handleRemoveFromWatchlist = async (ticker: string, market: Market) => {
    try {
      await watchlistApi.remove(ticker, market);
      setWatchlist((prev) =>
        prev.filter((item) => !(item.ticker.toUpperCase() === ticker.toUpperCase() && item.market === market))
      );
    } catch (err: any) {
      alert(err.message || "Failed to remove item.");
    }
  };

  return (
    <div className="aegis-dashboard-layout">
      {/* 1. Left Sidebar Navigation */}
      <Sidebar
        activeTab={activeTab}
        onTabChange={(t) => setActiveTab(t)}
        watchlistCount={watchlist.length}
      />

      {/* 2. Main Middle Workspace */}
      <div className="aegis-main-scrollable">
        {/* Top Navbar Header */}
        <header className="aegis-top-header">
          <div className="header-search-flex">
            <StockSearch
              onSelectStock={handleSelectStock}
              selectedStock={selectedStock}
            />
          </div>

          <div className="header-user-actions">
            <ThemeToggle />
            <div className="user-profile-badge">
              <div className="user-avatar-circle">
                {user?.full_name ? user.full_name[0].toUpperCase() : "U"}
              </div>
              <span className="user-display-name">{user?.full_name}</span>
            </div>

            <button
              type="button"
              className="btn-header-logout"
              onClick={logout}
              title="Sign out of Stock Analyst"
            >
              Sign out
            </button>
          </div>
        </header>

        {/* Dynamic Tab Body */}
        <main className="aegis-view-content">
          {activeTab === "research" && (
            <div className="research-tab-view">
              {/* Header Title Section */}
              <div className="view-intro-bar">
                <h2 className="view-main-title">Stock Research &amp; Multi-Agent Analytics</h2>
                <p className="view-main-subtitle">
                  Analyze fundamental ratios, technical indicator momentum, and downside solvency risk with pre-trained AI agents.
                </p>
              </div>

              {/* Stock Banner Card */}
              <StockHeader
                profile={profile}
                ticker={selectedStock.ticker}
                market={selectedStock.market}
                companyName={selectedStock.company_name}
                isWatchlisted={isWatchlisted}
                onToggleWatchlist={handleToggleWatchlist}
                watchlistLoading={watchlistUpdating}
              />

              {/* Key Financial Ratios Card Grid */}
              <KeyRatiosGrid
                ratios={fundamentals?.ratios || []}
                market={selectedStock.market}
                fiscalCurrency={fundamentals?.fiscal_currency}
                loading={loadingStockData}
              />

              {/* Interactive Price History Chart with Indicator Overlays */}
              <InteractiveChart
                rows={pricesData?.rows || []}
                market={selectedStock.market}
                period={period}
                onPeriodChange={(p) => setPeriod(p)}
                loading={loadingPrices}
              />

              {/* Detailed Fundamental Statements & Peer Benchmark */}
              <FundamentalTrends
                analysis={fundamentals}
                market={selectedStock.market}
                loading={loadingStockData}
              />
            </div>
          )}

          {activeTab === "watchlist" && (
            <div className="watchlist-tab-view">
              <div className="view-intro-bar">
                <h2 className="view-main-title">Saved Watchlist Portfolio</h2>
                <p className="view-main-subtitle">
                  Real-time monitoring across your preferred NSE, BSE, and US equities.
                </p>
              </div>

              {watchlist.length === 0 ? (
                <div className="empty-portfolio-state">
                  <h3>Your watchlist is currently empty.</h3>
                  <p>Search for any company and click the star icon to save it for immediate tracking.</p>
                </div>
              ) : (
                <div className="watchlist-grid">
                  {watchlist.map((item) => (
                    <div
                      key={`${item.market}:${item.ticker}`}
                      className="watchlist-card-large"
                      onClick={() => handleSelectStock(item)}
                    >
                      <div className="card-top">
                        <span className="card-ticker">{item.ticker}</span>
                        <span className={`market-pill market-${item.market.toLowerCase()}`}>{item.market}</span>
                      </div>
                      <div className="card-company">{item.company_name}</div>
                      <div className="card-footer-row">
                        <span className="view-link">Analyze Stock →</span>
                        <button
                          type="button"
                          className="btn-trash-card"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleRemoveFromWatchlist(item.ticker, item.market);
                          }}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "agents" && (
            <AgentConsoleView
              currentStock={selectedStock}
              tasks={tasks}
              onRefreshTasks={loadTasks}
              onSelectTask={(task) => {
                setSelectedStock({
                  ticker: task.ticker,
                  market: task.market,
                  company_name: task.company_name,
                });
              }}
            />
          )}

          {activeTab === "settings" && user && (
            <UserSettingsView
              user={user}
              preferences={preferences}
              onUpdatePreferences={(updated) => setPreferences(updated)}
            />
          )}
        </main>
      </div>

      {/* 3. Right-Hand Watchlist & Recent Searches Panel */}
      <WatchlistSidebar
        watchlist={watchlist}
        recentSearches={recentSearches}
        onSelectStock={handleSelectStock}
        onRemoveFromWatchlist={handleRemoveFromWatchlist}
        onClearRecentSearches={handleClearRecentSearches}
      />
    </div>
  );
}
