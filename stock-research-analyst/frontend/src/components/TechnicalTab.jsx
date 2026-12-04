import { useEffect, useMemo, useState } from "react";
import { api, PERIODS } from "../api.js";
import { fmt, pct, when } from "../format.js";
import { Alert, Spinner } from "./ui.jsx";

// Technical analysis tab: price chart with moving averages, RSI and MACD panels, and plain-English conditions.

const W = 640, P = 8;
const OVERLAYS = [
  { key: "sma20", label: "SMA 20", color: "#facc15" },
  { key: "sma50", label: "SMA 50", color: "#38bdf8" },
  { key: "sma200", label: "SMA 200", color: "#f472b6" },
  { key: "ema12", label: "EMA 12", color: "#a78bfa" },
  { key: "ema26", label: "EMA 26", color: "#fb923c" },
];
const STATE_CLASS = { bullish: "badge badge-good", bearish: "badge badge-weak", caution: "badge badge-fair", neutral: "badge badge-neutral" };
const TREND_CLASS = { "Upward trend": "badge badge-good", "Downward trend": "badge badge-weak", "Mixed signals": "badge badge-fair" };

// split a series into continuous runs so missing values (warm-up) leave a gap instead of a line to zero
function runs(series, key, x, y) {
  const out = [];
  let cur = [];
  series.forEach((d, i) => {
    if (d[key] === null || d[key] === undefined) {
      if (cur.length) {
        out.push(cur);
        cur = [];
      }
    } else cur.push(`${x(i)},${y(d[key])}`);
  });
  if (cur.length) out.push(cur);
  return out;
}

function Panel({ series, height, lines, bars, guides = [], domain, hover, setHover }) {
  const n = series.length;
  const x = (i) => P + (n < 2 ? 0 : (i / (n - 1)) * (W - 2 * P));
  const vals = [];
  [...lines.map((l) => l.key), ...(bars ? [bars] : [])].forEach((k) => series.forEach((d) => d[k] != null && vals.push(d[k])));
  let lo = domain ? domain[0] : Math.min(...vals, ...(bars ? [0] : []));
  let hi = domain ? domain[1] : Math.max(...vals, ...(bars ? [0] : []));
  if (!isFinite(lo) || lo === hi) {
    lo = 0;
    hi = 1;
  }
  const y = (v) => height - P - ((v - lo) / (hi - lo)) * (height - 2 * P);
  const bw = Math.max(1, ((W - 2 * P) / Math.max(n, 1)) * 0.7);

  function onMove(e) {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    setHover(Math.max(0, Math.min(n - 1, Math.round(((px - P) / (W - 2 * P)) * (n - 1)))));
  }

  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="w-full rounded-xl border border-ink-600 bg-ink-900" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
      {guides.map((g) => (
        <g key={g.value}>
          <line x1={P} x2={W - P} y1={y(g.value)} y2={y(g.value)} stroke={g.color || "#3a454a"} strokeDasharray="4 4" />
          {g.label && <text x={W - P - 2} y={y(g.value) - 3} textAnchor="end" fontSize="9" fill="#8c999f">{g.label}</text>}
        </g>
      ))}
      {bars && series.map((d, i) => d[bars] != null && (
        <rect key={i} x={x(i) - bw / 2} y={Math.min(y(0), y(d[bars]))} width={bw} height={Math.abs(y(d[bars]) - y(0))} fill={d[bars] >= 0 ? "#39ff8888" : "#f8717188"} />
      ))}
      {lines.map((l) => runs(series, l.key, x, y).map((pts, k) => (
        <polyline key={l.key + k} points={pts.join(" ")} fill="none" stroke={l.color} strokeWidth={l.width || 1.6} strokeLinejoin="round"
          style={l.glow ? { filter: `drop-shadow(0 0 3px ${l.color})` } : undefined} />
      )))}
      {hover !== null && hover < n && <line x1={x(hover)} x2={x(hover)} y1={0} y2={height} stroke="#39ff88" strokeOpacity="0.6" />}
    </svg>
  );
}

function Tile({ label, children, sub }) {
  return (
    <div className="tile">
      <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">{label}</p>
      <div className="mt-1">{children}</div>
      {sub && <p className="mt-1 text-xs text-ink-400">{sub}</p>}
    </div>
  );
}

