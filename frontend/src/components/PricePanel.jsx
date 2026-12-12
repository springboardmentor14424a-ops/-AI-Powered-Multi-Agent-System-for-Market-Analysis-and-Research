import { useEffect, useState } from "react";
import { api } from "../api.js";
import NewsPanel from "./NewsPanel";
import JumpButtons from "./JumpButtons";

// ---------------------------------------------------------------------------
// Hover helpers (new): they make every chart show the date and values when you
// point the mouse at it.
// ---------------------------------------------------------------------------

// Names shown in the hover box for each indicator
const NAMES = {
  close: "Close",
  sma20: "SMA 20",
  sma50: "SMA 50",
  ema20: "EMA 20",
  rsi14: "RSI (14)",
  macd: "MACD line",
  signal: "Signal line",
  histogram: "Histogram",
};

// Works out which day the mouse is over, from the mouse position on the chart.
function indexAt(event, count, w, pad) {
  const box = event.currentTarget.getBoundingClientRect();
  const x = ((event.clientX - box.left) / box.width) * w;
  const i = Math.round(((x - pad) / (w - 2 * pad)) * (count - 1));
  return Math.min(Math.max(i, 0), count - 1);
}

const show = (v) => (typeof v === "number" ? v.toFixed(2) : v);

// The small box that appears when you point at a chart: a title (the date)
// and one "name: value" line for each series.
function Tooltip({ x, w, top, title, items }) {
  const boxW = 150, lineH = 15;
  const boxH = 24 + items.length * lineH;
  const left = x > w / 2 ? x - boxW - 10 : x + 10; // keep the box inside the chart
  return (
    <g pointerEvents="none">
      <rect x={left} y={top} width={boxW} height={boxH} rx="5" fill="#ffffff" stroke="#8c959f" opacity="0.95" />
      <text x={left + 8} y={top + 16} fontSize="11" fontWeight="600" fill="#24292f">{title}</text>
      {items.map((it, k) => (
        <text key={it.label} x={left + 8} y={top + 16 + (k + 1) * lineH} fontSize="11" fill={it.color}>
          {it.label}: {show(it.value)}
        </text>
      ))}
    </g>
  );
}

function LineChart({ rows }) {
  const w = 600, h = 160, pad = 6;
  const [hover, setHover] = useState(null);
  const closes = rows.map((r) => r.close);
  const min = Math.min(...closes), max = Math.max(...closes);
  const span = max - min || 1;
  const xOf = (i) => pad + (i / Math.max(closes.length - 1, 1)) * (w - 2 * pad);
  const yOf = (c) => h - pad - ((c - min) / span) * (h - 2 * pad);
  const pts = closes.map((c, i) => `${xOf(i).toFixed(1)},${yOf(c).toFixed(1)}`).join(" ");
  const r = hover == null ? null : rows[hover];
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="chart"
      role="img"
      aria-label="Closing price chart"
      style={{ cursor: "crosshair" }}
      onMouseMove={(e) => setHover(indexAt(e, rows.length, w, pad))}
      onMouseLeave={() => setHover(null)}
    >
      <polyline points={pts} fill="none" stroke="#1f6feb" strokeWidth="2" />
      {r && (
        <>
          <line x1={xOf(hover)} x2={xOf(hover)} y1={pad} y2={h - pad} stroke="#6e7781" strokeWidth="1" strokeDasharray="3 3" />
          <circle cx={xOf(hover)} cy={yOf(r.close)} r="4" fill="#1f6feb" />
          <Tooltip
            x={xOf(hover)} w={w} top={pad + 4} title={r.date}
            items={[{ label: "Close", value: r.close, color: "#1f6feb" }]}
          />
        </>
      )}
    </svg>
  );
}

