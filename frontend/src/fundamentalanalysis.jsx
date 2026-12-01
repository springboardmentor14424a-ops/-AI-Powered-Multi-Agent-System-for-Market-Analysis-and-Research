import React, { useState } from "react";
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, BarChart, Bar
} from "recharts";
import "./FundamentalAnalysis.css";

const API_URL = "http://127.0.0.1:8000";

const money = (value, currency = "USD") => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "N/A";
  return new Intl.NumberFormat("en-US", {
    style: "currency", currency, notation: "compact", maximumFractionDigits: 2
  }).format(Number(value));
};
const number = (value, suffix = "") => value == null ? "N/A" : `${Number(value).toFixed(2)}${suffix}`;
const pct = value => number(value, "%");
const historyChart = history => (history || []).map(item => ({
  period: String(item.period).slice(0, 10),
  value: Number(item.value)
}));

function MetricCard({ title, value, subtitle }) {
  return <div className="fa-metric-card"><span>{title}</span><strong>{value}</strong>{subtitle && <small>{subtitle}</small>}</div>;
}

export default function FundamentalAnalysis({ token, initialTicker = "" }) {
  const [ticker, setTicker] = useState(initialTicker);
  const [peersInput, setPeersInput] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function analyze() {
    const symbol = ticker.trim().toUpperCase();
    if (!symbol) { setError("Enter a ticker symbol."); return; }
    setLoading(true); setError(""); setResult(null);
    try {
      const peers = peersInput.trim();
      const url = `${API_URL}/stocks/${encodeURIComponent(symbol)}/fundamental-analysis${peers ? `?peers=${encodeURIComponent(peers)}` : ""}`;
      const response = await fetch(url, { headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" } });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Fundamental analysis request failed.");
      setResult(data);
    } catch (e) {
      setError(e.message || "Unable to retrieve analysis. Check the backend and connection.");
    } finally { setLoading(false); }
  }

  const company = result?.company;
  const metrics = company?.metrics || {};
  const growth = company?.growth || {};
  const currency = company?.currency || "USD";
  const revenue = historyChart(company?.revenue_history);
  const earnings = historyChart(company?.net_income_history);
  const peers = (result?.peer_comparison || []).filter(p => p.metrics);
  const peerChart = peers.map(p => ({
    ticker: p.ticker,
    revenueGrowth: p.growth?.revenue_growth_percent,
    netMargin: p.metrics?.net_margin_percent,
    roe: p.metrics?.roe_percent
  }));
  const metricComparison = [{ ticker: company?.ticker, netMargin: metrics.net_margin_percent, roe: metrics.roe_percent, revenueGrowth: growth.revenue_growth_percent }, ...peerChart];

  return (
    <div className="fundamental-page">
      <header className="fa-header">
        <div><h1>Fundamental Analysis</h1><p>Company financial health, valuation, profitability and peer analysis</p></div>
      </header>
      <section className="fa-search-panel">
        <div className="fa-input-group"><label>Ticker Symbol</label><input value={ticker} onChange={e => setTicker(e.target.value)} placeholder="e.g. AAPL" /></div>
        <div className="fa-input-group"><label>Peer Tickers (comma-separated)</label><input value={peersInput} onChange={e => setPeersInput(e.target.value)} placeholder="e.g. MSFT, GOOGL" /></div>
        <button onClick={analyze} disabled={loading}>{loading ? "Analyzing..." : "Run Fundamental Analysis"}</button>
      </section>
      {error && <div className="fa-error">{error}</div>}
      {loading && <div className="fa-loading">Retrieving financial statements and calculating metrics...</div>}
      {result && company && <>
        <section className="fa-company-card">
          <div><h2>{company.company_name} ({company.ticker})</h2><p>{company.sector || "Sector unavailable"} · {company.industry || "Industry unavailable"}</p></div>
          <div className="fa-price">{money(company.price, currency)}<small>Latest available price</small></div>
        </section>
        <h2 className="fa-section-title">Financial Ratio Overview</h2>
        <div className="fa-metrics-grid">
          <MetricCard title="P/E Ratio" value={number(metrics.pe_ratio)} />
          <MetricCard title="P/B Ratio" value={number(metrics.pb_ratio)} />
          <MetricCard title="Return on Equity" value={pct(metrics.roe_percent)} />
          <MetricCard title="Gross Margin" value={pct(metrics.gross_margin_percent)} />
          <MetricCard title="Operating Margin" value={pct(metrics.operating_margin_percent)} />
          <MetricCard title="Net Margin" value={pct(metrics.net_margin_percent)} />
          <MetricCard title="Debt / Equity" value={pct(metrics.debt_to_equity_percent)} />
          <MetricCard title="Current Ratio" value={number(metrics.current_ratio)} />
          <MetricCard title="Market Capitalization" value={money(company.market_cap, currency)} />
        </div>
        <h2 className="fa-section-title">Growth Summary</h2>
        <div className="fa-metrics-grid">
          <MetricCard title="Revenue Growth" value={pct(growth.revenue_growth_percent)} subtitle="Change across latest two available periods" />
          <MetricCard title="Net Income Growth" value={pct(growth.net_income_growth_percent)} subtitle="Change across latest two available periods" />
        </div>
        <div className="fa-chart-grid">
          <section className="fa-chart-card"><h3>Historical Revenue</h3>{revenue.length ? <ResponsiveContainer width="100%" height={300}><LineChart data={revenue}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="period" minTickGap={30}/><YAxis tickFormatter={v => money(v, currency)}/><Tooltip formatter={v => money(v, currency)}/><Line dataKey="value" name="Revenue" type="monotone" stroke="#2563eb" strokeWidth={2}/></LineChart></ResponsiveContainer> : <p>Revenue history unavailable.</p>}</section>
          <section className="fa-chart-card"><h3>Historical Net Income</h3>{earnings.length ? <ResponsiveContainer width="100%" height={300}><LineChart data={earnings}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="period" minTickGap={30}/><YAxis tickFormatter={v => money(v, currency)}/><Tooltip formatter={v => money(v, currency)}/><Line dataKey="value" name="Net Income" type="monotone" stroke="#16a34a" strokeWidth={2}/></LineChart></ResponsiveContainer> : <p>Net income history unavailable.</p>}</section>
        </div>
        <section className="fa-chart-card"><h3>Profitability and Growth Comparison</h3>{metricComparison.some(row => row.netMargin != null || row.roe != null || row.revenueGrowth != null) ? <ResponsiveContainer width="100%" height={330}><BarChart data={metricComparison}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="ticker"/><YAxis/><Tooltip formatter={v => pct(v)}/><Legend/><Bar dataKey="netMargin" name="Net Margin (%)" fill="#2563eb"/><Bar dataKey="roe" name="ROE (%)" fill="#16a34a"/><Bar dataKey="revenueGrowth" name="Revenue Growth (%)" fill="#f59e0b"/></BarChart></ResponsiveContainer> : <p>Comparable metrics unavailable.</p>}</section>
        <h2 className="fa-section-title">Balance Sheet & Financial Stability</h2>
        <div className="fa-metrics-grid">
          <MetricCard title="Total Debt" value={money(company.balance_sheet_summary?.total_debt, currency)}/>
          <MetricCard title="Total Equity" value={money(company.balance_sheet_summary?.total_equity, currency)}/>
          <MetricCard title="Total Assets" value={money(company.balance_sheet_summary?.total_assets, currency)}/>
          <MetricCard title="Cash & Equivalents" value={money(company.balance_sheet_summary?.cash_and_equivalents, currency)}/>
          <MetricCard title="Current Assets" value={money(company.balance_sheet_summary?.current_assets, currency)}/>
          <MetricCard title="Current Liabilities" value={money(company.balance_sheet_summary?.current_liabilities, currency)}/>
        </div>
        <section className="fa-report-card"><h2>Automated Analysis</h2><ul>{(result.analysis_summary || []).map((item, i) => <li key={i}>{item}</li>)}</ul></section>
        <section className="fa-report-card"><h2>Data Quality & Warnings</h2>{(result.data_quality_issues || []).length ? <ul className="fa-warning-list">{result.data_quality_issues.map((item, i) => <li key={i}>{item}</li>)}</ul> : <p>No reported data-quality warnings from this run.</p>}</section>
        <section className="fa-report-card"><h2>Peer Comparison</h2>{peers.length ? <div className="fa-table-wrap"><table><thead><tr><th>Ticker</th><th>Company</th><th>P/E</th><th>P/B</th><th>ROE</th><th>Net Margin</th><th>Revenue Growth</th><th>Debt / Equity</th></tr></thead><tbody>{peers.map(peer => <tr key={peer.ticker}><td>{peer.ticker}</td><td>{peer.company_name}</td><td>{number(peer.metrics.pe_ratio)}</td><td>{number(peer.metrics.pb_ratio)}</td><td>{pct(peer.metrics.roe_percent)}</td><td>{pct(peer.metrics.net_margin_percent)}</td><td>{pct(peer.growth?.revenue_growth_percent)}</td><td>{pct(peer.metrics.debt_to_equity_percent)}</td></tr>)}</tbody></table></div> : <p>No peer data returned. Enter peer tickers to compare companies.</p>}</section>
        <section className="fa-report-card fa-disclaimer"><p>{result.disclaimer}</p></section>
      </>}
    </div>
  );
}
