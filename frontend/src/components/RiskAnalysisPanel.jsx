import React, { useState } from 'react';
import {
  ShieldAlert,
  TrendingDown,
  Activity,
  AlertTriangle,
  CheckCircle2,
  Info,
  Layers,
  Clock,
  Target,
  ShieldCheck
} from 'lucide-react';

export default function RiskAnalysisPanel({ data, isLoading }) {
  const [hoveredIdx, setHoveredIdx] = useState(null);

  if (isLoading) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500 font-mono">
        Calculating historical volatility, maximum drawdown, cross-agent conflicts, scenarios, and reliability score...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500">
        No risk analysis data available for this ticker and period.
      </div>
    );
  }

  const currSym = data.currency_symbol || (data.currency === 'INR' ? '₹' : '$');
  const vol = data.volatility_analysis || {};
  const dd = data.drawdown_analysis || {};
  const finSec = data.financial_and_sector_risks || {};
  const conflicts = data.conflicting_findings || [];
  const gaps = data.missing_and_outdated_info || { items: [], gap_count: 0 };
  const scenarios = data.alternative_scenarios || [];
  const rel = data.reliability_assessment || {};
  const limitations = data.uncertainty_and_limitations || [];
  const ddSeries = dd.drawdown_series || [];

  const riskBadgeCls =
    data.risk_rating === 'Low'
      ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
      : data.risk_rating === 'Elevated'
      ? 'bg-rose-100 text-rose-800 border-rose-200'
      : 'bg-amber-100 text-amber-800 border-amber-200';

  const relBadgeCls =
    (rel.reliability_score_pct || 0) >= 80
      ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
      : (rel.reliability_score_pct || 0) >= 58
      ? 'bg-blue-50 text-blue-800 border-blue-200'
      : 'bg-rose-50 text-rose-800 border-rose-200';

  const sevBadge = (sev) => {
    if (sev === 'High') return 'bg-rose-100 text-rose-800 border-rose-200';
    if (sev === 'Medium') return 'bg-amber-100 text-amber-800 border-amber-200';
    return 'bg-slate-100 text-slate-700 border-slate-200';
  };

  // SVG Drawdown Chart
  const renderDrawdownChart = () => {
    if (!ddSeries || ddSeries.length < 2) {
      return (
        <p className="text-xs text-slate-500 py-6 text-center">
          Insufficient historical bars to render peak-to-trough drawdown chart.
        </p>
      );
    }

    const width = 800;
    const height = 185;
    const pad = { top: 18, right: 24, bottom: 26, left: 48 };
    const minDd = Math.min(...ddSeries.map((p) => p.drawdown_pct), -2.0) * 1.15;

    const getX = (i) =>
      pad.left + (i / Math.max(ddSeries.length - 1, 1)) * (width - pad.left - pad.right);
    const getY = (v) =>
      pad.top + (v / minDd) * (height - pad.top - pad.bottom);

    const linePath = ddSeries.reduce((acc, pt, idx) => {
      const x = getX(idx);
      const y = getY(pt.drawdown_pct);
      return idx === 0 ? `M ${x} ${y}` : `${acc} L ${x} ${y}`;
    }, '');
    const areaPath = `${linePath} L ${getX(ddSeries.length - 1)} ${getY(0)} L ${getX(0)} ${getY(0)} Z`;
    const hovered = hoveredIdx !== null ? ddSeries[hoveredIdx] : null;

    return (
      <div className="relative w-full">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-44 select-none"
          onMouseLeave={() => setHoveredIdx(null)}
        >
          <defs>
            <linearGradient id="ddGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#ef4444" stopOpacity="0.08" />
              <stop offset="100%" stopColor="#ef4444" stopOpacity="0.38" />
            </linearGradient>
          </defs>

          {[0, 0.25, 0.5, 0.75, 1].map((pct, i) => {
            const val = minDd * pct;
            const y = getY(val);
            return (
              <g key={i}>
                <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#E2E8F0" strokeDasharray="4 4" strokeWidth="1" />
                <text x={pad.left - 6} y={y + 3} textAnchor="end" className="text-[10px] fill-slate-400 font-mono">
                  {val.toFixed(1)}%
                </text>
              </g>
            );
          })}

          <path d={areaPath} fill="url(#ddGrad)" />
          <path d={linePath} fill="none" stroke="#e11d48" strokeWidth="2" />

          {ddSeries.map((pt, idx) => {
            const step = Math.max(1, Math.floor(ddSeries.length / 6));
            if (idx !== 0 && idx !== ddSeries.length - 1 && idx % step !== 0) return null;
            return (
              <text
                key={idx}
                x={getX(idx)}
                y={height - 6}
                textAnchor="middle"
                className="text-[10px] fill-slate-400 font-mono"
              >
                {pt.display_date}
              </text>
            );
          })}

          {ddSeries.map((_, idx) => (
            <rect
              key={idx}
              x={getX(idx) - width / ddSeries.length / 2}
              y={pad.top}
              width={Math.max(4, width / ddSeries.length)}
              height={height - pad.top - pad.bottom}
              fill="transparent"
              onMouseEnter={() => setHoveredIdx(idx)}
            />
          ))}

          {hovered && (
            <g>
              <line x1={getX(hoveredIdx)} y1={pad.top} x2={getX(hoveredIdx)} y2={height - pad.bottom} stroke="#94a3b8" strokeDasharray="3 3" />
              <circle cx={getX(hoveredIdx)} cy={getY(hovered.drawdown_pct)} r="4" fill="#e11d48" stroke="#fff" strokeWidth="1.5" />
            </g>
          )}
        </svg>

        {hovered && (
          <div className="mt-2 p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-wrap items-center gap-4 text-[11px] font-mono text-slate-700">
            <span className="font-bold text-slate-900">{hovered.date}</span>
            <span>Close: <strong>{currSym}{hovered.close}</strong></span>
            <span className="text-rose-700 font-bold">Drawdown from Peak: {hovered.drawdown_pct}%</span>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Top Risk & Reliability Banner */}
      <div className="glass-panel rounded-3xl p-6 bg-gradient-to-r from-[#f1f6fd] via-white to-[#fdeee8]/70 border border-[#adcff6] shadow-md">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-200/70">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-mono font-bold text-[#22559c] mb-1.5">
              <ShieldAlert className="w-4 h-4 text-[#3575cb]" />
              <span>Module 6: Risk Analysis & Reliability Agent</span>
              <span className={`px-2.5 py-0.5 rounded-full text-[11px] border ${riskBadgeCls}`}>
                {data.risk_rating} Risk ({data.risk_score}/100)
              </span>
            </div>
            <h3 className="text-lg font-extrabold text-slate-900">
              {data.company_name} ({data.ticker} · {data.market}) — Risk, Conflict & Reliability Audit
            </h3>
          </div>

          <div className={`px-4 py-2.5 rounded-2xl border text-right ${relBadgeCls}`}>
            <p className="text-[10px] font-mono uppercase font-bold">Research Reliability</p>
            <p className="text-sm font-extrabold font-mono">
              {rel.reliability_score_pct}% · {rel.reliability_rating}
            </p>
          </div>
        </div>

        <p className="text-xs sm:text-sm text-slate-700 leading-relaxed pt-3">{data.summary}</p>
        {rel.explanation && (
          <p className="text-[11px] text-slate-500 font-mono mt-2">{rel.explanation}</p>
        )}
      </div>

      {/* 4 Volatility, Drawdown, VaR, & Beta Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono uppercase text-slate-500 font-bold">Historical Volatility</span>
            <Activity className="w-4 h-4 text-blue-600" />
          </div>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between">
              <span>Ann. Volatility:</span>
              <strong>{vol.annualized_volatility_pct != null ? `${vol.annualized_volatility_pct}%` : 'N/A'}</strong>
            </div>
            <div className="flex justify-between">
              <span>20D Rolling Vol:</span>
              <strong>{vol.rolling_20d_volatility_pct != null ? `${vol.rolling_20d_volatility_pct}%` : 'N/A'}</strong>
            </div>
            <div className="flex justify-between">
              <span>Downside Dev:</span>
              <strong>{vol.downside_volatility_pct != null ? `${vol.downside_volatility_pct}%` : 'N/A'}</strong>
            </div>
            <div className="pt-1 border-t border-slate-100 flex justify-between text-[11px] text-slate-500">
              <span>Regime:</span><span className="font-bold text-slate-800">{vol.volatility_regime}</span>
            </div>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono uppercase text-slate-500 font-bold">Maximum Drawdown</span>
            <TrendingDown className="w-4 h-4 text-rose-600" />
          </div>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between">
              <span>Max Drawdown:</span>
              <strong className="text-rose-700">{dd.max_drawdown_pct != null ? `${dd.max_drawdown_pct}%` : 'N/A'}</strong>
            </div>
            <div className="flex justify-between">
              <span>Current DD:</span>
              <strong>{dd.current_drawdown_pct != null ? `${dd.current_drawdown_pct}%` : 'N/A'}</strong>
            </div>
            <div className="flex justify-between">
              <span>Peak → Trough:</span>
              <span>{dd.peak_price ?? 'N/A'} → {dd.trough_price ?? 'N/A'}</span>
            </div>
            <div className="pt-1 border-t border-slate-100 flex justify-between text-[11px] text-slate-500">
              <span>Status:</span><span className="font-bold text-slate-800">{dd.recovery_status}</span>
            </div>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono uppercase text-slate-500 font-bold">Tail Risk & Stop-Loss</span>
            <ShieldCheck className="w-4 h-4 text-amber-600" />
          </div>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between">
              <span>1D VaR (95%):</span>
              <strong>{currSym}{vol.var_95_1day_amount} ({vol.var_95_1day_pct ?? 'N/A'}%)</strong>
            </div>
            <div className="flex justify-between">
              <span>Expected Shortfall:</span>
              <strong>{vol.cvar_95_1day_pct != null ? `-${vol.cvar_95_1day_pct}%` : 'N/A'}</strong>
            </div>
            <div className="flex justify-between">
              <span>Stop-Loss Bound:</span>
              <strong className="text-rose-700">{currSym}{data.recommended_stop_loss}</strong>
            </div>
            <div className="pt-1 border-t border-slate-100 flex justify-between text-[11px] text-slate-500">
              <span>Beta / Sharpe:</span><span className="font-bold text-slate-800">{data.beta_numeric} / {vol.sharpe_ratio_estimate}</span>
            </div>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-4 bg-white border border-slate-200">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono uppercase text-slate-500 font-bold">Findings Audit</span>
            <Layers className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex justify-between">
              <span>Agent Conflicts:</span>
              <strong className={conflicts.length > 0 ? 'text-amber-700' : 'text-emerald-700'}>{conflicts.length}</strong>
            </div>
            <div className="flex justify-between">
              <span>Data/Freshness Gaps:</span>
              <strong className={gaps.gap_count > 0 ? 'text-amber-700' : 'text-emerald-700'}>{gaps.gap_count}</strong>
            </div>
            <div className="flex justify-between">
              <span>Financial/Sector Risks:</span>
              <strong>{finSec.total_risks_identified ?? 0}</strong>
            </div>
            <div className="pt-1 border-t border-slate-100 flex justify-between text-[11px] text-slate-500">
              <span>Reliability:</span><span className="font-bold text-slate-800">{rel.reliability_score_pct}%</span>
            </div>
          </div>
        </div>
      </div>

      {/* Drawdown Chart */}
      <div className="glass-panel rounded-3xl p-5 sm:p-6 bg-white border border-slate-200 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
          <div>
            <h4 className="text-sm font-extrabold text-slate-900">
              Historical Peak-to-Trough Drawdown ({data.period})
            </h4>
            <p className="text-[11px] text-slate-500">{dd.narrative}</p>
          </div>
        </div>
        {renderDrawdownChart()}
      </div>

      {/* Conflicting Findings Across Agents */}
      <div className={`rounded-3xl p-5 border shadow-sm space-y-3 ${
        conflicts.length > 0
          ? 'bg-gradient-to-r from-amber-50 via-[#fff9f2] to-rose-50/70 border-amber-200'
          : 'bg-emerald-50/60 border-emerald-200'
      }`}>
        <div className="flex items-center space-x-2 text-xs font-extrabold uppercase tracking-wider text-slate-900">
          {conflicts.length > 0 ? (
            <AlertTriangle className="w-4 h-4 text-amber-600" />
          ) : (
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          )}
          <span>Cross-Agent Conflicting Findings ({conflicts.length})</span>
        </div>

        {conflicts.length === 0 ? (
          <p className="text-xs text-emerald-800">
            No major disagreements detected across Fundamental, Technical, and News & Sentiment agents.
          </p>
        ) : (
          <div className="space-y-2.5">
            {conflicts.map((c, idx) => (
              <div key={idx} className="p-3.5 rounded-2xl bg-white/95 border border-amber-200 space-y-1 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-extrabold text-slate-900">{c.title}</span>
                  <div className="flex items-center space-x-1.5">
                    {(c.agents_involved || []).map((ag) => (
                      <span key={ag} className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#E9E8F8] text-[#524398] font-bold">
                        {ag}
                      </span>
                    ))}
                    <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full border font-bold ${sevBadge(c.severity)}`}>
                      {c.severity}
                    </span>
                  </div>
                </div>
                <p className="text-slate-600 leading-relaxed">{c.description}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Missing or Outdated Information */}
      <div className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Clock className="w-4 h-4 text-slate-600" />
            <h4 className="text-sm font-extrabold text-slate-900">
              Missing or Outdated Information Audit ({gaps.gap_count})
            </h4>
          </div>
          <span className={`text-xs font-mono font-bold px-3 py-1 rounded-xl border ${
            gaps.gap_count === 0 ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-amber-50 text-amber-800 border-amber-200'
          }`}>
            {gaps.gap_count === 0 ? 'Complete & Current' : `${gaps.gap_count} Flag(s)`}
          </span>
        </div>
        <p className="text-xs text-slate-600">{gaps.summary}</p>
        {gaps.items?.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 pt-1">
            {gaps.items.map((g, idx) => (
              <div key={idx} className="p-3 rounded-2xl bg-slate-50 border border-slate-200 text-xs">
                <div className="flex items-center justify-between mb-1">
                  <span className="font-bold text-slate-900">{g.area}</span>
                  <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                    {g.status}
                  </span>
                </div>
                <p className="text-[11px] text-slate-600">{g.detail}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Financial & Sector Risks (2 Columns) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass-panel rounded-3xl p-5 bg-white border border-slate-200 space-y-3">
          <h4 className="text-xs font-mono font-extrabold uppercase text-slate-800">
            Financial Risks
          </h4>
          <div className="space-y-2.5">
            {(finSec.financial_risks || []).map((r, i) => (
              <div key={i} className="p-3 rounded-2xl bg-slate-50 border border-slate-200/80 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{r.category}</span>
                  <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${sevBadge(r.severity)}`}>
                    {r.severity}
                  </span>
                </div>
                <p className="text-[11px] text-slate-600 leading-relaxed">{r.description}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="glass-panel rounded-3xl p-5 bg-white border border-slate-200 space-y-3">
          <h4 className="text-xs font-mono font-extrabold uppercase text-slate-800">
            Sector & Macro Risks ({finSec.sector})
          </h4>
          <div className="space-y-2.5">
            {(finSec.sector_risks || []).map((r, i) => (
              <div key={i} className="p-3 rounded-2xl bg-slate-50 border border-slate-200/80 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{r.category}</span>
                  <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${sevBadge(r.severity)}`}>
                    {r.severity}
                  </span>
                </div>
                <p className="text-[11px] text-slate-600 leading-relaxed">{r.description}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Alternative Scenarios (Bull / Base / Bear) */}
      <div className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-4">
        <div className="flex items-center space-x-2">
          <Target className="w-4 h-4 text-[#3575cb]" />
          <h4 className="text-sm font-extrabold text-slate-900">
            Alternative Scenarios Analysis (6-Month Horizon)
          </h4>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {scenarios.map((sc, idx) => {
            const cls =
              sc.scenario === 'Bull Case'
                ? 'bg-emerald-50/70 border-emerald-200'
                : sc.scenario === 'Bear / Stress Case'
                ? 'bg-rose-50/70 border-rose-200'
                : 'bg-blue-50/70 border-blue-200';
            return (
              <div key={idx} className={`p-4 rounded-2xl border ${cls} space-y-2`}>
                <div className="flex items-center justify-between">
                  <span className="text-xs font-extrabold text-slate-900">{sc.scenario}</span>
                  <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-700">
                    {sc.probability_pct}% Prob.
                  </span>
                </div>
                <div className="flex items-baseline justify-between font-mono">
                  <span className="text-lg font-black text-slate-900">{sc.target_display}</span>
                  <span className={`text-xs font-bold ${sc.implied_return.startsWith('+') ? 'text-emerald-700' : 'text-rose-700'}`}>
                    {sc.implied_return}
                  </span>
                </div>
                <p className="text-[11px] text-slate-600 leading-relaxed">{sc.drivers}</p>
              </div>
            );
          })}
        </div>
      </div>

      {/* Uncertainty & Limitations */}
      <div className="glass-panel rounded-3xl p-6 bg-slate-50/90 border border-slate-200 space-y-3">
        <div className="flex items-center space-x-2 text-xs font-extrabold uppercase tracking-wider text-slate-800">
          <Info className="w-4 h-4 text-slate-600" />
          <span>Uncertainty & Analytical Limitations</span>
        </div>
        <ul className="space-y-1.5 text-xs text-slate-600 list-disc pl-5">
          {limitations.map((lim, i) => (
            <li key={i} className="leading-relaxed">{lim}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}
