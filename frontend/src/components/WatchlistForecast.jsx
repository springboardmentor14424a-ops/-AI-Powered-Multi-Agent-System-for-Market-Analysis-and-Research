import { useEffect, useState } from "react";
import { api } from "../api.js";

// One colour for each company line (up to 8 companies)
const COLORS = ["#1f6feb", "#e36209", "#1a7f37", "#8250df", "#cf222e", "#0a7ea4", "#bf8700", "#6e7781"];

const SIGNAL_COLORS = { Upward: "#1a7f37", Downward: "#cf222e", Mixed: "#6e7781" };

function signalColor(text) {
  const word = (text || "").split(" ")[0];
  return SIGNAL_COLORS[word] || "#6e7781";
}

const pct = (v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;

// Puts every company on one shared list of dates. Each company's prices are then
// "indexed": its first price is set to 100, so a Rs 1,300 share and a Rs 190 share
// can be compared on the same chart.
function buildChart(companies, horizon) {
  const dateSet = new Set();
  companies.forEach((c) => {
    c.history.forEach((p) => dateSet.add(p.date));
    (c.future[horizon] || []).forEach((p) => dateSet.add(p.date));
  });
  const dates = [...dateSet].sort();

  const lines = companies.map((c, k) => {
    const byDate = {};
    c.history.forEach((p) => { byDate[p.date] = p.close; });
    (c.future[horizon] || []).forEach((p) => { byDate[p.date] = p.estimate; });
    const base = c.history[0].close;
    let last = null; // if a market was closed on a day, keep the previous price
    const raw = dates.map((d) => {
      if (byDate[d] != null) last = byDate[d];
      return last;
    });
    return {
      ticker: c.ticker,
      color: COLORS[k % COLORS.length],
      raw,
      indexed: raw.map((v) => (v == null ? null : (v / base) * 100)),
      lastIdx: dates.indexOf(c.last_date), // where the real prices end and the estimate starts
    };
  });
  const dividerIdx = Math.max(...lines.map((l) => l.lastIdx));
  return { dates, lines, dividerIdx };
}

function MultiChart({ dates, lines, dividerIdx }) {
  const w = 600, h = 270, pad = 6, top = 22, bottom = 18;
  const [hover, setHover] = useState(null);

  const all = lines.flatMap((l) => l.indexed.filter((v) => v != null));
  const min = Math.min(...all, 100), max = Math.max(...all, 100);
  const span = max - min || 1;
  const xOf = (i) => pad + (i / Math.max(dates.length - 1, 1)) * (w - 2 * pad);
  const yOf = (v) => h - bottom - ((v - min) / span) * (h - top - bottom);

  const points = (values, from, to) => {
    const out = [];
    for (let i = from; i <= to && i < values.length; i++) {
      if (values[i] != null) out.push(`${xOf(i).toFixed(1)},${yOf(values[i]).toFixed(1)}`);
    }
    return out.join(" ");
  };

  function onMove(e) {
    const box = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * w;
    const i = Math.round(((x - pad) / (w - 2 * pad)) * (dates.length - 1));
    setHover(Math.min(Math.max(i, 0), dates.length - 1));
  }

  // The hover box: one line per company with its indexed value and real price
  const boxW = 215, lineH = 15;
  const boxH = 24 + lines.length * lineH;
  const hx = hover == null ? 0 : xOf(hover);
  const boxLeft = hx > w / 2 ? hx - boxW - 10 : hx + 10;

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="chart"
      role="img"
      aria-label="Future estimate of the watchlist companies, indexed to 100"
      style={{ cursor: "crosshair" }}
      onMouseMove={onMove}
      onMouseLeave={() => setHover(null)}
    >
      <line x1={pad} x2={w - pad} y1={yOf(100)} y2={yOf(100)} stroke="#8c959f" strokeWidth="1" strokeDasharray="4 4" />
      <text x={pad + 2} y={yOf(100) - 3} fontSize="10" fill="#6e7781">100 = start</text>

      <line x1={xOf(dividerIdx)} x2={xOf(dividerIdx)} y1={top - 6} y2={h - bottom} stroke="#6e7781" strokeWidth="1" strokeDasharray="4 4" />
      <text x={xOf(dividerIdx) - 4} y={12} fontSize="11" fill="#6e7781" textAnchor="end">Today</text>
      <text x={xOf(dividerIdx) + 4} y={12} fontSize="11" fill="#6e7781" textAnchor="start">Estimate →</text>

      {lines.map((l) => (
        <g key={l.ticker}>
          <polyline points={points(l.indexed, 0, l.lastIdx)} fill="none" stroke={l.color} strokeWidth="2" />
          <polyline points={points(l.indexed, l.lastIdx, dates.length - 1)} fill="none" stroke={l.color} strokeWidth="2" strokeDasharray="5 4" />
        </g>
      ))}

      <text x={pad} y={h - 4} fontSize="10" fill="#6e7781" textAnchor="start">{dates[0]}</text>
      <text x={w / 2} y={h - 4} fontSize="10" fill="#6e7781" textAnchor="middle">{dates[Math.floor(dates.length / 2)]}</text>
      <text x={w - pad} y={h - 4} fontSize="10" fill="#6e7781" textAnchor="end">{dates[dates.length - 1]}</text>

      {hover != null && (
        <>
          <line x1={hx} x2={hx} y1={top - 6} y2={h - bottom} stroke="#6e7781" strokeWidth="1" strokeDasharray="3 3" />
          {lines.map((l) =>
            l.indexed[hover] == null ? null : (
              <circle key={l.ticker} cx={hx} cy={yOf(l.indexed[hover])} r="3.5" fill={l.color} />
            )
          )}
          <g pointerEvents="none">
            <rect x={boxLeft} y={top} width={boxW} height={boxH} rx="5" fill="#ffffff" stroke="#8c959f" opacity="0.96" />
            <text x={boxLeft + 8} y={top + 16} fontSize="11" fontWeight="600" fill="#24292f">
              {dates[hover]}{hover > dividerIdx ? " (estimate)" : ""}
            </text>
            {lines.map((l, k) => (
              <text key={l.ticker} x={boxLeft + 8} y={top + 16 + (k + 1) * lineH} fontSize="11" fill={l.color}>
                {l.ticker}: {l.indexed[hover] == null ? "-" : `${l.indexed[hover].toFixed(1)}  (${l.raw[hover].toFixed(2)})`}
              </text>
            ))}
          </g>
        </>
      )}
    </svg>
  );
}

