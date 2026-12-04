import React, { useState } from "react";
import { IconAlertTriangle, IconCheck, IconTrendingDown, IconTrendingUp } from "./Icons";
import type { FundamentalAnalysis, Market } from "../types";

interface FundamentalTrendsProps {
  analysis: FundamentalAnalysis | null;
  market: Market;
  loading?: boolean;
}

function formatTrendVal(val: number | null, metric: string): string {
  if (val == null || isNaN(val)) return "—";
  const m = metric.toLowerCase();
  if (m.includes("margin") || m.includes("equity") || m.includes("assets") || m.includes("roe")) {
    return `${(val * 100).toFixed(1)}%`;
  }
  return Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(val);
}

function formatPeerVal(val: number | null, metricKey: string): string {
  if (val == null || isNaN(val)) return "—";
  if (metricKey === "trailing_pe" || metricKey === "price_to_book" || metricKey === "debt_to_equity") {
    return `${val.toFixed(2)}x`;
  }
  return `${(val * 100).toFixed(1)}%`;
}

export function FundamentalTrends({ analysis, loading }: FundamentalTrendsProps) {
  const [activeTab, setActiveTab] = useState<"summary" | "trends" | "peers" | "audit">("summary");

  if (loading) {
    return (
      <div className="fundamental-trends-card loading-state">
        <p className="loading-text">Synthesizing financial statements, peer benchmarks, and data quality checks…</p>
      </div>
    );
  }

  if (!analysis) return null;

  const {
    historical_trends = [],
    peer_comparison,
    data_quality = [],
    summary_points = [],
    notes = [],
  } = analysis;

  const comparisons = peer_comparison?.comparisons || [];
  const peerGroup = peer_comparison?.peer_group || [];
  const missingPeers = peer_comparison?.missing_peers || [];

  const getTrendIcon = (status: string) => {
    switch (status) {
      case "improving":
        return <IconTrendingUp size={16} className="trend-icon-improving" />;
      case "declining":
        return <IconTrendingDown size={16} className="trend-icon-declining" />;
      default:
        return <span className="trend-icon-stable">→</span>;
    }
  };

  return (
    <div className="fundamental-trends-card">
      {/* Subnavigation Bar */}
      <div className="trends-card-header">
        <div className="trends-title-group">
          <h4 className="trends-card-title">Fundamental In-Depth Intelligence</h4>
          <span className="trends-card-subtitle">
            {analysis.stance} ({analysis.score >= 0 ? `+${analysis.score.toFixed(2)}` : analysis.score.toFixed(2)}) · Multi-Year Trends, Peer Benchmarks &amp; Audit
          </span>
        </div>

        <div className="trends-tab-buttons">
          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "summary" ? "active" : ""}`}
            onClick={() => setActiveTab("summary")}
          >
            Agent Summary ({summary_points.length})
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "trends" ? "active" : ""}`}
            onClick={() => setActiveTab("trends")}
          >
            Historical Trends ({historical_trends.length})
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "peers" ? "active" : ""}`}
            onClick={() => setActiveTab("peers")}
          >
            Peer Benchmark ({comparisons.length})
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "audit" ? "active" : ""}`}
            onClick={() => setActiveTab("audit")}
          >
            Data Quality {data_quality.length > 0 && `(${data_quality.length})`}
          </button>
        </div>
      </div>

      {/* Tab 0: Agent Narrative Summary */}
      {activeTab === "summary" && (
        <div className="trends-content-panel">
          {summary_points.length === 0 ? (
            <p className="empty-subtext">No fundamental summary points available.</p>
          ) : (
            <ul className="fundamental-summary-list">
              {summary_points.map((pt, idx) => (
                <li key={idx} className="fundamental-summary-item">
                  {pt}
                </li>
              ))}
            </ul>
          )}
          {analysis.sources?.length > 0 && (
            <div className="data-notes-box">
              <span className="data-notes-title">Sources: {analysis.sources.join(" · ")}</span>
            </div>
          )}
        </div>
      )}

      {/* Tab 1: Historical Trends */}
      {activeTab === "trends" && (
        <div className="trends-content-panel">
          {historical_trends.length === 0 ? (
            <p className="empty-subtext">
              Insufficient multi-year financial statement periods to compute historical trends.
            </p>
          ) : (
            <div className="trends-table-wrapper">
              <table className="trends-data-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Trend Trajectory</th>
                    {historical_trends[0]?.periods.map((p) => (
                      <th key={p}>{p}</th>
                    ))}
                    <th>YoY Change</th>
                  </tr>
                </thead>
                <tbody>
                  {historical_trends.map((t) => (
                    <tr key={t.metric}>
                      <td className="metric-title-cell">
                        <strong>{t.metric}</strong>
                        <div className="metric-formula-sub">{t.formula}</div>
                      </td>
                      <td className="trajectory-cell">
                        <div className={`trajectory-badge status-${t.trend}`}>
                          {getTrendIcon(t.trend)}
                          <span>{t.trend.replace("_", " ")}</span>
                        </div>
                      </td>
                      {t.values.map((v, idx) => (
                        <td key={`${t.metric}-${idx}`} className="val-cell">
                          {formatTrendVal(v, t.metric)}
                        </td>
                      ))}
                      <td className="val-cell">
                        {t.change_yoy != null
                          ? `${t.change_yoy >= 0 ? "+" : ""}${(t.change_yoy * 100).toFixed(1)}%`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Peer Benchmark */}
      {activeTab === "peers" && (
        <div className="trends-content-panel">
          {comparisons.length === 0 ? (
            <p className="empty-subtext">No comparable peer group metrics available for {analysis.ticker}.</p>
          ) : (
            <div>
              {peerGroup.length > 0 && (
                <div className="peer-group-header">
                  <span>
                    Comparable Peer Group ({peerGroup.length})
                  </span>
                  <span className="peer-tickers-list">
                    Peers: {peerGroup.map((p) => p.ticker).join(", ")}
                  </span>
                </div>
              )}

              <div className="trends-table-wrapper">
                <table className="trends-data-table">
                  <thead>
                    <tr>
                      <th>Financial Metric</th>
                      <th>{analysis.ticker} Value</th>
                      <th>Peer Median</th>
                      <th>Relative Status</th>
                      <th>Evaluation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisons.map((m) => (
                      <tr key={m.metric}>
                        <td>
                          <strong>{m.label}</strong>
                        </td>
                        <td className="val-cell">{formatPeerVal(m.company_value, m.metric)}</td>
                        <td className="val-cell peer-median">{formatPeerVal(m.peer_median, m.metric)}</td>
                        <td className="trajectory-cell">
                          <span className={`trajectory-badge peer-${m.status}`}>
                            {m.status.replace("_", " ").toUpperCase()}
                          </span>
                        </td>
                        <td className="explanation-cell">{m.explanation}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {missingPeers.length > 0 && (
                <div className="missing-peers-note">
                  Unavailable peers: {missingPeers.map((p) => `${p.ticker} (${p.name})`).join(", ")}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Missing / Inconsistent Financial Data Audit */}
      {activeTab === "audit" && (
        <div className="trends-content-panel">
          {data_quality.length === 0 ? (
            <div className="audit-clean-state">
              <IconCheck size={20} className="clean-check-icon" />
              <div>
                <strong>No Missing or Inconsistent Financial Information Flagged</strong>
                <p className="clean-text">
                  Balance sheet identity, cash conversion, and statement coverage checks passed.
                </p>
              </div>
            </div>
          ) : (
            <div className="audit-inconsistencies-list">
              {data_quality.map((item, idx) => (
                <div key={`${item.type}-${idx}`} className={`audit-warning-box severity-${item.severity}`}>
                  <div className="audit-box-header">
                    <IconAlertTriangle size={18} className="audit-icon" />
                    <span className="audit-title">{item.type.replace("_", " ").toUpperCase()}</span>
                    <span className="audit-severity-pill">{item.severity}</span>
                  </div>
                  <p className="audit-explanation">{item.message}</p>
                </div>
              ))}
            </div>
          )}

          {notes.length > 0 && (
            <div className="data-notes-box">
              <span className="data-notes-title">Notes:</span>
              <ul>
                {notes.map((note, idx) => (
                  <li key={idx}>{note}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