export default function TechnicalTab({ ticker, market, defaultPeriod }) {
  const [period, setPeriod] = useState(defaultPeriod || "1Y");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [on, setOn] = useState(["sma20", "sma50"]);
  const [hover, setHover] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    api
      .getTechnical(ticker, market, period)
      .then((d) => !cancelled && setData(d))
      .catch((e) => {
        if (!cancelled) {
          setData(null);
          setError(e.message);
        }
      })
      .finally(() => !cancelled && setLoading(false));
    return () => { cancelled = true; };
  }, [ticker, market, period]);

  const s = data?.series || [];
  const shown = hover !== null && s[hover] ? s[hover] : s[s.length - 1];
  const lines = useMemo(() => [{ key: "close", color: "#39ff88", width: 2, glow: true }, ...OVERLAYS.filter((o) => on.includes(o.key))], [on]);
  const toggle = (k) => setOn((cur) => (cur.includes(k) ? cur.filter((x) => x !== k) : [...cur, k]));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {PERIODS.map((p) => (
          <button key={p.value} onClick={() => setPeriod(p.value)} className={`chip ${period === p.value ? "chip-active" : ""}`}>{p.label}</button>
        ))}
      </div>
      {loading && <Spinner label="Calculating indicators…" />}
      <Alert>{error}</Alert>

      {data && !loading && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <Tile label="Overall reading" sub={data.summary.explanation}>
              <span className={TREND_CLASS[data.summary.label] || "badge badge-neutral"}>{data.summary.label}</span>
            </Tile>
            <Tile label="Volatility (annualised)" sub={data.volatility.last_30d_pct !== null ? `Last 30 days: ${pct(data.volatility.last_30d_pct)}` : "Needs at least 21 days of history."}>
              <p className="text-2xl font-extrabold text-neon-400">{data.volatility.annualized_pct !== null ? pct(data.volatility.annualized_pct) : "N/A"}</p>
              {data.volatility.level && <span className="badge badge-neutral">{data.volatility.level}</span>}
            </Tile>
            <Tile label="Price change" sub={`${data.window_days} trading days shown`}>
              <p className="text-2xl font-extrabold text-neon-400">{pct(data.price_trend.window_change_pct)}</p>
              <p className="text-xs text-ink-300">1M {pct(data.price_trend.change_1m_pct)} · 3M {pct(data.price_trend.change_3m_pct)} · 6M {pct(data.price_trend.change_6m_pct)}</p>
            </Tile>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-ink-400">Overlays:</span>
            {OVERLAYS.map((o) => (
              <button key={o.key} onClick={() => toggle(o.key)} className={`chip !px-2.5 !py-0.5 text-xs ${on.includes(o.key) ? "chip-active" : ""}`}>
                <span className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ background: o.color }} />{o.label}
              </button>
            ))}
          </div>

          {shown && (
            <p className="rounded-lg border border-ink-600 bg-ink-900 px-3 py-1.5 font-mono text-xs text-ink-200">
              {shown.date} · close <span className="text-neon-300">{fmt(shown.close)}</span>
              {OVERLAYS.filter((o) => on.includes(o.key)).map((o) => <span key={o.key}> · {o.label} {fmt(shown[o.key])}</span>)}
              {" · "}RSI {fmt(shown.rsi)} · MACD {fmt(shown.macd)} / {fmt(shown.signal)}
            </p>
          )}

          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">Price and moving averages</p>
            <Panel series={s} height={210} lines={lines} hover={hover} setHover={setHover} />
            <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">RSI (14): above 70 overbought, below 30 oversold</p>
            <Panel series={s} height={110} lines={[{ key: "rsi", color: "#39ff88" }]} domain={[0, 100]} guides={[{ value: 70, label: "70", color: "#f87171" }, { value: 30, label: "30", color: "#38bdf8" }]} hover={hover} setHover={setHover} />
            <p className="text-xs font-semibold uppercase tracking-wider text-ink-300">MACD (12, 26, 9): <span className="text-sky-300">MACD</span>, <span className="text-orange-300">signal</span>, bars = histogram</p>
            <Panel series={s} height={120} bars="hist" lines={[{ key: "macd", color: "#38bdf8" }, { key: "signal", color: "#fb923c" }]} guides={[{ value: 0 }]} hover={hover} setHover={setHover} />
          </div>

          <section className="space-y-2">
            <h4 className="text-sm font-semibold text-neon-300">Technical conditions</h4>
            {data.conditions.length === 0 ? (
              <Alert type="warn">No indicator conditions could be calculated from the available history.</Alert>
            ) : (
              <ul className="space-y-1.5">
                {data.conditions.map((c) => (
                  <li key={c.key} className="panel flex items-start gap-3 !p-2.5 text-sm">
                    <span className={`${STATE_CLASS[c.state] || "badge badge-neutral"} shrink-0`}>{c.state}</span>
                    <span className="text-ink-200"><span className="font-medium">{c.label}:</span> {c.detail}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {data.limitations.map((l) => <Alert key={l} type="warn">{l}</Alert>)}
          <p className="text-xs text-ink-400">{data.disclaimer}</p>
          <p className="text-xs text-ink-400">
            Source: <a href={data.source.url} target="_blank" rel="noreferrer" className="text-neon-400 hover:text-neon-300 hover:underline">{data.source.name}</a>
            {" · "}retrieved {when(data.source.retrieved_at)}{data.source.from_cache ? " (cached)" : ""} · {data.trading_days_used} trading days used for the calculations
          </p>
        </>
      )}
    </div>
  );
}
