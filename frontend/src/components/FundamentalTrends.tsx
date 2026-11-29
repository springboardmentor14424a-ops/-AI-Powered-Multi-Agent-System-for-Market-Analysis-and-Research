import React, { useState } from "react";
import { IconAlertTriangle, IconCheck, IconTrendingDown, IconTrendingUp } from "./Icons";
import type { AccountingInconsistency, FundamentalAnalysis, HistoricalTrend, Market, PeerComparison } from "../types";

interface FundamentalTrendsProps {
  analysis: FundamentalAnalysis | null;
  market: Market;
  loading?: boolean;
}

export function FundamentalTrends({ analysis, market, loading }: FundamentalTrendsProps) {
  const [activeTab, setActiveTab] = useState<"trends" | "peers" | "audit">("trends");

  if (loading) {
    return (
      <div className="fundamental-trends-card loading-state">
        <p className="loading-text">Synthesizing 5-year financial statements and peer groups…</p>
      </div>
    );
  }

  if (!analysis) return null;

  const { historical_trends = [], peer_comparison, inconsistencies = [], notes = [] } = analysis;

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

  const formatTrendVal = (val: number | null, unit: string) => {
    if (val == null || isNaN(val)) return "—";
    if (unit === "%") return `${(val * 100).toFixed(1)}%`;
    if (unit === "x") return `${val.toFixed(2)}x`;
    return Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(val);
  };

  return (
    <div className="fundamental-trends-card">
      {/* Subnavigation Bar */}
      <div className="trends-card-header">
        <div className="trends-title-group">
          <h4 className="trends-card-title">Fundamental In-Depth Intelligence</h4>
          <span className="trends-card-subtitle">Historical Statement Trends &amp; Sector Benchmark</span>
        </div>

        <div className="trends-tab-buttons">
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
            Peer Benchmark
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "audit" ? "active" : ""}`}
            onClick={() => setActiveTab("audit")}
          >
            Financial Audit {inconsistencies.length > 0 && `(${inconsistencies.length})`}
          </button>
        </div>
      </div>

      {/* Tab 1: Historical Trends */}
      {activeTab === "trends" && (
        <div className="trends-content-panel">
          {historical_trends.length === 0 ? (
            <p className="empty-subtext">No historical trend data recorded for this security.</p>
          ) : (
            <div className="trends-table-wrapper">
              <table className="trends-data-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Trend Trajectory</th>
                    {historical_trends[0]?.values.map((v) => (
                      <th key={v.period}>{v.period}</th>
                    ))}
                    <th>Insight</th>
                  </tr>
                </thead>
                <tbody>
                  {historical_trends.map((t) => (
                    <tr key={t.id}>
                      <td className="metric-title-cell">
                        <strong>{t.name}</strong>
                      </td>
                      <td className="trajectory-cell">
                        <div className={`trajectory-badge status-${t.trend_status}`}>
                          {getTrendIcon(t.trend_status)}
                          <span>{t.trend_status.replace("_", " ")}</span>
                        </div>
                      </td>
                      {t.values.map((v) => (
                        <td key={v.period} className="val-cell">
                          {formatTrendVal(v.value, t.unit)}
                        </td>
                      ))}
                      <td className="explanation-cell">{t.explanation}</td>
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
          {!peer_comparison || peer_comparison.metrics.length === 0 ? (
            <p className="empty-subtext">
              No comparable peer group available for {analysis.ticker}.
            </p>
          ) : (
            <div>
              <div className="peer-group-header">
                <span>
                  Sector Category: <strong>{peer_comparison.category}</strong>
                </span>
                <span className="peer-tickers-list">
                  Benchmark Peers: {peer_comparison.peer_tickers.join(", ")}
                </span>
              </div>

              <div className="trends-table-wrapper">
                <table className="trends-data-table">
                  <thead>
                    <tr>
                      <th>Financial Metric</th>
                      <th>{analysis.ticker} Value</th>
                      <th>Peer Median</th>
                      <th>Relative Performance</th>
                      <th>Evaluation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {peer_comparison.metrics.map((m) => (
                      <tr key={m.id}>
                        <td><strong>{m.name}</strong></td>
                        <td className="val-cell">
                          {formatTrendVal(m.company_value, m.unit)}
                        </td>
                        <td className="val-cell peer-median">
                          {formatTrendVal(m.peer_median, m.unit)}
                        </td>
                        <td className="trajectory-cell">
                          <span className={`trajectory-badge peer-${m.status}`}>
                            {m.status.toUpperCase()}
                          </span>
                        </td>
                        <td className="explanation-cell">{m.explanation}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {peer_comparison.missing_peers.length > 0 && (
                <div className="missing-peers-note">
                  Excluded due to insufficient comparable metrics:{" "}
                  {peer_comparison.missing_peers.map((p) => `${p.ticker} (${p.name})`).join(", ")}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Accounting Inconsistencies & Audit */}
      {activeTab === "audit" && (
        <div className="trends-content-panel">
          {inconsistencies.length === 0 ? (
            <div className="audit-clean-state">
              <IconCheck size={20} className="clean-check-icon" />
              <div>
                <strong>Clean Financial Reporting Statement</strong>
                <p className="clean-text">
                  All balance sheet identities, cash flow reconciliations, and continuity checks passed.
                </p>
              </div>
            </div>
          ) : (
            <div className="audit-inconsistencies-list">
              {inconsistencies.map((item) => (
                <div key={item.check_id} className={`audit-warning-box severity-${item.severity}`}>
                  <div className="audit-box-header">
                    <IconAlertTriangle size={18} className="audit-icon" />
                    <span className="audit-title">{item.title}</span>
                    <span className="audit-severity-pill">{item.severity}</span>
                  </div>
                  <p className="audit-explanation">{item.explanation}</p>
                  {item.affected_periods.length > 0 && (
                    <div className="audit-affected-periods">
                      Affected Periods: {item.affected_periods.join(", ")}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {notes.length > 0 && (
            <div className="data-notes-box">
              <span className="data-notes-title">Data Quality &amp; Governance Notes:</span>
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
