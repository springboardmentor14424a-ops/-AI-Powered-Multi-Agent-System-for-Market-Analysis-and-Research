import React from "react";
import { IconAlertTriangle, IconShield } from "./Icons";
import type { RiskAnalysis } from "../types";

interface RiskAnalysisPanelProps {
  analysis: RiskAnalysis | null;
  period: string;
  loading?: boolean;
  error?: string | null;
}

export function RiskAnalysisPanel({
  analysis,
  period,
  loading = false,
  error = null,
}: RiskAnalysisPanelProps) {
  if (loading) {
    return (
      <section className="fundamental-trends-card loading-state" aria-label="Risk Analysis Agent">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Risk &amp; Volatility Agent ({period})</h3>
            <span className="section-badge-engine">Python Risk Agent</span>
          </div>
        </div>
        <p className="loading-text">
          Computing annualised volatility, max drawdown, 1-day 95% VaR, market beta, and VIX context…
        </p>
      </section>
    );
  }

  if (error && !analysis) {
    return (
      <section className="fundamental-trends-card empty" aria-label="Risk Analysis Agent">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Risk &amp; Volatility Agent ({period})</h3>
            <span className="section-badge-engine">Python Risk Agent</span>
          </div>
        </div>
        <p className="empty-notice">{error}</p>
      </section>
    );
  }

  if (!analysis) return null;

  const m = analysis.metrics || {};
  const levelLower = (analysis.label || "").toLowerCase();
  const badgeClass = levelLower.includes("low")
    ? "trend-up"
    : levelLower.includes("high") || levelLower.includes("unavailable")
    ? "trend-down"
    : "trend-mixed";

  return (
    <section className="fundamental-trends-card" aria-label="Risk Analysis Agent">
      <div className="section-header-row">
        <div className="section-title-wrap">
          <h3 className="section-title">
            Risk, Volatility &amp; Drawdown Analysis{" "}
            <span className="title-muted">({period})</span>
          </h3>
          <div className="engine-verified-pill">
            <IconShield size={14} className="engine-icon" />
            <span>Risk Agent · Historical &amp; Macro Volatility</span>
          </div>
        </div>

        <div className={`technical-trend-pill ${badgeClass}`}>
          <span>{analysis.label}</span>
          {analysis.score != null && (
            <span className="trend-score-chip">
              Score {analysis.score >= 0 ? "+" : ""}
              {analysis.score.toFixed(2)}
            </span>
          )}
        </div>
      </div>

      {/* Key Risk Metrics */}
      <div className="technical-metrics-grid">
        <div className="tech-metric-card">
          <span className="tech-metric-label">Annualised Volatility</span>
          <strong className="tech-metric-value">
            {m.annual_volatility != null ? `${(m.annual_volatility * 100).toFixed(1)}%` : "—"}
          </strong>
          <span className="tech-metric-sub">{m.level ? `${m.level} volatility regime` : "Price return dispersion"}</span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">Max Drawdown</span>
          <strong className="tech-metric-value val-neg">
            {m.max_drawdown != null ? `${(m.max_drawdown * 100).toFixed(1)}%` : "—"}
          </strong>
          <span className="tech-metric-sub">Worst peak-to-trough fall in window</span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">1-Day 95% VaR</span>
          <strong className="tech-metric-value">
            {m.var95_1d != null ? `${(m.var95_1d * 100).toFixed(2)}%` : "—"}
          </strong>
          <span className="tech-metric-sub">1-in-20 worst daily loss threshold</span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">
            Market Beta {m.benchmark_symbol ? `vs ${m.benchmark_symbol}` : ""}
          </span>
          <strong className="tech-metric-value">
            {m.beta != null ? m.beta.toFixed(2) : "—"}
          </strong>
          <span className="tech-metric-sub">
            {m.beta != null
              ? m.beta > 1.1
                ? "More volatile than benchmark"
                : m.beta < 0.9
                ? "Less volatile than benchmark"
                : "Moves roughly in line with market"
              : "Benchmark overlap unavailable"}
          </span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">{m.vol_index_name || "Market Fear Gauge"}</span>
          <strong className="tech-metric-value">
            {m.vol_index != null ? m.vol_index.toFixed(1) : "—"}
          </strong>
          <span className="tech-metric-sub">
            {m.vol_index_percentile != null
              ? `${Math.round(m.vol_index_percentile * 100)}th pct (as of ${m.vol_index_as_of || "latest"})`
              : "VIX / India VIX context"}
          </span>
        </div>
      </div>

      {/* Findings */}
      {analysis.summary_points.length > 0 && (
        <div className="trends-content-panel">
          <h4 className="risk-findings-heading">Risk Agent Findings</h4>
          <ul className="risk-findings-list">
            {analysis.summary_points.map((pt, idx) => (
              <li key={idx}>{pt}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Warnings */}
      {analysis.warnings.length > 0 && (
        <div className="technical-warnings-list">
          {analysis.warnings.map((w, idx) => (
            <div key={idx} className="technical-warning-item">
              <IconAlertTriangle size={14} />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      {/* Sources & Disclaimer */}
      {analysis.sources.length > 0 && (
        <div className="risk-sources-row">
          <strong>Sources:</strong> {analysis.sources.join(" · ")}
        </div>
      )}

      <div className="technical-disclaimer-bar">
        <IconShield size={14} />
        <span>{analysis.disclaimer}</span>
      </div>
    </section>
  );
}