// Shows the future estimate of every watchlist company on one chart, with a table below.
export default function WatchlistForecast({ tickers, onError }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState("");
  const [horizon, setHorizon] = useState("1w"); // "1w" = 1 week, "1m" = 1 month

  const key = tickers.join(",");
  useEffect(() => {
    let cancelled = false;
    setData(null);
    setFailed("");
    api("/watchlist/forecast")
      .then((d) => !cancelled && setData(d))
      .catch((err) => {
        if (cancelled) return;
        if (err.status === 401) onError(err);
        else setFailed(err.message);
      });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const companies = data ? data.companies : [];
  const chart = companies.length > 0 ? buildChart(companies, horizon) : null;

  return (
    <section className="card">
      <h4>Future estimate: all watchlist companies</h4>
      <p className="muted">
        Every company starts at 100 so they can be compared on one chart. Solid lines are real prices,
        dotted lines continue each company&apos;s recent trend.
      </p>

      {!data && !failed && (
        <p className="muted">Calculating estimates for your watchlist (this can take a few seconds)...</p>
      )}
      {failed && <p className="muted">The watchlist estimates could not be loaded: {failed}</p>}

      {data && (
        <>
          {data.skipped.length > 0 && (
            <p className="muted">
              Could not load: {data.skipped.map((s) => `${s.ticker} (${s.reason})`).join("; ")}
            </p>
          )}

          {chart && (
            <>
              <p className="row-actions">
                <button className={horizon === "1w" ? "btn" : "btn btn-ghost"} onClick={() => setHorizon("1w")}>
                  1 Week
                </button>{" "}
                <button className={horizon === "1m" ? "btn" : "btn btn-ghost"} onClick={() => setHorizon("1m")}>
                  1 Month
                </button>
              </p>

              <MultiChart dates={chart.dates} lines={chart.lines} dividerIdx={chart.dividerIdx} />

              <p className="muted">
                {chart.lines.map((l) => (
                  <span key={l.ticker} style={{ marginRight: 14 }}>
                    <span style={{ display: "inline-block", width: 10, height: 10, background: l.color, marginRight: 4 }} />
                    {l.ticker}
                  </span>
                ))}
              </p>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Stock</th><th>Latest close</th><th>Signal</th><th>RSI (14)</th>
                      <th>1 week estimate</th><th>1 month estimate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {companies.map((c, k) => (
                      <tr key={c.ticker}>
                        <td style={{ color: COLORS[k % COLORS.length], fontWeight: 600 }}>{c.ticker}</td>
                        <td>{c.latest_close}</td>
                        <td style={{ color: signalColor(c.overall_signal), fontWeight: 600 }}>{c.overall_signal}</td>
                        <td>{c.rsi14}</td>
                        <td>{c.estimate_1w} ({pct(c.change_1w_pct)})</td>
                        <td>{c.estimate_1m} ({pct(c.change_1m_pct)})</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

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
                <strong>Important:</strong> {data.disclaimer}
              </div>
            </>
          )}

          {!chart && <p className="muted">None of your watchlist stocks has enough price history for an estimate.</p>}
        </>
      )}
    </section>
  );
}
