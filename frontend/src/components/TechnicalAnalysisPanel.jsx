import React, { useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  MinusCircle,
  Info,
  Sliders,
  Sparkles,
} from 'lucide-react';

export default function TechnicalAnalysisPanel({ data, isLoading }) {
  const [showSma20, setShowSma20] = useState(true);
  const [showSma50, setShowSma50] = useState(true);
  const [showEma20, setShowEma20] = useState(false);
  const [showEma50, setShowEma50] = useState(false);
  const [showAiForecast, setShowAiForecast] = useState(true);
  const [hoveredIdx, setHoveredIdx] = useState(null);

  if (isLoading) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500 font-mono">
        Computing SMA, EMA, RSI, MACD, historical volatility, and 4-day AI projection...
      </div>
    );
  }

  if (!data || !data.chart_series || data.chart_series.length === 0) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500">
        No technical analysis data available for this ticker and lookback period.
      </div>
    );
  }

  const currSym = data.currency_symbol || (data.currency === 'INR' ? '₹' : '$');
  const trend = data.trend_analysis || {};
  const inds = data.indicators || {};
  const sma = inds.sma || {};
  const ema = inds.ema || {};
  const rsi = inds.rsi || {};
  const macd = inds.macd || {};
  const vol = inds.volatility || {};
  const conditions = data.conditions || [];
  const histSeries = data.chart_series || [];
  const aiPred = data.ai_prediction || {};
  const projPoints = showAiForecast && aiPred.projected_points ? aiPred.projected_points : [];
  const combinedSeries = [...histSeries, ...projPoints];
  const splitIdx = histSeries.length - 1;

  const signalColor =
    data.overall_signal === 'Upward Trend'
      ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
      : data.overall_signal === 'Downward Trend'
      ? 'bg-rose-50 border-rose-200 text-rose-800'
      : 'bg-amber-50 border-amber-200 text-amber-800';

  const signalBadge =
    data.overall_signal === 'Upward Trend'
      ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
      : data.overall_signal === 'Downward Trend'
      ? 'bg-rose-100 text-rose-800 border-rose-300'
      : 'bg-amber-100 text-amber-800 border-amber-300';

  const fmtVal = (v, prefix = '') =>
    v !== null && v !== undefined ? `${prefix}${Number(v).toLocaleString()}` : 'Insufficient Data';

  const fmtPct = (v) =>
    v !== null && v !== undefined ? `${v >= 0 ? '+' : ''}${v}%` : 'N/A';

  // Helper to build SVG path across an index range [startIdx, endIdx]
  const buildRangePath = (arr, key, startIdx, endIdx, getX, getY) => {
    let d = '';
    for (let i = startIdx; i <= endIdx; i++) {
      const val = arr[i]?.[key];
      if (val == null) continue;
      const x = getX(i);
      const y = getY(val);
      d += d === '' ? `M ${x} ${y}` : ` L ${x} ${y}`;
    }
    return d;
  };

  // ---- SVG Price + Moving Averages + AI Prediction Chart ----
  const renderPriceOverlayChart = () => {
    const width = 800;
    const height = 280;
    const pad = { top: 24, right: 24, bottom: 32, left: 58 };

    const allVals = [];
    combinedSeries.forEach((pt) => {
      allVals.push(pt.close);
      if (pt.upper_bound != null) allVals.push(pt.upper_bound);
      if (pt.lower_bound != null) allVals.push(pt.lower_bound);
      if (showSma20 && pt.sma_20 != null) allVals.push(pt.sma_20);
      if (showSma50 && pt.sma_50 != null) allVals.push(pt.sma_50);
      if (showEma20 && pt.ema_20 != null) allVals.push(pt.ema_20);
      if (showEma50 && pt.ema_50 != null) allVals.push(pt.ema_50);
    });

    const minV = Math.min(...allVals) * 0.985;
    const maxV = Math.max(...allVals) * 1.015;
    const range = maxV - minV || 1;

    const getX = (i) =>
      pad.left + (i / Math.max(combinedSeries.length - 1, 1)) * (width - pad.left - pad.right);
    const getY = (v) =>
      height - pad.bottom - ((v - minV) / range) * (height - pad.top - pad.bottom);

    const splitX = getX(splitIdx);
    const endX = getX(combinedSeries.length - 1);

    // Confidence band polygon for AI prediction
    let bandPath = '';
    if (projPoints.length > 0) {
      const upperPts = [`${splitX},${getY(histSeries[splitIdx].close)}`];
      const lowerPts = [`${splitX},${getY(histSeries[splitIdx].close)}`];
      for (let i = splitIdx + 1; i < combinedSeries.length; i++) {
        const pt = combinedSeries[i];
        upperPts.push(`${getX(i)},${getY(pt.upper_bound ?? pt.close)}`);
        lowerPts.unshift(`${getX(i)},${getY(pt.lower_bound ?? pt.close)}`);
      }
      bandPath = `M ${upperPts.join(' L ')} L ${lowerPts.join(' L ')} Z`;
    }

    const hovered = hoveredIdx !== null ? combinedSeries[hoveredIdx] : null;

    return (
      <div className="relative w-full">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-72 select-none"
          onMouseLeave={() => setHoveredIdx(null)}
        >
          {/* AI Prediction Zone Background */}
          {projPoints.length > 0 && (
            <rect
              x={splitX}
              y={pad.top}
              width={Math.max(0, endX - splitX)}
              height={height - pad.top - pad.bottom}
              fill="#F5B69E"
              opacity="0.14"
            />
          )}

          {/* Grid lines */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct, i) => {
            const val = minV + range * pct;
            const y = getY(val);
            return (
              <g key={i}>
                <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#E2E8F0" strokeDasharray="4 4" strokeWidth="1" />
                <text x={pad.left - 8} y={y + 4} textAnchor="end" className="text-[10px] fill-slate-400 font-mono">
                  {currSym}{Math.round(val).toLocaleString()}
                </text>
              </g>
            );
          })}

          {/* Confidence Band */}
          {bandPath && <path d={bandPath} fill="#8b5cf6" opacity="0.12" />}

          {/* Historical Price & MAs */}
          <path d={buildRangePath(combinedSeries, 'close', 0, splitIdx, getX, getY)} fill="none" stroke="#1e3a8a" strokeWidth="2.2" />
          {showSma20 && <path d={buildRangePath(combinedSeries, 'sma_20', 0, splitIdx, getX, getY)} fill="none" stroke="#3b82f6" strokeWidth="1.5" strokeDasharray="4 2" />}
          {showSma50 && <path d={buildRangePath(combinedSeries, 'sma_50', 0, splitIdx, getX, getY)} fill="none" stroke="#f59e0b" strokeWidth="1.5" />}
          {showEma20 && <path d={buildRangePath(combinedSeries, 'ema_20', 0, splitIdx, getX, getY)} fill="none" stroke="#10b981" strokeWidth="1.5" strokeDasharray="3 3" />}
          {showEma50 && <path d={buildRangePath(combinedSeries, 'ema_50', 0, splitIdx, getX, getY)} fill="none" stroke="#ec4899" strokeWidth="1.5" />}

          {/* Projected AI Lines (from splitIdx to end) */}
          {projPoints.length > 0 && (
            <g>
              <path
                d={buildRangePath(combinedSeries, 'close', splitIdx, combinedSeries.length - 1, getX, getY)}
                fill="none"
                stroke="#7c3aed"
                strokeWidth="2.4"
                strokeDasharray="5 3"
              />
              {showSma20 && <path d={buildRangePath(combinedSeries, 'sma_20', splitIdx, combinedSeries.length - 1, getX, getY)} fill="none" stroke="#3b82f6" strokeWidth="1.5" strokeDasharray="2 3" opacity="0.8" />}
              {showSma50 && <path d={buildRangePath(combinedSeries, 'sma_50', splitIdx, combinedSeries.length - 1, getX, getY)} fill="none" stroke="#f59e0b" strokeWidth="1.5" strokeDasharray="2 3" opacity="0.8" />}
              {showEma20 && <path d={buildRangePath(combinedSeries, 'ema_20', splitIdx, combinedSeries.length - 1, getX, getY)} fill="none" stroke="#10b981" strokeWidth="1.5" strokeDasharray="2 3" opacity="0.8" />}
              {showEma50 && <path d={buildRangePath(combinedSeries, 'ema_50', splitIdx, combinedSeries.length - 1, getX, getY)} fill="none" stroke="#ec4899" strokeWidth="1.5" strokeDasharray="2 3" opacity="0.8" />}

              {/* Projected dots */}
              {projPoints.map((_, pIdx) => {
                const idx = splitIdx + 1 + pIdx;
                return (
                  <circle
                    key={idx}
                    cx={getX(idx)}
                    cy={getY(combinedSeries[idx].close)}
                    r="3.5"
                    fill="#7c3aed"
                    stroke="#fff"
                    strokeWidth="1.2"
                  />
                );
              })}

              {/* Vertical Today | Prediction Divider */}
              <line x1={splitX} y1={pad.top} x2={splitX} y2={height - pad.bottom} stroke="#ef4444" strokeWidth="1.6" strokeDasharray="4 3" />
              <text x={splitX + 5} y={pad.top + 11} className="text-[9px] fill-rose-600 font-mono font-bold">
                AI PREDICTION (+4D)
              </text>
            </g>
          )}

          {/* X-axis labels */}
          {combinedSeries.map((pt, idx) => {
            const step = Math.max(1, Math.floor(histSeries.length / 6));
            const isLast = idx === combinedSeries.length - 1;
            const isSplit = idx === splitIdx;
            if (!isLast && !isSplit && (idx > splitIdx || idx % step !== 0)) return null;
            return (
              <text
                key={idx}
                x={getX(idx)}
                y={height - 10}
                textAnchor="middle"
                className={`text-[10px] font-mono ${pt.is_prediction ? 'fill-violet-700 font-bold' : 'fill-slate-400'}`}
              >
                {pt.display_date}
              </text>
            );
          })}

          {/* Hover targets */}
          {combinedSeries.map((_, idx) => (
            <rect
              key={idx}
              x={getX(idx) - width / combinedSeries.length / 2}
              y={pad.top}
              width={Math.max(4, width / combinedSeries.length)}
              height={height - pad.top - pad.bottom}
              fill="transparent"
              onMouseEnter={() => setHoveredIdx(idx)}
            />
          ))}

          {hovered && (
            <g>
              <line x1={getX(hoveredIdx)} y1={pad.top} x2={getX(hoveredIdx)} y2={height - pad.bottom} stroke="#94a3b8" strokeDasharray="3 3" />
              <circle cx={getX(hoveredIdx)} cy={getY(hovered.close)} r="4" fill={hovered.is_prediction ? '#7c3aed' : '#1e3a8a'} stroke="#fff" strokeWidth="1.5" />
            </g>
          )}
        </svg>

        {hovered && (
          <div className="mt-2 p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-wrap items-center gap-3 text-[11px] font-mono text-slate-700">
            <span className="font-bold text-slate-900">
              {hovered.date} {hovered.is_prediction ? `(${hovered.day_label} — AI Assumption)` : ''}
            </span>
            <span>Close: <strong>{currSym}{hovered.close}</strong></span>
            {hovered.is_prediction && hovered.lower_bound != null && (
              <span className="text-violet-700">Range: {currSym}{hovered.lower_bound} – {currSym}{hovered.upper_bound}</span>
            )}
            {hovered.sma_20 != null && <span className="text-blue-600">SMA20: {currSym}{hovered.sma_20}</span>}
            {hovered.sma_50 != null && <span className="text-amber-600">SMA50: {currSym}{hovered.sma_50}</span>}
            {hovered.ema_20 != null && <span className="text-emerald-600">EMA20: {currSym}{hovered.ema_20}</span>}
            {hovered.rsi_14 != null && <span className="text-indigo-600">RSI: {hovered.rsi_14}</span>}
          </div>
        )}
      </div>
    );
  };

  // ---- SVG RSI (14) + AI Prediction Chart ----
  const renderRsiChart = () => {
    const validRsi = combinedSeries.filter((p) => p.rsi_14 != null);
    if (validRsi.length < 2) {
      return <p className="text-xs text-slate-500 py-6 text-center">Insufficient bars for RSI(14) chart.</p>;
    }
    const width = 800;
    const height = 145;
    const pad = { top: 18, right: 24, bottom: 22, left: 42 };
    const getX = (i) =>
      pad.left + (i / Math.max(combinedSeries.length - 1, 1)) * (width - pad.left - pad.right);
    const getY = (v) =>
      height - pad.bottom - (v / 100) * (height - pad.top - pad.bottom);

    const splitX = getX(splitIdx);
    const endX = getX(combinedSeries.length - 1);

    return (
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-36 select-none">
        {projPoints.length > 0 && (
          <rect
            x={splitX}
            y={pad.top}
            width={Math.max(0, endX - splitX)}
            height={height - pad.top - pad.bottom}
            fill="#F5B69E"
            opacity="0.14"
          />
        )}

        <line x1={pad.left} y1={getY(70)} x2={width - pad.right} y2={getY(70)} stroke="#f43f5e" strokeDasharray="4 4" strokeWidth="1" />
        <text x={pad.left - 6} y={getY(70) + 3} textAnchor="end" className="text-[10px] fill-rose-500 font-mono">70</text>
        <line x1={pad.left} y1={getY(50)} x2={width - pad.right} y2={getY(50)} stroke="#cbd5e1" strokeDasharray="2 4" strokeWidth="1" />
        <text x={pad.left - 6} y={getY(50) + 3} textAnchor="end" className="text-[10px] fill-slate-400 font-mono">50</text>
        <line x1={pad.left} y1={getY(30)} x2={width - pad.right} y2={getY(30)} stroke="#10b981" strokeDasharray="4 4" strokeWidth="1" />
        <text x={pad.left - 6} y={getY(30) + 3} textAnchor="end" className="text-[10px] fill-emerald-600 font-mono">30</text>

        <path d={buildRangePath(combinedSeries, 'rsi_14', 0, splitIdx, getX, getY)} fill="none" stroke="#6366f1" strokeWidth="2" />

        {projPoints.length > 0 && (
          <g>
            <path
              d={buildRangePath(combinedSeries, 'rsi_14', splitIdx, combinedSeries.length - 1, getX, getY)}
              fill="none"
              stroke="#7c3aed"
              strokeWidth="2.2"
              strokeDasharray="4 3"
            />
            <line x1={splitX} y1={pad.top} x2={splitX} y2={height - pad.bottom} stroke="#ef4444" strokeWidth="1.4" strokeDasharray="4 3" />
            <text x={splitX + 4} y={pad.top + 9} className="text-[9px] fill-rose-600 font-mono font-bold">
              AI (+4D)
            </text>
          </g>
        )}
      </svg>
    );
  };

  // ---- SVG MACD + AI Prediction Chart ----
  const renderMacdChart = () => {
    const macdPts = combinedSeries.filter((p) => p.macd_line != null);
    if (macdPts.length < 2) {
      return <p className="text-xs text-slate-500 py-6 text-center">Insufficient bars for MACD (12, 26, 9) chart (requires 26+ bars).</p>;
    }
    const width = 800;
    const height = 145;
    const pad = { top: 18, right: 24, bottom: 22, left: 48 };

    const vals = [];
    combinedSeries.forEach((p) => {
      if (p.macd_line != null) vals.push(p.macd_line);
      if (p.signal_line != null) vals.push(p.signal_line);
      if (p.macd_histogram != null) vals.push(p.macd_histogram);
    });
    const maxAbs = Math.max(...vals.map((v) => Math.abs(v)), 0.01) * 1.15;
    const getX = (i) =>
      pad.left + (i / Math.max(combinedSeries.length - 1, 1)) * (width - pad.left - pad.right);
    const getY = (v) =>
      height - pad.bottom - ((v + maxAbs) / (2 * maxAbs)) * (height - pad.top - pad.bottom);
    const zeroY = getY(0);
    const splitX = getX(splitIdx);
    const endX = getX(combinedSeries.length - 1);
    const barW = Math.max(2, (width - pad.left - pad.right) / combinedSeries.length - 2);

    return (
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-36 select-none">
        {projPoints.length > 0 && (
          <rect
            x={splitX}
            y={pad.top}
            width={Math.max(0, endX - splitX)}
            height={height - pad.top - pad.bottom}
            fill="#F5B69E"
            opacity="0.14"
          />
        )}

        <line x1={pad.left} y1={zeroY} x2={width - pad.right} y2={zeroY} stroke="#cbd5e1" strokeWidth="1" />
        <text x={pad.left - 6} y={zeroY + 3} textAnchor="end" className="text-[10px] fill-slate-400 font-mono">0</text>

        {combinedSeries.map((pt, idx) => {
          if (pt.macd_histogram == null) return null;
          const yVal = getY(pt.macd_histogram);
          const h = Math.abs(yVal - zeroY);
          const yTop = pt.macd_histogram >= 0 ? yVal : zeroY;
          return (
            <rect
              key={idx}
              x={getX(idx) - barW / 2}
              y={yTop}
              width={barW}
              height={Math.max(1, h)}
              fill={pt.macd_histogram >= 0 ? '#10b981' : '#f43f5e'}
              opacity={pt.is_prediction ? '0.28' : '0.45'}
            />
          );
        })}

        <path d={buildRangePath(combinedSeries, 'macd_line', 0, splitIdx, getX, getY)} fill="none" stroke="#2563eb" strokeWidth="1.8" />
        <path d={buildRangePath(combinedSeries, 'signal_line', 0, splitIdx, getX, getY)} fill="none" stroke="#f97316" strokeWidth="1.6" />

        {projPoints.length > 0 && (
          <g>
            <path d={buildRangePath(combinedSeries, 'macd_line', splitIdx, combinedSeries.length - 1, getX, getY)} fill="none" stroke="#7c3aed" strokeWidth="2" strokeDasharray="4 3" />
            <path d={buildRangePath(combinedSeries, 'signal_line', splitIdx, combinedSeries.length - 1, getX, getY)} fill="none" stroke="#f97316" strokeWidth="1.6" strokeDasharray="3 3" />
            <line x1={splitX} y1={pad.top} x2={splitX} y2={height - pad.bottom} stroke="#ef4444" strokeWidth="1.4" strokeDasharray="4 3" />
            <text x={splitX + 4} y={pad.top + 9} className="text-[9px] fill-rose-600 font-mono font-bold">
              AI (+4D)
            </text>
          </g>
        )}
      </svg>
    );
  };

  return (
    <div className="space-y-6">
      {/* Overall Signal Banner & Disclaimer */}
      <div className={`rounded-3xl p-5 sm:p-6 border ${signalColor} shadow-sm`}>
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <span className="inline-flex items-center space-x-1.5 text-xs font-extrabold uppercase tracking-wider">
                <Activity className="w-4 h-4" />
                <span>Technical Analysis Agent</span>
              </span>
              <span className={`px-3 py-0.5 rounded-full text-xs font-extrabold border ${signalBadge}`}>
                {data.overall_signal}
              </span>
              <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-white/80 border border-slate-200 text-slate-700">
                {data.bullish_signals_count} Bullish / {data.bearish_signals_count} Bearish Signals
              </span>
            </div>
            <p className="text-xs sm:text-sm leading-relaxed font-sans">{data.summary}</p>
          </div>
          <div className="flex items-center gap-3 flex-shrink-0">
            <div className="bg-white/90 rounded-2xl px-4 py-2.5 border border-slate-200/80 text-right">
              <p className="text-[10px] font-mono uppercase text-slate-500">Period Return</p>
              <p className={`text-sm font-extrabold font-mono ${(trend.period_return_pct || 0) >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                {fmtPct(trend.period_return_pct)}
              </p>
            </div>
            <div className="bg-white/90 rounded-2xl px-4 py-2.5 border border-slate-200/80 text-right">
              <p className="text-[10px] font-mono uppercase text-slate-500">Ann. Volatility</p>
              <p className="text-sm font-extrabold font-mono text-slate-800">
                {vol.annualized_volatility_pct != null ? `${vol.annualized_volatility_pct}%` : 'N/A'}
              </p>
            </div>
          </div>
        </div>
        <div className="mt-3 pt-3 border-t border-black/10 flex items-center space-x-2 text-[11px] opacity-85">
          <Info className="w-3.5 h-3.5 flex-shrink-0" />
          <span>{data.disclaimer}</span>
        </div>
      </div>

      {/* Key Indicator Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <p className="text-[11px] font-mono uppercase text-slate-500 font-bold mb-2">Simple Moving Averages (SMA)</p>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between"><span>SMA (20):</span><strong>{fmtVal(sma.sma_20, currSym)}</strong></div>
            <div className="flex justify-between"><span>SMA (50):</span><strong>{fmtVal(sma.sma_50, currSym)}</strong></div>
            <div className="flex justify-between"><span>SMA (200):</span><strong>{fmtVal(sma.sma_200, currSym)}</strong></div>
            <div className="pt-1 border-t border-slate-100 flex justify-between text-[11px] text-slate-500">
              <span>vs SMA 20:</span><span>{fmtPct(sma.price_vs_sma_20)}</span>
            </div>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <p className="text-[11px] font-mono uppercase text-slate-500 font-bold mb-2">Exponential Moving Averages (EMA)</p>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between"><span>EMA (12):</span><strong>{fmtVal(ema.ema_12, currSym)}</strong></div>
            <div className="flex justify-between"><span>EMA (20):</span><strong>{fmtVal(ema.ema_20, currSym)}</strong></div>
            <div className="flex justify-between"><span>EMA (26):</span><strong>{fmtVal(ema.ema_26, currSym)}</strong></div>
            <div className="flex justify-between"><span>EMA (50):</span><strong>{fmtVal(ema.ema_50, currSym)}</strong></div>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <p className="text-[11px] font-mono uppercase text-slate-500 font-bold mb-2">Momentum (RSI & MACD)</p>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between"><span>RSI (14):</span><strong className="text-indigo-700">{rsi.rsi_14 ?? 'N/A'}</strong></div>
            <div className="text-[11px] text-slate-500">{rsi.condition}</div>
            <div className="pt-1 border-t border-slate-100 flex justify-between"><span>MACD Line:</span><strong>{macd.macd_line ?? 'N/A'}</strong></div>
            <div className="flex justify-between"><span>Signal Line:</span><strong>{macd.signal_line ?? 'N/A'}</strong></div>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <p className="text-[11px] font-mono uppercase text-slate-500 font-bold mb-2">Historical Volatility & Range</p>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between"><span>Regime:</span><strong>{vol.regime || 'N/A'}</strong></div>
            <div className="flex justify-between"><span>20D Vol (Ann.):</span><strong>{vol.rolling_20d_volatility_pct != null ? `${vol.rolling_20d_volatility_pct}%` : 'N/A'}</strong></div>
            <div className="flex justify-between"><span>ATR (14):</span><strong>{fmtVal(vol.atr_14, currSym)}</strong></div>
            <div className="pt-1 border-t border-slate-100 flex justify-between text-[11px] text-slate-500">
              <span>Support / Res:</span><span>{currSym}{trend.support_level} / {currSym}{trend.resistance_level}</span>
            </div>
          </div>
        </div>
      </div>

      {/* AI Prediction Alert Banner + 4-Day Forecast Cards */}
      {aiPred?.projected_points?.length > 0 && (
        <div className="rounded-3xl p-5 bg-gradient-to-r from-[#fdeee8] via-[#fff8f5] to-[#f4f3fb] border border-[#F5B69E] shadow-sm space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
            <div className="flex items-start space-x-2.5">
              <AlertTriangle className="w-5 h-5 text-[#be6543] flex-shrink-0 mt-0.5" />
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-xs font-extrabold uppercase tracking-wider text-[#9b5136]">
                    AI Agent Assumption — Tomorrow + Next 3 Days Forecast
                  </h3>
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-white border border-[#F5B69E] text-[#9b5136]">
                    {aiPred.forecast_bias} ({fmtPct(aiPred.projected_change_pct)})
                  </span>
                </div>
                <p className="text-xs text-[#7c3f28] mt-1 leading-relaxed">
                  {aiPred.alert_message}
                </p>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {aiPred.projected_points.map((pt) => (
              <div key={pt.date} className="p-3 rounded-2xl bg-white/90 border border-[#E9E8F8] shadow-xs">
                <div className="flex items-center justify-between text-[10px] font-mono text-violet-700 font-bold">
                  <span>{pt.day_label}</span>
                  <span>{pt.display_date}</span>
                </div>
                <p className="text-sm font-extrabold font-mono text-slate-900 mt-1">
                  {currSym}{pt.close.toLocaleString()}
                </p>
                <p className="text-[10px] font-mono text-slate-500 mt-0.5">
                  Est. Band: {currSym}{pt.lower_bound} – {currSym}{pt.upper_bound}
                </p>
                {pt.rsi_14 != null && (
                  <p className="text-[10px] font-mono text-indigo-600 mt-0.5">
                    Proj. RSI(14): {pt.rsi_14}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Price & Moving Average Overlay Chart */}
      <div className="glass-panel rounded-3xl p-5 sm:p-6 bg-white border border-[#8DB9F0]/30 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="text-sm font-extrabold text-slate-900">Price & Moving Average Indicators ({data.period}) + AI Forecast</h3>
            <p className="text-[11px] text-slate-500">{trend.summary}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
            <Sliders className="w-3.5 h-3.5 text-slate-400 mr-1" />
            <button onClick={() => setShowSma20(!showSma20)} className={`px-2.5 py-1 rounded-lg border ${showSma20 ? 'bg-blue-50 border-blue-300 text-blue-700 font-bold' : 'bg-slate-50 border-slate-200 text-slate-500'}`}>SMA 20</button>
            <button onClick={() => setShowSma50(!showSma50)} className={`px-2.5 py-1 rounded-lg border ${showSma50 ? 'bg-amber-50 border-amber-300 text-amber-700 font-bold' : 'bg-slate-50 border-slate-200 text-slate-500'}`}>SMA 50</button>
            <button onClick={() => setShowEma20(!showEma20)} className={`px-2.5 py-1 rounded-lg border ${showEma20 ? 'bg-emerald-50 border-emerald-300 text-emerald-700 font-bold' : 'bg-slate-50 border-slate-200 text-slate-500'}`}>EMA 20</button>
            <button onClick={() => setShowEma50(!showEma50)} className={`px-2.5 py-1 rounded-lg border ${showEma50 ? 'bg-pink-50 border-pink-300 text-pink-700 font-bold' : 'bg-slate-50 border-slate-200 text-slate-500'}`}>EMA 50</button>
            <button
              onClick={() => setShowAiForecast(!showAiForecast)}
              className={`px-2.5 py-1 rounded-lg border inline-flex items-center space-x-1 ${showAiForecast ? 'bg-violet-50 border-violet-300 text-violet-700 font-bold' : 'bg-slate-50 border-slate-200 text-slate-500'}`}
            >
              <Sparkles className="w-3 h-3" />
              <span>AI Prediction (+4D)</span>
            </button>
          </div>
        </div>
        {renderPriceOverlayChart()}
      </div>

      {/* RSI & MACD Sub-Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass-panel rounded-3xl p-5 bg-white border border-slate-200">
          <div className="flex items-center justify-between mb-2">
            <h4 className="text-xs font-extrabold text-slate-900">Relative Strength Index — RSI (14) + AI Forecast</h4>
            <span className="text-[11px] font-mono font-bold text-indigo-700">{rsi.condition}</span>
          </div>
          {renderRsiChart()}
        </div>

        <div className="glass-panel rounded-3xl p-5 bg-white border border-slate-200">
          <div className="flex items-center justify-between mb-2">
            <h4 className="text-xs font-extrabold text-slate-900">MACD (12, 26, 9) & Histogram + AI Forecast</h4>
            <span className="text-[11px] font-mono font-bold text-blue-700">{macd.status}</span>
          </div>
          {renderMacdChart()}
        </div>
      </div>

      {/* Predefined Technical Conditions */}
      <div className="glass-panel rounded-3xl p-5 sm:p-6 bg-white border border-slate-200">
        <h3 className="text-sm font-extrabold text-slate-900 mb-3">Predefined Technical Conditions</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {conditions.map((c) => {
            const Icon =
              c.signal === 'Bullish' ? CheckCircle2 : c.signal === 'Bearish' ? XCircle : MinusCircle;
            const badgeCls =
              c.signal === 'Bullish'
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : c.signal === 'Bearish'
                ? 'bg-rose-50 text-rose-700 border-rose-200'
                : 'bg-slate-50 text-slate-600 border-slate-200';
            return (
              <div key={c.id} className="p-3.5 rounded-2xl bg-slate-50/70 border border-slate-200/80 flex items-start justify-between gap-3">
                <div className="flex items-start space-x-2.5">
                  <Icon className={`w-4 h-4 mt-0.5 flex-shrink-0 ${c.signal === 'Bullish' ? 'text-emerald-600' : c.signal === 'Bearish' ? 'text-rose-600' : 'text-slate-400'}`} />
                  <div>
                    <p className="text-xs font-bold text-slate-900">{c.name}</p>
                    <p className="text-[11px] text-slate-600 mt-0.5">{c.description}</p>
                  </div>
                </div>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border flex-shrink-0 ${badgeCls}`}>
                  {c.signal}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
