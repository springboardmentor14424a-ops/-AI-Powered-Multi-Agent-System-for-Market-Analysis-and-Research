import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import {
  Search, Loader2, Activity, TrendingUp, TrendingDown, AlertTriangle,
  BarChart2, ShieldCheck, XCircle, Zap, Sliders, Gauge, LineChart, Info, Globe
} from 'lucide-react';
import api from '../api/axios';

const INDICATOR_OPTIONS = [
  { id: 'sma', label: 'SMA (20/50/200)' },
  { id: 'ema', label: 'EMA (12/20/26/50)' },
  { id: 'rsi', label: 'RSI (14)' },
  { id: 'macd', label: 'MACD (12/26/9)' },
  { id: 'volatility', label: 'Volatility & BB' },
];

const PERIOD_OPTIONS = [
  { value: '3mo', label: '3M' },
  { value: '6mo', label: '6M' },
  { value: '1y', label: '1Y' },
  { value: '2y', label: '2Y' },
  { value: '5y', label: '5Y' },
  { value: 'max', label: 'MAX' },
];

const hasVal = (v) => v !== null && v !== undefined && !(typeof v === 'number' && Number.isNaN(v));

const fmtPrice = (v, sym = '₹') => (hasVal(v) ? `${sym}${Number(v).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—');
const fmtPct = (v, decimals = 2, showSign = false) => {
  if (!hasVal(v)) return '—';
  const n = Number(v);
  return `${showSign && n > 0 ? '+' : ''}${n.toFixed(decimals)}%`;
};

const resolveMarket = (tkr, mkt) => {
  const valid = ['NSE', 'BSE', 'NASDAQ', 'NYSE'];
  const upperMkt = (mkt || '').toUpperCase();
  if (valid.includes(upperMkt)) return upperMkt;
  const upperTkr = (tkr || '').toUpperCase();
  if (upperTkr.endsWith('.NS')) return 'NSE';
  if (upperTkr.endsWith('.BO')) return 'BSE';
  return 'NASDAQ';
};

const signalBadgeStyle = (sig) => {
  if (sig === 'Bullish' || sig === 'Upward Trend' || sig === 'Stable') {
    return 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60';
  }
  if (sig === 'Bearish' || sig === 'Downward Trend' || sig === 'Alert') {
    return 'bg-red-900/50 text-red-300 border border-red-700/60';
  }
  return 'bg-amber-900/50 text-amber-300 border border-amber-700/60';
};

function Card({ title, icon: Icon, children, iconColor = 'text-emerald-400' }) {
  return (
    <div className="bg-gray-900/60 border border-emerald-900/30 rounded-xl p-5">
      <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider mb-4 flex items-center gap-2">
        <Icon className={`w-4 h-4 ${iconColor}`} />
        {title}
      </h3>
      {children}
    </div>
  );
}

function KV({ label, value, badge, valueColor = 'text-white' }) {
  return (
    <div className="flex items-center justify-between py-1.5 border-b border-gray-800/60 last:border-0 gap-2">
      <span className="text-xs text-gray-400">{label}</span>
      <div className="flex items-center gap-2 text-right">
        {badge && (
          <span className="text-[11px] px-2 py-0.5 rounded bg-gray-800 text-gray-300 border border-gray-700/60">
            {badge}
          </span>
        )}
        <span className={`text-sm font-medium font-mono ${valueColor}`}>{value}</span>
      </div>
    </div>
  );
}

/* ─── Build SVG polyline path safely skipping nulls ─── */
function buildLineSegments(bars, getVal, toX, toY) {
  const segments = [];
  let current = [];
  bars.forEach((b, idx) => {
    const val = getVal(b);
    if (hasVal(val)) {
      current.push(`${toX(idx).toFixed(1)},${toY(Number(val)).toFixed(1)}`);
    } else if (current.length > 0) {
      if (current.length > 1) segments.push(current.join(' '));
      current = [];
    }
  });
  if (current.length > 1) segments.push(current.join(' '));
  return segments;
}

/* ─── Interactive Price + Moving Averages + Bollinger + ML Forecast + Volume SVG Chart ─── */
function PriceIndicatorChart({ bars, forecast, currencySymbol, selectedIndicators }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const [showOverlays, setShowOverlays] = useState({
    sma20: true,
    sma50: true,
    sma200: true,
    ema12: false,
    ema26: false,
    bb: true,
    forecast: true,
  });

  const toggleOverlay = (key) => setShowOverlays((prev) => ({ ...prev, [key]: !prev[key] }));

  const forecastPoints = forecast?.available && showOverlays.forecast ? (forecast.points || []) : [];
  const totalCount = bars.length + forecastPoints.length;

  const W = 860;
  const H = 295;
  const volH = 55;
  const pad = { top: 20, right: 28, bottom: 24, left: 64 };
  const plotLeft = pad.left;
  const plotRight = W - pad.right;
  const plotW = plotRight - plotLeft;
  const forecastW = forecastPoints.length > 0 ? (forecastPoints.length >= 15 ? 190 : 140) : 0;
  const histW = plotW - forecastW;
  const splitX = plotLeft + histW;

  const { minP, maxP, maxVol } = useMemo(() => {
    if (!bars.length) return { minP: 0, maxP: 1, maxVol: 1 };
    let lo = Infinity;
    let hi = -Infinity;
    let mv = 1;
    bars.forEach((b) => {
      const vals = [b.low, b.high, b.close];
      if (selectedIndicators.includes('sma')) {
        if (showOverlays.sma20) vals.push(b.sma_short);
        if (showOverlays.sma50) vals.push(b.sma_long);
        if (showOverlays.sma200) vals.push(b.sma_trend);
      }
      if (selectedIndicators.includes('ema')) {
        if (showOverlays.ema12) vals.push(b.ema_short);
        if (showOverlays.ema26) vals.push(b.ema_long);
      }
      if (selectedIndicators.includes('volatility') && showOverlays.bb) {
        vals.push(b.bb_upper, b.bb_lower);
      }
      vals.forEach((v) => {
        if (hasVal(v)) {
          lo = Math.min(lo, Number(v));
          hi = Math.max(hi, Number(v));
        }
      });
      if (hasVal(b.volume)) mv = Math.max(mv, Number(b.volume));
    });
    forecastPoints.forEach((fp) => {
      [fp.predicted_close, fp.lower_bound, fp.upper_bound].forEach((v) => {
        if (hasVal(v)) {
          lo = Math.min(lo, Number(v));
          hi = Math.max(hi, Number(v));
        }
      });
    });
    if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi === lo) {
      return { minP: 0, maxP: 100, maxVol: mv };
    }
    const margin = (hi - lo) * 0.05;
    return { minP: lo - margin, maxP: hi + margin, maxVol: mv };
  }, [bars, forecastPoints, selectedIndicators, showOverlays]);

  if (!bars.length) return null;

  const toX = (i) => {
    if (i < bars.length) {
      return plotLeft + (i / Math.max(bars.length - 1, 1)) * histW;
    }
    const k = i - bars.length;
    return splitX + ((k + 1) / Math.max(forecastPoints.length, 1)) * forecastW;
  };
  const toY = (p) => pad.top + (1 - (p - minP) / (maxP - minP || 1)) * (H - pad.top - pad.bottom);

  const closeSegs = buildLineSegments(bars, (b) => b.close, toX, toY);
  const sma20Segs = selectedIndicators.includes('sma') && showOverlays.sma20 ? buildLineSegments(bars, (b) => b.sma_short, toX, toY) : [];
  const sma50Segs = selectedIndicators.includes('sma') && showOverlays.sma50 ? buildLineSegments(bars, (b) => b.sma_long, toX, toY) : [];
  const sma200Segs = selectedIndicators.includes('sma') && showOverlays.sma200 ? buildLineSegments(bars, (b) => b.sma_trend, toX, toY) : [];
  const ema12Segs = selectedIndicators.includes('ema') && showOverlays.ema12 ? buildLineSegments(bars, (b) => b.ema_short, toX, toY) : [];
  const ema26Segs = selectedIndicators.includes('ema') && showOverlays.ema26 ? buildLineSegments(bars, (b) => b.ema_long, toX, toY) : [];
  const bbUpSegs = selectedIndicators.includes('volatility') && showOverlays.bb ? buildLineSegments(bars, (b) => b.bb_upper, toX, toY) : [];
  const bbLoSegs = selectedIndicators.includes('volatility') && showOverlays.bb ? buildLineSegments(bars, (b) => b.bb_lower, toX, toY) : [];

  const lastHistIdx = bars.length - 1;
  const lastHistClose = bars[lastHistIdx].close;
  const forecastLinePts = forecastPoints.length
    ? [`${toX(lastHistIdx).toFixed(1)},${toY(lastHistClose).toFixed(1)}`]
        .concat(
          forecastPoints.map((fp, k) => `${toX(bars.length + k).toFixed(1)},${toY(fp.predicted_close).toFixed(1)}`)
        )
        .join(' ')
    : '';
  const forecastBandPath = forecastPoints.length
    ? `M ${toX(lastHistIdx).toFixed(1)},${toY(lastHistClose).toFixed(1)} ` +
      forecastPoints.map((fp, k) => `L ${toX(bars.length + k).toFixed(1)},${toY(fp.upper_bound).toFixed(1)}`).join(' ') +
      ' ' +
      [...forecastPoints]
        .reverse()
        .map((fp, revK) => {
          const k = forecastPoints.length - 1 - revK;
          return `L ${toX(bars.length + k).toFixed(1)},${toY(fp.lower_bound).toFixed(1)}`;
        })
        .join(' ') +
      ' Z'
    : '';

  const areaPath =
    `M ${toX(0)},${H - pad.bottom} ` +
    bars.map((b, i) => `L ${toX(i).toFixed(1)},${toY(b.close).toFixed(1)}`).join(' ') +
    ` L ${toX(lastHistIdx)},${H - pad.bottom} Z`;

  const isHoverForecast = hoverIdx !== null && hoverIdx >= bars.length;
  const hoveredHist = hoverIdx !== null && hoverIdx < bars.length ? bars[hoverIdx] : bars[lastHistIdx];
  const hoveredForecast = isHoverForecast ? forecastPoints[hoverIdx - bars.length] : null;
  const histStep = histW / Math.max(bars.length, 1);
  const fcStep = forecastPoints.length > 0 ? forecastW / forecastPoints.length : histStep;
  const barW = Math.max(1.5, histStep * 0.72);

  return (
    <div className="bg-gray-950/90 border border-emerald-900/40 rounded-xl p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold text-emerald-400 flex items-center gap-1.5 uppercase tracking-wider">
          <LineChart className="w-4 h-4" />
          Price, Indicators & ML Future Forecast ({forecast?.horizon_short || 'Adaptive'})
        </span>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          {forecast?.available && (
            <button onClick={() => toggleOverlay('forecast')} className={`px-2 py-0.5 rounded border ${showOverlays.forecast ? 'border-sky-500/60 bg-sky-950/60 text-sky-300' : 'border-gray-700 text-gray-500'}`}>
              ● Forecast ({forecast.horizon_short})
            </button>
          )}
          {selectedIndicators.includes('sma') && (
            <>
              <button onClick={() => toggleOverlay('sma20')} className={`px-2 py-0.5 rounded border ${showOverlays.sma20 ? 'border-emerald-500/60 bg-emerald-950 text-emerald-300' : 'border-gray-700 text-gray-500'}`}>
                ● SMA 20
              </button>
              <button onClick={() => toggleOverlay('sma50')} className={`px-2 py-0.5 rounded border ${showOverlays.sma50 ? 'border-blue-500/60 bg-blue-950/60 text-blue-300' : 'border-gray-700 text-gray-500'}`}>
                ● SMA 50
              </button>
              <button onClick={() => toggleOverlay('sma200')} className={`px-2 py-0.5 rounded border ${showOverlays.sma200 ? 'border-amber-500/60 bg-amber-950/60 text-amber-300' : 'border-gray-700 text-gray-500'}`}>
                ● SMA 200
              </button>
            </>
          )}
          {selectedIndicators.includes('ema') && (
            <>
              <button onClick={() => toggleOverlay('ema12')} className={`px-2 py-0.5 rounded border ${showOverlays.ema12 ? 'border-cyan-500/60 bg-cyan-950/60 text-cyan-300' : 'border-gray-700 text-gray-500'}`}>
                ● EMA 12
              </button>
              <button onClick={() => toggleOverlay('ema26')} className={`px-2 py-0.5 rounded border ${showOverlays.ema26 ? 'border-pink-500/60 bg-pink-950/60 text-pink-300' : 'border-gray-700 text-gray-500'}`}>
                ● EMA 26
              </button>
            </>
          )}
          {selectedIndicators.includes('volatility') && (
            <button onClick={() => toggleOverlay('bb')} className={`px-2 py-0.5 rounded border ${showOverlays.bb ? 'border-slate-500/60 bg-slate-900 text-slate-300' : 'border-gray-700 text-gray-500'}`}>
              ● BB (20,2)
            </button>
          )}
        </div>
      </div>

      {hoveredForecast ? (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs font-mono bg-sky-950/50 border border-sky-800/60 rounded-lg px-3 py-1.5 text-sky-100">
          <span className="text-sky-300 font-semibold">ML Forecast (Day +{hoveredForecast.step} · {hoveredForecast.date})</span>
          <span>Projected: <strong className="text-white">{fmtPrice(hoveredForecast.predicted_close, currencySymbol)}</strong></span>
          <span className={hoveredForecast.expected_change_pct >= 0 ? 'text-emerald-300' : 'text-red-300'}>
            ({fmtPct(hoveredForecast.expected_change_pct, 2, true)})
          </span>
          <span className="text-gray-300">
            Range: {fmtPrice(hoveredForecast.lower_bound, currencySymbol)} – {fmtPrice(hoveredForecast.upper_bound, currencySymbol)}
          </span>
        </div>
      ) : hoveredHist && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs font-mono bg-gray-900/90 border border-emerald-900/40 rounded-lg px-3 py-1.5 text-gray-300">
          <span className="text-gray-400">{hoveredHist.date}</span>
          <span>Close: <strong className="text-white">{fmtPrice(hoveredHist.close, currencySymbol)}</strong></span>
          <span className="text-emerald-400">H: {fmtPrice(hoveredHist.high, currencySymbol)}</span>
          <span className="text-red-400">L: {fmtPrice(hoveredHist.low, currencySymbol)}</span>
          {hasVal(hoveredHist.sma_short) && <span className="text-emerald-300">SMA20: {fmtPrice(hoveredHist.sma_short, currencySymbol)}</span>}
          {hasVal(hoveredHist.sma_long) && <span className="text-blue-300">SMA50: {fmtPrice(hoveredHist.sma_long, currencySymbol)}</span>}
          {hasVal(hoveredHist.ema_short) && <span className="text-cyan-300">EMA12: {fmtPrice(hoveredHist.ema_short, currencySymbol)}</span>}
          <span className="text-gray-400">Vol: {(hoveredHist.volume || 0).toLocaleString()}</span>
        </div>
      )}

      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H + volH}`} className="w-full h-auto min-w-[620px]">
          <defs>
            <linearGradient id="techPriceGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#10b981" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
            </linearGradient>
          </defs>

          {[0, 0.25, 0.5, 0.75, 1].map((p, idx) => {
            const y = pad.top + p * (H - pad.top - pad.bottom);
            const lbl = (maxP - p * (maxP - minP)).toFixed(1);
            return (
              <g key={idx}>
                <line x1={pad.left} y1={y} x2={W - pad.right} y2={y} stroke="#064e3b" strokeDasharray="3 3" strokeOpacity="0.45" />
                <text x={pad.left - 8} y={y + 3} fill="#6ee7b7" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                  {lbl}
                </text>
              </g>
            );
          })}

          <path d={areaPath} fill="url(#techPriceGrad)" />

          {forecastPoints.length > 0 && (
            <g>
              <rect
                x={splitX}
                y={pad.top}
                width={forecastW}
                height={H - pad.top - pad.bottom}
                fill="#0284c7"
                opacity="0.06"
              />
              <line
                x1={splitX}
                y1={pad.top}
                x2={splitX}
                y2={H - pad.bottom}
                stroke="#38bdf8"
                strokeDasharray="4 3"
                strokeOpacity="0.6"
              />
              <text x={splitX + forecastW / 2} y={pad.top + 11} fill="#7dd3fc" fontSize="9" textAnchor="middle" fontFamily="monospace">
                ML Forecast ({forecast.horizon_short})
              </text>
              {forecastBandPath && <path d={forecastBandPath} fill="#38bdf8" opacity="0.18" />}
              {forecastLinePts && (
                <polyline
                  fill="none"
                  stroke="#38bdf8"
                  strokeWidth="2.2"
                  strokeDasharray="5 3"
                  strokeLinecap="round"
                  points={forecastLinePts}
                />
              )}
              {forecastPoints.map((fp, k) => (
                <circle
                  key={`fc-pt-${k}`}
                  cx={toX(bars.length + k)}
                  cy={toY(fp.predicted_close)}
                  r={hoverIdx === bars.length + k ? 4.5 : 2}
                  fill="#38bdf8"
                  opacity={hoverIdx === bars.length + k ? 1 : 0.75}
                />
              ))}
            </g>
          )}

          {bbUpSegs.map((pts, i) => <polyline key={`bbu-${i}`} fill="none" stroke="#94a3b8" strokeWidth="1" strokeDasharray="4 3" strokeOpacity="0.7" points={pts} />)}
          {bbLoSegs.map((pts, i) => <polyline key={`bbl-${i}`} fill="none" stroke="#94a3b8" strokeWidth="1" strokeDasharray="4 3" strokeOpacity="0.7" points={pts} />)}
          {sma200Segs.map((pts, i) => <polyline key={`s200-${i}`} fill="none" stroke="#f59e0b" strokeWidth="1.7" strokeDasharray="5 3" points={pts} />)}
          {sma50Segs.map((pts, i) => <polyline key={`s50-${i}`} fill="none" stroke="#3b82f6" strokeWidth="1.6" points={pts} />)}
          {sma20Segs.map((pts, i) => <polyline key={`s20-${i}`} fill="none" stroke="#10b981" strokeWidth="1.5" points={pts} />)}
          {ema26Segs.map((pts, i) => <polyline key={`e26-${i}`} fill="none" stroke="#ec4899" strokeWidth="1.4" points={pts} />)}
          {ema12Segs.map((pts, i) => <polyline key={`e12-${i}`} fill="none" stroke="#06b6d4" strokeWidth="1.4" points={pts} />)}
          {closeSegs.map((pts, i) => <polyline key={`cl-${i}`} fill="none" stroke="#f8fafc" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" points={pts} />)}

          {/* Volume strip */}
          {bars.map((b, i) => {
            const vh = ((b.volume || 0) / maxVol) * (volH - 12);
            const vy = H + (volH - vh);
            const up = b.close >= b.open;
            return <rect key={`v-${i}`} x={toX(i) - barW / 2} y={vy} width={barW} height={vh} fill={up ? '#10b981' : '#ef4444'} opacity={0.45} />;
          })}

          {/* Crosshair & Hover zones (historical + forecast) */}
          {hoverIdx !== null && (
            <g>
              <line x1={toX(hoverIdx)} y1={pad.top} x2={toX(hoverIdx)} y2={H + volH} stroke={isHoverForecast ? '#38bdf8' : '#34d399'} strokeWidth="1" strokeDasharray="3 3" strokeOpacity="0.7" />
              <circle
                cx={toX(hoverIdx)}
                cy={toY(isHoverForecast ? hoveredForecast.predicted_close : hoveredHist.close)}
                r={4.5}
                fill={isHoverForecast ? '#38bdf8' : '#34d399'}
                stroke="#064e3b"
                strokeWidth="1.5"
              />
            </g>
          )}
          {Array.from({ length: totalCount }).map((_, i) => {
            const stepW = i < bars.length ? Math.max(histStep, 4) : Math.max(fcStep, 8);
            return (
              <rect
                key={`hz-${i}`}
                x={toX(i) - stepW / 2}
                y={0}
                width={stepW}
                height={H + volH}
                fill="transparent"
                onMouseEnter={() => setHoverIdx(i)}
                onMouseLeave={() => setHoverIdx(null)}
                className="cursor-crosshair"
              />
            );
          })}

          {/* X-axis dates (spaced cleanly across historical and forecast zones) */}
          <text x={plotLeft} y={H - 5} fill="#9ca3af" fontSize="9" textAnchor="start" fontFamily="monospace">
            {bars[0]?.date}
          </text>
          {bars.length > 6 && (
            <text x={toX(Math.floor(lastHistIdx / 2))} y={H - 5} fill="#9ca3af" fontSize="9" textAnchor="middle" fontFamily="monospace">
              {bars[Math.floor(lastHistIdx / 2)]?.date}
            </text>
          )}
          <text x={forecastPoints.length > 0 ? splitX - 6 : plotRight} y={H - 5} fill="#9ca3af" fontSize="9" textAnchor="end" fontFamily="monospace">
            {bars[lastHistIdx]?.date}
          </text>
          {forecastPoints.length > 0 && (
            <text x={plotRight} y={H - 5} fill="#7dd3fc" fontSize="9" textAnchor="end" fontFamily="monospace">
              {forecastPoints[forecastPoints.length - 1]?.date}
            </text>
          )}
        </svg>
      </div>

      {/* Warning banner directly under Price & Forecast chart */}
      <div className="flex items-start gap-2 bg-amber-950/30 border border-amber-800/40 rounded-lg px-3 py-2 text-xs text-amber-200/90">
        <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
        <span>
          <strong>Warning:</strong> {forecast?.warning || 'Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.'}
        </span>
      </div>
    </div>
  );
}

