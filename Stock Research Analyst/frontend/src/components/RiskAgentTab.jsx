import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import {
  Search, Loader2, ShieldAlert, AlertTriangle, ShieldCheck, Activity,
  TrendingDown, TrendingUp, GitCompare, Database, Info, HelpCircle,
  Layers, Gauge, CheckCircle2, XCircle, Building2, Zap
} from 'lucide-react';
import api from '../api/axios';

const PERIOD_OPTIONS = [
  { value: '6mo', label: '6M' },
  { value: '1y', label: '1Y' },
  { value: '2y', label: '2Y' },
  { value: '5y', label: '5Y' },
  { value: 'max', label: 'MAX' },
];

const resolveMarket = (tkr, mkt) => {
  const valid = ['NSE', 'BSE', 'NASDAQ', 'NYSE'];
  const upperMkt = (mkt || '').toUpperCase();
  if (valid.includes(upperMkt)) return upperMkt;
  const upperTkr = (tkr || '').toUpperCase();
  if (upperTkr.endsWith('.NS')) return 'NSE';
  if (upperTkr.endsWith('.BO')) return 'BSE';
  return 'NASDAQ';
};

const hasVal = (v) => v !== null && v !== undefined && !(typeof v === 'number' && Number.isNaN(v));

const fmtPrice = (v, sym = '₹') =>
  hasVal(v)
    ? `${sym}${Number(v).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : '—';

const fmtPct = (v, digits = 2, showSign = false) => {
  if (!hasVal(v)) return '—';
  const n = Number(v);
  return `${showSign && n > 0 ? '+' : ''}${n.toFixed(digits)}%`;
};

const severityBadge = (sev) => {
  const s = (sev || '').toLowerCase();
  if (s.includes('severe') || s.includes('critical') || s === 'high') {
    return 'bg-red-900/50 text-red-300 border border-red-700/60';
  }
  if (s.includes('moderate') || s === 'medium') {
    return 'bg-amber-900/50 text-amber-300 border border-amber-700/60';
  }
  return 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60';
};

const stanceBadge = (stance) => {
  const s = (stance || '').toLowerCase();
  if (s.includes('bullish')) return 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60';
  if (s.includes('bearish') || s.includes('weak')) return 'bg-red-900/50 text-red-300 border border-red-700/60';
  if (s.includes('insufficient')) return 'bg-gray-800 text-gray-400 border border-gray-700';
  return 'bg-amber-900/50 text-amber-300 border border-amber-700/60';
};

function Card({ title, icon: Icon, children, iconColor = 'text-emerald-400', badge = null }) {
  return (
    <div className="bg-gray-900/60 border border-emerald-900/30 rounded-xl p-5">
      <div className="flex items-center justify-between gap-2 mb-4 flex-wrap">
        <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider flex items-center gap-2">
          <Icon className={`w-4 h-4 ${iconColor}`} />
          {title}
        </h3>
        {badge}
      </div>
      {children}
    </div>
  );
}

/* ─── Underwater Maximum Drawdown SVG Chart ─── */
function DrawdownChart({ series = [], peakDate, troughDate, currencySym = '₹' }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const W = 580;
  const H = 195;
  const pad = { top: 16, right: 18, bottom: 26, left: 52 };

  const { minDD } = useMemo(() => {
    if (!series.length) return { minDD: -10 };
    const lo = Math.min(...series.map((d) => Number(d.drawdown_pct || 0)), -1);
    return { minDD: lo * 1.12 };
  }, [series]);

  if (!series.length) return null;

  const toX = (i) => pad.left + (i / Math.max(series.length - 1, 1)) * (W - pad.left - pad.right);
  const toY = (v) => pad.top + ((0 - v) / Math.max(0 - minDD, 1e-6)) * (H - pad.top - pad.bottom);
  const zeroY = toY(0);

  const linePts = series.map((d, i) => `${toX(i).toFixed(1)},${toY(d.drawdown_pct).toFixed(1)}`).join(' ');
  const areaPath =
    `M ${toX(0).toFixed(1)},${zeroY.toFixed(1)} ` +
    series.map((d, i) => `L ${toX(i).toFixed(1)},${toY(d.drawdown_pct).toFixed(1)}`).join(' ') +
    ` L ${toX(series.length - 1).toFixed(1)},${zeroY.toFixed(1)} Z`;

  const troughIdx = series.findIndex((d) => d.date === troughDate);
  const peakIdx = series.findIndex((d) => d.date === peakDate);
  const activePt = hoverIdx !== null ? series[hoverIdx] : series[series.length - 1];

  return (
    <div className="bg-gray-950/85 border border-red-900/30 rounded-xl p-3.5 space-y-2">
      <div className="flex items-center justify-between text-xs flex-wrap gap-2">
        <span className="text-red-300 font-semibold uppercase tracking-wider flex items-center gap-1.5">
          <TrendingDown className="w-3.5 h-3.5" />
          Underwater Drawdown Curve
        </span>
        {activePt && (
          <div className="flex gap-3 font-mono text-[11px] text-gray-300">
            <span>{activePt.date}</span>
            <span className="text-red-400">DD: {fmtPct(activePt.drawdown_pct)}</span>
            <span>Close: {fmtPrice(activePt.close, currencySym)}</span>
          </div>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto">
        {[0, minDD * 0.5, minDD].map((tick, idx) => {
          const y = toY(tick);
          return (
            <g key={idx}>
              <line x1={pad.left} y1={y} x2={W - pad.right} y2={y} stroke="#1f2937" strokeDasharray="3 3" />
              <text x={pad.left - 6} y={y + 3} fill="#9ca3af" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                {tick.toFixed(0)}%
              </text>
            </g>
          );
        })}
        <path d={areaPath} fill="#ef4444" fillOpacity="0.18" />
        <polyline fill="none" stroke="#f87171" strokeWidth="1.8" points={linePts} />
        {peakIdx >= 0 && (
          <circle cx={toX(peakIdx)} cy={toY(series[peakIdx].drawdown_pct)} r="3.5" fill="#10b981" />
        )}
        {troughIdx >= 0 && (
          <circle cx={toX(troughIdx)} cy={toY(series[troughIdx].drawdown_pct)} r="4" fill="#ef4444" stroke="#fff" strokeWidth="1" />
        )}
        <text x={pad.left} y={H - 6} fill="#6b7280" fontSize="9" fontFamily="monospace">{series[0].date}</text>
        <text x={W - pad.right} y={H - 6} fill="#6b7280" fontSize="9" textAnchor="end" fontFamily="monospace">
          {series[series.length - 1].date}
        </text>
        {series.map((_, i) => (
          <rect
            key={i}
            x={toX(i) - 3}
            y={pad.top}
            width={6}
            height={H - pad.top - pad.bottom}
            fill="transparent"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
            className="cursor-crosshair"
          />
        ))}
      </svg>
    </div>
  );
}

/* ─── Rolling Volatility (20D vs 60D) SVG Chart ─── */
function RollingVolChart({ series = [] }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const validPts = useMemo(() => series.filter((d) => hasVal(d.vol_20d) || hasVal(d.vol_60d)), [series]);
  const W = 580;
  const H = 195;
  const pad = { top: 16, right: 18, bottom: 26, left: 52 };

  const { minV, maxV } = useMemo(() => {
    if (!validPts.length) return { minV: 0, maxV: 50 };
    const vals = [];
    validPts.forEach((d) => {
      if (hasVal(d.vol_20d)) vals.push(Number(d.vol_20d));
      if (hasVal(d.vol_60d)) vals.push(Number(d.vol_60d));
    });
    const lo = Math.max(0, Math.min(...vals) * 0.85);
    const hi = Math.max(...vals) * 1.12;
    return { minV: lo, maxV: hi === lo ? lo + 10 : hi };
  }, [validPts]);

  if (!validPts.length) return null;

  const toX = (i) => pad.left + (i / Math.max(validPts.length - 1, 1)) * (W - pad.left - pad.right);
  const toY = (v) => pad.top + (1 - (v - minV) / (maxV - minV || 1)) * (H - pad.top - pad.bottom);

  const pts20 = validPts
    .map((d, i) => (hasVal(d.vol_20d) ? `${toX(i).toFixed(1)},${toY(d.vol_20d).toFixed(1)}` : null))
    .filter(Boolean)
    .join(' ');
  const pts60 = validPts
    .map((d, i) => (hasVal(d.vol_60d) ? `${toX(i).toFixed(1)},${toY(d.vol_60d).toFixed(1)}` : null))
    .filter(Boolean)
    .join(' ');

  const active = hoverIdx !== null ? validPts[hoverIdx] : validPts[validPts.length - 1];

  return (
    <div className="bg-gray-950/85 border border-amber-900/30 rounded-xl p-3.5 space-y-2">
      <div className="flex items-center justify-between text-xs flex-wrap gap-2">
        <span className="text-amber-300 font-semibold uppercase tracking-wider flex items-center gap-1.5">
          <Activity className="w-3.5 h-3.5" />
          Rolling Annualized Volatility (20D vs 60D)
        </span>
        {active && (
          <div className="flex gap-3 font-mono text-[11px] text-gray-300">
            <span>{active.date}</span>
            <span className="text-amber-400">20D: {fmtPct(active.vol_20d, 1)}</span>
            <span className="text-cyan-400">60D: {fmtPct(active.vol_60d, 1)}</span>
          </div>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto">
        {[minV, (minV + maxV) / 2, maxV].map((tick, idx) => {
          const y = toY(tick);
          return (
            <g key={idx}>
              <line x1={pad.left} y1={y} x2={W - pad.right} y2={y} stroke="#1f2937" strokeDasharray="3 3" />
              <text x={pad.left - 6} y={y + 3} fill="#9ca3af" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                {tick.toFixed(0)}%
              </text>
            </g>
          );
        })}
        {pts60 && <polyline fill="none" stroke="#22d3ee" strokeWidth="1.6" strokeDasharray="4 3" points={pts60} />}
        {pts20 && <polyline fill="none" stroke="#f59e0b" strokeWidth="2" points={pts20} />}
        <text x={pad.left} y={H - 6} fill="#6b7280" fontSize="9" fontFamily="monospace">{validPts[0].date}</text>
        <text x={W - pad.right} y={H - 6} fill="#6b7280" fontSize="9" textAnchor="end" fontFamily="monospace">
          {validPts[validPts.length - 1].date}
        </text>
        {validPts.map((_, i) => (
          <rect
            key={i}
            x={toX(i) - 3}
            y={pad.top}
            width={6}
            height={H - pad.top - pad.bottom}
            fill="transparent"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
            className="cursor-crosshair"
          />
        ))}
      </svg>
    </div>
  );
}

/* ─── ML Forecast vs Opposite Alternative Scenario SVG Chart ─── */
function AlternativeScenarioChart({ baseClose, points = [], isMlBullish, currencySym = '₹' }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const W = 780;
  const H = 225;
  const pad = { top: 20, right: 24, bottom: 26, left: 66 };

  const allSeriesPts = useMemo(() => {
    if (!points.length) return [];
    return [{ step: 0, date: 'Today', ml_forecast_close: baseClose, opposite_close: baseClose, stress_close: baseClose }, ...points];
  }, [baseClose, points]);

  const { minP, maxP } = useMemo(() => {
    if (!allSeriesPts.length) return { minP: 0, maxP: 100 };
    const vals = [];
    allSeriesPts.forEach((p) => {
      vals.push(p.ml_forecast_close, p.opposite_close, p.stress_close);
    });
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const margin = Math.max((hi - lo) * 0.14, baseClose * 0.01);
    return { minP: lo - margin, maxP: hi + margin };
  }, [allSeriesPts, baseClose]);

  if (!allSeriesPts.length) return null;

  const toX = (i) => pad.left + (i / Math.max(allSeriesPts.length - 1, 1)) * (W - pad.left - pad.right);
  const toY = (v) => pad.top + (1 - (v - minP) / (maxP - minP || 1)) * (H - pad.top - pad.bottom);

  const mlLine = allSeriesPts.map((p, i) => `${toX(i).toFixed(1)},${toY(p.ml_forecast_close).toFixed(1)}`).join(' ');
  const oppLine = allSeriesPts.map((p, i) => `${toX(i).toFixed(1)},${toY(p.opposite_close).toFixed(1)}`).join(' ');
  const stressLine = allSeriesPts.map((p, i) => `${toX(i).toFixed(1)},${toY(p.stress_close).toFixed(1)}`).join(' ');

  const active = hoverIdx !== null ? allSeriesPts[hoverIdx] : allSeriesPts[allSeriesPts.length - 1];

  return (
    <div className="bg-gray-950/90 border border-emerald-900/40 rounded-xl p-4 space-y-2.5">
      <div className="flex items-center justify-between flex-wrap gap-2 text-xs">
        <div className="flex items-center gap-4 flex-wrap">
          <span className="flex items-center gap-1.5 text-cyan-300 font-medium">
            <span className="w-4 h-0.5 bg-cyan-400 inline-block" />
            ML Forecast ({isMlBullish ? 'Bullish Baseline' : 'Bearish Baseline'})
          </span>
          <span className="flex items-center gap-1.5 text-amber-300 font-medium">
            <span className="w-4 h-0.5 bg-amber-400 inline-block" />
            Opposite Scenario ({isMlBullish ? 'Bearish Reversal' : 'Bullish Rebound'})
          </span>
          <span className="flex items-center gap-1.5 text-red-400 font-medium">
            <span className="w-4 h-0.5 bg-red-500 inline-block" />
            Extreme ±2σ Shock
          </span>
        </div>
        {active && (
          <div className="flex gap-3 font-mono text-[11px] text-gray-300">
            <span>{active.date}</span>
            <span className="text-cyan-300">ML: {fmtPrice(active.ml_forecast_close, currencySym)}</span>
            <span className="text-amber-300">Opp: {fmtPrice(active.opposite_close, currencySym)}</span>
            <span className="text-red-400">Shock: {fmtPrice(active.stress_close, currencySym)}</span>
          </div>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto">
        {[minP, (minP + maxP) / 2, maxP].map((tick, idx) => {
          const y = toY(tick);
          return (
            <g key={idx}>
              <line x1={pad.left} y1={y} x2={W - pad.right} y2={y} stroke="#1f2937" strokeDasharray="3 3" />
              <text x={pad.left - 8} y={y + 3} fill="#9ca3af" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                {fmtPrice(tick, currencySym)}
              </text>
            </g>
          );
        })}
        <polyline fill="none" stroke="#22d3ee" strokeWidth="2.2" points={mlLine} />
        <polyline fill="none" stroke="#f59e0b" strokeWidth="2.2" strokeDasharray="6 4" points={oppLine} />
        <polyline fill="none" stroke="#ef4444" strokeWidth="1.7" strokeDasharray="3 3" points={stressLine} />
        {allSeriesPts.map((p, i) => (
          <g key={i}>
            <circle cx={toX(i)} cy={toY(p.ml_forecast_close)} r="2.6" fill="#22d3ee" />
            <circle cx={toX(i)} cy={toY(p.opposite_close)} r="2.6" fill="#f59e0b" />
          </g>
        ))}
        <text x={pad.left} y={H - 6} fill="#6b7280" fontSize="9.5" fontFamily="monospace">{allSeriesPts[0].date}</text>
        <text x={W - pad.right} y={H - 6} fill="#6b7280" fontSize="9.5" textAnchor="end" fontFamily="monospace">
          {allSeriesPts[allSeriesPts.length - 1].date}
        </text>
        {allSeriesPts.map((_, i) => (
          <rect
            key={`sc-${i}`}
            x={toX(i) - 10}
            y={pad.top}
            width={20}
            height={H - pad.top - pad.bottom}
            fill="transparent"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
            className="cursor-crosshair"
          />
        ))}
      </svg>
    </div>
  );
}

export default function RiskAgentTab({ initialStock = null }) {
  const [ticker, setTicker] = useState(initialStock?.ticker || 'RELIANCE.NS');
  const [market, setMarket] = useState(
    initialStock ? resolveMarket(initialStock.ticker, initialStock.market) : 'NSE'
  );
  const [period, setPeriod] = useState('2y');

  const [searchResults, setSearchResults] = useState([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const debounceRef = useRef(null);

  const [loading, setLoading] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const activeReqRef = useRef(0);

  const runAnalysis = useCallback(async (targetTicker, targetMarket, targetPeriod) => {
    const clean = (targetTicker || '').trim().toUpperCase();
    if (!clean) return;
    const reqId = ++activeReqRef.current;
    setLoading(true);
    setError(null);
    setShowDropdown(false);

    try {
      const res = await api.get(`/agent/risk/${encodeURIComponent(clean)}`, {
        params: { market: targetMarket || undefined, period: targetPeriod || '2y' },
      });
      if (reqId === activeReqRef.current) {
        setData(res.data);
      }
    } catch (err) {
      if (reqId === activeReqRef.current) {
        setData(null);
        setError(err.response?.data?.detail || 'Failed to execute Risk Analysis Agent. Check the ticker and retry.');
      }
    } finally {
      if (reqId === activeReqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (initialStock?.ticker) {
      const mkt = resolveMarket(initialStock.ticker, initialStock.market);
      setTicker(initialStock.ticker);
      setMarket(mkt);
      runAnalysis(initialStock.ticker, mkt, period);
    }
  }, [initialStock?.ticker, initialStock?.market, initialStock?.requestKey, runAnalysis]);

  const handleTickerChange = (val) => {
    setTicker(val);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    const trimmed = val.trim();
    if (trimmed.length < 2) {
      setSearchResults([]);
      setShowDropdown(false);
      return;
    }
    debounceRef.current = setTimeout(async () => {
      try {
        const res = await api.get('/stocks/search', { params: { q: trimmed, market: market || 'ALL' } });
        setSearchResults(res.data || []);
        setShowDropdown((res.data || []).length > 0);
      } catch {
        setSearchResults([]);
      }
    }, 350);
  };

  const handleSelectSuggestion = (s) => {
    const mkt = resolveMarket(s.ticker, s.market);
    setTicker(s.ticker);
    setMarket(mkt);
    setShowDropdown(false);
    runAnalysis(s.ticker, mkt, period);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    runAnalysis(ticker, market, period);
  };

  const currencySym = data?.currency_symbol || '₹';
  const overall = data?.overall_risk || {};
  const compScores = overall.component_scores || {};
  const vol = data?.historical_volatility || {};
  const dd = data?.maximum_drawdown || {};
  const finSec = data?.financial_and_sector_risks || {};
  const conflicts = data?.conflicting_findings || {};
  const missingAudit = data?.missing_or_outdated_information || {};
  const alt = data?.alternative_scenarios || {};
  const mlBase = alt.ml_baseline || {};
  const oppSc = alt.opposite_scenario || {};
  const extSc = alt.extreme_opposite_scenario || {};
  const stagSc = alt.stagnation_scenario || {};
  const limits = data?.uncertainty_and_limitations || {};

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-emerald-400" />
              Risk Analysis Agent
            </h2>
            <p className="text-xs text-gray-400 mt-0.5">
              Synthesizes Fundamental, Technical, and News agents to evaluate volatility, drawdowns, cross-agent conflicts, missing data, and counter-forecast scenarios.
            </p>
          </div>
          <div className="flex gap-1 bg-gray-900/80 border border-emerald-900/40 rounded-xl p-1">
            {PERIOD_OPTIONS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => {
                  setPeriod(p.value);
                  if (data) runAnalysis(ticker, market, p.value);
                }}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-colors ${
                  period === p.value ? 'bg-emerald-600 text-white' : 'text-gray-400 hover:text-white'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Search Form */}
        <form onSubmit={handleSubmit} className="flex gap-3 flex-wrap relative">
          <div className="relative flex-1 min-w-[230px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
            <input
              value={ticker}
              onChange={(e) => handleTickerChange(e.target.value)}
              onFocus={() => searchResults.length > 0 && setShowDropdown(true)}
              placeholder="Enter ticker or company name (e.g. RELIANCE.NS, AAPL, STLA, PLUG, TCS.NS)..."
              className="w-full bg-gray-800/80 border border-gray-700 focus:border-emerald-500 rounded-xl pl-9 pr-4 py-2.5 text-sm text-white placeholder-gray-500 outline-none"
            />
            {showDropdown && searchResults.length > 0 && (
              <div className="absolute z-30 left-0 right-0 mt-1.5 bg-gray-900 border border-emerald-800/60 rounded-xl shadow-2xl max-h-60 overflow-y-auto">
                {searchResults.slice(0, 7).map((s) => (
                  <button
                    key={`${s.ticker}-${s.market}`}
                    type="button"
                    onClick={() => handleSelectSuggestion(s)}
                    className="w-full text-left px-4 py-2.5 hover:bg-emerald-900/30 flex items-center justify-between text-xs border-b border-gray-800/70 last:border-b-0"
                  >
                    <div>
                      <span className="font-mono font-bold text-emerald-400 mr-2">{s.ticker}</span>
                      <span className="text-gray-200">{s.company_name}</span>
                    </div>
                    <span className="text-gray-400 text-[11px] bg-gray-800 px-2 py-0.5 rounded">
                      {s.market || s.exchange}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            className="bg-gray-800/80 border border-gray-700 focus:border-emerald-500 rounded-xl px-3.5 py-2.5 text-sm text-white outline-none"
          >
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
            <option value="ALL">ALL</option>
          </select>

          <button
            type="submit"
            disabled={loading}
            className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white text-sm font-semibold px-5 py-2.5 rounded-xl flex items-center gap-2 transition-colors shadow-lg shadow-emerald-900/30"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <ShieldAlert className="w-4 h-4" />}
            Run Risk Analysis
          </button>
        </form>

        {/* Quick Select */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-gray-500">Quick Select:</span>
          {[
            { t: 'RELIANCE.NS', m: 'NSE' },
            { t: 'TCS.NS', m: 'NSE' },
            { t: 'AAPL', m: 'NASDAQ' },
            { t: 'NVDA', m: 'NASDAQ' },
            { t: 'STLA', m: 'NYSE' },
            { t: 'PLUG', m: 'NASDAQ' },
            { t: 'YESBANK.NS', m: 'NSE' },
          ].map((item) => (
            <button
              key={item.t}
              type="button"
              onClick={() => {
                setTicker(item.t);
                setMarket(item.m);
                runAnalysis(item.t, item.m, period);
              }}
              className="px-2.5 py-1 rounded-lg bg-gray-800/80 hover:bg-emerald-900/40 text-gray-300 hover:text-emerald-300 border border-gray-700/80 transition-colors font-mono"
            >
              {item.t}
            </button>
          ))}
        </div>
      </div>

      {/* Empty State */}
      {!loading && !data && !error && (
        <div className="bg-gray-900/40 border border-dashed border-emerald-900/40 rounded-2xl p-10 text-center space-y-3">
          <ShieldAlert className="w-10 h-10 text-emerald-500/70 mx-auto" />
          <h3 className="text-white font-semibold">Evaluate Comprehensive Risk &amp; Cross-Agent Reliability</h3>
          <p className="text-gray-400 text-sm max-w-xl mx-auto">
            Run the Risk Analysis Agent on any US or Indian equity to inspect historical volatility, peak-to-trough drawdown, financial &amp; sector vulnerabilities, cross-agent disagreements, missing/stale data, and opposite scenarios to the ML forecast.
          </p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-950/50 border border-red-800/60 rounded-xl p-4 flex items-center gap-3 text-red-300 text-sm">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Loading */}
      {loading && (
        <div className="py-16 flex flex-col items-center justify-center gap-3 text-gray-400">
          <Loader2 className="w-8 h-8 animate-spin text-emerald-400" />
          <p className="text-sm">
            Cross-checking Technical, Fundamental, and News findings &amp; computing risk scenarios for{' '}
            <span className="text-emerald-300 font-mono">{ticker.toUpperCase()}</span>...
          </p>
        </div>
      )}

      {/* Results Dashboard */}
      {!loading && data && (
        <div className="space-y-6">
          {/* 1. Overall Risk Banner & Sub-Scores */}
          <div className="bg-gray-900/70 border border-emerald-800/40 rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h3 className="text-xl font-bold text-white">{data.company_name}</h3>
                  <span className="font-mono text-xs bg-emerald-900/60 text-emerald-300 px-2.5 py-0.5 rounded-full border border-emerald-700/50">
                    {data.ticker}
                  </span>
                  <span className="text-xs bg-gray-800 text-gray-300 px-2.5 py-0.5 rounded-full">{data.market}</span>
                  {data.sector && data.sector !== 'N/A' && (
                    <span className="text-xs bg-gray-800/70 text-gray-400 px-2.5 py-0.5 rounded-full">{data.sector}</span>
                  )}
                </div>
                <p className="text-xs text-gray-400 mt-1.5">
                  Latest Close: <strong className="text-white">{fmtPrice(data.latest_close, currencySym)}</strong> • Source: {data.data_source} • Window: {data.period?.toUpperCase()}
                </p>
              </div>

              <div className={`px-4 py-2 rounded-xl flex items-center gap-2.5 ${severityBadge(overall.risk_level)}`}>
                <Gauge className="w-5 h-5" />
                <div>
                  <div className="text-[10px] uppercase tracking-wider opacity-80">Composite Risk Rating</div>
                  <div className="text-base font-bold leading-tight">
                    {overall.risk_level} ({overall.composite_risk_score}/100)
                  </div>
                </div>
              </div>
            </div>

            <div className="bg-gray-950/70 border border-emerald-900/40 rounded-lg p-3.5 text-sm text-gray-200 leading-relaxed flex items-start gap-2.5">
              <Info className="w-4 h-4 text-emerald-400 mt-0.5 shrink-0" />
              <span>{overall.executive_verdict}</span>
            </div>

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
              {[
                { label: 'Volatility & Drawdown (35%)', val: compScores.market_volatility_drawdown },
                { label: 'Financial & Sector (25%)', val: compScores.financial_and_sector },
                { label: 'Cross-Agent Conflict (20%)', val: compScores.cross_agent_conflict },
                { label: 'Data Gaps & Staleness (20%)', val: compScores.data_uncertainty_gap },
              ].map((item) => {
                const v = Number(item.val || 0);
                const barCls = v >= 60 ? 'bg-red-500' : v >= 35 ? 'bg-amber-400' : 'bg-emerald-500';
                return (
                  <div key={item.label} className="bg-gray-950/75 border border-gray-800/80 rounded-lg p-3 space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-gray-400">{item.label}</span>
                      <span className="font-mono font-bold text-white">{v.toFixed(1)}</span>
                    </div>
                    <div className="w-full h-1.5 bg-gray-800 rounded-full overflow-hidden">
                      <div style={{ width: `${Math.min(100, v)}%` }} className={`h-full ${barCls}`} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* 2. Conflicting Findings Across Agents */}
          <Card
            title="Conflicting Findings Across Agents"
            icon={GitCompare}
            iconColor={conflicts.conflicts_detected ? 'text-amber-400' : 'text-emerald-400'}
            badge={
              <div className="flex items-center gap-2">
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-gray-800 text-gray-300 border border-gray-700 font-semibold">
                  Agreement: {conflicts.agreement_score_pct ?? 100}%
                </span>
                <span
                  className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                    conflicts.conflicts_detected
                      ? 'bg-amber-900/50 text-amber-300 border border-amber-700/60'
                      : 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60'
                  }`}
                >
                  {conflicts.conflict_count || 0} Disagreement(s)
                </span>
              </div>
            }
          >
            {/* 3-Agent Stance Overview */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
              {(conflicts.agent_stances || []).map((ag) => (
                <div key={ag.agent} className="bg-gray-950/80 border border-gray-800 rounded-xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-white">{ag.agent}</span>
                    <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${stanceBadge(ag.stance)}`}>
                      {ag.stance}
                    </span>
                  </div>
                  <p className="text-xs text-gray-400 leading-relaxed">{ag.summary}</p>
                </div>
              ))}
            </div>

            {conflicts.conflicts && conflicts.conflicts.length > 0 ? (
              <div className="space-y-3">
                {conflicts.conflicts.map((c, idx) => (
                  <div key={idx} className="bg-amber-950/20 border border-amber-800/50 rounded-xl p-4 space-y-3">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <div>
                        <span className="text-xs font-bold text-amber-300">{c.pair}</span>
                        <span className="text-xs text-gray-400 ml-2">— {c.type}</span>
                      </div>
                      <span className={`text-[10px] px-2.5 py-0.5 rounded-full font-semibold ${severityBadge(c.severity)}`}>
                        {c.severity} Conflict
                      </span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                      <div className="bg-gray-950/75 border border-gray-800 rounded-lg p-3 space-y-1">
                        <div className="flex items-center justify-between">
                          <strong className="text-cyan-300">{c.agent_a?.name}</strong>
                          <span className="font-mono text-[11px] text-gray-300">{c.agent_a?.stance}</span>
                        </div>
                        <p className="text-gray-400">{c.agent_a?.evidence}</p>
                      </div>
                      <div className="bg-gray-950/75 border border-gray-800 rounded-lg p-3 space-y-1">
                        <div className="flex items-center justify-between">
                          <strong className="text-purple-300">{c.agent_b?.name}</strong>
                          <span className="font-mono text-[11px] text-gray-300">{c.agent_b?.stance}</span>
                        </div>
                        <p className="text-gray-400">{c.agent_b?.evidence}</p>
                      </div>
                    </div>

                    <p className="text-xs text-amber-200/95 bg-gray-950/60 border border-amber-900/40 rounded-lg px-3 py-2">
                      <strong>Risk Implication:</strong> {c.implication}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="bg-emerald-950/25 border border-emerald-900/40 rounded-lg p-3.5 text-xs text-emerald-300 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                Fundamental, Technical, and News Sentiment agents are broadly aligned without major inter-agent contradiction.
              </div>
            )}
          </Card>

          {/* 3. Alternative Scenarios (Opposite to ML Forecast Prediction) */}
          <Card
            title={`Alternative Scenarios (Opposite to ML Forecast · ${mlBase.horizon_label || 'Horizon'})`}
            icon={Zap}
            iconColor="text-cyan-400"
            badge={
              <span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${mlBase.expected_change_pct >= 0 ? 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/50' : 'bg-red-900/50 text-red-300 border border-red-700/50'}`}>
                ML Baseline: {mlBase.direction} ({fmtPct(mlBase.expected_change_pct, 2, true)})
              </span>
            }
          >
            <div className="space-y-4">
              <AlternativeScenarioChart
                baseClose={mlBase.base_close || data.latest_close}
                points={alt.trajectory_points || []}
                isMlBullish={(mlBase.expected_change_pct || 0) >= 0}
                currencySym={currencySym}
              />

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {/* Opposite Scenario Card */}
                <div className="bg-amber-950/20 border border-amber-800/50 rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-amber-300 flex items-center gap-1.5">
                      {(mlBase.expected_change_pct || 0) >= 0 ? <TrendingDown className="w-4 h-4" /> : <TrendingUp className="w-4 h-4" />}
                      {oppSc.title}
                    </span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-900/50 text-amber-200 border border-amber-700/50">
                      Est. {oppSc.probability_band}
                    </span>
                  </div>
                  <div className="flex items-baseline gap-2.5">
                    <span className="text-xl font-bold text-white">{fmtPrice(oppSc.target_close, currencySym)}</span>
                    <span className={`text-xs font-mono font-bold ${oppSc.expected_change_pct >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {fmtPct(oppSc.expected_change_pct, 2, true)}
                    </span>
                  </div>
                  <p className="text-xs text-gray-300 leading-relaxed">{oppSc.rationale}</p>
                  {oppSc.triggers && (
                    <ul className="space-y-1 pt-2 border-t border-amber-900/40">
                      {oppSc.triggers.map((t, i) => (
                        <li key={i} className="text-[11px] text-gray-400 flex items-start gap-1.5">
                          <span className="text-amber-400">•</span>
                          <span>{t}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Extreme Opposite Shock Card */}
                <div className="bg-red-950/20 border border-red-900/40 rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-red-300">{extSc.title}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-red-900/50 text-red-200 border border-red-700/50">
                      Est. {extSc.probability_band}
                    </span>
                  </div>
                  <div className="flex items-baseline gap-2.5">
                    <span className="text-xl font-bold text-white">{fmtPrice(extSc.target_close, currencySym)}</span>
                    <span className={`text-xs font-mono font-bold ${extSc.expected_change_pct >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {fmtPct(extSc.expected_change_pct, 2, true)}
                    </span>
                  </div>
                  <p className="text-xs text-gray-300 leading-relaxed">{extSc.rationale}</p>
                  <div className="text-[11px] text-gray-400 pt-2 border-t border-red-900/30">
                    Contrasted against ML Base Target: <strong className="text-cyan-300">{fmtPrice(mlBase.target_close, currencySym)} ({fmtPct(mlBase.expected_change_pct, 2, true)})</strong>
                  </div>
                </div>

                {/* Sideways / Invalidation Scenario Card */}
                <div className="bg-gray-950/75 border border-gray-800 rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-gray-200">{stagSc.title}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-gray-800 text-gray-300 border border-gray-700">
                      Est. {stagSc.probability_band}
                    </span>
                  </div>
                  <div className="text-base font-bold text-white font-mono">
                    {fmtPrice(stagSc.range_low, currencySym)} – {fmtPrice(stagSc.range_high, currencySym)}
                  </div>
                  <p className="text-xs text-gray-400 leading-relaxed">{stagSc.rationale}</p>
                </div>
              </div>
            </div>
          </Card>

          {/* 4. Historical Volatility & Maximum Drawdown Side-by-Side */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Historical Volatility */}
            <Card
              title="Historical Volatility Analysis"
              icon={Activity}
              iconColor="text-amber-400"
              badge={<span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${severityBadge(vol.volatility_risk_tier)}`}>{vol.volatility_regime}</span>}
            >
              <div className="space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                  {[
                    { k: '20D Ann. Vol', v: fmtPct(vol.vol_20d_ann_pct) },
                    { k: '60D Ann. Vol', v: fmtPct(vol.vol_60d_ann_pct) },
                    { k: 'Downside Dev.', v: fmtPct(vol.downside_deviation_ann_pct) },
                    { k: '95% 1D VaR', v: fmtPct(vol.var_95_daily_pct) },
                    { k: '95% CVaR (Tail)', v: fmtPct(vol.cvar_95_daily_pct) },
                    { k: 'Sharpe / Sortino', v: `${vol.sharpe_ratio_approx ?? '—'} / ${vol.sortino_ratio_approx ?? '—'}` },
                  ].map((m) => (
                    <div key={m.k} className="bg-gray-950/75 border border-gray-800/80 rounded-lg p-2.5">
                      <div className="text-[10px] text-gray-500 uppercase">{m.k}</div>
                      <div className="text-sm font-bold text-white font-mono mt-0.5">{m.v}</div>
                    </div>
                  ))}
                </div>

                <RollingVolChart series={vol.rolling_series || []} />

                <div className="grid grid-cols-2 gap-2.5 text-[11px]">
                  <div className="bg-red-950/25 border border-red-900/40 rounded-lg p-2.5">
                    <span className="text-gray-400">Worst Single Session:</span>{' '}
                    <strong className="text-red-400 font-mono">
                      {fmtPct(vol.worst_single_day?.return_pct)} ({vol.worst_single_day?.date})
                    </strong>
                  </div>
                  <div className="bg-emerald-950/25 border border-emerald-900/40 rounded-lg p-2.5">
                    <span className="text-gray-400">Best Single Session:</span>{' '}
                    <strong className="text-emerald-400 font-mono">
                      {fmtPct(vol.best_single_day?.return_pct, 2, true)} ({vol.best_single_day?.date})
                    </strong>
                  </div>
                </div>
              </div>
            </Card>

            {/* Maximum Drawdown */}
            <Card
              title="Maximum Drawdown Calculation"
              icon={TrendingDown}
              iconColor="text-red-400"
              badge={<span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${severityBadge(dd.drawdown_severity)}`}>{fmtPct(dd.max_drawdown_pct)} Max DD</span>}
            >
              <div className="space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                  <div className="bg-gray-950/75 border border-gray-800/80 rounded-lg p-2.5">
                    <div className="text-[10px] text-gray-500 uppercase">Peak Price ({dd.peak_date})</div>
                    <div className="text-sm font-bold text-emerald-400 font-mono mt-0.5">{fmtPrice(dd.peak_price, currencySym)}</div>
                  </div>
                  <div className="bg-gray-950/75 border border-gray-800/80 rounded-lg p-2.5">
                    <div className="text-[10px] text-gray-500 uppercase">Trough Price ({dd.trough_date})</div>
                    <div className="text-sm font-bold text-red-400 font-mono mt-0.5">{fmtPrice(dd.trough_price, currencySym)}</div>
                  </div>
                  <div className="bg-gray-950/75 border border-gray-800/80 rounded-lg p-2.5">
                    <div className="text-[10px] text-gray-500 uppercase">Current vs Peak</div>
                    <div className="text-sm font-bold text-amber-300 font-mono mt-0.5">{fmtPct(dd.current_drawdown_pct)}</div>
                  </div>
                </div>

                <DrawdownChart
                  series={dd.underwater_series || []}
                  peakDate={dd.peak_date}
                  troughDate={dd.trough_date}
                  currencySym={currencySym}
                />

                {dd.episodes && dd.episodes.length > 0 && (
                  <div className="overflow-x-auto bg-gray-950/75 border border-gray-800/80 rounded-lg p-2.5">
                    <table className="w-full text-[11px]">
                      <thead>
                        <tr className="text-gray-500 border-b border-gray-800 text-left">
                          <th className="py-1 px-1.5">Peak Date</th>
                          <th className="py-1 px-1.5">Trough Date</th>
                          <th className="py-1 px-1.5">Recovery</th>
                          <th className="py-1 px-1.5 text-right">Drawdown</th>
                        </tr>
                      </thead>
                      <tbody>
                        {dd.episodes.map((ep, idx) => (
                          <tr key={idx} className="border-b border-gray-900 last:border-b-0 text-gray-300">
                            <td className="py-1 px-1.5 font-mono">{ep.peak_date}</td>
                            <td className="py-1 px-1.5 font-mono">{ep.trough_date}</td>
                            <td className="py-1 px-1.5">{ep.recovery_date}</td>
                            <td className="py-1 px-1.5 text-right font-mono font-bold text-red-400">{fmtPct(ep.drawdown_pct)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </Card>
          </div>

          {/* 5. Financial & Sector-Related Risks */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card
              title="Financial & Balance-Sheet Risks"
              icon={Layers}
              iconColor="text-orange-400"
              badge={<span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${severityBadge(finSec.financial_risk_tier)}`}>{finSec.financial_risk_tier} Financial Risk</span>}
            >
              {finSec.financial_risks && finSec.financial_risks.length > 0 ? (
                <div className="space-y-2.5">
                  {finSec.financial_risks.map((r, idx) => (
                    <div key={idx} className="bg-gray-950/80 border border-gray-800 rounded-lg p-3 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-white">{r.title}</span>
                        <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${severityBadge(r.severity)}`}>{r.severity}</span>
                      </div>
                      <p className="text-[11px] text-gray-400">{r.detail}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="bg-emerald-950/25 border border-emerald-900/40 rounded-lg p-3.5 text-xs text-emerald-300 flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                  No major profitability, leverage, liquidity, or cash-burn red flags identified from available statements.
                </div>
              )}
            </Card>

            <Card
              title={`Sector & Industry Risks (${finSec.sector || 'General'})`}
              icon={Building2}
              iconColor="text-cyan-400"
              badge={<span className="text-xs text-gray-400">{finSec.industry}</span>}
            >
              <div className="space-y-2.5">
                {(finSec.sector_risks || []).map((r, idx) => (
                  <div key={idx} className="bg-gray-950/80 border border-gray-800 rounded-lg p-3 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white">{r.title}</span>
                      <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${severityBadge(r.severity)}`}>{r.severity}</span>
                    </div>
                    <p className="text-[11px] text-gray-400">{r.detail}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          {/* 6. Missing/Outdated Information & Uncertainty/Limitations */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card
              title="Missing & Outdated Information Audit"
              icon={Database}
              iconColor="text-yellow-400"
              badge={<span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${severityBadge(missingAudit.reliability_score >= 80 ? 'Low' : missingAudit.reliability_score >= 55 ? 'Moderate' : 'High')}`}>Reliability: {missingAudit.reliability_score}/100</span>}
            >
              <div className="space-y-3">
                <div className="flex flex-wrap gap-3 text-xs text-gray-400 bg-gray-950/75 border border-gray-800 rounded-lg p-3">
                  <span>Latest Bar: <strong className="text-white">{missingAudit.latest_price_date}</strong> ({missingAudit.price_data_age_days}d ago)</span>
                  <span>•</span>
                  <span>Missing Fields: <strong className="text-yellow-300">{missingAudit.missing_count || 0}</strong></span>
                  <span>•</span>
                  <span>Stale Items: <strong className="text-orange-300">{missingAudit.outdated_count || 0}</strong></span>
                </div>

                {missingAudit.missing_fields && missingAudit.missing_fields.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {missingAudit.missing_fields.map((mf) => (
                      <span key={mf} className="text-[10px] font-mono bg-gray-800 text-gray-300 border border-gray-700 px-2 py-0.5 rounded">
                        missing: {mf}
                      </span>
                    ))}
                  </div>
                )}

                {missingAudit.issues && missingAudit.issues.length > 0 ? (
                  <div className="space-y-2 max-h-[260px] overflow-y-auto pr-1">
                    {missingAudit.issues.map((iss, idx) => (
                      <div key={idx} className="bg-gray-950/80 border border-gray-800 rounded-lg p-2.5 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-gray-200">{iss.category}</span>
                          <span className={`text-[10px] px-2 py-0.5 rounded-full ${severityBadge(iss.severity)}`}>{iss.severity}</span>
                        </div>
                        <p className="text-[11px] text-gray-400">{iss.detail}</p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="bg-emerald-950/25 border border-emerald-900/40 rounded-lg p-3 text-xs text-emerald-300 flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                    All price feeds, statements, and news sources are up-to-date and complete.
                  </div>
                )}
              </div>
            </Card>

            <Card
              title="Uncertainty & Analytical Limitations"
              icon={HelpCircle}
              iconColor="text-purple-400"
              badge={
                hasVal(limits.forecast_ci_width_pct) && (
                  <span className="text-xs px-2.5 py-0.5 rounded-full bg-purple-900/40 text-purple-300 border border-purple-700/50">
                    80% CI Width: ±{(limits.forecast_ci_width_pct / 2).toFixed(1)}%
                  </span>
                )
              }
            >
              <div className="space-y-2.5">
                {(limits.items || []).map((lim, idx) => (
                  <div key={idx} className="bg-gray-950/80 border border-gray-800 rounded-lg p-3 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white">{lim.area}</span>
                      <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${severityBadge(lim.impact)}`}>{lim.impact} Impact</span>
                    </div>
                    <p className="text-[11px] text-gray-400 leading-relaxed">{lim.explanation}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <p className="text-[11px] text-gray-500 text-center">{data.disclaimer}</p>
        </div>
      )}
    </div>
  );
}
