import React from "react";
import { IconAlertTriangle, IconCheck, IconCpu, IconTrendingDown, IconTrendingUp } from "./Icons";
import type { Market, TechnicalAnalysis } from "../types";

interface TechnicalAnalysisPanelProps {
  analysis: TechnicalAnalysis | null;
  market: Market;
  loading?: boolean;
  error?: string | null;
}

export function TechnicalAnalysisPanel({
  analysis,
  market,
  loading = false,
  error = null,
}: TechnicalAnalysisPanelProps) {
  if (loading) {
    return (
      <div className="technical-panel-card loading-state">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Technical Trend, ML Probabilities &amp; Conditions</h3>
            <span className="section-badge-engine">Python Technical Agent</span>
          </div>
        </div>
        <p className="loading-text">
          Computing SMA, EMA, RSI (14), MACD, ATR, historical volatility, ML regime probabilities &amp; trajectory…
        </p>
      </div>
    );
  }

  if (error && !analysis) {
    return (
      <div className="technical-panel-card empty">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Technical Trend, ML Probabilities &amp; Conditions</h3>
            <span className="section-badge-engine">Python Technical Agent</span>
          </div>
        </div>
        <p className="empty-notice">{error}</p>
      </div>
    );
  }

  if (!analysis) return null;

  const sym = market === "US" || market === "NASDAQ" || market === "NYSE" ? "$" : "₹";
  const fmtPrice = (v: number | null | undefined) =>
    v == null || isNaN(v)
      ? "—"
      : `${sym}${v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const fmtPct = (v: number | null | undefined, signed = false) =>
    v == null || isNaN(v)
      ? "—"
      : `${signed && v >= 0 ? "+" : ""}${(v * 100).toFixed(2)}%`;

  const trendClass =
    analysis.trend_signal === "Upward trend"
      ? "trend-up"
      : analysis.trend_signal === "Downward trend"
      ? "trend-down"
      : "trend-mixed";

  const { indicators, trend_metrics, volatility, ml_probabilities, ml_trajectory, conditions } = analysis;

  return (
    <section className="technical-panel-card" aria-label="Technical Trend, ML Probabilities & Condition Analysis">
      <div className="section-header-row">
        <div className="section-title-wrap">
          <h3 className="section-title">
            Technical Indicators &amp; ML Probabilities <span className="title-muted">({analysis.period})</span>
          </h3>
          <div className="engine-verified-pill">
            <IconCpu size={14} className="engine-icon" />
            <span>Technical Agent · As of {analysis.as_of}</span>
          </div>
        </div>

        <div className={`technical-trend-pill ${trendClass}`}>
          {analysis.trend_signal === "Upward trend" && <IconTrendingUp size={16} />}
          {analysis.trend_signal === "Downward trend" && <IconTrendingDown size={16} />}
          <span>{analysis.trend_signal}</span>
          <span className="trend-score-chip">
            Score {analysis.score >= 0 ? "+" : ""}{analysis.score.toFixed(2)}
          </span>
        </div>
      </div>

      {/* Narrative Explanation */}
      <div className={`technical-summary-banner ${trendClass}`}>
        <p className="technical-explanation-text">{analysis.explanation}</p>
        {analysis.warnings.length > 0 && (
          <div className="technical-warnings-list">
            {analysis.warnings.map((w, i) => (
              <div key={i} className="technical-warning-item">
                <IconAlertTriangle size={14} />
                <span>{w}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Indicator Snapshot Cards */}
      <div className="technical-metrics-grid">
        <div className="tech-metric-card">
          <span className="tech-metric-label">Window Price Trend</span>
          <strong className={`tech-metric-value ${(trend_metrics.period_return ?? 0) >= 0 ? "val-pos" : "val-neg"}`}>
            {fmtPct(trend_metrics.period_return, true)}
          </strong>
          <span className="tech-metric-sub">
            {fmtPrice(trend_metrics.first_close)} → {fmtPrice(trend_metrics.last_close)}
          </span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">SMA (20 / 50 / 200)</span>
          <strong className="tech-metric-value">{fmtPrice(indicators.sma50)}</strong>
          <span className="tech-metric-sub">
            20D: {fmtPrice(indicators.sma20)} · 200D: {fmtPrice(indicators.sma200)}
          </span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">EMA (12 / 26 / 50)</span>
          <strong className="tech-metric-value">{fmtPrice(indicators.ema12)}</strong>
          <span className="tech-metric-sub">
            26D: {fmtPrice(indicators.ema26)} · 50D: {fmtPrice(indicators.ema50)}
          </span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">RSI (14)</span>
          <strong className="tech-metric-value">
            {indicators.rsi14 != null ? indicators.rsi14.toFixed(2) : "—"}
          </strong>
          <span className="tech-metric-sub">
            {indicators.rsi14 == null
              ? "Unavailable"
              : indicators.rsi14 > 70
              ? "Overbought (>70)"
              : indicators.rsi14 < 30
              ? "Oversold (<30)"
              : "Neutral (30–70)"}
          </span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">MACD / Signal</span>
          <strong className={`tech-metric-value ${(indicators.macd_hist ?? 0) >= 0 ? "val-pos" : "val-neg"}`}>
            {indicators.macd != null ? indicators.macd.toFixed(2) : "—"} /{" "}
            {indicators.macd_signal != null ? indicators.macd_signal.toFixed(2) : "—"}
          </strong>
          <span className="tech-metric-sub">
            Hist:{" "}
            {indicators.macd_hist != null
              ? `${indicators.macd_hist >= 0 ? "+" : ""}${indicators.macd_hist.toFixed(2)}`
              : "—"}
          </span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">20D Volatility / ATR (14)</span>
          <strong className="tech-metric-value">
            {fmtPct(volatility.rolling_20d_volatility ?? volatility.period_annual_volatility)} /{" "}
            {fmtPrice(indicators.atr14)}
          </strong>
          <span className="tech-metric-sub">
            {volatility.regime} · Window Vol: {fmtPct(volatility.period_annual_volatility)}
          </span>
        </div>
      </div>

      {/* ML Regime Probabilities & Future ML Trajectory Summary */}
      {(ml_probabilities || ml_trajectory) && (
        <div className="ml-outlook-box">
          <div className="ml-outlook-header">
            <div>
              <h4 className="conditions-title">
                ML Regime Probabilities &amp; {ml_trajectory?.horizon_days ?? 20}-Day Trajectory Projection
              </h4>
              <span className="ml-model-caption">
                {ml_probabilities?.model || ml_trajectory?.model} ({ml_probabilities?.training_samples ?? 0} walk-forward samples)
              </span>
            </div>
            {ml_trajectory && (
              <div className="ml-trajectory-pill">
                <span>+{ml_trajectory.horizon_days}D Target:</span>
                <strong>{fmtPrice(ml_trajectory.projected_end_close)}</strong>
                <span className={ml_trajectory.projected_return >= 0 ? "val-pos" : "val-neg"}>
                  ({fmtPct(ml_trajectory.projected_return, true)})
                </span>
              </div>
            )}
          </div>

          {ml_probabilities && (
            <div className="ml-prob-bars">
              {(
                [
                  { key: "downward", label: "Downward Trend (Bearish)", val: ml_probabilities.downward, cls: "prob-down" },
                  { key: "mixed", label: "Mixed Signals (Consolidation)", val: ml_probabilities.mixed, cls: "prob-mixed" },
                  { key: "upward", label: "Upward Trend (Bullish)", val: ml_probabilities.upward, cls: "prob-up" },
                ] as const
              ).map((row) => {
                const pctVal = Math.max(0, Math.min(100, (row.val ?? 0) * 100));
                return (
                  <div key={row.key} className="ml-prob-row">
                    <div className="ml-prob-label-row">
                      <span className="ml-prob-name">{row.label}</span>
                      <strong className="ml-prob-pct">{pctVal.toFixed(2)}%</strong>
                    </div>
                    <div className="ml-prob-track">
                      <div className={`ml-prob-fill ${row.cls}`} style={{ width: `${pctVal}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {ml_trajectory?.disclaimer && (
            <p className="ml-disclaimer-caption">{ml_trajectory.disclaimer}</p>
          )}
        </div>
      )}

      {/* Predefined Technical Conditions */}
      <div className="technical-conditions-section">
        <div className="conditions-header-row">
          <h4 className="conditions-title">Predefined Technical Conditions ({conditions.length})</h4>
          <span className="conditions-subtitle">
            52W Range Position:{" "}
            {trend_metrics.range_position != null ? `${(trend_metrics.range_position * 100).toFixed(0)}%` : "—"} (
            {fmtPrice(trend_metrics.low_52w)} – {fmtPrice(trend_metrics.high_52w)})
          </span>
        </div>

        <div className="technical-conditions-grid">
          {conditions.map((cond) => (
            <div key={cond.id} className={`condition-card status-${cond.status}`}>
              <div className="condition-card-top">
                <span className="condition-indicator-tag">{cond.indicator}</span>
                <span className={`condition-status-badge status-${cond.status}`}>
                  {cond.status === "bullish" && <IconCheck size={12} />}
                  {cond.status === "bearish" && <IconAlertTriangle size={12} />}
                  <span>{cond.signal}</span>
                </span>
              </div>
              <div className="condition-name">{cond.name}</div>
              <p className="condition-summary">{cond.summary}</p>
              {cond.value_text && <div className="condition-value-chip">{cond.value_text}</div>}
            </div>
          ))}
        </div>
      </div>

      {/* Historical Indicator Disclaimer */}
      <div className="technical-disclaimer-bar">
        <IconAlertTriangle size={15} />
        <span>{analysis.disclaimer}</span>
      </div>
    </section>
  );
}
