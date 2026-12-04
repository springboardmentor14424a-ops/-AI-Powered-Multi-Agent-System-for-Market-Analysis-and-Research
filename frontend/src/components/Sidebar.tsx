import React from "react";
import { IconActivity, IconCpu, IconSearch, IconSettings, IconStar } from "./Icons";
import type { ActiveNavTab } from "../types";

interface SidebarProps {
  activeTab: ActiveNavTab;
  onTabChange: (tab: ActiveNavTab) => void;
  watchlistCount: number;
  searchHistoryCount: number;
}

export function Sidebar({ activeTab, onTabChange, watchlistCount, searchHistoryCount }: SidebarProps) {
  return (
    <aside className="app-sidebar">
      {/* Brand & Platform Badge */}
      <div className="sidebar-brand-section">
        <div className="brand-header">
          <div className="brand-logo-mark">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
              <path d="M3 17L9 11L13 15L21 7" stroke="#10b981" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
              <circle cx="21" cy="7" r="2.5" fill="#10b981" />
            </svg>
          </div>
          <div className="brand-meta">
            <h1 className="brand-title">Stock Analyst</h1>
            <span className="brand-subtitle">Multi-Agent AI Platform</span>
          </div>
        </div>

        <div className="platform-intelligence-pill">
          <div className="intelligence-glow-dot" />
          <div className="intelligence-text">
            <span className="pill-lead">PLATFORM INTELLIGENCE</span>
            <span className="pill-detail">Multi-Agent S&P/NSE/BSE Engine</span>
          </div>
        </div>
      </div>

      {/* Navigation Links */}
      <nav className="sidebar-nav" aria-label="Main Navigation">
        <button
          type="button"
          className={`nav-item-btn ${activeTab === "research" ? "active" : ""}`}
          onClick={() => onTabChange("research")}
        >
          <div className="nav-item-left">
            <IconActivity size={18} className="nav-icon" />
            <span className="nav-label">Stock Research</span>
          </div>
          <span className="nav-badge-live">Live</span>
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "watchlist" ? "active" : ""}`}
          onClick={() => onTabChange("watchlist")}
        >
          <div className="nav-item-left">
            <IconStar size={18} className="nav-icon" />
            <span className="nav-label">Saved Watchlist</span>
          </div>
          {watchlistCount > 0 && <span className="nav-badge-count">{watchlistCount}</span>}
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "history" ? "active" : ""}`}
          onClick={() => onTabChange("history")}
        >
          <div className="nav-item-left">
            <IconSearch size={18} className="nav-icon" />
            <span className="nav-label">Search History</span>
          </div>
          {searchHistoryCount > 0 && <span className="nav-badge-count">{searchHistoryCount}</span>}
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "agents" ? "active" : ""}`}
          onClick={() => onTabChange("agents")}
        >
          <div className="nav-item-left">
            <IconCpu size={18} className="nav-icon" />
            <span className="nav-label">AI Agent Console</span>
          </div>
          <span className="nav-badge-status">4 Ready</span>
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "settings" ? "active" : ""}`}
          onClick={() => onTabChange("settings")}
        >
          <div className="nav-item-left">
            <IconSettings size={18} className="nav-icon" />
            <span className="nav-label">User Settings</span>
          </div>
        </button>
      </nav>

      {/* Active AI Agents System Status */}
      <div className="sidebar-agent-status-card">
        <div className="agent-status-header">
          <span className="agent-status-title">Active AI Agents</span>
          <span className="agent-status-count">All Operational</span>
        </div>

        <ul className="agent-status-list">
          <li className="agent-status-item">
            <div className="agent-info">
              <span className="agent-name">Fundamental Agent</span>
              <span className="agent-desc">Ratios & Balance Sheets</span>
            </div>
            <div className="agent-badge online">
              <span className="dot" />
              <span>Online</span>
            </div>
          </li>

          <li className="agent-status-item">
            <div className="agent-info">
              <span className="agent-name">Technical Agent</span>
              <span className="agent-desc">Momentum & Moving Averages</span>
            </div>
            <div className="agent-badge online">
              <span className="dot" />
              <span>Online</span>
            </div>
          </li>

          <li className="agent-status-item">
            <div className="agent-info">
              <span className="agent-name">Risk Agent</span>
              <span className="agent-desc">Volatility & Solvency</span>
            </div>
            <div className="agent-badge online">
              <span className="dot" />
              <span>Online</span>
            </div>
          </li>

          <li className="agent-status-item">
            <div className="agent-info">
              <span className="agent-name">Sentiment Agent</span>
              <span className="agent-desc">Filings & Earnings Calls</span>
            </div>
            <div className="agent-badge online">
              <span className="dot" />
              <span>Online</span>
            </div>
          </li>
        </ul>
      </div>
    </aside>
  );
}