// A flexible chart for the technical indicators: several lines, optional bars
// (used for the MACD histogram) and optional dashed guide lines (like RSI 30 / 70).
function IndicatorChart({ rows, lines, bars, guides, fixedRange, label }) {
  const w = 600, h = 170, pad = 6;
  const [hover, setHover] = useState(null);
  const values = [];
  lines.forEach((l) => rows.forEach((r) => { if (r[l.key] != null) values.push(r[l.key]); }));
  if (bars) rows.forEach((r) => { if (r[bars.key] != null) values.push(r[bars.key]); });
  if (guides) guides.forEach((g) => values.push(g.value));
  const min = fixedRange ? fixedRange[0] : Math.min(...values);
  const max = fixedRange ? fixedRange[1] : Math.max(...values);
  const span = max - min || 1;
  const xOf = (i) => pad + (i / Math.max(rows.length - 1, 1)) * (w - 2 * pad);
  const yOf = (v) => h - pad - ((v - min) / span) * (h - 2 * pad);
  const barWidth = Math.max(((w - 2 * pad) / Math.max(rows.length, 1)) * 0.7, 1);

  // What to show in the hover box for the day under the mouse
  const r = hover == null ? null : rows[hover];
  const hoverItems = [];
  if (r) {
    lines.forEach((l) => {
      if (r[l.key] != null) hoverItems.push({ label: NAMES[l.key] || l.key, value: r[l.key], color: l.color });
    });
    if (bars && r[bars.key] != null) {
      hoverItems.push({
        label: NAMES[bars.key] || bars.key,
        value: r[bars.key],
        color: r[bars.key] >= 0 ? "#1a7f37" : "#cf222e",
      });
    }
  }

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="chart"
      role="img"
      aria-label={label}
      style={{ cursor: "crosshair" }}
      onMouseMove={(e) => setHover(indexAt(e, rows.length, w, pad))}
      onMouseLeave={() => setHover(null)}
    >
      {guides && guides.map((g) => (
        <g key={g.label}>
          <line
            x1={pad} x2={w - pad} y1={yOf(g.value)} y2={yOf(g.value)}
            stroke="#8c959f" strokeWidth="1" strokeDasharray="4 4"
          />
          <text x={w - pad - 2} y={yOf(g.value) - 3} fontSize="10" fill="#6e7781" textAnchor="end">
            {g.label}
          </text>
        </g>
      ))}
      {bars && rows.map((row, i) => {
        const v = row[bars.key];
        if (v == null) return null;
        const y0 = yOf(0), y1 = yOf(v);
        return (
          <rect
            key={row.date}
            x={xOf(i) - barWidth / 2}
            y={Math.min(y0, y1)}
            width={barWidth}
            height={Math.abs(y1 - y0)}
            fill={v >= 0 ? "#1a7f37" : "#cf222e"}
            opacity="0.45"
          />
        );
      })}
      {lines.map((l) => {
        const pts = rows
          .map((row, i) => (row[l.key] == null ? null : `${xOf(i).toFixed(1)},${yOf(row[l.key]).toFixed(1)}`))
          .filter(Boolean)
          .join(" ");
        return <polyline key={l.key} points={pts} fill="none" stroke={l.color} strokeWidth="2" />;
      })}
      {r && (
        <>
          <line x1={xOf(hover)} x2={xOf(hover)} y1={pad} y2={h - pad} stroke="#6e7781" strokeWidth="1" strokeDasharray="3 3" />
          {lines.map((l) =>
            r[l.key] == null ? null : (
              <circle key={l.key} cx={xOf(hover)} cy={yOf(r[l.key])} r="3.5" fill={l.color} />
            )
          )}
          <Tooltip x={xOf(hover)} w={w} top={pad + 4} title={r.date} items={hoverItems} />
        </>
      )}
    </svg>
  );
}

