import React, { useMemo, useState } from "react";
import { IconActivity, IconAlertTriangle, IconCheck, IconShield, IconTrendingDown } from "./Icons";
import type {
  DrawdownSeriesPoint,
  Market,
  RiskAnalysis,
  VolatilitySeriesPoint,
} from "../types";

interface RiskAnalysisPanelProps {
  analysis: RiskAnalysis | null;
  market?: Market;
  period: string;
  loading?: boolean;
  error?: string | null;
}

function formatCurrency(val: number | undefined | null, sym: string): string {
  if (val == null || Number.isNaN(val)) return "—";
  return `${sym}${val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function VolatilityChart({ series }: { series: VolatilitySeriesPoint[] }) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const valid = useMemo(
    () => series.filter((p) => p.vol20 != null || p.vol60 != null),
    [series]
  );

  if (valid.length < 2) {
    return <p className="empty-subtext">Not enough observations to plot rolling volatility.</p>;
  }

  const w = 520;
  const h = 165;
  const padL = 36;
  const padR = 12;
  const padT = 12;
  const padB = 22;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const vals = valid.flatMap((p) => [p.vol20 ?? 0, p.vol60 ?? 0]).filter((v) => v > 0);
  const minV = Math.max(0, Math.min(...vals) * 0.85);
  const maxV = Math.max(minV + 0.05, Math.max(...vals) * 1.08);

  const xAt = (i: number) => padL + (i / Math.max(1, valid.length - 1)) * plotW;
  const yAt = (v: number) => padT + (1 - (v - minV) / (maxV - minV)) * plotH;

  const buildPath = (key: "vol20" | "vol60") => {
    let d = "";
    valid.forEach((p, idx) => {
      const v = p[key];
      if (v == null) return;
      d += `${d ? " L " : "M "}${xAt(idx).toFixed(1)} ${yAt(v).toFixed(1)}`;
    });
    return d;
  };

  const activeIdx = hoverIdx != null && hoverIdx < valid.length ? hoverIdx : valid.length - 1;
  const activePt = valid[activeIdx];
  const midV = (minV + maxV) / 2;

  return (
    <div className="risk-chart-box">
      <div className="risk-chart-head">
        <span className="risk-chart-title">Rolling Annualized Volatility (20D vs 60D)</span>
        <div className="risk-chart-readout">
          <span>{activePt.date}</span>
          {activePt.vol20 != null && (
            <span className="vol20-val">20D: {(activePt.vol20 * 100).toFixed(1)}%</span>
          )}
          {activePt.vol60 != null && (
            <span className="vol60-val">60D: {(activePt.vol60 * 100).toFixed(1)}%</span>
          )}
        </div>
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        className="risk-svg-chart"
        onMouseLeave={() => setHoverIdx(null)}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const relX = ((e.clientX - rect.left) / rect.width) * w;
          const t = Math.max(0, Math.min(1, (relX - padL) / plotW));
          setHoverIdx(Math.round(t * (valid.length - 1)));
        }}
      >
        {[maxV, midV, minV].map((lvl, i) => {
          const y = yAt(lvl);
          return (
            <g key={i}>
              <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="rgba(148,163,184,0.16)" strokeDasharray="3 3" />
              <text x={padL - 5} y={y + 3} textAnchor="end" className="risk-axis-text">
                {Math.round(lvl * 100)}%
              </text>
            </g>
          );
        })}

        <path d={buildPath("vol60")} fill="none" stroke="#38bdf8" strokeWidth="1.75" strokeDasharray="4 3" />
        <path d={buildPath("vol20")} fill="none" stroke="#f59e0b" strokeWidth="2.1" />

        <line
          x1={xAt(activeIdx)}
          y1={padT}
          x2={xAt(activeIdx)}
          y2={h - padB}
          stroke="rgba(226,232,240,0.28)"
          strokeDasharray="2 2"
        />
        {activePt.vol20 != null && (
          <circle cx={xAt(activeIdx)} cy={yAt(activePt.vol20)} r="3.5" fill="#f59e0b" />
        )}

        <text x={padL} y={h - 5} textAnchor="start" className="risk-axis-text">
          {valid[0].date}
        </text>
        <text x={w - padR} y={h - 5} textAnchor="end" className="risk-axis-text">
          {valid[valid.length - 1].date}
        </text>
      </svg>
    </div>
  );
}

function UnderwaterDrawdownChart({
  series,
  sym,
}: {
  series: DrawdownSeriesPoint[];
  sym: string;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (series.length < 2) {
    return <p className="empty-subtext">Not enough observations to plot drawdown curve.</p>;
  }

  const w = 520;
  const h = 165;
  const padL = 38;
  const padR = 12;
  const padT = 12;
  const padB = 22;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const minDD = Math.min(-0.04, Math.min(...series.map((p) => p.drawdown)) * 1.12);
  const xAt = (i: number) => padL + (i / Math.max(1, series.length - 1)) * plotW;
  const yAt = (dd: number) => padT + ((0 - dd) / (0 - minDD)) * plotH;

  const linePath = series
    .map((p, idx) => `${idx === 0 ? "M" : "L"} ${xAt(idx).toFixed(1)} ${yAt(p.drawdown).toFixed(1)}`)
    .join(" ");
  const areaPath = `${linePath} L ${xAt(series.length - 1).toFixed(1)} ${yAt(0).toFixed(1)} L ${xAt(0).toFixed(1)} ${yAt(0).toFixed(1)} Z`;

  let minIdx = 0;
  series.forEach((p, idx) => {
    if (p.drawdown < series[minIdx].drawdown) minIdx = idx;
  });

  const activeIdx = hoverIdx != null && hoverIdx < series.length ? hoverIdx : series.length - 1;
  const activePt = series[activeIdx];
  const midDD = minDD / 2;

  return (
    <div className="risk-chart-box">
      <div className="risk-chart-head">
        <span className="risk-chart-title">Underwater Drawdown Curve</span>
        <div className="risk-chart-readout">
          <span>{activePt.date}</span>
          <span className="dd-val">DD: {(activePt.drawdown * 100).toFixed(2)}%</span>
          <span>Close: {formatCurrency(activePt.close, sym)}</span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        className="risk-svg-chart"
        onMouseLeave={() => setHoverIdx(null)}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const relX = ((e.clientX - rect.left) / rect.width) * w;
          const t = Math.max(0, Math.min(1, (relX - padL) / plotW));
          setHoverIdx(Math.round(t * (series.length - 1)));
        }}
      >
        <defs>
          <linearGradient id="underwaterDdGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgba(244, 63, 94, 0.08)" />
            <stop offset="100%" stopColor="rgba(244, 63, 94, 0.36)" />
          </linearGradient>
        </defs>

        {[0, midDD, minDD].map((lvl, i) => {
          const y = yAt(lvl);
          return (
            <g key={i}>
              <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="rgba(148,163,184,0.16)" strokeDasharray="3 3" />
              <text x={padL - 5} y={y + 3} textAnchor="end" className="risk-axis-text">
                {Math.round(lvl * 100)}%
              </text>
            </g>
          );
        })}

        <path d={areaPath} fill="url(#underwaterDdGrad)" />
        <path d={linePath} fill="none" stroke="#f87171" strokeWidth="1.9" />

        {/* Trough dot */}
        <circle cx={xAt(minIdx)} cy={yAt(series[minIdx].drawdown)} r="3.6" fill="#f43f5e" />

        <line
          x1={xAt(activeIdx)}
          y1={padT}
          x2={xAt(activeIdx)}
          y2={h - padB}
          stroke="rgba(226,232,240,0.28)"
          strokeDasharray="2 2"
        />

        <text x={padL} y={h - 5} textAnchor="start" className="risk-axis-text">
          {series[0].date}
        </text>
        <text x={w - padR} y={h - 5} textAnchor="end" className="risk-axis-text">
          {series[series.length - 1].date}
        </text>
      </svg>
    </div>
  );
}

export function RiskAnalysisPanel({
  analysis,
  market,
  period,
  loading = false,
  error = null,
}: RiskAnalysisPanelProps) {
  const [activeTab, setActiveTab] = useState<"conflicts" | "scenarios" | "details">("conflicts");

  const sym = market === "US" || market === "NASDAQ" || market === "NYSE" ? "$" : "₹";

  if (loading) {
    return (
      <section className="fundamental-trends-card loading-state" aria-label="Risk Analysis Agent">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Risk &amp; Reliability Agent ({period})</h3>
            <span className="section-badge-engine">Python Risk Agent</span>
          </div>
        </div>
        <p className="loading-text">
          Calculating rolling volatility, CVaR, drawdown curve, episodes, financial/sector risks, and cross-agent reliability…
        </p>
      </section>
    );
  }

  if (error && !analysis) {
    return (
      <section className="fundamental-trends-card empty" aria-label="Risk Analysis Agent">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Risk &amp; Reliability Agent ({period})</h3>
            <span className="section-badge-engine">Python Risk Agent</span>
          </div>
        </div>
        <p className="empty-notice">{error}</p>
      </section>
    );
  }

  if (!analysis) return null;

  const m = analysis.metrics || {};
  const volSeries = analysis.volatility_series || [];
  const ddSeries = analysis.drawdown_series || [];
  const ddEpisodes = analysis.drawdown_episodes || [];

  const financialSectorRisks = analysis.financial_sector_risks || [];
  const financialRisks = financialSectorRisks.filter(
    (r) => r.category === "financial" || r.category === "valuation"
  );
  const sectorRisks = financialSectorRisks.filter(
    (r) => r.category === "sector" || r.category === "market"
  );

  const hasHighFin = financialRisks.some((r) => r.severity === "high");
  const hasModFin = financialRisks.some((r) => r.severity === "moderate");
  const finBadgeLabel = hasHighFin
    ? "High Financial Risk"
    : hasModFin
    ? "Moderate Financial Risk"
    : "Low Financial Risk";
  const finBadgeClass = hasHighFin ? "trend-down" : hasModFin ? "trend-mixed" : "trend-up";

  const conflicts = analysis.cross_agent_conflicts || [];
  const dataGaps = analysis.data_gaps || [];
  const scenarios = analysis.scenarios || [];
  const limitations = analysis.limitations || [];
  const reliability = analysis.reliability;

  const volAnn = m.annual_volatility ?? 0;
  const volBandLabel =
    volAnn < 0.2
      ? "Low Volatility (<20% Ann.)"
      : volAnn < 0.35
      ? "Moderate Volatility (20%–35% Ann.)"
      : "High Volatility (>35% Ann.)";
  const volPillClass = volAnn < 0.2 ? "trend-up" : volAnn < 0.35 ? "trend-mixed" : "trend-down";

  return (
    <div className="risk-workspace-shell" aria-label="Risk Analysis Agent">
      {/* Top 2-Column Visual Grid: Historical Volatility Analysis & Maximum Drawdown Calculation */}
      <div className="risk-dual-analytics-grid">
        {/* LEFT PANEL: HISTORICAL VOLATILITY ANALYSIS */}
        <section className="fundamental-trends-card risk-visual-card">
          <div className="section-header-row">
            <div className="section-title-wrap">
              <div className="risk-card-title-row">
                <IconActivity size={17} className="engine-icon" />
                <h3 className="section-title">Historical Volatility Analysis</h3>
              </div>
            </div>
            <div className={`technical-trend-pill ${volPillClass}`}>
              <span>{volBandLabel}</span>
            </div>
          </div>

          <div className="risk-six-metrics-grid">
            <div className="tech-metric-card">
              <span className="tech-metric-label">20D Ann. Vol</span>
              <strong className="tech-metric-value">
                {m.rolling_20d_volatility != null ? `${(m.rolling_20d_volatility * 100).toFixed(2)}%` : "—"}
              </strong>
            </div>

            <div className="tech-metric-card">
              <span className="tech-metric-label">60D Ann. Vol</span>
              <strong className="tech-metric-value">
                {m.rolling_60d_volatility != null ? `${(m.rolling_60d_volatility * 100).toFixed(2)}%` : "—"}
              </strong>
            </div>

            <div className="tech-metric-card">
              <span className="tech-metric-label">Downside Dev.</span>
              <strong className="tech-metric-value">
                {m.downside_deviation != null ? `${(m.downside_deviation * 100).toFixed(2)}%` : "—"}
              </strong>
            </div>

            <div className="tech-metric-card">
              <span className="tech-metric-label">95% 1D VaR</span>
              <strong className="tech-metric-value">
                {m.var95_1d != null ? `-${(m.var95_1d * 100).toFixed(2)}%` : "—"}
              </strong>
            </div>

            <div className="tech-metric-card">
              <span className="tech-metric-label">95% CVaR (Tail)</span>
              <strong className="tech-metric-value">
                {m.cvar95_1d != null ? `-${(m.cvar95_1d * 100).toFixed(2)}%` : "—"}
              </strong>
            </div>

            <div className="tech-metric-card">
              <span className="tech-metric-label">Sharpe / Sortino</span>
              <strong className="tech-metric-value">
                {m.sharpe_ratio != null && m.sortino_ratio != null
                  ? `${m.sharpe_ratio.toFixed(2)} / ${m.sortino_ratio.toFixed(2)}`
                  : "—"}
              </strong>
            </div>
          </div>

          <VolatilityChart series={volSeries} />

          {(m.worst_session || m.best_session) && (
            <div className="risk-session-extremes">
              {m.worst_session && (
                <div className="session-pill negative">
                  Worst Single Session:{" "}
                  <strong>{(m.worst_session.return * 100).toFixed(2)}%</strong> ({m.worst_session.date})
                </div>
              )}
              {m.best_session && (
                <div className="session-pill positive">
                  Best Single Session:{" "}
                  <strong>+{(m.best_session.return * 100).toFixed(2)}%</strong> ({m.best_session.date})
                </div>
              )}
            </div>
          )}
        </section>

        {/* RIGHT PANEL: MAXIMUM DRAWDOWN CALCULATION */}
        <section className="fundamental-trends-card risk-visual-card">
          <div className="section-header-row">
            <div className="section-title-wrap">
              <div className="risk-card-title-row">
                <IconTrendingDown size={17} className="val-neg" />
                <h3 className="section-title">Maximum Drawdown Calculation</h3>
              </div>
            </div>
            <div className="technical-trend-pill trend-up">
              <span>
                {m.max_drawdown != null ? `${(m.max_drawdown * 100).toFixed(2)}% Max DD` : "Max DD"}
              </span>
            </div>
          </div>

          <div className="risk-three-metrics-grid">
            <div className="tech-metric-card">
              <span className="tech-metric-label">
                Peak Price {m.drawdown_peak_date ? `(${m.drawdown_peak_date})` : ""}
              </span>
              <strong className="tech-metric-value val-pos">
                {formatCurrency(m.peak_price, sym)}
              </strong>
            </div>

            <div className="tech-metric-card">
              <span className="tech-metric-label">
                Trough Price {m.drawdown_trough_date ? `(${m.drawdown_trough_date})` : ""}
              </span>
              <strong className="tech-metric-value val-neg">
                {formatCurrency(m.trough_price, sym)}
              </strong>
            </div>

            <div className="tech-metric-card">
              <span className="tech-metric-label">Current vs Peak</span>
              <strong className="tech-metric-value">
                {m.current_drawdown != null ? `${(m.current_drawdown * 100).toFixed(2)}%` : "—"}
              </strong>
            </div>
          </div>

          <UnderwaterDrawdownChart series={ddSeries} sym={sym} />

          {ddEpisodes.length > 0 && (
            <div className="risk-episodes-table-wrap">
              <table className="risk-episodes-table">
                <thead>
                  <tr>
                    <th>Peak Date</th>
                    <th>Trough Date</th>
                    <th>Recovery</th>
                    <th>Drawdown</th>
                  </tr>
                </thead>
                <tbody>
                  {ddEpisodes.map((ep, idx) => (
                    <tr key={`${ep.peak_date}-${idx}`}>
                      <td className="mono-cell">{ep.peak_date}</td>
                      <td className="mono-cell">{ep.trough_date}</td>
                      <td>
                        <span className={ep.recovery_date === "Ongoing" ? "dd-ongoing" : "mono-cell"}>
                          {ep.recovery_date}
                        </span>
                      </td>
                      <td className="mono-cell val-neg">{(ep.drawdown * 100).toFixed(2)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      {/* Bottom Split Cards: Financial & Balance-Sheet Risks vs Sector & Industry Risks */}
      <div className="risk-split-domain-grid">
        <section className="fundamental-trends-card">
          <div className="section-header-row">
            <div className="section-title-wrap">
              <h3 className="section-title">Financial &amp; Balance-Sheet Risks</h3>
            </div>
            <div className={`technical-trend-pill ${finBadgeClass}`}>
              <span>{finBadgeLabel}</span>
            </div>
          </div>

          {financialRisks.length === 0 ? (
            <div className="risk-aligned-banner">
              <IconCheck size={15} />
              <span>
                Leverage, profit margins, ROE, and valuation multiples show no severe balance-sheet red flags.
              </span>
            </div>
          ) : (
            <div className="risk-domain-stack">
              {financialRisks.map((item, idx) => (
                <div key={idx} className={`risk-item-card severity-${item.severity}`}>
                  <div className="condition-card-top">
                    <span className="condition-indicator-tag">{item.category.toUpperCase()}</span>
                    <span
                      className={`condition-status-badge ${
                        item.severity === "high"
                          ? "status-bearish"
                          : item.severity === "low"
                          ? "status-bullish"
                          : "status-neutral"
                      }`}
                    >
                      {item.severity.toUpperCase()}
                    </span>
                  </div>
                  <div className="condition-name">{item.title}</div>
                  <p className="condition-summary">{item.detail}</p>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="fundamental-trends-card">
          <div className="section-header-row">
            <div className="section-title-wrap">
              <h3 className="section-title">
                Sector &amp; Industry Risks{m.sector ? ` (${m.sector})` : ""}
              </h3>
            </div>
            <span className="title-muted">
              {m.industry || (m.beta != null ? `Beta ${m.beta.toFixed(2)}x` : period)}
            </span>
          </div>

          <div className="risk-sector-kpis">
            <div className="risk-sector-chip">
              <span>Market Beta{m.benchmark_symbol ? ` (${m.benchmark_symbol})` : ""}:</span>
              <strong>{m.beta != null ? `${m.beta.toFixed(2)}x` : "—"}</strong>
            </div>
            <div className="risk-sector-chip">
              <span>{m.vol_index_name || "Market Fear Gauge"}:</span>
              <strong>{m.vol_index != null ? m.vol_index.toFixed(1) : "—"}</strong>
            </div>
          </div>

          <div className="risk-domain-stack">
            {sectorRisks.map((item, idx) => (
              <div key={idx} className={`risk-item-card severity-${item.severity}`}>
                <div className="condition-card-top">
                  <span className="condition-indicator-tag">{item.category.toUpperCase()}</span>
                  <span
                    className={`condition-status-badge ${
                      item.severity === "high"
                        ? "status-bearish"
                        : item.severity === "low"
                        ? "status-bullish"
                        : "status-neutral"
                    }`}
                  >
                    {item.severity.toUpperCase()}
                  </span>
                </div>
                <div className="condition-name">{item.title}</div>
                <p className="condition-summary">{item.detail}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Cross-Agent Reliability, Conflicts, Missing/Outdated Data & Scenarios Card */}
      <section className="fundamental-trends-card">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Cross-Agent Reliability, Scenarios &amp; Limitations</h3>
            {reliability && (
              <div className="engine-verified-pill">
                <IconShield size={14} className="engine-icon" />
                <span>
                  Reliability: {reliability.grade} ({reliability.score.toFixed(2)})
                </span>
              </div>
            )}
          </div>

          <div className="trends-tab-buttons">
            <button
              type="button"
              className={`trends-subtab-btn ${activeTab === "conflicts" ? "active" : ""}`}
              onClick={() => setActiveTab("conflicts")}
            >
              Agent Conflicts &amp; Data Gaps ({conflicts.length + dataGaps.length})
            </button>
            <button
              type="button"
              className={`trends-subtab-btn ${activeTab === "scenarios" ? "active" : ""}`}
              onClick={() => setActiveTab("scenarios")}
            >
              Alternative Scenarios ({scenarios.length})
            </button>
            <button
              type="button"
              className={`trends-subtab-btn ${activeTab === "details" ? "active" : ""}`}
              onClick={() => setActiveTab("details")}
            >
              Uncertainty &amp; Limitations
            </button>
          </div>
        </div>

        {activeTab === "conflicts" && (
          <div className="trends-content-panel risk-tab-stack">
            <div>
              <h4 className="risk-findings-heading">Cross-Agent Disagreements</h4>
              {conflicts.length === 0 ? (
                <div className="risk-aligned-banner">
                  <IconCheck size={15} />
                  <span>
                    No major directional disagreements detected across Technical, Fundamental, and Sentiment agents.
                  </span>
                </div>
              ) : (
                <div className="risk-cards-grid">
                  {conflicts.map((c, idx) => (
                    <div key={idx} className={`risk-item-card severity-${c.severity}`}>
                      <div className="condition-card-top">
                        <span className="condition-indicator-tag">{c.agents.join(" vs ")}</span>
                        <span
                          className={`condition-status-badge ${
                            c.severity === "high" ? "status-bearish" : "status-neutral"
                          }`}
                        >
                          {c.severity.toUpperCase()}
                        </span>
                      </div>
                      <div className="condition-name">{c.title}</div>
                      <p className="condition-summary">{c.detail}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h4 className="risk-findings-heading">Missing or Outdated Information</h4>
              {dataGaps.length === 0 ? (
                <div className="risk-aligned-banner">
                  <IconCheck size={15} />
                  <span>All expected price, benchmark, macro, fundamental, and news inputs are up to date.</span>
                </div>
              ) : (
                <div className="risk-gaps-list">
                  {dataGaps.map((g, idx) => (
                    <div key={idx} className={`risk-gap-row severity-${g.severity}`}>
                      <IconAlertTriangle size={15} />
                      <div>
                        <strong>[{g.area.toUpperCase()}] {g.title}:</strong> {g.detail}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === "scenarios" && (
          <div className="trends-content-panel risk-tab-stack">
            {scenarios.length > 0 && (
              <div className="risk-scenarios-grid">
                {scenarios.map((sc) => {
                  const scClass =
                    sc.name.toLowerCase().includes("bull")
                      ? "scenario-bull"
                      : sc.name.toLowerCase().includes("bear")
                      ? "scenario-bear"
                      : "scenario-base";
                  return (
                    <div key={sc.name} className={`risk-scenario-card ${scClass}`}>
                      <div className="condition-card-top">
                        <span className="scenario-name">{sc.name}</span>
                        <span className="condition-indicator-tag">{sc.probability_label}</span>
                      </div>
                      <div className="scenario-range-row">
                        <strong className="scenario-return-range">
                          {sc.expected_return_low >= 0 ? "+" : ""}
                          {(sc.expected_return_low * 100).toFixed(1)}% to{" "}
                          {sc.expected_return_high >= 0 ? "+" : ""}
                          {(sc.expected_return_high * 100).toFixed(1)}%
                        </strong>
                        {sc.target_price_low != null && sc.target_price_high != null && (
                          <span className="scenario-price-range">
                            {sym}
                            {sc.target_price_low.toFixed(2)} – {sym}
                            {sc.target_price_high.toFixed(2)}
                          </span>
                        )}
                      </div>
                      <p className="condition-summary">{sc.summary}</p>
                      {sc.drivers.length > 0 && (
                        <ul className="scenario-drivers-list">
                          {sc.drivers.map((d, idx) => (
                            <li key={idx}>{d}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {activeTab === "details" && (
          <div className="trends-content-panel risk-tab-stack">
            {(reliability || limitations.length > 0) && (
              <div className="risk-limitations-box">
                <h4 className="risk-findings-heading">Uncertainty &amp; Methodological Limitations</h4>
                {reliability && (
                  <p className="reliability-summary-line">
                    <strong>Overall Reliability ({reliability.grade} · {reliability.score.toFixed(2)}):</strong>{" "}
                    {reliability.summary}
                  </p>
                )}
                <ul className="risk-findings-list">
                  {limitations.map((lim, idx) => (
                    <li key={idx}>{lim}</li>
                  ))}
                </ul>
              </div>
            )}

            {analysis.sources.length > 0 && (
              <div className="risk-sources-row">
                <strong>Sources:</strong> {analysis.sources.join(" · ")}
              </div>
            )}
          </div>
        )}

        <div className="technical-disclaimer-bar">
          <IconShield size={14} />
          <span>{analysis.disclaimer}</span>
        </div>
      </section>
    </div>
  );
}