/* ─── RSI (14) Oscillator SVG Chart ─── */
function RsiChart({ bars, periodLabel }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const W = 860;
  const H = 155;
  const pad = { top: 14, right: 24, bottom: 22, left: 64 };
  if (!bars.length) return null;

  const toX = (i) => pad.left + (i / Math.max(bars.length - 1, 1)) * (W - pad.left - pad.right);
  const toY = (v) => pad.top + (1 - v / 100) * (H - pad.top - pad.bottom);
  const rsiSegs = buildLineSegments(bars, (b) => b.rsi, toX, toY);
  const hovered = hoverIdx !== null ? bars[hoverIdx] : bars[bars.length - 1];
  const barW = Math.max(2, ((W - pad.left - pad.right) / bars.length) * 0.8);

  return (
    <div className="bg-gray-950/90 border border-emerald-900/40 rounded-xl p-4 space-y-2">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <span className="text-xs font-semibold text-purple-300 flex items-center gap-1.5 uppercase tracking-wider">
          <Gauge className="w-4 h-4" />
          Relative Strength Index (RSI-{periodLabel})
        </span>
        {hovered && (
          <span className="text-xs font-mono text-gray-300">
            {hovered.date}: <strong className="text-purple-300">{hasVal(hovered.rsi) ? hovered.rsi.toFixed(2) : '—'}</strong>
          </span>
        )}
      </div>
      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto min-w-[620px]">
          <rect x={pad.left} y={toY(100)} width={W - pad.left - pad.right} height={toY(70) - toY(100)} fill="#ef4444" opacity="0.08" />
          <rect x={pad.left} y={toY(30)} width={W - pad.left - pad.right} height={toY(0) - toY(30)} fill="#10b981" opacity="0.08" />
          {[70, 50, 30].map((lvl) => (
            <g key={lvl}>
              <line
                x1={pad.left}
                y1={toY(lvl)}
                x2={W - pad.right}
                y2={toY(lvl)}
                stroke={lvl === 70 ? '#ef4444' : lvl === 30 ? '#10b981' : '#6b7280'}
                strokeDasharray="4 3"
                strokeOpacity="0.6"
              />
              <text x={pad.left - 8} y={toY(lvl) + 3} fill="#9ca3af" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                {lvl}
              </text>
            </g>
          ))}
          {rsiSegs.map((pts, i) => (
            <polyline key={`rsi-${i}`} fill="none" stroke="#a855f7" strokeWidth="1.9" points={pts} />
          ))}
          {hoverIdx !== null && hasVal(bars[hoverIdx].rsi) && (
            <circle cx={toX(hoverIdx)} cy={toY(bars[hoverIdx].rsi)} r={4} fill="#c084fc" stroke="#1f2937" strokeWidth="1.5" />
          )}
          {bars.map((_, i) => (
            <rect
              key={`rh-${i}`}
              x={toX(i) - barW}
              y={0}
              width={barW * 2}
              height={H}
              fill="transparent"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              className="cursor-crosshair"
            />
          ))}
        </svg>
      </div>
    </div>
  );
}