// The future estimate chart: recent price history as a solid line, a vertical
// divider at "today", then a dotted estimate line with a light band (likely range).
function FutureChart({ historyRows, estimate }) {
  const w = 600, h = 220, pad = 6, top = 20;
  const [hover, setHover] = useState(null);
  const points = estimate.points;
  const n = historyRows.length;
  const total = n + points.length;

  const values = [
    ...historyRows.map((r) => r.close),
    ...points.flatMap((p) => [p.estimate, p.upper, p.lower]),
  ];
  const min = Math.min(...values), max = Math.max(...values);
  const span = max - min || 1;
  const xOf = (i) => pad + (i / Math.max(total - 1, 1)) * (w - 2 * pad);
  const yOf = (v) => h - pad - ((v - min) / span) * (h - top - pad);
  const fmt = (x, y) => `${x.toFixed(1)},${y.toFixed(1)}`;

  const lastClose = historyRows[n - 1].close;
  const dividerX = xOf(n - 1);

  const historyPts = historyRows.map((r, i) => fmt(xOf(i), yOf(r.close))).join(" ");

  // Future lines all start at the last real price, so they join the solid line.
  const future = (key) =>
    [fmt(dividerX, yOf(lastClose)), ...points.map((p, k) => fmt(xOf(n + k), yOf(p[key])))].join(" ");

  const bandPts = [
    fmt(dividerX, yOf(lastClose)),
    ...points.map((p, k) => fmt(xOf(n + k), yOf(p.upper))),
    ...points.map((p, k) => fmt(xOf(n + points.length - 1 - k), yOf(points[points.length - 1 - k].lower))),
  ].join(" ");

  // What to show when the mouse is over a past day (actual price) or a future day (estimate)
  let hoverTitle = "", hoverItems = [], hoverY = 0;
  if (hover != null) {
    if (hover < n) {
      const row = historyRows[hover];
      hoverTitle = row.date;
      hoverItems = [{ label: "Actual price", value: row.close, color: "#1f6feb" }];
      hoverY = yOf(row.close);
    } else {
      const p = points[hover - n];
      hoverTitle = `${p.date} (estimate)`;
      hoverItems = [
        { label: "Estimate", value: p.estimate, color: "#e36209" },
        { label: "Upper", value: p.upper, color: "#6e7781" },
        { label: "Lower", value: p.lower, color: "#6e7781" },
      ];
      hoverY = yOf(p.estimate);
    }
  }

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="chart"
      role="img"
      aria-label="Price history with future estimate"
      style={{ cursor: "crosshair" }}
      onMouseMove={(e) => setHover(indexAt(e, total, w, pad))}
      onMouseLeave={() => setHover(null)}
    >
      <polygon points={bandPts} fill="#8c959f" opacity="0.18" />
      <line
        x1={dividerX} x2={dividerX} y1={top - 6} y2={h - pad}
        stroke="#6e7781" strokeWidth="1" strokeDasharray="4 4"
      />
      <text x={dividerX - 4} y={12} fontSize="11" fill="#6e7781" textAnchor="end">Today</text>
      <text x={dividerX + 4} y={12} fontSize="11" fill="#6e7781" textAnchor="start">Estimate →</text>
      <polyline points={future("upper")} fill="none" stroke="#8c959f" strokeWidth="1.5" strokeDasharray="2 3" />
      <polyline points={future("lower")} fill="none" stroke="#8c959f" strokeWidth="1.5" strokeDasharray="2 3" />
      <polyline points={historyPts} fill="none" stroke="#1f6feb" strokeWidth="2" />
      <polyline points={future("estimate")} fill="none" stroke="#e36209" strokeWidth="2" strokeDasharray="5 4" />
      {hover != null && (
        <>
          <line x1={xOf(hover)} x2={xOf(hover)} y1={top - 6} y2={h - pad} stroke="#6e7781" strokeWidth="1" strokeDasharray="3 3" />
          <circle cx={xOf(hover)} cy={hoverY} r="4" fill={hover < n ? "#1f6feb" : "#e36209"} />
          <Tooltip x={xOf(hover)} w={w} top={top + 4} title={hoverTitle} items={hoverItems} />
        </>
      )}
    </svg>
  );
}

