import { useEffect, useState } from "react";
import { api } from "../api.js";

const box = {
  padding: "12px 14px",
  marginBottom: 12,
  borderRadius: 12,
  background: "#f8f7ff",
  border: "1px solid #e0dcff",
};

function List({ items }) {
  return (
    <ul style={{ margin: "4px 0", paddingLeft: 18 }}>
      {(items || []).map((t, i) => <li key={i}>{t}</li>)}
    </ul>
  );
}

// One scenario graph: past prices (solid line) followed by the scenario (dotted line)
function ScenarioChart({ title, history, future, color, min, max }) {
  const [hover, setHover] = useState(null); // which point the mouse is on
  const w = 300, h = 150, pad = 8;
  const all = [...history, ...future];
  const total = all.length;
  const x = (i) => pad + (i / Math.max(total - 1, 1)) * (w - 2 * pad);
  const y = (v) => h - pad - ((v - min) / (max - min || 1)) * (h - 2 * pad);
  const line = (values, start) => values.map((v, i) => `${x(start + i)},${y(v)}`).join(" ");
  const last = history[history.length - 1];

  // Turn the mouse position into the nearest point on the line
  function onMove(e) {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * w;
    const i = Math.round(((px - pad) / (w - 2 * pad)) * (total - 1));
    setHover(Math.min(Math.max(i, 0), total - 1));
  }

  const i = hover !== null && hover < total ? hover : null;
  let label = "Point at the graph to see the price";
  if (i !== null) {
    const daysAgo = history.length - 1 - i;
    const when =
      daysAgo > 0 ? `Past, ${daysAgo} trading days ago`
      : daysAgo === 0 ? "Latest price"
      : `Estimate, day ${-daysAgo} ahead`;
    label = `${when}: ₹${Number(all[i]).toFixed(2)}`;
  }

  return (
    <div style={{ flex: "1 1 260px" }}>
      <strong style={{ color }}>{title}</strong>
      <svg viewBox={`0 0 ${w} ${h}`} onPointerMove={onMove} onPointerDown={onMove}
           onPointerLeave={() => setHover(null)}
           style={{ width: "100%", background: "#ffffff", borderRadius: 8, cursor: "crosshair" }}>
        <polyline points={line(history, 0)} fill="none" stroke="#1f6feb" strokeWidth="2" />
        <polyline
          points={line([last, ...future], history.length - 1)}
          fill="none" stroke={color} strokeWidth="2" strokeDasharray="5 4"
        />
        {i !== null && (
          <>
            <line x1={x(i)} x2={x(i)} y1={pad} y2={h - pad} stroke="#999" strokeDasharray="3 3" />
            <circle cx={x(i)} cy={y(all[i])} r="4" fill={color} />
          </>
        )}
      </svg>
      <div style={{ color: "#333", fontWeight: 600 }}>{label}</div>
      <div className="muted">From {last} to {future[future.length - 1]}</div>
    </div>
  );
}

function Scenarios({ scenarios, prices }) {
  const [horizon, setHorizon] = useState("one_week");
  const chosen = scenarios && scenarios[horizon];
  const history = prices.slice(-60);
  if (!chosen || history.length === 0) return <p className="muted">Not enough data for scenarios.</p>;

  const trend = chosen.points.map((p) => p.trend);
  const downside = chosen.points.map((p) => p.downside);
  // Both graphs use the same scale, so they can be compared fairly
  const all = [...history, ...trend, ...downside];
  const min = Math.min(...all), max = Math.max(...all);

  return (
    <>
      <p>
        <button className={horizon === "one_week" ? "btn" : "btn btn-ghost"} onClick={() => setHorizon("one_week")}>
          1 Week
        </button>{" "}
        <button className={horizon === "one_month" ? "btn" : "btn btn-ghost"} onClick={() => setHorizon("one_month")}>
          1 Month
        </button>
      </p>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <ScenarioChart title="If the recent trend continues" history={history} future={trend}
                       color="#1a7f37" min={min} max={max} />
        <ScenarioChart title="Downside scenario (bad case)" history={history} future={downside}
                       color="#cf222e" min={min} max={max} />
      </div>
      <p className="muted">{scenarios.note}</p>
    </>
  );
}

