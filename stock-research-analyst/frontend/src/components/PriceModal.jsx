import { useEffect, useMemo, useState } from "react";
import { api, PERIODS } from "../api.js";
import { fmt, fmtBig, pct, ratingClass, when } from "../format.js";
import TechnicalTab from "./TechnicalTab.jsx";
import { Alert, Empty, Spinner } from "./ui.jsx";

// Stock details window: prices, company, financials, analysis, history, peers and data sources.

const SECTION_LABELS = {
  price_history: "Historical prices (OHLCV)",
  company_profile: "Company profile",
  income_statement: "Income statement",
  balance_sheet: "Balance sheet",
  cash_flow: "Cash flow statement",
};

function SourceLine({ source }) {
  if (!source) return null;
  return (
    <p className="mt-2 text-xs text-ink-400">
      Source: <a href={source.url} target="_blank" rel="noreferrer" className="text-neon-400 hover:text-neon-300 hover:underline">{source.name}</a>
      {" · "}retrieved {when(source.retrieved_at)}
      {source.from_cache ? " (cached)" : ""}
    </p>
  );
}

// SVG area chart of closing prices (no chart library needed).
function CloseChart({ rows }) {
  if (rows.length < 2) return null;
  const W = 600, H = 170, P = 10;
  const closes = rows.map((r) => r.close);
  const min = Math.min(...closes), max = Math.max(...closes);
  const span = max - min || 1;
  const x = (i) => P + (i / (closes.length - 1)) * (W - 2 * P);
  const y = (c) => H - P - ((c - min) / span) * (H - 2 * P);
  const line = closes.map((c, i) => `${x(i)},${y(c)}`).join(" ");
  const area = `${P},${H - P} ${line} ${W - P},${H - P}`;
  const up = closes[closes.length - 1] >= closes[0];
  const color = up ? "#39ff88" : "#f87171";
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full rounded-xl border border-ink-600 bg-ink-900" role="img" aria-label="Closing price chart">
      <defs>
        <linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.35" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon points={area} fill="url(#areaFill)" />
      <polyline points={line} fill="none" stroke={color} strokeWidth="2" style={{ filter: `drop-shadow(0 0 4px ${color})` }} />
      <circle cx={x(closes.length - 1)} cy={y(closes[closes.length - 1])} r="4" fill={color} />
    </svg>
  );
}

function Chips({ options, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button key={o.value} onClick={() => onChange(o.value)} className={`chip ${value === o.value ? "chip-active" : ""}`}>{o.label}</button>
      ))}
    </div>
  );
}