function Legend({ items }) {
  return (
    <p className="muted">
      {items.map(([name, color]) => (
        <span key={name} style={{ marginRight: 14 }}>
          <span
            style={{ display: "inline-block", width: 10, height: 10, background: color, marginRight: 4 }}
          />
          {name}
        </span>
      ))}
    </p>
  );
}

// The rows of the peer comparison table: [key in the data, label shown on the page]
const PEER_ROWS = [
  ["revenue_growth_percent", "Revenue growth (%)"],
  ["operating_margin_percent", "Operating margin (%)"],
  ["net_margin_percent", "Net margin (%)"],
  ["roe_percent", "Return on equity (%)"],
  ["debt_to_equity", "Debt-to-equity"],
  ["pe_ratio", "P/E ratio"],
  ["pb_ratio", "P/B ratio"],
];

// The indicator table of the technical analysis: [key in the data, label shown on the page]
const INDICATOR_ROWS = [
  ["latest_close", "Latest close"],
  ["sma20", "20-day SMA"],
  ["sma50", "50-day SMA"],
  ["ema20", "20-day EMA"],
  ["rsi14", "RSI (14)"],
  ["macd", "MACD line"],
  ["macd_signal", "Signal line"],
  ["macd_histogram", "MACD histogram"],
];

const SIGNAL_COLORS = {
  bullish: "#1a7f37",
  bearish: "#cf222e",
  overbought: "#9a6700",
  oversold: "#9a6700",
  neutral: "#6e7781",
};