/* ─── MACD (12, 26, 9) SVG Chart ─── */
function MacdChart({ bars }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const W = 860;
  const H = 165;
  const pad = { top: 14, right: 24, bottom: 22, left: 64 };

  const { minV, maxV } = useMemo(() => {
    let lo = 0;
    let hi = 0;
    bars.forEach((b) => {
      [b.macd, b.macd_signal, b.macd_hist].forEach((v) => {
        if (hasVal(v)) {
          lo = Math.min(lo, Number(v));
          hi = Math.max(hi, Number(v));
        }
      });
    });
    const span = Math.max(hi - lo, 0.01);
    return { minV: lo - span * 0.1, maxV: hi + span * 0.1 };
  }, [bars]);

  if (!bars.length) return null;

  const toX = (i) => pad.left + (i / Math.max(bars.length - 1, 1)) * (W - pad.left - pad.right);
  const toY = (v) => pad.top + (1 - (v - minV) / (maxV - minV || 1)) * (H - pad.top - pad.bottom);
  const zeroY = toY(0);
  const macdSegs = buildLineSegments(bars, (b) => b.macd, toX, toY);
  const sigSegs = buildLineSegments(bars, (b) => b.macd_signal, toX, toY);
  const barW = Math.max(1.5, ((W - pad.left - pad.right) / bars.length) * 0.68);
  const hovered = hoverIdx !== null ? bars[hoverIdx] : bars[bars.length - 1];

  return (
    <div className="bg-gray-950/90 border border-emerald-900/40 rounded-xl p-4 space-y-2">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <span className="text-xs font-semibold text-blue-300 flex items-center gap-1.5 uppercase tracking-wider">
          <BarChart2 className="w-4 h-4" />
          MACD (12, 26, 9) — Line, Signal & Histogram
        </span>
        {hovered && (
          <div className="flex gap-3 text-xs font-mono text-gray-300">
            <span>{hovered.date}</span>
            <span className="text-blue-400">MACD: {hasVal(hovered.macd) ? hovered.macd.toFixed(2) : '—'}</span>
            <span className="text-amber-400">Signal: {hasVal(hovered.macd_signal) ? hovered.macd_signal.toFixed(2) : '—'}</span>
            <span className={hovered.macd_hist >= 0 ? 'text-emerald-400' : 'text-red-400'}>
              Hist: {hasVal(hovered.macd_hist) ? hovered.macd_hist.toFixed(2) : '—'}
            </span>
          </div>
        )}
      </div>
      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto min-w-[620px]">
          <line x1={pad.left} y1={zeroY} x2={W - pad.right} y2={zeroY} stroke="#6b7280" strokeDasharray="3 3" strokeOpacity="0.6" />
          <text x={pad.left - 8} y={zeroY + 3} fill="#9ca3af" fontSize="9.5" textAnchor="end" fontFamily="monospace">0</text>
          {bars.map((b, i) => {
            if (!hasVal(b.macd_hist)) return null;
            const yVal = toY(b.macd_hist);
            const topY = Math.min(zeroY, yVal);
            const h = Math.max(1, Math.abs(zeroY - yVal));
            return (
              <rect
                key={`mh-${i}`}
                x={toX(i) - barW / 2}
                y={topY}
                width={barW}
                height={h}
                fill={b.macd_hist >= 0 ? '#10b981' : '#ef4444'}
                opacity={0.55}
              />
            );
          })}
          {macdSegs.map((pts, i) => <polyline key={`ml-${i}`} fill="none" stroke="#3b82f6" strokeWidth="1.7" points={pts} />)}
          {sigSegs.map((pts, i) => <polyline key={`ms-${i}`} fill="none" stroke="#f59e0b" strokeWidth="1.5" points={pts} />)}
          {bars.map((_, i) => (
            <rect
              key={`mhz-${i}`}
              x={toX(i) - Math.max(barW, 3)}
              y={0}
              width={Math.max(barW * 2, 6)}
              height={H}
              fill="transparent"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              className="cursor-crosshair"
            />
          ))}
        </svg>
      </div>
    </div>
  );
}

