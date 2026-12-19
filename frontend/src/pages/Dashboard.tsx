import React, { useCallback, useEffect, useState } from "react";
import { marketApi, preferencesApi, researchApi, watchlistApi } from "../api";
import { useAuth } from "../auth";
import { AgentConsoleView } from "../components/AgentConsoleView";
import { FundamentalTrends } from "../components/FundamentalTrends";
import {
  IconActivity,
  IconBarChart,
  IconChevronLeft,
  IconChevronRight,
  IconCpu,
  IconDownload,
  IconPrinter,
  IconSearch,
  IconShield,
  IconStar,
  IconTrash,
} from "../components/Icons";
import { InteractiveChart } from "../components/InteractiveChart";
import { KeyRatiosGrid } from "../components/KeyRatiosGrid";
import { MarketDataDetails } from "../components/MarketDataDetails";
import { NewsSentimentPanel } from "../components/NewsSentimentPanel";
import { RiskAnalysisPanel } from "../components/RiskAnalysisPanel";
import { Sidebar } from "../components/Sidebar";
import { StockHeader } from "../components/StockHeader";
import { StockSearch } from "../components/StockSearch";
import { TechnicalAnalysisPanel } from "../components/TechnicalAnalysisPanel";
import { ThemeToggle } from "../components/ThemeToggle";
import { UserSettingsView } from "../components/UserSettingsView";
import { WatchlistSidebar } from "../components/WatchlistSidebar";
import { buildDashboardReportMarkdown, safeFileStem, triggerBlobDownload } from "../utils/reportExport";
import type {
  ActiveNavTab,
  AgentWorkspaceTab,
  CompanyProfile,
  DataRetrievalLogItem,
  FinancialsResponse,
  FundamentalAnalysis,
  NewsSentimentAnalysis,
  PriceHistoryResponse,
  ResearchTask,
  RiskAnalysis,
  SearchHistoryEntry,
  StockSearchResult,
  TechnicalAnalysisResponse,
  UserPreferences,
  WatchlistItem,
} from "../types";

const SEARCH_HISTORY_KEY = "stock_analyst_search_history_v1";

const AGENT_WORKSPACE_LABELS: Record<AgentWorkspaceTab, string> = {
  overview: "Overview",
  fundamentals: "Fundamental Agent",
  technical: "Technical Agent",
  risk: "Risk Agent",
  sentiment: "Sentiment Agent",
  data: "Market Data & Logs",
};

