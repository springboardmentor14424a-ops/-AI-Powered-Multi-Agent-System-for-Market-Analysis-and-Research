import React, { useState } from "react";
import { IconCpu, IconRefresh, IconShield, IconTrendingUp } from "./Icons";
import { researchApi } from "../api";
import type { Market, ResearchTask, StockSearchResult } from "../types";

interface AgentConsoleViewProps {
  currentStock: StockSearchResult | null;
  tasks: ResearchTask[];
  onRefreshTasks: () => void;
  onSelectTask?: (task: ResearchTask) => void;
}

export function AgentConsoleView({
  currentStock,
  tasks,
  onRefreshTasks,
  onSelectTask,
}: AgentConsoleViewProps) {
  const [submitting, setSubmitting] = useState(false);
  const [customTicker, setCustomTicker] = useState("");
  const [customMarket, setCustomMarket] = useState<Market>("NSE");
  const [customName, setCustomName] = useState("");
  const [activeTask, setActiveTask] = useState<ResearchTask | null>(tasks[0] || null);

  const handleStartTask = async (ticker: string, market: Market, companyName: string) => {
    if (!ticker) return;
    setSubmitting(true);
    try {
      const newTask = await researchApi.create({
        ticker,
        market,
        company_name: companyName || ticker,
        analysis_period: "6 months",
      });
      setActiveTask(newTask);
      onRefreshTasks();
    } catch (err: any) {
      alert(err.message || "Failed to trigger AI research task.");
    } finally {
      setSubmitting(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return <span className="task-status-pill completed">Completed</span>;
      case "processing":
      case "pending":
        return (
          <span className="task-status-pill processing">
            <span className="spinner-dot" /> Analyzing…
          </span>
        );
      case "failed":
        return <span className="task-status-pill failed">Failed</span>;
      default:
        return <span className="task-status-pill">{status}</span>;
    }
  };

  return (
    <div className="agent-console-container">
      {/* Top Banner */}
      <div className="agent-console-header">
        <div>
          <h2 className="agent-console-title">Multi-Agent Intelligence Console</h2>
          <p className="agent-console-desc">
            Autonomous multi-agent research pipeline combining fundamental modeling, technical momentum, and risk profiling.
          </p>
        </div>

        <div className="agent-console-actions">
          {currentStock && (
            <button
              type="button"
              className="btn-trigger-research"
              disabled={submitting}
              onClick={() => handleStartTask(currentStock.ticker, currentStock.market, currentStock.company_name)}
            >
              <IconCpu size={18} />
              <span>
                {submitting ? "Deploying Agents…" : `Run AI Research on ${currentStock.ticker}`}
              </span>
            </button>
          )}

          <button
            type="button"
            className="btn-refresh-tasks"
            onClick={onRefreshTasks}
            title="Refresh tasks"
          >
            <IconRefresh size={16} />
          </button>
        </div>
      </div>

      {/* Grid of 4 Specialized Agents Overview */}
      <div className="agent-roster-grid">
        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar fundamental">📊</div>
            <div>
              <h4 className="roster-name">Fundamental Agent</h4>
              <span className="roster-role">Balance Sheet & Valuation</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Analyzes multi-year revenue growth, operating leverage, free cash flow generation, and computes industry-median peer valuation multiples.
          </p>
        </div>

        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar technical">📈</div>
            <div>
              <h4 className="roster-name">Technical Agent</h4>
              <span className="roster-role">Trend &amp; Momentum</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Computes simple &amp; exponential moving average crossovers, RSI overbought/oversold momentum, and structural support/resistance channels.
          </p>
        </div>

        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar risk">🛡️</div>
            <div>
              <h4 className="roster-name">Risk &amp; Solvency Agent</h4>
              <span className="roster-role">Downside &amp; Volatility</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Evaluates debt-to-equity leverage, interest coverage headroom, maximum historical drawdown, and capital structure risk.
          </p>
        </div>

        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar sentiment">💬</div>
            <div>
              <h4 className="roster-name">Sentiment Agent</h4>
              <span className="roster-role">Filings &amp; Market Tone</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Extracts tone and management commentary from corporate announcements, quarterly earnings summaries, and regulatory filings.
          </p>
        </div>
      </div>

      {/* Research Tasks Workspace */}
      <div className="agent-tasks-split-view">
        {/* Task List Left Column */}
        <div className="task-history-list-panel">
          <div className="task-panel-header">
            <h4>Research History &amp; Pipeline</h4>
            <span className="task-count">{tasks.length} Reports</span>
          </div>

          {tasks.length === 0 ? (
            <div className="empty-task-history">
              <p>No research reports executed yet.</p>
              <span>Click "Run AI Research" on any stock to dispatch all 4 agents.</span>
            </div>
          ) : (
            <ul className="task-item-list">
              {tasks.map((task) => {
                const isSelected = activeTask?.id === task.id;
                return (
                  <li
                    key={task.id}
                    className={`task-row-item ${isSelected ? "selected" : ""}`}
                    onClick={() => {
                      setActiveTask(task);
                      if (onSelectTask) onSelectTask(task);
                    }}
                  >
                    <div className="task-row-top">
                      <strong className="task-ticker">{task.ticker}</strong>
                      <span className={`task-market-badge market-${task.market.toLowerCase()}`}>
                        {task.market}
                      </span>
                      {getStatusBadge(task.status)}
                    </div>
                    <div className="task-row-name">{task.company_name}</div>
                    <div className="task-row-date">
                      {new Date(task.created_at).toLocaleDateString(undefined, {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {/* Task Detail View Right Column */}
        <div className="task-report-viewer-panel">
          {activeTask ? (
            <div>
              <div className="viewer-header">
                <div>
                  <h3 className="viewer-title">
                    {activeTask.company_name} ({activeTask.ticker})
                  </h3>
                  <span className="viewer-subtitle">
                    Market: {activeTask.market} · Dispatched: {new Date(activeTask.created_at).toLocaleString()}
                  </span>
                </div>
                {getStatusBadge(activeTask.status)}
              </div>

              {activeTask.status === "failed" && (
                <div className="report-failed-notice">
                  <strong>Analysis Interrupted:</strong> {activeTask.error_message || "Unknown error occurred."}
                </div>
              )}

              {activeTask.status === "processing" && (
                <div className="report-processing-state">
                  <div className="processing-spinner" />
                  <h4>Agents Are Synthesizing Intelligence</h4>
                  <p>Processing financial reports, technical indicators, and computing peer multiples…</p>
                </div>
              )}

              {activeTask.status === "completed" && (
                <div className="report-completed-content">
                  {/* Consensus Banner */}
                  {activeTask.consensus && (
                    <div className="consensus-summary-card">
                      <div className="consensus-left">
                        <span className="consensus-label">Consensus Recommendation</span>
                        <h2 className="consensus-rec">{activeTask.consensus.recommendation}</h2>
                      </div>
                      <div className="consensus-stats">
                        <div className="stat-box">
                          <span className="stat-lbl">Confidence</span>
                          <span className="stat-val">{(activeTask.consensus.confidence * 100).toFixed(0)}%</span>
                        </div>
                        <div className="stat-box">
                          <span className="stat-lbl">Risk Rating</span>
                          <span className="stat-val">{activeTask.consensus.risk_rating}</span>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Individual Agent Reports */}
                  {activeTask.agents && activeTask.agents.length > 0 ? (
                    <div className="agent-findings-grid">
                      {activeTask.agents.map((ag) => (
                        <div key={ag.agent_name} className="agent-finding-card">
                          <div className="finding-card-header">
                            <div>
                              <h4 className="finding-agent-title">{ag.title || ag.agent_name}</h4>
                              <span className="finding-signal-badge">{ag.signal}</span>
                            </div>
                            <span className="finding-confidence">
                              {(ag.confidence * 100).toFixed(0)}% Conf.
                            </span>
                          </div>
                          <p className="finding-summary">{ag.summary}</p>
                          {ag.key_points && ag.key_points.length > 0 && (
                            <ul className="finding-key-points">
                              {ag.key_points.map((pt, i) => (
                                <li key={i}>{pt}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="no-agents-fallback">
                      Report generated. View market data tabs for detailed fundamental ratio breakdowns.
                    </p>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="viewer-empty-state">
              <IconCpu size={36} className="empty-cpu-icon" />
              <h3>Select a Research Task</h3>
              <p>Choose any previous report from the list or trigger a new multi-agent analysis.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