/* ─── Historical Rolling Volatility SVG Chart ─── */
function VolatilityChart({ bars, windowDays }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const W = 860;
  const H = 155;
  const pad = { top: 14, right: 24, bottom: 22, left: 64 };

  const maxVol = useMemo(() => {
    let hi = 40;
    bars.forEach((b) => {
      if (hasVal(b.vol_short_ann_pct)) hi = Math.max(hi, b.vol_short_ann_pct);
      if (hasVal(b.vol_long_ann_pct)) hi = Math.max(hi, b.vol_long_ann_pct);
    });
    return Math.ceil(hi * 1.1);
  }, [bars]);

  if (!bars.length) return null;

  const toX = (i) => pad.left + (i / Math.max(bars.length - 1, 1)) * (W - pad.left - pad.right);
  const toY = (v) => pad.top + (1 - v / maxVol) * (H - pad.top - pad.bottom);
  const vShortSegs = buildLineSegments(bars, (b) => b.vol_short_ann_pct, toX, toY);
  const vLongSegs = buildLineSegments(bars, (b) => b.vol_long_ann_pct, toX, toY);
  const hovered = hoverIdx !== null ? bars[hoverIdx] : bars[bars.length - 1];
  const barW = Math.max(2, ((W - pad.left - pad.right) / bars.length) * 0.8);

  return (
    <div className="bg-gray-950/90 border border-emerald-900/40 rounded-xl p-4 space-y-2">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <span className="text-xs font-semibold text-rose-300 flex items-center gap-1.5 uppercase tracking-wider">
          <Activity className="w-4 h-4" />
          Historical Annualized Volatility ({windowDays}D Rolling vs 60D Baseline)
        </span>
        {hovered && (
          <div className="flex gap-3 text-xs font-mono text-gray-300">
            <span>{hovered.date}</span>
            <span className="text-rose-400">{windowDays}D Vol: {fmtPct(hovered.vol_short_ann_pct)}</span>
            <span className="text-sky-400">60D Vol: {fmtPct(hovered.vol_long_ann_pct)}</span>
          </div>
        )}
      </div>
      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto min-w-[620px]">
          {[20, 35].map((lvl) => (
            lvl <= maxVol && (
              <g key={lvl}>
                <line x1={pad.left} y1={toY(lvl)} x2={W - pad.right} y2={toY(lvl)} stroke={lvl === 35 ? '#ef4444' : '#3b82f6'} strokeDasharray="4 3" strokeOpacity="0.5" />
                <text x={pad.left - 8} y={toY(lvl) + 3} fill="#9ca3af" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                  {lvl}%
                </text>
              </g>
            )
          ))}
          {vLongSegs.map((pts, i) => <polyline key={`vl-${i}`} fill="none" stroke="#38bdf8" strokeWidth="1.4" strokeDasharray="4 3" points={pts} />)}
          {vShortSegs.map((pts, i) => <polyline key={`vs-${i}`} fill="none" stroke="#fb7185" strokeWidth="1.8" points={pts} />)}
          {bars.map((_, i) => (
            <rect
              key={`vh-${i}`}
              x={toX(i) - barW}
              y={0}
              width={barW * 2}
              height={H}
              fill="transparent"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              className="cursor-crosshair"
            />
          ))}
        </svg>
      </div>
    </div>
  );
}