export default function Dashboard() {
  const { user, logout } = useAuth();

  // Navigation & drawer state
  const [activeTab, setActiveTab] = useState<ActiveNavTab>("research");
  const [activeAgentView, setActiveAgentView] = useState<AgentWorkspaceTab>("overview");
  const [watchlistOpen, setWatchlistOpen] = useState<boolean>(false);

  // Selected stock starts empty until the user searches and selects a company
  const [selectedStock, setSelectedStock] = useState<StockSearchResult | null>(null);

  // Selected period for historical price chart & technical analysis
  const [period, setPeriod] = useState<string>("1 year");

  // Live data states
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [pricesData, setPricesData] = useState<PriceHistoryResponse | null>(null);
  const [technicalData, setTechnicalData] = useState<TechnicalAnalysisResponse | null>(null);
  const [technicalError, setTechnicalError] = useState<string | null>(null);
  const [financials, setFinancials] = useState<FinancialsResponse | null>(null);
  const [fundamentals, setFundamentals] = useState<FundamentalAnalysis | null>(null);
  const [riskAnalysis, setRiskAnalysis] = useState<RiskAnalysis | null>(null);
  const [riskError, setRiskError] = useState<string | null>(null);
  const [newsSentiment, setNewsSentiment] = useState<NewsSentimentAnalysis | null>(null);
  const [newsError, setNewsError] = useState<string | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [tasks, setTasks] = useState<ResearchTask[]>([]);
  const [retrievals, setRetrievals] = useState<DataRetrievalLogItem[]>([]);
  const [preferences, setPreferences] = useState<UserPreferences | null>(null);

  // Loading states
  const [loadingStockData, setLoadingStockData] = useState(false);
  const [loadingPrices, setLoadingPrices] = useState(false);
  const [pricesError, setPricesError] = useState<string | null>(null);
  const [loadingTechnical, setLoadingTechnical] = useState(false);
  const [loadingRisk, setLoadingRisk] = useState(false);
  const [loadingNews, setLoadingNews] = useState(false);
  const [watchlistUpdating, setWatchlistUpdating] = useState(false);

  // Dedicated Search History state (persisted per browser, starts empty without hardcoded stocks)
  const [searchHistory, setSearchHistory] = useState<SearchHistoryEntry[]>(() => {
    try {
      const saved = localStorage.getItem(SEARCH_HISTORY_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) return parsed;
      }
    } catch {}
    return [];
  });

  // Load Initial User Watchlist, Tasks, Retrievals & Preferences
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

  const loadRetrievals = useCallback(async () => {
    try {
      const items = await marketApi.getRetrievals();
      setRetrievals(items);
    } catch {}
  }, []);

  const loadPreferences = useCallback(async () => {
    try {
      const prefs = await preferencesApi.get();
      setPreferences(prefs);
      if (prefs.analysis_period) {
        setPeriod(prefs.analysis_period);
      }
    } catch {}
  }, []);

  useEffect(() => {
    loadWatchlist();
    loadTasks();
    loadRetrievals();
    loadPreferences();
  }, [loadWatchlist, loadTasks, loadRetrievals, loadPreferences]);

  // Periodic poll for research tasks while any task is active
  const hasActiveTasks = tasks.some((t) => t.status === "pending" || t.status === "processing");
  useEffect(() => {
    if (!hasActiveTasks) return;
    const interval = setInterval(loadTasks, 2500);
    return () => clearInterval(interval);
  }, [hasActiveTasks, loadTasks]);

  // Load stock profile, financials, and fundamentals only after a company is searched/selected
  useEffect(() => {
    if (!selectedStock) {
      setProfile(null);
      setFundamentals(null);
      setFinancials(null);
      setLoadingStockData(false);
      return;
    }

    let isSubscribed = true;
    setLoadingStockData(true);

    const { market, ticker } = selectedStock;

    Promise.allSettled([
      marketApi.getProfile(market, ticker),
      marketApi.getFundamentals(market, ticker),
      marketApi.getFinancials(market, ticker),
    ]).then(([profileRes, fundamentalsRes, financialsRes]) => {
      if (!isSubscribed) return;
      setProfile(profileRes.status === "fulfilled" ? profileRes.value : null);
      setFundamentals(fundamentalsRes.status === "fulfilled" ? fundamentalsRes.value : null);
      setFinancials(financialsRes.status === "fulfilled" ? financialsRes.value : null);
      setLoadingStockData(false);
      loadRetrievals();
    });

    return () => {
      isSubscribed = false;
    };
  }, [selectedStock?.ticker, selectedStock?.market, loadRetrievals]);

  // Load price chart, technical analysis, risk analysis & news sentiment when a company is selected or period changes
  useEffect(() => {
    if (!selectedStock) {
      setPricesData(null);
      setPricesError(null);
      setTechnicalData(null);
      setTechnicalError(null);
      setRiskAnalysis(null);
      setRiskError(null);
      setNewsSentiment(null);
      setNewsError(null);
      setLoadingPrices(false);
      setLoadingTechnical(false);
      setLoadingRisk(false);
      setLoadingNews(false);
      return;
    }

    let isSubscribed = true;
    setLoadingPrices(true);
    setPricesError(null);
    setLoadingTechnical(true);
    setTechnicalError(null);
    setLoadingRisk(true);
    setRiskError(null);
    setLoadingNews(true);
    setNewsError(null);

    Promise.allSettled([
      marketApi.getPrices(selectedStock.market, selectedStock.ticker, period),
      marketApi.getTechnical(selectedStock.market, selectedStock.ticker, period),
      marketApi.getRisk(selectedStock.market, selectedStock.ticker, period),
      marketApi.getNews(selectedStock.market, selectedStock.ticker, period),
    ]).then(([pricesRes, techRes, riskRes, newsRes]) => {
      if (!isSubscribed) return;
      if (pricesRes.status === "fulfilled") {
        setPricesData(pricesRes.value);
        setPricesError(null);
      } else {
        setPricesData(null);
        setPricesError(pricesRes.reason?.message || "Failed to load price history for this period.");
      }
      setLoadingPrices(false);

      if (techRes.status === "fulfilled") {
        setTechnicalData(techRes.value);
        setTechnicalError(null);
      } else {
        setTechnicalData(null);
        setTechnicalError(techRes.reason?.message || "Technical indicator analysis unavailable.");
      }
      setLoadingTechnical(false);

      if (riskRes.status === "fulfilled") {
        setRiskAnalysis(riskRes.value.analysis);
        setRiskError(null);
      } else {
        setRiskAnalysis(null);
        setRiskError(riskRes.reason?.message || "Risk and volatility analysis unavailable.");
      }
      setLoadingRisk(false);

      if (newsRes.status === "fulfilled") {
        setNewsSentiment(newsRes.value.analysis);
        setNewsError(null);
      } else {
        setNewsSentiment(null);
        setNewsError(newsRes.reason?.message || "News and sentiment analysis unavailable.");
      }
      setLoadingNews(false);

      loadRetrievals();
    });

    return () => {
      isSubscribed = false;
    };
  }, [selectedStock?.ticker, selectedStock?.market, period, loadRetrievals]);

  const handleSelectAgent = (agent: AgentWorkspaceTab) => {
    setActiveAgentView(agent);
    setActiveTab("research");
  };

  // Stock selection handler
  const handleSelectStock = (stock: StockSearchResult) => {
    setSelectedStock(stock);
    if (activeTab !== "research") {
      setActiveTab("research");
    }

    const entry: SearchHistoryEntry = {
      ...stock,
      searched_at: new Date().toISOString(),
    };

    setSearchHistory((prev) => {
      const filtered = prev.filter(
        (s) => !(s.ticker.toUpperCase() === stock.ticker.toUpperCase() && s.market === stock.market)
      );
      const updated = [entry, ...filtered].slice(0, 30);
      try {
        localStorage.setItem(SEARCH_HISTORY_KEY, JSON.stringify(updated));
      } catch {}
      return updated;
    });
  };

  const handleRemoveHistoryItem = (market: string, ticker: string) => {
    setSearchHistory((prev) => {
      const updated = prev.filter(
        (s) => !(s.ticker.toUpperCase() === ticker.toUpperCase() && s.market === market)
      );
      try {
        localStorage.setItem(SEARCH_HISTORY_KEY, JSON.stringify(updated));
      } catch {}
      return updated;
    });
  };

  const handleClearSearchHistory = () => {
    setSearchHistory([]);
    try {
      localStorage.removeItem(SEARCH_HISTORY_KEY);
    } catch {}
  };

  // Watchlist Toggle
  const watchlistedEntry = selectedStock
    ? watchlist.find(
        (item) =>
          item.ticker.toUpperCase() === selectedStock.ticker.toUpperCase() &&
          item.market === selectedStock.market
      )
    : undefined;
  const isWatchlisted = Boolean(watchlistedEntry);

  const handleToggleWatchlist = async () => {
    if (!selectedStock) return;
    setWatchlistUpdating(true);
    try {
      if (watchlistedEntry) {
        await watchlistApi.remove(watchlistedEntry.id);
        setWatchlist((prev) => prev.filter((item) => item.id !== watchlistedEntry.id));
      } else {
        const added = await watchlistApi.add({
          ticker: selectedStock.ticker,
          market: selectedStock.market,
        });
        setWatchlist((prev) => [added, ...prev]);
      }
    } catch (err: any) {
      alert(err.message || "Failed to update watchlist.");
    } finally {
      setWatchlistUpdating(false);
    }
  };

  const handleRemoveFromWatchlist = async (id: number) => {
    try {
      await watchlistApi.remove(id);
      setWatchlist((prev) => prev.filter((item) => item.id !== id));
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
        activeAgentView={activeAgentView}
        onSelectAgent={handleSelectAgent}
        watchlistCount={watchlist.length}
        searchHistoryCount={searchHistory.length}
      />

      {/* 2. Main Middle Workspace */}
      <div className="aegis-main-scrollable">
        {/* Top Navbar Header */}
        <header className="aegis-top-header">
          <div className="header-search-flex">
            <StockSearch onSelectStock={handleSelectStock} selectedStock={selectedStock} />
          </div>

          <div className="header-user-actions">
            <button
              type="button"
              className={`btn-toggle-watchlist-panel ${watchlistOpen ? "active" : ""}`}
              onClick={() => setWatchlistOpen((prev) => !prev)}
              aria-expanded={watchlistOpen}
              title={watchlistOpen ? "Close Watchlist panel" : "Open Watchlist panel"}
            >
              <IconStar size={14} fill={watchlistOpen ? "#f59e0b" : "none"} stroke="#f59e0b" />
              <span>Watchlist</span>
              {watchlistOpen ? <IconChevronRight size={14} /> : <IconChevronLeft size={14} />}
            </button>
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
          {activeTab === "research" && !selectedStock && (
            <div className="research-tab-view">
              <div className="web-discovery-hero">
                <span className="discovery-eyebrow">Web Equity Intelligence Workspace</span>
                {activeAgentView !== "overview" && (
                  <div className="discovery-target-agent-pill">
                    <span>
                      Direct Agent Mode: <strong>{AGENT_WORKSPACE_LABELS[activeAgentView]}</strong> —
                      select a stock below to open this agent directly
                    </span>
                    <button
                      type="button"
                      className="btn-link-inline"
                      onClick={() => setActiveAgentView("overview")}
                    >
                      Reset to Overview
                    </button>
                  </div>
                )}
                <h2 className="discovery-title">Search Any Listed Company to Begin Research</h2>
                <p className="discovery-subtitle">
                  Connects to live Yahoo Finance &amp; SEC EDGAR feeds across{" "}
                  <strong>NSE</strong>, <strong>BSE</strong>, <strong>NASDAQ</strong>, and{" "}
                  <strong>NYSE</strong>. Company charts, ratios, and technical conditions appear
                  only after you search and select a stock.
                </p>

                <div className="discovery-search-box">
                  <StockSearch onSelectStock={handleSelectStock} selectedStock={null} />
                </div>

                <div className="discovery-meta-note">
                  <span>Default preference: {preferences?.market || "NASDAQ"} · {period}</span>
                  {searchHistory.length > 0 && (
                    <button
                      type="button"
                      className="btn-link-inline"
                      onClick={() => setActiveTab("history")}
                    >
                      View Search History ({searchHistory.length}) →
                    </button>
                  )}
                </div>
              </div>

              <div className="discovery-capabilities-grid">
                <div className="discovery-cap-card">
                  <div className="cap-icon-wrap">
                    <IconSearch size={18} />
                  </div>
                  <h3>Live Web Market Feeds</h3>
                  <p>
                    Searches built-in and live Yahoo Finance listings, pulls daily OHLCV bars,
                    records UTC retrieval timestamps, and validates gaps, duplicates, or outliers.
                  </p>
                </div>

                <div className="discovery-cap-card">
                  <div className="cap-icon-wrap">
                    <IconActivity size={18} />
                  </div>
                  <h3>Technical Analysis Agent</h3>
                  <p>
                    Computes SMA (20/50/200), EMA (12/26/50), RSI (14), MACD, and historical
                    volatility with interactive charts and upward/downward/mixed trend signals.
                  </p>
                </div>

                <div className="discovery-cap-card">
                  <div className="cap-icon-wrap">
                    <IconBarChart size={18} />
                  </div>
                  <h3>Fundamental Analysis Agent</h3>
                  <p>
                    Evaluates revenue growth, profitability margins, ROE, debt stability, P/E &amp;
                    P/B ratios, multi-year trends, peer medians, and accounting consistency.
                  </p>
                </div>

                <div className="discovery-cap-card">
                  <div className="cap-icon-wrap">
                    <IconCpu size={18} />
                  </div>
                  <h3>Multi-Agent Research &amp; Export</h3>
                  <p>
                    Combines Technical, Fundamental, Sentiment, and Risk agents into downloadable
                    `.MD`, `.TXT`, and printable PDF research reports.
                  </p>
                </div>
              </div>

              <div className="technical-disclaimer-bar">
                <IconShield size={15} />
                <span>
                  External market prices, company filings, and news feeds may be delayed, incomplete,
                  or contain provider discrepancies and cannot be guaranteed 100% accurate. Technical
                  indicators describe historical conditions and should not be treated as guaranteed predictions.
                </span>
              </div>
            </div>
          )}

          {activeTab === "research" && selectedStock && (
            <div className="research-tab-view">
              <div className="view-intro-bar view-intro-flex">
                <div>
                  <button
                    type="button"
                    className="btn-back-discovery"
                    onClick={() => setSelectedStock(null)}
                  >
                    ← Back to Search Home
                  </button>
                  <h2 className="view-main-title">Stock Research &amp; Multi-Agent Analytics</h2>
                  <p className="view-main-subtitle">
                    Analyze OHLCV market data, fundamental ratios, technical indicators, and multi-agent research reports.
                  </p>
                </div>
                <div className="report-export-toolbar">
                  <button
                    type="button"
                    className="btn-download-report"
                    disabled={loadingStockData && loadingTechnical && loadingPrices && loadingRisk && loadingNews}
                    onClick={() => {
                      const md = buildDashboardReportMarkdown({
                        stock: selectedStock,
                        period,
                        profile,
                        pricesData,
                        technical: technicalData?.analysis || null,
                        fundamentals,
                        risk: riskAnalysis,
                        newsSentiment,
                      });
                      const dateTag = new Date().toISOString().slice(0, 10);
                      triggerBlobDownload(
                        `${safeFileStem(selectedStock.ticker)}_full_multi_agent_report_${dateTag}.md`,
                        md,
                        "text/markdown;charset=utf-8"
                      );
                    }}
                  >
                    <IconDownload size={15} />
                    <span>Download Full Report (.MD)</span>
                  </button>
                  <button
                    type="button"
                    className="btn-download-report"
                    disabled={loadingStockData && loadingTechnical && loadingPrices && loadingRisk && loadingNews}
                    onClick={() => {
                      const txt = buildDashboardReportMarkdown({
                        stock: selectedStock,
                        period,
                        profile,
                        pricesData,
                        technical: technicalData?.analysis || null,
                        fundamentals,
                        risk: riskAnalysis,
                        newsSentiment,
                      });
                      const dateTag = new Date().toISOString().slice(0, 10);
                      triggerBlobDownload(
                        `${safeFileStem(selectedStock.ticker)}_full_multi_agent_report_${dateTag}.txt`,
                        txt,
                        "text/plain;charset=utf-8"
                      );
                    }}
                  >
                    <IconDownload size={15} />
                    <span>Download (.TXT)</span>
                  </button>
                  <button
                    type="button"
                    className="btn-download-report secondary"
                    onClick={() => window.print()}
                  >
                    <IconPrinter size={15} />
                    <span>Print Full PDF</span>
                  </button>
                </div>
              </div>

              {/* Stock Banner Card */}
              <StockHeader
                profile={profile}
                ticker={selectedStock.ticker}
                market={selectedStock.market}
                companyName={selectedStock.company_name}
                priceRows={pricesData?.rows || []}
                technicalAnalysis={technicalData?.analysis || null}
                isWatchlisted={isWatchlisted}
                onToggleWatchlist={handleToggleWatchlist}
                watchlistLoading={watchlistUpdating}
              />

              <div className="technical-disclaimer-bar">
                <IconShield size={15} />
                <span>
                  Market data, financial ratios, and indicators come from third-party sources and
                  cannot be guaranteed 100% accurate or real-time. Verify critical figures against
                  official exchange quotes and company filings before making financial decisions.
                </span>
              </div>

              {/* Separate Agent Workspace Switcher (uncluttered focused view) */}
              <div className="agent-workspace-bar" role="tablist" aria-label="Agent Workspaces">
                <div className="agent-workspace-tabs">
                  {(
                    [
                      { id: "overview", label: "Overview" },
                      { id: "fundamentals", label: "Fundamental Agent" },
                      { id: "technical", label: "Technical Agent" },
                      { id: "risk", label: "Risk Agent" },
                      { id: "sentiment", label: "Sentiment Agent" },
                      { id: "data", label: "Market Data & Logs" },
                    ] as Array<{ id: AgentWorkspaceTab; label: string }>
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={activeAgentView === tab.id}
                      className={`agent-workspace-tab ${activeAgentView === tab.id ? "active" : ""}`}
                      onClick={() => setActiveAgentView(tab.id)}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <span className="agent-workspace-note">
                  Viewing one workspace at a time · Full download &amp; PDF include all 4 agents
                </span>
              </div>

              {/* Screen-only Focused Agent Workspace */}
              <div className="screen-only-workspace">
                {activeAgentView === "overview" && (
                  <div className="agent-overview-stack">
                    <div className="agent-summary-hub">
                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Fundamental Agent</span>
                          <span className="agent-hub-badge">
                            {loadingStockData
                              ? "Loading…"
                              : fundamentals
                              ? `${fundamentals.stance} (${fundamentals.score >= 0 ? "+" : ""}${fundamentals.score.toFixed(2)})`
                              : "Unavailable"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {fundamentals?.summary_points?.[0] ||
                            "Financial ratios, revenue & margin trends, peer comparison, and balance-sheet checks."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("fundamentals")}
                        >
                          Open Fundamental Agent →
                        </button>
                      </div>

                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Technical Agent</span>
                          <span className="agent-hub-badge">
                            {loadingTechnical
                              ? "Loading…"
                              : technicalData?.analysis
                              ? `${technicalData.analysis.trend_signal} (${technicalData.analysis.score >= 0 ? "+" : ""}${technicalData.analysis.score.toFixed(2)})`
                              : technicalError
                              ? "Unavailable"
                              : "—"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {technicalData?.analysis?.explanation ||
                            "SMA/EMA moving averages, RSI(14), MACD momentum, ML trajectory, and technical conditions."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("technical")}
                        >
                          Open Technical Agent →
                        </button>
                      </div>

                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Risk Agent</span>
                          <span className="agent-hub-badge">
                            {loadingRisk
                              ? "Loading…"
                              : riskAnalysis
                              ? `${riskAnalysis.label}${
                                  riskAnalysis.score != null
                                    ? ` (${riskAnalysis.score >= 0 ? "+" : ""}${riskAnalysis.score.toFixed(2)})`
                                    : ""
                                }`
                              : riskError
                              ? "Unavailable"
                              : "—"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {riskAnalysis?.summary_points?.[0] ||
                            "Annualised volatility, max drawdown, 1-day 95% VaR, market beta, and VIX / India VIX context."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("risk")}
                        >
                          Open Risk Agent →
                        </button>
                      </div>

                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Sentiment Agent</span>
                          <span className="agent-hub-badge">
                            {loadingNews
                              ? "Loading…"
                              : newsSentiment
                              ? `${newsSentiment.label} (${newsSentiment.score >= 0 ? "+" : ""}${newsSentiment.score.toFixed(2)})`
                              : newsError
                              ? "Unavailable"
                              : "—"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {newsSentiment
                            ? `${newsSentiment.counts.total} articles analysed · ${newsSentiment.corporate_events.length} corporate events · ${newsSentiment.conflicts_and_uncertainties.length} conflict checks.`
                            : "Financial news headlines, official SEC/company announcements, event summaries, and conflict flags."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("sentiment")}
                        >
                          Open Sentiment Agent →
                        </button>
                      </div>
                    </div>

                    <InteractiveChart
                      rows={pricesData?.rows || []}
                      technicalRows={technicalData?.rows}
                      mlTrajectory={technicalData?.analysis?.ml_trajectory || null}
                      market={selectedStock.market}
                      period={period}
                      onPeriodChange={(p) => setPeriod(p)}
                      loading={loadingPrices || loadingTechnical}
                      error={pricesError}
                    />
                  </div>
                )}

                {activeAgentView === "technical" && (
                  <div className="agent-single-stack">
                    <InteractiveChart
                      rows={pricesData?.rows || []}
                      technicalRows={technicalData?.rows}
                      mlTrajectory={technicalData?.analysis?.ml_trajectory || null}
                      market={selectedStock.market}
                      period={period}
                      onPeriodChange={(p) => setPeriod(p)}
                      loading={loadingPrices || loadingTechnical}
                      error={pricesError}
                    />
                    <TechnicalAnalysisPanel
                      analysis={technicalData?.analysis || null}
                      market={selectedStock.market}
                      loading={loadingTechnical}
                      error={technicalError}
                    />
                  </div>
                )}

                {activeAgentView === "fundamentals" && (
                  <div className="agent-single-stack">
                    <KeyRatiosGrid
                      ratios={fundamentals?.ratios || []}
                      market={selectedStock.market}
                      stance={fundamentals?.stance}
                      score={fundamentals?.score}
                      asOf={fundamentals?.as_of}
                      loading={loadingStockData}
                    />
                    <FundamentalTrends
                      analysis={fundamentals}
                      market={selectedStock.market}
                      loading={loadingStockData}
                    />
                  </div>
                )}

                {activeAgentView === "risk" && (
                  <div className="agent-single-stack">
                    <div className="agent-period-strip">
                      <span className="agent-period-label">Analysis Window:</span>
                      {["3 months", "6 months", "1 year", "3 years"].map((p) => (
                        <button
                          key={p}
                          type="button"
                          className={`period-pill-btn ${period === p ? "active" : ""}`}
                          onClick={() => setPeriod(p)}
                        >
                          {p}
                        </button>
                      ))}
                    </div>
                    <RiskAnalysisPanel
                      analysis={riskAnalysis}
                      market={selectedStock.market}
                      period={period}
                      loading={loadingRisk}
                      error={riskError}
                    />
                  </div>
                )}

                {activeAgentView === "sentiment" && (
                  <div className="agent-single-stack">
                    <div className="agent-period-strip">
                      <span className="agent-period-label">Coverage Window:</span>
                      {["3 months", "6 months", "1 year", "3 years"].map((p) => (
                        <button
                          key={p}
                          type="button"
                          className={`period-pill-btn ${period === p ? "active" : ""}`}
                          onClick={() => setPeriod(p)}
                        >
                          {p}
                        </button>
                      ))}
                    </div>
                    <NewsSentimentPanel
                      analysis={newsSentiment}
                      loading={loadingNews}
                      error={newsError}
                    />
                  </div>
                )}

                {activeAgentView === "data" && (
                  <div className="agent-single-stack">
                    <MarketDataDetails
                      profile={profile}
                      pricesData={pricesData}
                      financials={financials}
                      retrievals={retrievals}
                      onRefreshRetrievals={loadRetrievals}
                      loading={loadingStockData || loadingPrices}
                    />
                  </div>
                )}
              </div>

              {/* Print-only Full Multi-Agent Report (ensures Print / PDF always includes every agent) */}
              <div className="print-only-full-report">
                <TechnicalAnalysisPanel
                  analysis={technicalData?.analysis || null}
                  market={selectedStock.market}
                  loading={loadingTechnical}
                  error={technicalError}
                />
                <KeyRatiosGrid
                  ratios={fundamentals?.ratios || []}
                  market={selectedStock.market}
                  stance={fundamentals?.stance}
                  score={fundamentals?.score}
                  asOf={fundamentals?.as_of}
                  loading={loadingStockData}
                />
                <FundamentalTrends
                  analysis={fundamentals}
                  market={selectedStock.market}
                  loading={loadingStockData}
                />
                <RiskAnalysisPanel
                  analysis={riskAnalysis}
                  market={selectedStock.market}
                  period={period}
                  loading={loadingRisk}
                  error={riskError}
                />
                <NewsSentimentPanel
                  analysis={newsSentiment}
                  loading={loadingNews}
                  error={newsError}
                />
              </div>
            </div>
          )}

          {activeTab === "watchlist" && (
            <div className="watchlist-tab-view">
              <div className="view-intro-bar">
                <h2 className="view-main-title">Saved Watchlist Portfolio</h2>
                <p className="view-main-subtitle">
                  Your saved stocks across NSE, BSE, NASDAQ, and NYSE exchanges.
                </p>
              </div>

              {watchlist.length === 0 ? (
                <div className="empty-portfolio-state">
                  <h3>Your watchlist is currently empty.</h3>
                  <p>Search for any company and click the star icon to save it for tracking.</p>
                </div>
              ) : (
                <div className="watchlist-grid">
                  {watchlist.map((item) => (
                    <div
                      key={item.id}
                      className="watchlist-card-large"
                      onClick={() =>
                        handleSelectStock({
                          ticker: item.ticker,
                          market: item.market,
                          company_name: item.company_name,
                        })
                      }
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
                            handleRemoveFromWatchlist(item.id);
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

          {activeTab === "history" && (
            <div className="search-history-tab-view">
              <div className="view-intro-bar view-intro-flex">
                <div>
                  <h2 className="view-main-title">Search History</h2>
                  <p className="view-main-subtitle">
                    Companies you have searched and inspected in this workspace. Click any entry to reopen its full analysis.
                  </p>
                </div>
                {searchHistory.length > 0 && (
                  <button
                    type="button"
                    className="btn-trash-card"
                    onClick={handleClearSearchHistory}
                  >
                    <IconTrash size={14} /> Clear All History
                  </button>
                )}
              </div>

              {searchHistory.length === 0 ? (
                <div className="empty-portfolio-state">
                  <h3>No search history yet.</h3>
                  <p>Use the search bar above to look up any company by name or ticker symbol.</p>
                </div>
              ) : (
                <div className="watchlist-grid">
                  {searchHistory.map((item) => (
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
                      <div className="history-searched-at">
                        Searched {new Date(item.searched_at).toLocaleString()}
                      </div>
                      <div className="card-footer-row">
                        <span className="view-link">Open Analysis →</span>
                        <button
                          type="button"
                          className="btn-trash-card"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleRemoveHistoryItem(item.market, item.ticker);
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
              defaultPeriod={period}
              tasks={tasks}
              onRefreshTasks={loadTasks}
              onSelectTask={(task) => {
                handleSelectStock({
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
              onUpdatePreferences={(updated) => {
                setPreferences(updated);
                if (updated.analysis_period) setPeriod(updated.analysis_period);
              }}
            />
          )}
        </main>
      </div>

      {/* 3. Right-Hand Watchlist Drawer */}
      <WatchlistSidebar
        isOpen={watchlistOpen}
        onToggleOpen={() => setWatchlistOpen((prev) => !prev)}
        watchlist={watchlist}
        searchHistoryCount={searchHistory.length}
        onOpenSearchHistory={() => setActiveTab("history")}
        onSelectStock={handleSelectStock}
        onRemoveFromWatchlist={handleRemoveFromWatchlist}
      />
    </div>
  );
}