// Everything about one company, collected from all the agents
function CompanyRisk({ ticker, market, onSummary }) {
  const [risk, setRisk] = useState(null);
  const [error, setError] = useState("");
  const [technical, setTechnical] = useState(null);
  const [fundamental, setFundamental] = useState(null);
  const [news, setNews] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setRisk(null);
    setError("");
    setTechnical(null);
    setFundamental(null);
    setNews(null);
    const base = `/stocks/${encodeURIComponent(ticker)}`;
    const q = market ? `?market=${market}` : "";

    api(`${base}/risk-analysis${q}`)
      .then((d) => {
        if (cancelled) return;
        setRisk(d);
        if (onSummary) onSummary(ticker, d);
      })
      .catch((err) => !cancelled && setError(err.message));
    api(`${base}/technical-analysis?period=1y${market ? `&market=${market}` : ""}`)
      .then((d) => !cancelled && setTechnical(d)).catch(() => {});
    api(`${base}/fundamental-analysis${q}`)
      .then((d) => !cancelled && setFundamental(d)).catch(() => {});
    api(`${base}/news-analysis${q}`)
      .then((d) => !cancelled && setNews(d)).catch(() => {});

    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ticker, market]);

  if (error) return <p className="muted">{ticker}: risk analysis could not be loaded: {error}</p>;
  if (!risk) return <p className="muted">{ticker}: calculating risk analysis...</p>;

  const { volatility: vol, drawdown: dd, financial_and_sector: fin } = risk;
  const invested = dd.if_5000_rupees_was_invested_at_the_start;
  const terms = risk.uncertainty_and_limitations;
  const prices = technical ? technical.chart_data.map((r) => r.close).filter((c) => c != null) : [];

  return (
    <section className="card">
      <h4>{risk.ticker}</h4>

      <div style={box}>
        <h5>What the other agents found</h5>
        <p>
          <strong>Technical:</strong>{" "}
          {technical ? technical.technical_conditions.overall_signal : "Loading or not available"}
        </p>
        <p>
          <strong>Fundamental:</strong>{" "}
          {fundamental && fundamental.valuation_analysis
            ? `P/E ${fundamental.valuation_analysis.pe_ratio}, P/B ${fundamental.valuation_analysis.pb_ratio}`
            : "Loading or not available"}
        </p>
        {fundamental && fundamental.historical_comparison && (
          <List items={fundamental.historical_comparison.summary} />
        )}
        <p>
          <strong>News:</strong>{" "}
          {news ? `${news.overall_sentiment} (${news.news_count} stories)` : "Loading or not available"}
        </p>
      </div>

      <div style={box}>
        <h5>1. Historical volatility</h5>
        <p>
          {vol.level || vol.status}
          {vol.level && ` — last 30 days: ${vol.last_30_days_percent_a_year}% a year, past year: ${vol.past_year_percent_a_year}% a year`}
        </p>
      </div>

      <div style={box}>
        <h5>2. Maximum drawdown, financial and sector risks</h5>
        {dd.maximum_drawdown_percent !== undefined ? (
          <>
            <p><strong>Maximum drawdown: {dd.maximum_drawdown_percent}%</strong> (from {dd.fell_from} to {dd.fell_to})</p>
            <p className="muted">Formula: {dd.formula}</p>
            {invested && (
              <p>
                ₹5,000 invested on {invested.start_date}: lowest ₹{invested.lowest_value}, highest
                ₹{invested.highest_value}, latest ₹{invested.latest_value}.
              </p>
            )}
          </>
        ) : (
          <p>{dd.status}</p>
        )}
        <strong>Financial risks</strong>
        <List items={fin.financial_risks} />
        <p>Debt-to-equity: {fin.debt_to_equity ?? "Not available"}</p>
        <strong>Common risks in the {fin.sector} sector</strong>
        <List items={fin.common_sector_risks} />
      </div>

      <div style={box}>
        <h5>3. Conflicting findings between agents</h5>
        <List items={risk.conflicting_findings} />
      </div>

      <div style={box}>
        <h5>4. Missing or outdated information</h5>
        <List items={risk.missing_or_outdated} />
      </div>

      <div style={box}>
        <h5>5. Alternative scenarios</h5>
        <Scenarios scenarios={risk.alternative_scenarios} prices={prices} />
      </div>

      <div style={box}>
        <h5>6. Uncertainty and limitations</h5>
        {Object.entries(terms.meaning_of_terms).map(([name, meaning]) => (
          <p key={name}><strong>{name}:</strong> {meaning}</p>
        ))}
        <List items={terms.limits} />
      </div>
    </section>
  );
}