/* ─── Main Technical Analysis Agent Tab ─── */
export default function TechnicalAgentTab({ initialStock = null }) {
  const [ticker, setTicker] = useState(initialStock?.ticker || 'RELIANCE.NS');
  const [market, setMarket] = useState(initialStock ? resolveMarket(initialStock.ticker, initialStock.market) : 'NSE');
  const [period, setPeriod] = useState('1y');
  const [selectedIndicators, setSelectedIndicators] = useState(['sma', 'ema', 'rsi', 'macd', 'volatility']);

  const [loading, setLoading] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const activeReqRef = useRef(0);

  const runAnalysis = useCallback(async (targetTicker, targetMarket, targetPeriod, targetIndicators) => {
    const clean = (targetTicker || '').trim().toUpperCase();
    if (!clean) return;
    const reqId = ++activeReqRef.current;
    setLoading(true);
    setError(null);
    try {
      const res = await api.get(`/agent/technical/${encodeURIComponent(clean)}`, {
        params: {
          market: targetMarket,
          period: targetPeriod,
          source: 'live',
          indicators: targetIndicators.join(','),
        },
      });
      if (reqId === activeReqRef.current) {
        setData(res.data);
      }
    } catch (err) {
      if (reqId === activeReqRef.current) {
        setData(null);
        setError(err.response?.data?.detail || 'Failed to execute technical analysis. Check the ticker and try again.');
      }
    } finally {
      if (reqId === activeReqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (initialStock?.ticker) {
      const resolvedMkt = resolveMarket(initialStock.ticker, initialStock.market);
      setTicker(initialStock.ticker);
      setMarket(resolvedMkt);
      runAnalysis(initialStock.ticker, resolvedMkt, period, selectedIndicators);
    }
  }, [initialStock?.ticker, initialStock?.market, initialStock?.requestKey]);

  const handleSubmit = (e) => {
    e.preventDefault();
    runAnalysis(ticker, market, period, selectedIndicators);
  };

  const toggleIndicator = (id) => {
    setSelectedIndicators((prev) => {
      const exists = prev.includes(id);
      if (exists && prev.length === 1) return prev; // Keep at least one indicator active
      const next = exists ? prev.filter((item) => item !== id) : [...prev, id];
      if (data) {
        runAnalysis(ticker, market, period, next);
      }
      return next;
    });
  };

  const currencySym = data?.currency_symbol || '₹';
  const trend = data?.historical_trend || {};
  const ind = data?.indicators || {};
  const cond = data?.technical_conditions || {};
  const forecast = data?.price_forecast || {};
  const prep = data?.preprocessing_report || {};
  const bars = data?.chart_data || [];

  return (
    <div className="space-y-6">
      {/* Header & Search Controls */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Activity className="w-5 h-5 text-emerald-400" />
              Technical Analysis Agent
            </h2>
            <p className="text-xs text-gray-400 mt-0.5">
              Connects to live market data API to compute SMA, EMA, RSI, MACD, Volatility & ML future stock forecasts (trained on 98 NIFTY stocks).
            </p>
          </div>
          <span className="text-xs bg-emerald-950/70 border border-emerald-800/50 text-emerald-300 px-3 py-1 rounded-full flex items-center gap-1.5">
            <Globe className="w-3.5 h-3.5" />
            Live Market API · NIFTY-Trained ML Forecast
          </span>
        </div>

        <form onSubmit={handleSubmit} className="flex gap-3 flex-wrap">
          <div className="relative flex-1 min-w-[210px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
            <input
              value={ticker}
              onChange={(e) => setTicker(e.target.value)}
              placeholder="Enter live ticker (e.g. RELIANCE.NS, TCS.NS, AAPL, NVDA)..."
              className="w-full bg-gray-800/60 border border-gray-700 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 rounded-lg pl-10 pr-4 py-2.5 text-white placeholder-gray-500 outline-none transition-all"
            />
          </div>

          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            className="bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-2.5 text-white outline-none text-sm"
          >
            {['NSE', 'BSE', 'NASDAQ', 'NYSE'].map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>

          <select
            value={period}
            onChange={(e) => {
              const p = e.target.value;
              setPeriod(p);
              if (data) runAnalysis(ticker, market, p, selectedIndicators);
            }}
            className="bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-2.5 text-white outline-none text-sm"
          >
            {PERIOD_OPTIONS.map((p) => (
              <option key={p.value} value={p.value}>Window: {p.label}</option>
            ))}
          </select>

          <button
            type="submit"
            disabled={loading || !ticker.trim()}
            className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold px-5 py-2.5 rounded-lg flex items-center gap-2 transition-colors"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}
            {loading ? 'Analyzing...' : 'Analyze'}
          </button>
        </form>

        {/* Selected Technical Indicators Selector */}
        <div className="flex flex-wrap items-center gap-2 bg-gray-900/60 border border-emerald-900/30 rounded-xl px-4 py-2.5">
          <span className="text-xs text-gray-400 font-medium flex items-center gap-1.5 mr-1">
            <Sliders className="w-3.5 h-3.5 text-emerald-400" />
            Selected Indicators:
          </span>
          {INDICATOR_OPTIONS.map((opt) => {
            const active = selectedIndicators.includes(opt.id);
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => toggleIndicator(opt.id)}
                className={`text-xs px-3 py-1 rounded-full border transition-all font-medium ${
                  active
                    ? 'bg-emerald-600/30 border-emerald-500/70 text-emerald-200'
                    : 'bg-gray-800/50 border-gray-700 text-gray-500 hover:text-gray-300'
                }`}
              >
                {active ? '✓ ' : ''}{opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Loading */}
      {loading && (
        <div className="flex flex-col items-center justify-center py-20 gap-4">
          <Loader2 className="w-10 h-10 text-emerald-400 animate-spin" />
          <p className="text-gray-400 text-sm">Preprocessing historical prices and computing technical indicators...</p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-900/20 border border-red-800/50 rounded-xl p-5 flex items-start gap-3">
          <XCircle className="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-red-300 font-medium">Technical Analysis Failed</p>
            <p className="text-red-400/80 text-sm mt-1">{error}</p>
          </div>
        </div>
      )}

      {/* Results */}
      {data && !loading && (
        <div className="space-y-5">
          {/* Company Header + Preprocessing Audit Banner */}
          <div className="bg-gradient-to-r from-emerald-900/30 to-gray-900/60 border border-emerald-800/40 rounded-xl p-5 space-y-3">
            <div className="flex items-start justify-between flex-wrap gap-4">
              <div>
                <h2 className="text-xl font-bold text-white">{data.company_name || data.ticker}</h2>
                <p className="text-sm text-gray-400 mt-0.5">
                  <span className="text-emerald-400 font-mono font-semibold">{data.ticker}</span>
                  <span> · {data.market}</span>
                  <span> · {data.data_source}</span>
                </p>
              </div>
              <div className="text-right">
                <p className="text-2xl font-bold text-emerald-300 font-mono">
                  {fmtPrice(trend.latest_close, currencySym)}
                </p>
                <p className={`text-xs font-mono mt-0.5 ${(trend.period_return_pct || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                  {period.toUpperCase()} Return: {fmtPct(trend.period_return_pct, 2, true)} ({trend.start_date} → {trend.end_date})
                </p>
              </div>
            </div>

            {prep.clean_rows > 0 && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 pt-3 border-t border-emerald-900/40 text-xs text-gray-300">
                <span className="flex items-center gap-1.5 text-emerald-400 font-semibold">
                  <ShieldCheck className="w-4 h-4" />
                  Preprocessed Integrity: {prep.data_integrity_score}
                </span>
                <span>Clean Sessions: <strong className="text-white">{prep.clean_rows?.toLocaleString()}</strong></span>
                <span>Missing Handled: <strong className="text-emerald-300">{prep.missing_values_handled}</strong></span>
                <span>Duplicates Removed: <strong className="text-emerald-300">{prep.duplicates_removed}</strong></span>
                <span>Bounds Corrected: <strong className="text-emerald-300">{prep.inconsistencies_corrected}</strong></span>
              </div>
            )}
          </div>

          {/* Stability-Adaptive ML Price Forecast Card */}
          {forecast?.available && (
            <Card title="ML Price Forecast & Stability Horizon" icon={TrendingUp} iconColor="text-sky-400">
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span
                      className={`text-xs px-3 py-1 rounded-full font-semibold border ${
                        forecast.stability?.is_stable
                          ? 'bg-emerald-900/50 text-emerald-300 border-emerald-700/60'
                          : 'bg-amber-900/50 text-amber-300 border-amber-700/60'
                      }`}
                    >
                      {forecast.stability?.stability_tier} (Score: {forecast.stability?.stability_score}/100)
                    </span>
                    <span className="text-xs px-3 py-1 rounded-full font-semibold bg-sky-900/50 text-sky-300 border border-sky-700/60">
                      Horizon: {forecast.horizon_label}
                    </span>
                    {hasVal(forecast.benchmark_accuracy?.price_accuracy_pct) && (
                      <span className="text-xs px-3 py-1 rounded-full font-semibold bg-emerald-950 text-emerald-300 border border-emerald-800/60">
                        Out-of-Sample Accuracy: {forecast.benchmark_accuracy.price_accuracy_pct}% (R² {forecast.benchmark_accuracy.r2_score})
                      </span>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                  <div className="bg-gray-800/40 border border-gray-800 rounded-lg p-3">
                    <p className="text-[11px] text-gray-400">Current Close ({forecast.base_date})</p>
                    <p className="text-lg font-bold text-white font-mono mt-0.5">
                      {fmtPrice(forecast.base_close, currencySym)}
                    </p>
                  </div>
                  <div className="bg-sky-950/35 border border-sky-800/50 rounded-lg p-3">
                    <p className="text-[11px] text-sky-300">Projected ({forecast.target_date})</p>
                    <p className="text-lg font-bold text-sky-200 font-mono mt-0.5">
                      {fmtPrice(forecast.predicted_target_close, currencySym)}
                    </p>
                  </div>
                  <div className="bg-gray-800/40 border border-gray-800 rounded-lg p-3">
                    <p className="text-[11px] text-gray-400">Expected Move ({forecast.horizon_short})</p>
                    <p className={`text-lg font-bold font-mono mt-0.5 ${(forecast.predicted_change_pct || 0) >= 0 ? 'text-emerald-300' : 'text-red-300'}`}>
                      {fmtPct(forecast.predicted_change_pct, 2, true)}
                    </p>
                  </div>
                  <div className="bg-gray-800/40 border border-gray-800 rounded-lg p-3">
                    <p className="text-[11px] text-gray-400">80% Confidence Band</p>
                    <p className="text-sm font-semibold text-gray-200 font-mono mt-1">
                      {fmtPrice(forecast.lower_target_close, currencySym)} – {fmtPrice(forecast.upper_target_close, currencySym)}
                    </p>
                  </div>
                </div>

                <p className="text-xs text-gray-300 leading-relaxed">
                  <strong className="text-white">{forecast.model_name}:</strong> {forecast.stability?.rationale}
                </p>
              </div>
            </Card>
          )}

          {/* Feature 7: Price & Indicator Charts (with Future Stock Forecast) */}
          <PriceIndicatorChart bars={bars} forecast={forecast} currencySymbol={currencySym} selectedIndicators={selectedIndicators} />

          <div className="space-y-4">
            {selectedIndicators.includes('rsi') && (
              <RsiChart bars={bars} periodLabel={ind.rsi?.period || 14} />
            )}
            {selectedIndicators.includes('macd') && <MacdChart bars={bars} />}
            {selectedIndicators.includes('volatility') && (
              <VolatilityChart bars={bars} windowDays={ind.volatility?.window_days || 20} />
            )}
          </div>

          {/* Detailed Indicator Breakdown Cards */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Feature 1: Historical Price Trend Analysis */}
            <Card title="Historical Price Trend Analysis" icon={TrendingUp}>
              <KV label="Trend Regime" value={trend.trend_direction || '—'} />
              <KV label="Market Structure" value={trend.market_structure || '—'} />
              <KV label="Sessions Analyzed" value={trend.sessions_analyzed ?? '—'} />
              <KV label="Period Return" value={fmtPct(trend.period_return_pct, 2, true)} valueColor={(trend.period_return_pct || 0) >= 0 ? 'text-emerald-300' : 'text-red-300'} />
              <KV label="Annualized CAGR" value={fmtPct(trend.cagr_annualized_pct, 2, true)} />
              <KV label="5D / 20D Change" value={`${fmtPct(trend.return_5d_pct, 2, true)} / ${fmtPct(trend.return_20d_pct, 2, true)}`} />
              <KV label="Period High / Low" value={`${fmtPrice(trend.period_high, currencySym)} / ${fmtPrice(trend.period_low, currencySym)}`} />
              <KV label="Range Position & Max Drawdown" value={`${fmtPct(trend.range_position_pct, 1)} | ${fmtPct(trend.max_drawdown_pct)}`} />
              <KV label="Regression Slope (Ann.)" value={fmtPct(trend.annualized_trend_slope_pct, 2, true)} badge={`R² ${trend.trend_r_squared ?? '—'}`} />
            </Card>

            {/* Feature 2: Simple Moving Average (SMA) */}
            {selectedIndicators.includes('sma') && ind.sma && (
              <Card title="Simple Moving Average (SMA)" icon={LineChart}>
                <KV label={`SMA (${ind.sma.short_period})`} value={fmtPrice(ind.sma.sma_short, currencySym)} badge={fmtPct(ind.sma.price_vs_sma_short_pct, 2, true)} />
                <KV label={`SMA (${ind.sma.long_period})`} value={fmtPrice(ind.sma.sma_long, currencySym)} badge={fmtPct(ind.sma.price_vs_sma_long_pct, 2, true)} />
                <KV label={`SMA (${ind.sma.trend_period})`} value={fmtPrice(ind.sma.sma_trend, currencySym)} badge={fmtPct(ind.sma.price_vs_sma_trend_pct, 2, true)} />
                <KV label="Long-Term Regime (50/200)" value={ind.sma.long_term_cross || '—'} />
                <KV
                  label="Latest Short/Long Crossover"
                  value={
                    ind.sma.last_short_long_crossover
                      ? `${ind.sma.last_short_long_crossover.type} (${ind.sma.last_short_long_crossover.date})`
                      : 'None in window'
                  }
                />
              </Card>
            )}

            {/* Feature 3: Exponential Moving Average (EMA) */}
            {selectedIndicators.includes('ema') && ind.ema && (
              <Card title="Exponential Moving Average (EMA)" icon={TrendingUp} iconColor="text-cyan-400">
                <KV label={`EMA (${ind.ema.short_period})`} value={fmtPrice(ind.ema.ema_short, currencySym)} badge={fmtPct(ind.ema.price_vs_ema_short_pct, 2, true)} />
                <KV label={`EMA (${ind.ema.medium_period})`} value={fmtPrice(ind.ema.ema_medium, currencySym)} badge={fmtPct(ind.ema.price_vs_ema_medium_pct, 2, true)} />
                <KV label={`EMA (${ind.ema.long_period})`} value={fmtPrice(ind.ema.ema_long, currencySym)} badge={fmtPct(ind.ema.price_vs_ema_long_pct, 2, true)} />
                <KV label={`EMA (${ind.ema.trend_period})`} value={fmtPrice(ind.ema.ema_trend, currencySym)} />
                <KV label="EMA 12/26 Spread" value={fmtPct(ind.ema.ema_spread_pct, 2, true)} />
                <KV
                  label="Latest EMA Crossover"
                  value={
                    ind.ema.last_ema_crossover
                      ? `${ind.ema.last_ema_crossover.type} (${ind.ema.last_ema_crossover.date})`
                      : 'None in window'
                  }
                />
              </Card>
            )}

            {/* Feature 4 & 5: RSI & MACD */}
            {(selectedIndicators.includes('rsi') || selectedIndicators.includes('macd')) && (
              <Card title="Momentum Oscillators (RSI & MACD)" icon={Gauge} iconColor="text-purple-400">
                {selectedIndicators.includes('rsi') && ind.rsi && (
                  <>
                    <KV label={`RSI (${ind.rsi.period})`} value={hasVal(ind.rsi.value) ? ind.rsi.value.toFixed(2) : '—'} badge={ind.rsi.zone} />
                    <KV label="RSI 5-Session Delta" value={hasVal(ind.rsi.delta_5d) ? `${ind.rsi.delta_5d > 0 ? '+' : ''}${ind.rsi.delta_5d.toFixed(2)}` : '—'} />
                    <KV label="RSI Window Min / Max" value={`${ind.rsi.period_min ?? '—'} / ${ind.rsi.period_max ?? '—'}`} />
                  </>
                )}
                {selectedIndicators.includes('macd') && ind.macd && (
                  <>
                    <KV label="MACD Line (12, 26)" value={hasVal(ind.macd.macd_line) ? ind.macd.macd_line.toFixed(4) : '—'} badge={ind.macd.state} />
                    <KV label="Signal Line (9)" value={hasVal(ind.macd.signal_line) ? ind.macd.signal_line.toFixed(4) : '—'} />
                    <KV label="Histogram" value={hasVal(ind.macd.histogram) ? ind.macd.histogram.toFixed(4) : '—'} badge={ind.macd.histogram_momentum} />
                    <KV
                      label="Latest MACD Crossover"
                      value={
                        ind.macd.last_crossover
                          ? `${ind.macd.last_crossover.type} (${ind.macd.last_crossover.date})`
                          : 'None in window'
                      }
                    />
                  </>
                )}
              </Card>
            )}

            {/* Feature 6: Historical Volatility Calculation */}
            {selectedIndicators.includes('volatility') && ind.volatility && (
              <Card title="Historical Volatility & Bollinger Risk" icon={Activity} iconColor="text-rose-400">
                <KV label={`${ind.volatility.window_days}D Annualized Volatility`} value={fmtPct(ind.volatility.rolling_short_ann_pct)} badge={ind.volatility.regime} />
                <KV label="60D Annualized Volatility" value={fmtPct(ind.volatility.rolling_60d_ann_pct)} />
                <KV label="Full Window Annualized Vol" value={fmtPct(ind.volatility.period_annualized_vol_pct)} />
                <KV label="Daily Return Std Dev" value={fmtPct(ind.volatility.daily_return_std_pct)} />
                <KV label="ATR (14) / % of Price" value={`${fmtPrice(ind.volatility.atr_14, currencySym)} (${fmtPct(ind.volatility.atr_pct_of_price)})`} />
                <KV label="Bollinger Bands (20, 2σ)" value={`${fmtPrice(ind.volatility.bollinger_lower, currencySym)} – ${fmtPrice(ind.volatility.bollinger_upper, currencySym)}`} />
                <KV label="Bollinger Bandwidth / %B" value={`${fmtPct(ind.volatility.bollinger_bandwidth_pct)} | ${fmtPct(ind.volatility.bollinger_pct_b, 1)}`} />
              </Card>
            )}
          </div>

          {/* Feature 8: Predefined Technical Conditions & Agent Explanation (at end of tab) */}
          <Card title="Predefined Technical Conditions & Trend Verdict" icon={Activity}>
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-3">
                  <span className={`text-sm px-4 py-1.5 rounded-full font-bold tracking-wide flex items-center gap-2 ${signalBadgeStyle(cond.overall_signal)}`}>
                    {cond.overall_signal === 'Upward Trend' && <TrendingUp className="w-4 h-4" />}
                    {cond.overall_signal === 'Downward Trend' && <TrendingDown className="w-4 h-4" />}
                    {cond.overall_signal === 'Mixed Signals' && <AlertTriangle className="w-4 h-4" />}
                    {cond.overall_signal}
                  </span>
                  <span className="text-xs px-2.5 py-1 rounded bg-emerald-950/60 text-emerald-300 border border-emerald-800/50">
                    Bullish: {cond.signal_counts?.bullish ?? 0}
                  </span>
                  <span className="text-xs px-2.5 py-1 rounded bg-red-950/60 text-red-300 border border-red-800/50">
                    Bearish: {cond.signal_counts?.bearish ?? 0}
                  </span>
                  <span className="text-xs px-2.5 py-1 rounded bg-gray-800 text-gray-300 border border-gray-700">
                    Neutral / Alert: {cond.signal_counts?.neutral_or_alert ?? 0}
                  </span>
                </div>
              </div>

              <div className="bg-gray-800/50 border border-emerald-900/40 rounded-lg p-4 text-sm text-gray-100 leading-relaxed">
                {cond.narrative_explanation}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {(cond.conditions || []).map((c, idx) => (
                  <div key={idx} className="bg-gray-800/35 border border-gray-800 rounded-lg p-3.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white">{c.name}</span>
                      <span className={`text-[11px] px-2 py-0.5 rounded-full font-semibold ${signalBadgeStyle(c.signal)}`}>
                        {c.signal}
                      </span>
                    </div>
                    <p className="text-xs text-emerald-300 font-medium">{c.condition_met}</p>
                    <p className="text-xs text-gray-400 leading-relaxed">{c.explanation}</p>
                  </div>
                ))}
              </div>

              {/* Mandatory Historical Conditions Disclaimer */}
              <div className="flex items-start gap-2.5 bg-amber-950/30 border border-amber-800/40 rounded-lg p-3 text-xs text-amber-200/90">
                <Info className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
                <span>{cond.disclaimer}</span>
              </div>
            </div>
          </Card>
        </div>
      )}

      {/* Empty state */}
      {!data && !loading && !error && (
        <div className="text-center py-20 bg-gray-900/40 rounded-xl border border-emerald-900/30">
          <Activity className="w-14 h-14 text-emerald-900 mx-auto mb-4" />
          <p className="text-gray-400 font-medium text-lg">Technical Analysis Agent</p>
          <p className="text-gray-600 text-sm mt-2 max-w-md mx-auto">
            Select a live stock ticker to analyze SMA, EMA, RSI, MACD, historical volatility, predefined technical conditions, and NIFTY-trained ML forecasts.
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2 text-xs text-gray-500">
            {['RELIANCE.NS', 'TCS.NS', 'INFY.NS', 'HDFCBANK.NS', 'AAPL', 'MSFT', 'NVDA'].map((t) => (
              <button
                key={t}
                onClick={() => {
                  const mkt = resolveMarket(t);
                  setTicker(t);
                  setMarket(mkt);
                  runAnalysis(t, mkt, period, selectedIndicators);
                }}
                className="px-3 py-1 bg-gray-800/60 hover:bg-emerald-900/30 hover:text-emerald-400 rounded-full border border-gray-700/50 hover:border-emerald-800 transition-all font-mono"
              >
                {t}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