function PricesTab({ ticker, market, defaultPeriod }) {
  const [period, setPeriod] = useState(defaultPeriod || "6M");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    api
      .getHistory(ticker, market, period)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && (setData(null), setError(e.message)))
      .finally(() => !cancelled && setLoading(false));
    return () => { cancelled = true; };
  }, [ticker, market, period]);

  const newestFirst = useMemo(() => (data ? [...data.data].reverse() : []), [data]);

  return (
    <div className="space-y-3">
      <Chips options={PERIODS} value={period} onChange={setPeriod} />
      {loading && <Spinner label="Loading prices…" />}
      <Alert>{error}</Alert>
      {data && !loading && (
        <>
          <p className="text-xs text-ink-400">{data.count} trading days · daily OHLCV · split/dividend-adjusted prices</p>
          <CloseChart rows={data.data} />
          <div className="max-h-72 overflow-auto rounded-xl border border-ink-600">
            <table className="w-full text-right text-sm">
              <thead className="sticky top-0 bg-ink-800">
                <tr>
                  <th className="th text-left">Date</th>
                  <th className="th">Open</th><th className="th">High</th><th className="th">Low</th>
                  <th className="th">Close</th><th className="th">Volume</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-700">
                {newestFirst.map((r) => (
                  <tr key={r.date} className="row">
                    <td className="px-3 py-1.5 text-left text-ink-300">{r.date}</td>
                    <td className="px-3 py-1.5">{fmt(r.open)}</td>
                    <td className="px-3 py-1.5">{fmt(r.high)}</td>
                    <td className="px-3 py-1.5">{fmt(r.low)}</td>
                    <td className="px-3 py-1.5 font-semibold text-neon-300">{fmt(r.close)}</td>
                    <td className="px-3 py-1.5 text-ink-300">{r.volume.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <SourceLine source={data.source} />
        </>
      )}
    </div>
  );
}

const PROFILE_ROWS = [
  ["Sector", "sector"], ["Industry", "industry"], ["Country", "country"], ["Exchange", "exchange"],
  ["Trading currency", "currency"], ["Statements currency", "financial_currency"], ["Employees", "employees"],
  ["Market cap", "market_cap", fmtBig], ["P/E (trailing)", "pe_ratio", fmt], ["P/E (forward)", "forward_pe", fmt],
  ["EPS (trailing)", "eps", fmt], ["Price / book", "price_to_book", fmt], ["Dividend yield", "dividend_yield", fmt],
  ["Beta", "beta", fmt], ["52-week high", "fifty_two_week_high", fmt], ["52-week low", "fifty_two_week_low", fmt],
];

function Unavailable({ fund, section }) {
  const item = fund.unavailable.find((u) => u.section === section);
  return <Alert type="warn">{`${SECTION_LABELS[section]} not available. ${item ? item.reason : ""}`}</Alert>;
}

function CompanyTab({ fund, loading, error }) {
  if (loading) return <Spinner label="Loading company data…" />;
  if (error) return <Alert>{error}</Alert>;
  if (!fund) return null;
  const p = fund.profile;
  return (
    <div className="space-y-3">
      {!p ? (
        <Unavailable fund={fund} section="company_profile" />
      ) : (
        <>
          <dl className="grid grid-cols-1 gap-x-8 gap-y-1 text-sm sm:grid-cols-2">
            {PROFILE_ROWS.filter(([, key]) => p[key] !== null && p[key] !== undefined).map(([label, key, f]) => (
              <div key={key} className="row flex justify-between rounded px-1 py-1.5">
                <dt className="text-ink-300">{label}</dt>
                <dd className="font-semibold">{f ? f(p[key]) : typeof p[key] === "number" ? p[key].toLocaleString() : p[key]}</dd>
              </div>
            ))}
          </dl>
          {p.website && (
            <p className="text-sm">Website: <a href={p.website} target="_blank" rel="noreferrer" className="text-neon-400 hover:text-neon-300 hover:underline">{p.website}</a></p>
          )}
          {p.business_summary && <p className="panel text-sm leading-relaxed text-ink-200">{p.business_summary}</p>}
        </>
      )}
      <SourceLine source={fund.sources.find((s) => s.section === "company_profile")} />
    </div>
  );
}

const STATEMENTS = [["income_statement", "Income statement"], ["balance_sheet", "Balance sheet"], ["cash_flow", "Cash flow"]];

function FinancialsTab({ fund, loading, error, frequency, setFrequency }) {
  const [which, setWhich] = useState("income_statement");
  const statement = fund ? fund[which] : null;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {STATEMENTS.map(([key, label]) => (
          <button key={key} onClick={() => setWhich(key)} className={`chip ${which === key ? "chip-active" : ""}`}>{label}</button>
        ))}
        <select className="input ml-auto w-auto" value={frequency} onChange={(e) => setFrequency(e.target.value)} aria-label="Frequency">
          <option value="annual">Annual</option>
          <option value="quarterly">Quarterly</option>
        </select>
      </div>
      {loading && <Spinner label="Loading financial statements…" />}
      <Alert>{error}</Alert>
      {fund && !loading && (
        <>
          {!statement ? (
            <Unavailable fund={fund} section={which} />
          ) : (
            <div className="max-h-80 overflow-auto rounded-xl border border-ink-600">
              <table className="w-full text-right text-sm">
                <thead className="sticky top-0 bg-ink-800">
                  <tr>
                    <th className="th text-left">Item</th>
                    {statement.periods.map((d) => <th key={d} className="th">{d}</th>)}
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-700">
                  {statement.rows.map((r) => (
                    <tr key={r.item} className="row">
                      <td className="px-3 py-1.5 text-left text-ink-200">{r.item}</td>
                      {r.values.map((v, i) => <td key={i} className="px-3 py-1.5">{fmtBig(v)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="text-xs text-ink-400">Values in {fund.profile?.financial_currency || "the company's reporting currency"}; "—" means not reported.</p>
          <SourceLine source={fund.sources.find((s) => s.section === which)} />
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- analysis
function RatioTile({ label, value, suffix = "", basis, reason, reported }) {
  const has = value !== null && value !== undefined;
  return (
    <div className="tile">
      <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">{label}</p>
      <p className={`mt-1 text-2xl font-extrabold ${has ? "text-neon-400 [text-shadow:0_0_14px_rgba(57,255,136,0.35)]" : "text-ink-400"}`}>
        {has ? `${fmt(value)}${suffix}` : "N/A"}
      </p>
      <p className="mt-1 text-xs text-ink-400">{has ? basis : reason}</p>
      {reported !== null && reported !== undefined && <p className="mt-1 text-xs text-ink-400">Yahoo reports {fmt(reported)}</p>}
    </div>
  );
}

function AnalysisTab({ data, loading, error }) {
  if (loading) return <Spinner label="Running fundamental analysis…" />;
  if (error) return <Alert>{error}</Alert>;
  if (!data) return null;
  const { ratios: r, profitability: p, stability: s, data_quality: dq } = data;
  const m = r.margins;
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="tile">
          <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">Profitability</p>
          <span className={`${ratingClass(p.rating)} mt-2`}>{p.label}</span>
          <p className="mt-2 text-xs text-ink-300">{p.reason}</p>
        </div>
        <div className="tile">
          <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">Financial stability</p>
          <span className={`${ratingClass(s.rating)} mt-2`}>{s.label}</span>
          <p className="mt-2 text-xs text-ink-300">{s.score !== null ? `Score ${s.score.toFixed(1)} out of 2` : "Not enough data to score."}{s.debt_to_equity_trend ? ` · debt-to-equity ${s.debt_to_equity_trend.toLowerCase()}` : ""}</p>
        </div>
        <div className="tile">
          <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">Data quality</p>
          <span className={`${ratingClass(dq.status === "good" ? "good" : dq.status === "fair" ? "fair" : "weak")} mt-2 capitalize`}>{dq.status}</span>
          <p className="mt-2 text-xs text-ink-300">{dq.counts.error} errors · {dq.counts.warning} warnings · {dq.counts.info} notes</p>
        </div>
      </div>

      <section className="space-y-2">
        <h4 className="text-sm font-semibold text-neon-300">Valuation and returns</h4>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <RatioTile label="P/E" value={r.pe.value} basis={r.pe.basis} reason={r.pe.reason} reported={r.pe.reported} />
          <RatioTile label="P/B" value={r.pb.value} basis={r.pb.basis} reason={r.pb.reason} reported={r.pb.reported} />
          <RatioTile label="ROE" value={r.roe.latest_pct} suffix="%" basis="Net income / shareholders' equity" reason={r.roe.reason} />
          <RatioTile label="ROA" value={r.roa.latest_pct} suffix="%" basis="Net income / total assets" reason={r.roa.reason} />
        </div>
        <p className="text-xs text-ink-400">
          Margins: gross {pct(m.gross_pct)} · operating {pct(m.operating_pct)} · net {pct(m.net_pct)}
          {data.price ? ` · latest price ${fmt(data.price.value)} (${data.price.date})` : " · latest price unavailable"}
        </p>
        <p className="text-xs text-ink-400">{p.criteria}</p>
      </section>

      <section className="space-y-2">
        <h4 className="text-sm font-semibold text-neon-300">Debt and financial stability</h4>
        <div className="overflow-x-auto rounded-xl border border-ink-600">
          <table className="w-full text-left text-sm">
            <thead className="bg-ink-800"><tr><th className="th">Measure</th><th className="th text-right">Value</th><th className="th">Rating</th><th className="th">What it means</th></tr></thead>
            <tbody className="divide-y divide-ink-700">
              {s.metrics.map((x) => (
                <tr key={x.key} className="row">
                  <td className="px-3 py-2"><span className="font-medium">{x.label}</span><br /><span className="text-xs text-ink-400">{x.formula}</span></td>
                  <td className="px-3 py-2 text-right font-mono">{x.key === "net_debt" ? fmtBig(x.value) : fmt(x.value)}</td>
                  <td className="px-3 py-2">{x.rating ? <span className={ratingClass(x.rating)}>{x.rating}</span> : <span className="text-ink-400">—</span>}</td>
                  <td className="px-3 py-2 text-xs text-ink-300">{x.comment}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {s.caveats.map((c) => <Alert key={c} type="warn">{c}</Alert>)}
        <p className="text-xs text-ink-400">{s.criteria}</p>
      </section>

      <section className="space-y-2">
        <h4 className="text-sm font-semibold text-neon-300">Missing or inconsistent information</h4>
        {dq.issues.length === 0 ? (
          <Alert type="success">No missing or inconsistent values were found in the data used.</Alert>
        ) : (
          <ul className="space-y-1.5">
            {dq.issues.map((i, idx) => (
              <li key={idx} className="panel flex items-start gap-3 !p-2.5 text-sm">
                <span className={ratingClass(i.severity)}>{i.severity}</span>
                <span className="text-ink-200">{i.message} <span className="text-xs text-ink-400">({i.category})</span></span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div>
        {data.sources.map((src) => <SourceLine key={src.section} source={{ ...src, name: `${src.name}: ${SECTION_LABELS[src.section] || src.section}` }} />)}
        <p className="mt-2 text-xs text-ink-400">{data.note}</p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- history
function HistoryTab({ data, loading, error }) {
  if (loading) return <Spinner label="Comparing historical performance…" />;
  if (error) return <Alert>{error}</Alert>;
  if (!data) return null;
  const h = data.history;
  if (!h.metrics.length) return <Empty>{h.summary[0]}</Empty>;
  const show = (m, v) => (m.kind === "percent" ? pct(v) : m.kind === "ratio" ? fmt(v) : fmtBig(v));
  return (
    <div className="space-y-4">
      <ul className="space-y-1.5">
        {h.summary.map((s) => (
          <li key={s} className="panel flex items-start gap-2 !p-2.5 text-sm text-ink-200">
            <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-neon-400 shadow-glow-sm" />{s}
          </li>
        ))}
      </ul>
      <div className="overflow-x-auto rounded-xl border border-ink-600">
        <table className="w-full text-right text-sm">
          <thead className="bg-ink-800">
            <tr>
              <th className="th text-left">Metric</th>
              {h.periods.map((p) => <th key={p} className="th">{p}</th>)}
              <th className="th">CAGR</th>
              <th className="th text-left">Trend</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-ink-700">
            {h.metrics.map((m) => (
              <tr key={m.key} className="row">
                <td className="px-3 py-2 text-left font-medium">{m.label}</td>
                {m.values.map((v, i) => (
                  <td key={i} className="px-3 py-2">
                    {show(m, v)}
                    {m.kind === "amount" && m.yoy_pct[i] !== null && (
                      <span className={`block text-xs ${m.yoy_pct[i] >= 0 ? "text-neon-400" : "text-red-300"}`}>{m.yoy_pct[i] >= 0 ? "+" : ""}{m.yoy_pct[i].toFixed(1)}%</span>
                    )}
                  </td>
                ))}
                <td className="px-3 py-2 font-mono">{m.cagr_pct !== null ? `${m.cagr_pct > 0 ? "+" : ""}${m.cagr_pct.toFixed(1)}%` : "—"}</td>
                <td className="px-3 py-2 text-left"><span className={ratingClass(m.assessment === "neutral" ? "stable" : m.assessment)}>{m.label}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-ink-400">Annual statements, latest year first. Small figures under each value are year-over-year changes; CAGR is the average yearly growth across the periods shown.</p>
    </div>
  );
}

// ---------------------------------------------------------------- peers
function verdictClass(v) {
  if (!v) return "badge badge-neutral";
  if (v.startsWith("Better") || v.startsWith("Less leveraged")) return "badge badge-good";
  if (v.startsWith("Weaker") || v.startsWith("More leveraged")) return "badge badge-weak";
  if (v.startsWith("Trades")) return "badge badge-fair";
  return "badge badge-neutral";
}

function PeersTab({ ticker, market }) {
  const [text, setText] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function run(peers) {
    setLoading(true);
    setError("");
    try {
      setData(await api.getPeers(ticker, market, peers));
    } catch (e) {
      setData(null);
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => { run(""); }, [ticker, market]); // eslint-disable-line react-hooks/exhaustive-deps

  const cols = [
    ["Mkt cap", (m) => fmtBig(m.market_cap)], ["P/E", (m) => fmt(m.pe)], ["P/B", (m) => fmt(m.pb)],
    ["ROE", (m) => pct(m.roe_pct)], ["Net margin", (m) => pct(m.net_margin_pct)], ["D/E", (m) => fmt(m.debt_to_equity)],
    ["Rev growth", (m) => pct(m.revenue_growth_pct)],
  ];

  return (
    <div className="space-y-4">
      <form onSubmit={(e) => { e.preventDefault(); run(text.trim()); }} className="flex flex-col gap-2 sm:flex-row">
        <input className="input" value={text} onChange={(e) => setText(e.target.value)} placeholder={`Optional: peer tickers on ${market}, e.g. INFY, WIPRO (blank = default peers)`} aria-label="Peer tickers" />
        <button className="btn whitespace-nowrap" disabled={loading}>{loading ? "Comparing…" : "Compare"}</button>
      </form>
      {loading && <Spinner label="Fetching peer financials (the first run can take a few seconds)…" />}
      <Alert>{error}</Alert>
      {data && !loading && (
        <>
          {data.peer_group && <p className="text-sm text-ink-300">Peer group: <span className="font-semibold text-neon-300">{data.peer_group}</span></p>}
          {data.note && <Alert type="warn">{data.note}</Alert>}
          {data.skipped.map((s) => <Alert key={s.ticker} type="warn">{`${s.ticker}: ${s.reason}`}</Alert>)}

          <div className="overflow-x-auto rounded-xl border border-ink-600">
            <table className="w-full text-right text-sm">
              <thead className="bg-ink-800">
                <tr>
                  <th className="th text-left">Company</th>
                  {cols.map(([c]) => <th key={c} className="th">{c}</th>)}
                  <th className="th text-left">Profitability</th>
                  <th className="th text-left">Stability</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-700">
                {[{ ...data.target, available: true, isTarget: true }, ...data.peers].map((c) => (
                  <tr key={c.ticker} className={`row ${c.isTarget ? "bg-neon-400/5" : ""}`}>
                    <td className="px-3 py-2 text-left"><span className="font-semibold">{c.ticker}</span>{c.isTarget && <span className="badge badge-good ml-2">selected</span>}<br /><span className="text-xs text-ink-400">{c.company_name}</span></td>
                    {c.available ? (
                      <>
                        {cols.map(([name, f]) => <td key={name} className="px-3 py-2 font-mono">{f(c.metrics)}</td>)}
                        <td className="px-3 py-2 text-left"><span className={ratingClass(c.metrics.profitability)}>{c.metrics.profitability}</span></td>
                        <td className="px-3 py-2 text-left"><span className={ratingClass(c.metrics.stability)}>{c.metrics.stability}</span></td>
                      </>
                    ) : (
                      <td colSpan={cols.length + 2} className="px-3 py-2 text-left text-xs text-red-300">{c.reason}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {data.comparisons.map((c) => (
              <div key={c.key} className="tile">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold">{c.label}</p>
                  <span className={verdictClass(c.verdict)}>{c.position === "insufficient_data" ? "No comparison" : c.verdict}</span>
                </div>
                <p className="mt-1 text-xs text-ink-300">
                  {c.position === "insufficient_data" ? c.verdict : `Selected ${fmt(c.target)} vs peer median ${fmt(c.peer_median)} (${c.peers_with_data} peers)`}
                </p>
              </div>
            ))}
          </div>
          <p className="text-xs text-ink-400">Peers are compared only where at least 2 peers have comparable data. Peers must trade on the same market and currency.</p>
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- sources
function SourcesTab({ ticker, market, reloadKey }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.getSources(ticker, market).then(setRows).catch((e) => setError(e.message));
  }, [ticker, market, reloadKey]);

  if (error) return <Alert>{error}</Alert>;
  if (!rows) return <Spinner />;
  if (rows.length === 0) return <Empty>No data has been retrieved for this stock yet. Open the other tabs first.</Empty>;
  return (
    <div className="max-h-96 overflow-auto rounded-xl border border-ink-600">
      <table className="w-full text-left text-sm">
        <thead className="sticky top-0 bg-ink-800">
          <tr><th className="th">Data</th><th className="th">Retrieved</th><th className="th">Latest data point</th><th className="th">Records</th><th className="th">Used in</th></tr>
        </thead>
        <tbody className="divide-y divide-ink-700">
          {rows.map((r) => (
            <tr key={r.source_id} className="row">
              <td className="px-3 py-1.5">
                <a href={r.source_url} target="_blank" rel="noreferrer" className="text-neon-400 hover:text-neon-300 hover:underline">{SECTION_LABELS[r.data_type] || r.data_type}</a>
                {r.period ? ` (${r.period})` : ""}
              </td>
              <td className="px-3 py-1.5 text-ink-300">{when(r.retrieved_at)}</td>
              <td className="px-3 py-1.5">{r.publication_time ? r.publication_time.slice(0, 10) : "—"}</td>
              <td className="px-3 py-1.5">{r.record_count ?? "—"}</td>
              <td className="px-3 py-1.5">{r.task_id ? `Research #${r.task_id}` : "Browsing"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const TABS = [
  { id: "prices", label: "Prices" },
  { id: "company", label: "Company" },
  { id: "financials", label: "Financials" },
  { id: "analysis", label: "Analysis" },
  { id: "technical", label: "Technical" },
  { id: "history", label: "History" },
  { id: "peers", label: "Peers" },
  { id: "sources", label: "Sources" },
];

export default function PriceModal({ ticker, market, defaultPeriod, onClose }) {
  const [tab, setTab] = useState("prices");
  const [frequency, setFrequency] = useState("annual");
  const [fund, setFund] = useState(null);
  const [fundError, setFundError] = useState("");
  const [fundLoading, setFundLoading] = useState(false);
  const [analysis, setAnalysis] = useState(null);
  const [analysisError, setAnalysisError] = useState("");
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [sourcesKey, setSourcesKey] = useState(0);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // Company profile and statements come from one request; load it when first needed.
  const needsFund = tab === "company" || tab === "financials";
  useEffect(() => {
    if (!needsFund) return;
    let cancelled = false;
    setFundLoading(true);
    setFundError("");
    api
      .getFundamentals(ticker, market, frequency)
      .then((d) => !cancelled && setFund(d))
      .catch((e) => !cancelled && (setFund(null), setFundError(e.message)))
      .finally(() => !cancelled && setFundLoading(false));
    return () => { cancelled = true; };
  }, [needsFund, ticker, market, frequency]);

  // The analysis and history tabs share one request (annual statements + latest price).
  const needsAnalysis = tab === "analysis" || tab === "history";
  useEffect(() => {
    if (!needsAnalysis || analysis) return;
    let cancelled = false;
    setAnalysisLoading(true);
    setAnalysisError("");
    api
      .getAnalysis(ticker, market)
      .then((d) => !cancelled && setAnalysis(d))
      .catch((e) => !cancelled && setAnalysisError(e.message))
      .finally(() => !cancelled && setAnalysisLoading(false));
    return () => { cancelled = true; };
  }, [needsAnalysis, analysis, ticker, market]);

  function openTab(id) {
    setTab(id);
    if (id === "sources") setSourcesKey((k) => k + 1); // refresh so newly recorded sources show up
  }

  const title = analysis?.company_name || fund?.company_name || ticker;

  return (
    <div className="fixed inset-0 z-20 flex animate-fade-in items-center justify-center bg-black/75 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="max-h-[92vh] w-full max-w-4xl animate-fade-up overflow-y-auto rounded-2xl border border-neon-400/30 bg-ink-850 p-6 shadow-glow" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <h3 className="text-xl font-bold"><span className="gradient-text">{title}</span> <span className="font-mono text-sm text-ink-300">({ticker})</span></h3>
            <p className="text-xs text-ink-400">{market} · data from Yahoo Finance</p>
          </div>
          <button className="btn-secondary" onClick={onClose}>Close</button>
        </div>

        <nav className="mb-5 flex gap-1 overflow-x-auto border-b border-ink-600">
          {TABS.map((t) => (
            <button key={t.id} onClick={() => openTab(t.id)} className={`tab ${tab === t.id ? "tab-active" : ""}`}>{t.label}</button>
          ))}
        </nav>

        {tab === "prices" && <PricesTab ticker={ticker} market={market} defaultPeriod={defaultPeriod} />}
        {tab === "company" && <CompanyTab fund={fund} loading={fundLoading} error={fundError} />}
        {tab === "financials" && <FinancialsTab fund={fund} loading={fundLoading} error={fundError} frequency={frequency} setFrequency={setFrequency} />}
        {tab === "analysis" && <AnalysisTab data={analysis} loading={analysisLoading} error={analysisError} />}
        {tab === "technical" && <TechnicalTab ticker={ticker} market={market} defaultPeriod={defaultPeriod} />}
        {tab === "history" && <HistoryTab data={analysis} loading={analysisLoading} error={analysisError} />}
        {tab === "peers" && <PeersTab ticker={ticker} market={market} />}
        {tab === "sources" && <SourcesTab ticker={ticker} market={market} reloadKey={sourcesKey} />}
      </div>
    </div>
  );
}