// Used inside the stock panel
export default function RiskPanel({ ticker }) {
  return (
    <div style={{ marginTop: 24 }}>
      <h3>Risk analysis</h3>
      <CompanyRisk ticker={ticker} />
    </div>
  );
}

// The separate Risk analysis page: one company, several, or the whole watchlist
export function RiskPage({ watchlist, market }) {
  const [typed, setTyped] = useState("");
  const [picked, setPicked] = useState([]);
  const [shown, setShown] = useState([]);
  const [summaries, setSummaries] = useState({});
  const saved = watchlist.map((s) => s.ticker);

  const toggle = (t) =>
    setPicked(picked.includes(t) ? picked.filter((p) => p !== t) : [...picked, t]);
  const addSummary = (ticker, data) => setSummaries((old) => ({ ...old, [ticker]: data }));

  function analyseTyped(e) {
    e.preventDefault();
    if (typed.trim()) setShown([typed.trim().toUpperCase()]);
  }

  return (
    <>
      <section className="card">
        <h4>Analyse one company</h4>
        <form className="inline" onSubmit={analyseTyped}>
          <input placeholder="Ticker, e.g. TCS or RELIANCE" value={typed}
                 onChange={(e) => setTyped(e.target.value)} maxLength={20} />
          <button className="btn">Analyse</button>
        </form>

        <h4>Or choose from your watchlist</h4>
        {saved.length === 0 && <p className="muted">Your watchlist is empty.</p>}
        <p>
          {saved.map((t) => (
            <label key={t} style={{ display: "inline-block", marginRight: 16 }}>
              <input type="checkbox" checked={picked.includes(t)} onChange={() => toggle(t)}
                     style={{ width: "auto", marginRight: 6 }} />
              {t}
            </label>
          ))}
        </p>
        <button className="btn" disabled={picked.length === 0} onClick={() => setShown(picked)}>
          Analyse selected
        </button>{" "}
        <button className="btn btn-ghost" disabled={saved.length === 0}
                onClick={() => setShown(saved.slice(0, 8))}>
          Analyse whole watchlist (up to 8)
        </button>
      </section>

      {shown.length > 1 && (
        <section className="card">
          <h4>Comparison</h4>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Company</th><th>Volatility</th><th>Max drawdown</th><th>Debt-to-equity</th><th>1-month bad case</th></tr>
              </thead>
              <tbody>
                {shown.map((t) => {
                  const d = summaries[t];
                  const month = d && d.alternative_scenarios.one_month;
                  return (
                    <tr key={t}>
                      <td>{t}</td>
                      <td>{d ? d.volatility.level || "Not available" : "Loading..."}</td>
                      <td>{d ? `${d.drawdown.maximum_drawdown_percent ?? "-"}%` : "..."}</td>
                      <td>{d ? d.financial_and_sector.debt_to_equity ?? "-" : "..."}</td>
                      <td>{month ? month.downside_case_at_end : "..."}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {shown.map((t) => (
        <CompanyRisk key={t} ticker={t} market={market} onSummary={addSummary} />
      ))}
    </>
  );
}