// Shows profile, price history (OHLCV), validation notes and the data source.
export default function PricePanel({ ticker, period, market, onClose, onError, onResearch }) {
  const [history, setHistory] = useState(null);
  const [profile, setProfile] = useState(null);
  const [financials, setFinancials] = useState(null);
  const [fundamental, setFundamental] = useState(null);
  const [fundamentalFailed, setFundamentalFailed] = useState(false);
  const [technical, setTechnical] = useState(null);
  const [technicalFailed, setTechnicalFailed] = useState(false);
  const [horizon, setHorizon] = useState("1w"); // "1w" = 1 week, "1m" = 1 month
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setHistory(null);
    setProfile(null);
    setFinancials(null);
    setFundamental(null);
    setFundamentalFailed(false);
    setTechnical(null);
    setTechnicalFailed(false);
    setError("");
    const q = `?period=${period}&market=${market}`;
    api(`/stocks/${encodeURIComponent(ticker)}/history${q}`)
      .then((d) => !cancelled && setHistory(d))
      .catch((err) => {
        if (cancelled) return;
        if (err.status === 401) onError(err);
        else setError(err.message);
      });
    api(`/stocks/${encodeURIComponent(ticker)}/profile?market=${market}`)
      .then((d) => !cancelled && setProfile(d))
      .catch(() => {}); // the profile is optional; prices are the main result
    api(`/stocks/${encodeURIComponent(ticker)}/financials`)
      .then((d) => !cancelled && setFinancials(d))
      .catch(() => {}); // financials are optional; prices are the main result
    api(`/stocks/${encodeURIComponent(ticker)}/fundamental-analysis`)
      .then((d) => !cancelled && setFundamental(d))
      .catch(() => !cancelled && setFundamentalFailed(true)); // optional; prices are the main result
    api(`/stocks/${encodeURIComponent(ticker)}/technical-analysis?period=6mo&market=${market}`)
      .then((d) => !cancelled && setTechnical(d))
      .catch(() => !cancelled && setTechnicalFailed(true)); // optional; prices are the main result
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ticker, period, market]);

  const rows = history ? history.rows : [];
  const last = rows[rows.length - 1];
  const first = rows[0];
  const change = last && first ? ((last.close - first.close) / first.close) * 100 : null;
  const v = history && history.validation;
  const peers = fundamental && fundamental.peer_comparison;
  const peerNames = peers && peers.metrics ? Object.keys(peers.metrics) : [];

  const chartRows = technical ? technical.chart_data : [];
  const trend = technical && technical.price_trend;
  const vol = technical && technical.volatility;
  const cond = technical && technical.technical_conditions;

  // Future estimate for the chosen horizon (can be missing if there is too little history)
  const futureAll = technical && technical.future_estimate;
  const future = futureAll ? futureAll[horizon] : null;
  const futureEnd = future && future.points.length > 0 ? future.points[future.points.length - 1] : null;

  return (
    <section className="card">
      <div className="panel-head">
        <h3>{profile ? `${profile.name} (${ticker})` : ticker}</h3>
        <span className="row-actions">
          <button className="btn" onClick={() => onResearch(ticker)}>Start research</button>
          <button className="btn btn-ghost" onClick={onClose}>Close</button>
        </span>
      </div>

      <JumpButtons />

      {!history && !error && <p className="muted">Fetching data from Yahoo Finance...</p>}
      {error && <div className="alert alert-error">{error}</div>}

      {profile && (profile.sector || profile.industry) && (
        <p className="muted">
          {[profile.sector, profile.industry, profile.country, profile.currency].filter(Boolean).join(" · ")}
        </p>
      )}
      {profile && profile.summary && <p className="summary">{profile.summary}</p>}

      {history && (
        <>
          <div className="stats small">
            <div><span className="stat">{last.close}</span> Latest close ({last.date})</div>
            <div><span className="stat">{Math.max(...rows.map((r) => r.high))}</span> Period high</div>
            <div><span className="stat">{Math.min(...rows.map((r) => r.low))}</span> Period low</div>
            <div>
              <span className={`stat ${change >= 0 ? "up" : "down"}`}>{change.toFixed(2)}%</span>
              Change over {period}
            </div>
          </div>

          <LineChart rows={rows} />

          <h4>Latest 10 trading days (OHLCV)</h4>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Date</th><th>Open</th><th>High</th><th>Low</th><th>Close</th><th>Volume</th></tr>
              </thead>
              <tbody>
                {rows.slice(-10).reverse().map((r) => (
                  <tr key={r.date}>
                    <td>{r.date}</td><td>{r.open}</td><td>{r.high}</td><td>{r.low}</td>
                    <td>{r.close}</td><td>{r.volume.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h4>Data checks</h4>
          <p className="muted">
            {v.rows_received} rows received, {v.rows_kept} kept ({v.first_date} to {v.last_date}).
            Duplicates removed: {v.duplicate_dates_removed}. Rows with missing prices removed:{" "}
            {v.rows_with_missing_prices_removed}. Inconsistent rows removed: {v.inconsistent_rows_removed}.
          </p>
          <p className="muted">
            Source: <a href={history.source.url} target="_blank" rel="noreferrer">{history.source.name}</a>,
            retrieved {new Date(history.source.retrieved_at).toLocaleString()}.
          </p>
        </>
      )}

      {financials && (
        <>
          <h4>Financial statements (annual)</h4>
          {Object.entries(financials.statements).map(([name, items]) => {
            const years = [...new Set(Object.values(items).flatMap((o) => Object.keys(o)))].sort().reverse();
            if (years.length === 0) return null;
            return (
              <div key={name}>
                <h5>{name.replace("_", " ")}</h5>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>Item</th>{years.map((y) => <th key={y}>{y}</th>)}</tr>
                    </thead>
                    <tbody>
                      {Object.entries(items).map(([item, byYear]) => (
                        <tr key={item}>
                          <td>{item}</td>
                          {years.map((y) => (
                            <td key={y}>
                              {byYear[y] == null ? "-" : byYear[y].toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
          <p className="muted">
            Source: <a href={financials.source.url} target="_blank" rel="noreferrer">{financials.source.name}</a>
            {financials.from_cache ? " (served from cache)" : ""}.
          </p>
        </>
      )}

      {!fundamental && !fundamentalFailed && history && (
        <p className="muted">Calculating fundamental analysis (this can take a few seconds)...</p>
      )}
      {fundamentalFailed && (
        <p className="muted">Fundamental analysis could not be loaded for this stock.</p>
      )}

      {fundamental && (
        <>
          <h4>Fundamental analysis</h4>

          {fundamental.historical_comparison && (
            <>
              <h5>Trend: oldest year compared with latest year</h5>
              <ul>
                {fundamental.historical_comparison.summary.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </>
          )}

          {fundamental.valuation_analysis && (
            <>
              <h5>Valuation</h5>
              <p className="muted">
                P/E ratio: {fundamental.valuation_analysis.pe_ratio} · P/B ratio:{" "}
                {fundamental.valuation_analysis.pb_ratio}
              </p>
            </>
          )}

          {peerNames.length > 0 && (
            <>
              <h5>Peer comparison (latest financial year)</h5>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Measure</th>{peerNames.map((n) => <th key={n}>{n}</th>)}</tr>
                  </thead>
                  <tbody>
                    {PEER_ROWS.map(([key, label]) => (
                      <tr key={key}>
                        <td>{label}</td>
                        {peerNames.map((n) => (
                          <td key={n}>{peers.metrics[n][key]}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ul>
                {peers.versus_peer_average.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
              <p className="muted">{peers.note}</p>
            </>
          )}
          {peers && peerNames.length === 0 && peers.note && (
            <p className="muted">{peers.note}</p>
          )}

          <h5>Data quality: {fundamental.data_quality_status}</h5>
          {fundamental.data_issues.length > 0 && (
            <ul>
              {fundamental.data_issues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          )}
          <p className="muted">
            Source: {fundamental.source && fundamental.source.name}. These are calculated
            numbers, not investment advice.
          </p>
        </>
      )}

      {!technical && !technicalFailed && history && (
        <p className="muted">Calculating technical analysis (this can take a few seconds)...</p>
      )}
      {technicalFailed && (
        <p className="muted">Technical analysis could not be loaded for this stock.</p>
      )}

      {technical && (
        <>
          <h4>Technical analysis</h4>
          <p>
            Overall signal:{" "}
            <strong>{cond ? cond.overall_signal : "Not available"}</strong>
            {cond && (
              <span className="muted">
                {" "}({cond.bullish_count} bullish, {cond.bearish_count} bearish out of 3 trend rules)
              </span>
            )}
          </p>

          <h5>Indicators (latest day)</h5>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Indicator</th><th>Value</th></tr>
              </thead>
              <tbody>
                {INDICATOR_ROWS.map(([key, label]) => (
                  <tr key={key}>
                    <td>{label}</td>
                    <td>{technical.indicators[key]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {trend && trend.trend !== "Not enough data" && (
            <>
              <h5>Price trend: {trend.trend}</h5>
              <ul>
                <li>Change over the last month: {trend.change_1m_pct}%</li>
                <li>Change over the last 3 months: {trend.change_3m_pct}%</li>
                <li>Change over the whole {technical.period} period: {trend.change_period_pct}%</li>
              </ul>
            </>
          )}

          {vol && vol.volatility_label !== "Not enough data" && (
            <>
              <h5>Historical volatility: {vol.volatility_label}</h5>
              <p className="muted">
                Last 30 trading days: {vol.volatility_30d_pct}% a year · Whole period:{" "}
                {vol.volatility_period_pct}% a year
              </p>
            </>
          )}

          {cond && (
            <>
              <h5>Technical conditions</h5>
              <ul>
                {cond.conditions.map((c) => (
                  <li key={c.name}>
                    <strong>{c.name}:</strong>{" "}
                    <span style={{ color: SIGNAL_COLORS[c.signal] || "#6e7781", fontWeight: 600 }}>
                      {c.signal}
                    </span>
                    . {c.explanation}
                  </li>
                ))}
              </ul>
            </>
          )}

          {chartRows.length > 0 && futureAll && (
            <>
              <h5>Future estimate (based on past price patterns)</h5>
              <p className="row-actions">
                <button
                  className={horizon === "1w" ? "btn" : "btn btn-ghost"}
                  onClick={() => setHorizon("1w")}
                >
                  1 Week
                </button>{" "}
                <button
                  className={horizon === "1m" ? "btn" : "btn btn-ghost"}
                  onClick={() => setHorizon("1m")}
                >
                  1 Month
                </button>
              </p>

              {future ? (
                <>
                  <FutureChart historyRows={chartRows.slice(-60)} estimate={future} />
                  <Legend
                    items={[
                      ["Actual price", "#1f6feb"],
                      ["Estimate (dotted)", "#e36209"],
                      ["Likely range", "#8c959f"],
                    ]}
                  />
                  {futureEnd && (
                    <p className="muted">
                      If the recent trend simply continued, the price on {futureEnd.date} would be
                      about {futureEnd.estimate} (range {futureEnd.lower} to {futureEnd.upper}).{" "}
                      {future.basis}.
                    </p>
                  )}
                  <div
                    role="note"
                    style={{
                      background: "#fff8c5",
                      border: "1px solid #d4a72c",
                      color: "#3b2f00",
                      borderRadius: 6,
                      padding: "8px 12px",
                      fontSize: 13,
                      margin: "8px 0",
                    }}
                  >
                    <strong>Important:</strong> {future.disclaimer}
                  </div>
                </>
              ) : (
                <p className="muted">Not enough price history to show a future estimate for this stock.</p>
              )}
            </>
          )}

          {chartRows.length > 0 && (
            <>
              <h5>Price with moving averages</h5>
              <IndicatorChart
                rows={chartRows}
                label="Closing price with SMA 20, SMA 50 and EMA 20"
                lines={[
                  { key: "close", color: "#1f6feb" },
                  { key: "sma20", color: "#e36209" },
                  { key: "sma50", color: "#8250df" },
                  { key: "ema20", color: "#1a7f37" },
                ]}
              />
              <Legend
                items={[
                  ["Close", "#1f6feb"],
                  ["SMA 20", "#e36209"],
                  ["SMA 50", "#8250df"],
                  ["EMA 20", "#1a7f37"],
                ]}
              />

              <h5>RSI (14)</h5>
              <IndicatorChart
                rows={chartRows}
                label="Relative Strength Index"
                fixedRange={[0, 100]}
                lines={[{ key: "rsi14", color: "#8250df" }]}
                guides={[
                  { value: 70, label: "70 overbought" },
                  { value: 30, label: "30 oversold" },
                ]}
              />

              <h5>MACD</h5>
              <IndicatorChart
                rows={chartRows}
                label="MACD, signal line and histogram"
                lines={[
                  { key: "macd", color: "#1f6feb" },
                  { key: "signal", color: "#e36209" },
                ]}
                bars={{ key: "histogram" }}
                guides={[{ value: 0, label: "0" }]}
              />
              <Legend
                items={[
                  ["MACD line", "#1f6feb"],
                  ["Signal line", "#e36209"],
                  ["Histogram", "#1a7f37"],
                ]}
              />
              <p className="muted">
                Charts show {chartRows[0].date} to {chartRows[chartRows.length - 1].date}. Lines start
                later where an indicator needs more days of prices first.
              </p>
            </>
          )}

          <p className="muted">
            Source: {technical.source}, retrieved {new Date(technical.retrieved_at).toLocaleString()}.{" "}
            {technical.disclaimer}
          </p>
        </>
      )}

      <NewsPanel ticker={ticker} />
    </section>
  );
}
