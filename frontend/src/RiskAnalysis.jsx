import React, { useMemo, useState } from "react";
import "./RiskAnalysis.css";

const API_URL = "http://127.0.0.1:8000";

function makePath(points, width = 700, height = 150, minOverride = null, maxOverride = null) {
  if (!Array.isArray(points) || points.length < 2) return "";
  const values = points.map(p => Number(p.value)).filter(Number.isFinite);
  if (values.length < 2) return "";
  const min = minOverride ?? Math.min(...values);
  const max = maxOverride ?? Math.max(...values);
  const span = max - min || 1;
  return points.map((point, index) => {
    const x = (index / (points.length - 1)) * width;
    const y = height - ((Number(point.value) - min) / span) * (height - 12) - 6;
    return `${index === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`;
  }).join(" ");
}

function RiskChart({ title, points, tone = "violet", suffix = "%" }) {
  const path = useMemo(() => makePath(points), [points]);
  const values = (points || []).map(p => Number(p.value)).filter(Number.isFinite);
  const latest = values.length ? `${values[values.length - 1].toFixed(2)}${suffix}` : "Unavailable";
  return (
    <section className="risk-panel risk-chart-panel">
      <div className="risk-panel-heading">
        <h2>{title}</h2>
        <span className="risk-chart-latest">{latest}</span>
      </div>
      {path ? (
        <div className="risk-chart-wrap">
          <svg viewBox="0 0 700 165" role="img" aria-label={title}>
            {[30, 65, 100, 135].map(y => <line key={y} x1="0" x2="700" y1={y} y2={y} className="risk-grid-line" />)}
            <path d={path} className={`risk-chart-line ${tone}`} />
          </svg>
          <div className="risk-chart-dates">
            <span>{points[0]?.date || ""}</span>
            <span>{points[Math.floor(points.length / 2)]?.date || ""}</span>
            <span>{points[points.length - 1]?.date || ""}</span>
          </div>
        </div>
      ) : <div className="risk-chart-empty">Chart unavailable: sufficient dated historical observations were not returned.</div>}
    </section>
  );
}

function Severity({ value }) {
  const level = String(value || "info").toLowerCase();
  return <span className={`risk-severity ${level}`}>{value || "Info"}</span>;
}

