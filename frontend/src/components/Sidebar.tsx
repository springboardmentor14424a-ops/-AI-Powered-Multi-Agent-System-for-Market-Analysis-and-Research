import React from "react";
import { IconActivity, IconCpu, IconSearch, IconSettings, IconStar } from "./Icons";
import { CandlestickLogoMark } from "./Logo";
import type { ActiveNavTab, AgentWorkspaceTab } from "../types";

interface SidebarProps {
  activeTab: ActiveNavTab;
  onTabChange: (tab: ActiveNavTab) => void;
  activeAgentView: AgentWorkspaceTab;
  onSelectAgent: (agent: AgentWorkspaceTab) => void;
  watchlistCount: number;
  searchHistoryCount: number;
}

const SIDEBAR_AGENTS: Array<{
  id: AgentWorkspaceTab;
  name: string;
  desc: string;
}> = [
  { id: "fundamentals", name: "Fundamental Agent", desc: "Ratios & Balance Sheets" },
  { id: "technical", name: "Technical Agent", desc: "Momentum & Moving Averages" },
  { id: "risk", name: "Risk Agent", desc: "Volatility & Solvency" },
  { id: "sentiment", name: "Sentiment Agent", desc: "Filings & Earnings Calls" },
];

export function Sidebar({
  activeTab,
  onTabChange,
  activeAgentView,
  onSelectAgent,
  watchlistCount,
  searchHistoryCount,
}: SidebarProps) {
  return (
    <aside className="app-sidebar">
      {/* Brand & Platform Badge */}
      <div className="sidebar-brand-section">
        <div className="brand-header">
          <div className="brand-logo-mark">
            <CandlestickLogoMark />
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

      {/* Active AI Agents Direct Workspace Access */}
      <div className="sidebar-agent-status-card">
        <div className="agent-status-header">
          <span className="agent-status-title">Active AI Agents</span>
          <span className="agent-status-count">Direct View</span>
        </div>

        <ul className="agent-status-list">
          {SIDEBAR_AGENTS.map((agent) => {
            const isSelected = activeTab === "research" && activeAgentView === agent.id;
            return (
              <li key={agent.id} className="agent-status-item">
                <button
                  type="button"
                  className={`agent-status-btn ${isSelected ? "active" : ""}`}
                  onClick={() => onSelectAgent(agent.id)}
                  title={`Open ${agent.name} workspace`}
                >
                  <div className="agent-info">
                    <span className="agent-name">{agent.name}</span>
                    <span className="agent-desc">{agent.desc}</span>
                  </div>
                  <div className="agent-badge online">
                    <span className="dot" />
                    <span>{isSelected ? "Open" : "Online"}</span>
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </aside>
  );
}