export default function RiskAnalysis({ token, initialTicker = "AMZN" }) {
  const [ticker, setTicker] = useState(initialTicker);
  const [period, setPeriod] = useState("1 Year");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  async function analyze(event) {
    event?.preventDefault();
    const symbol = ticker.trim().toUpperCase();
    if (!symbol) {
      setError("Enter a stock ticker.");
      return;
    }
    if (!token) {
      setError("Your login token is missing. Please sign in again.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch(
        `${API_URL}/stocks/${encodeURIComponent(symbol)}/risk-analysis?analysis_period=${encodeURIComponent(period)}`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` }
        }
      );
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Risk analysis failed.");
      setResult(data);
    } catch (err) {
      setError(err.message || "Unable to analyze risk.");
    } finally {
      setLoading(false);
    }
  }

  const metrics = result?.historical_risk_metrics || {};
  const beta = result?.beta || {};
  const reliability = result?.data_reliability || {};
  const comparison = result?.agent_comparison || {};
  const factors = result?.risk_factors || result?.risk_findings || [];
  const conflicts = result?.cross_agent_conflicts || [];
  const quality = result?.data_quality_issues || [];
  const scenarios = result?.alternative_scenarios || [];

  return (
    <main className="risk-page">
      <header className="risk-topbar">
        <div className="risk-brand-icon">🛡️</div>
        <div className="risk-title-block">
          <h1>Risk Analysis Agent</h1>
          <p>Evaluates market, financial and information risks and the reliability of research findings</p>
        </div>
        <form className="risk-search" onSubmit={analyze}>
          <input value={ticker} onChange={e => setTicker(e.target.value.toUpperCase())} placeholder="Search ticker (e.g. AMZN)" aria-label="Stock ticker" />
          <button disabled={loading}>{loading ? "Analyzing..." : "Analyze Risk"}</button>
        </form>
      </header>

      {error && <div className="risk-alert">{error}</div>}

      {result && (
        <>
          <section className="risk-company-bar">
            <strong className="risk-symbol">{result.ticker}</strong>
            <strong>{result.company?.name || result.ticker}</strong>
            <span>{result.company?.exchange || "Exchange unavailable"}</span>
            <span>{result.company?.sector || "Sector unavailable"}</span>
            <span>{result.company?.industry || ""}</span>
            <label className="risk-period">
              Analysis Period
              <select value={period} onChange={e => setPeriod(e.target.value)}>
                <option>1 Month</option><option>3 Months</option><option>6 Months</option><option>1 Year</option><option>5 Years</option>
              </select>
            </label>
            <button className="risk-refresh" onClick={analyze} disabled={loading}>↻ Refresh</button>
          </section>

          <section className="risk-kpi-grid">
            <article className="risk-kpi overall">
              <div className="risk-kpi-label">🛡️ Overall Risk Assessment</div>
              <strong>{result.overall_risk_assessment || "Undetermined"}</strong>
              <p>{result.summary}</p>
            </article>
            <article className="risk-kpi">
              <div className="risk-kpi-label">〰 Annualized Volatility</div>
              <strong>{metrics.available ? `${Number(metrics.annualized_volatility).toFixed(2)}%` : "Unavailable"}</strong>
              <Severity value={metrics.annualized_volatility >= 30 ? "High" : metrics.available ? "Observed" : "Missing"} />
            </article>
            <article className="risk-kpi">
              <div className="risk-kpi-label">↘ Maximum Drawdown</div>
              <strong>{metrics.available ? `${Number(metrics.maximum_drawdown).toFixed(2)}%` : "Unavailable"}</strong>
              <Severity value={metrics.maximum_drawdown <= -20 ? "Significant" : metrics.available ? "Observed" : "Missing"} />
            </article>
            <article className="risk-kpi">
              <div className="risk-kpi-label">▥ Beta (vs. Market)</div>
              <strong>{beta.available ? Number(beta.value).toFixed(2) : "Unavailable"}</strong>
              <Severity value={beta.available ? (beta.value > 1 ? "Higher than Market" : "At / Below Market") : "Missing"} />
            </article>
            <article className="risk-kpi">
              <div className="risk-kpi-label">▱ Data Reliability</div>
              <strong>{reliability.score ?? 0}%</strong>
              <Severity value={reliability.label || "Limited"} />
            </article>
          </section>

          <section className="risk-chart-grid">
            <RiskChart title="Historical Volatility (30-day Rolling)" points={metrics.rolling_volatility} tone="violet" />
            <RiskChart title="Drawdown Analysis" points={metrics.drawdown_series} tone="red" />
          </section>

          <section className="risk-detail-grid">
            <section className="risk-panel">
              <h2>⚠ Key Risk Factors</h2>
              {factors.length ? factors.map((item, index) => (
                <article className="risk-factor" key={`${item.title}-${index}`}>
                  <div><strong>{item.title || item.finding}</strong><small>{item.category} · {item.source || "Research finding"}</small></div>
                  <Severity value={item.severity} />
                  <p>{item.evidence}</p>
                </article>
              )) : <p className="risk-muted">No material risk factors identified from the available inputs. This does not mean risk is absent.</p>}
            </section>

            <section className="risk-panel">
              <h2>⇄ Conflicting Findings Across Agents</h2>
              <div className="risk-agent-grid">
                {[
                  ["Technical Analysis", comparison.technical],
                  ["Fundamental Analysis", comparison.fundamental],
                  ["News & Sentiment", comparison.news]
                ].map(([name, item]) => (
                  <article className="risk-agent-card" key={name}>
                    <div><strong>{name}</strong><Severity value={item?.signal || "Unavailable"} /></div>
                    <p>{Array.isArray(item?.summary) ? item.summary.join(" ") : (item?.summary || "Agent output unavailable.")}</p>
                  </article>
                ))}
              </div>
              {conflicts.length ? conflicts.map((item, index) => (
                <article className="risk-conflict" key={index}>
                  <div><strong>{item.type}</strong><Severity value={item.severity} /></div>
                  <p>{item.message}</p>
                  <small>{item.why_it_matters}</small>
                </article>
              )) : <p className="risk-muted">No direct conflict detected from the supplied agent summaries. This does not prove all agents agree.</p>}
            </section>

            <section className="risk-panel">
              <h2>◇ Alternative Scenarios</h2>
              {scenarios.map((item, index) => (
                <article className={`risk-scenario scenario-${index}`} key={item.scenario}>
                  <div><strong>{item.scenario}</strong><Severity value={item.risk_level} /></div>
                  <p>{item.description}</p>
                  <small>Monitor: {item.monitor}</small>
                </article>
              ))}
            </section>
          </section>

          <section className="risk-bottom-grid">
            <section className="risk-panel">
              <h2>▤ Data Quality & Information Issues</h2>
              {quality.length ? quality.map((item, index) => (
                <div className="risk-quality-row" key={index}>
                  <Severity value={item.severity} /><span>{item.message}</span>
                </div>
              )) : <p className="risk-muted">No data-quality issues detected in the supplied metadata.</p>}
              {result.agent_errors && Object.entries(result.agent_errors).map(([agent, message]) => (
                <div className="risk-quality-row" key={agent}><Severity value="warning" /><span>{agent}: {message}</span></div>
              ))}
              <small className="risk-data-period">
                Period: {result.source_metadata?.analysis_period || period}
                {metrics.data_start_date ? ` · ${metrics.data_start_date} to ${metrics.data_end_date || "latest"}` : ""}
                {` · ${metrics.observations ?? 0} price observations`}
              </small>
            </section>
            <section className="risk-panel">
              <h2>ⓘ Uncertainty & Limitations</h2>
              <ul className="risk-limitations">
                {(result.uncertainty_and_limitations || []).map((item, index) => <li key={index}>{item}</li>)}
              </ul>
              <p className="risk-disclaimer">{result.disclaimer}</p>
            </section>
          </section>
        </>
      )}

      {!result && !loading && !error && (
        <section className="risk-empty-state">
          <div>🛡️</div>
          <h2>Run a complete risk assessment</h2>
          <p>Enter a ticker and select Analyze Risk. The backend will retrieve historical prices and run the Fundamental, Technical and News agents before calculating the risk dashboard.</p>
        </section>
      )}
      {loading && <div className="risk-loading">Retrieving data and running all research agents…</div>}
    </main>
  );
}
