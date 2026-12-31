import { useEffect, useRef, useState } from 'react'
import Plotly from 'plotly.js-dist-min'
import api, { getErrorMessage } from '../api'
import ExplainableMetric from './MetricExplain'
import SkeletonCard from './ui/SkeletonCard'

const RISK_STYLE = {
  low: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  moderate: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  high: 'bg-red-500/20 text-red-300 border-red-500/40',
  unknown: 'bg-slate-700 text-slate-300 border-slate-600',
}

const SEVERITY_STYLE = {
  low: 'text-slate-300 border-slate-700 bg-slate-900',
  medium: 'text-amber-200 border-amber-500/40 bg-amber-500/10',
  high: 'text-red-200 border-red-500/40 bg-red-500/10',
}

export default function RiskAnalysis({ symbol, market }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [activeFocus, setActiveFocus] = useState('all')
  const drawdownRef = useRef(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    setActiveFocus('all')
    api
      .get(`/risk/${encodeURIComponent(symbol)}`, { params: { market } })
      .then((res) => {
        if (!cancelled) setData(res.data)
      })
      .catch((err) => {
        if (!cancelled) {
          setData(null)
          setError(getErrorMessage(err))
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [symbol, market])

  useEffect(() => {
    const el = drawdownRef.current
    if (!data?.drawdown_series?.length || !el) return

    const dates = data.drawdown_series.map((p) => p.date)
    const vals = data.drawdown_series.map((p) => p.drawdown_pct)

    Plotly.newPlot(
      el,
      [
        {
          type: 'scatter',
          mode: 'lines',
          name: 'Drawdown %',
          x: dates,
          y: vals,
          fill: 'tozeroy',
          fillcolor: 'rgba(239, 68, 68, 0.16)',
          line: { color: '#ef4444', width: 1.6 },
          hovertemplate: '%{x}: %{y:.2f}%<extra></extra>',
        },
      ],
      {
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: '#cbd5e1', size: 11 },
        margin: { l: 48, r: 16, t: 28, b: 28 },
        height: 240,
        title: { text: 'Historical Drawdown from Peak (%)', font: { size: 13 } },
        xaxis: { gridcolor: '#1e293b' },
        yaxis: { gridcolor: '#1e293b', ticksuffix: '%' },
      },
      { responsive: true, displaylogo: false },
    )

    return () => {
      Plotly.purge(el)
    }
  }, [data])

  if (loading) return <SkeletonCard title="Risk Analysis" lines={4} />
  if (error) return <p className="mt-6 text-sm text-red-300">{error}</p>
  if (!data) return null

  const conflictCount = data.conflicts?.length || 0

  return (
    <div className="mt-4 rounded-xl bg-slate-800 p-6 space-y-6 border border-slate-700">
      {/* Interactive Header & Risk Score Meter */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h3 className="text-lg font-semibold text-emerald-400">Risk Analysis Agent</h3>
          <span
            className={`shrink-0 rounded-md border px-3 py-1 text-xs font-semibold uppercase ${
              RISK_STYLE[data.risk_level] || RISK_STYLE.unknown
            }`}
          >
            {data.risk_level} risk ({data.risk_score}/100)
          </span>
        </div>

        {/* Visual Risk Score Gauge */}
        <div className="space-y-1.5">
          <div className="relative h-2.5 w-full rounded-full bg-slate-900 overflow-hidden flex">
            <div className="h-full bg-emerald-500/70" style={{ width: '35%' }} title="Low (0-34)" />
            <div className="h-full bg-amber-500/70" style={{ width: '30%' }} title="Moderate (35-64)" />
            <div className="h-full bg-red-500/70" style={{ width: '35%' }} title="High (65-100)" />
          </div>
          <div className="relative h-3">
            <div
              className="absolute -top-1 -translate-x-1/2 flex flex-col items-center"
              style={{ left: `${Math.min(98, Math.max(2, data.risk_score))}%` }}
            >
              <span className="h-2.5 w-2.5 rounded-full bg-white border-2 border-slate-900" />
            </div>
          </div>
          <div className="flex justify-between text-[11px] text-slate-400">
            <span>Low (0–34)</span>
            <span>Moderate (35–64)</span>
            <span>High (65–100)</span>
          </div>
        </div>

        {/* Interactive Summary Pill Buttons */}
        <div className="flex flex-wrap gap-2">
          {[
            { key: 'all', label: `All Sections` },
            {
              key: 'volatility',
              label: `Volatility: ${
                data.volatility_annualized_pct !== null ? `${data.volatility_annualized_pct}%` : '—'
              }`,
            },
            {
              key: 'drawdown',
              label: `Max Drawdown: ${
                data.drawdown?.max_drawdown_pct !== null ? `${data.drawdown.max_drawdown_pct}%` : '—'
              }`,
            },
            {
              key: 'conflicts',
              label: `Conflicts: ${conflictCount}`,
            },
            {
              key: 'scenarios',
              label: `Scenarios (${data.scenarios?.length || 0})`,
            },
          ].map((btn) => (
            <button
              key={btn.key}
              type="button"
              onClick={() => setActiveFocus(btn.key)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                activeFocus === btn.key
                  ? 'bg-emerald-500 text-slate-900 border-emerald-500 font-semibold'
                  : 'bg-slate-900 text-slate-200 border-slate-600 hover:border-slate-400'
              }`}
            >
              {btn.label}
            </button>
          ))}
        </div>
      </div>

      {/* Key Risk Metrics with Formula Drawer */}
      {(activeFocus === 'all' || activeFocus === 'volatility' || activeFocus === 'drawdown') && (
        <div className="grid gap-4 sm:grid-cols-3">
          <ExplainableMetric
            label="20-Day Annualized Volatility"
            value={data.volatility_annualized_pct !== null ? `${data.volatility_annualized_pct}%` : '—'}
            subtext={data.volatility_level ? `Level: ${data.volatility_level}` : undefined}
            formula="std(ln(Close_t / Close_{t-1}), 20d) * sqrt(252) * 100"
            inputs="20-trading-day daily log returns"
          />
          <ExplainableMetric
            label="Max Historical Drawdown"
            value={data.drawdown?.max_drawdown_pct !== null ? `${data.drawdown.max_drawdown_pct}%` : '—'}
            subtext={
              data.drawdown?.peak_date && data.drawdown?.trough_date
                ? `${data.drawdown.peak_date} to ${data.drawdown.trough_date}`
                : undefined
            }
            valueClass="text-red-400"
            formula="min((Close_t - RunningPeak_t) / RunningPeak_t) * 100"
            inputs={`Peak: ${data.drawdown?.peak_date ?? '—'}, Trough: ${data.drawdown?.trough_date ?? '—'}`}
          />
          <ExplainableMetric
            label="Current Drawdown from Peak"
            value={
              data.drawdown?.current_drawdown_pct !== null
                ? `${data.drawdown.current_drawdown_pct}%`
                : '—'
            }
            formula="(LatestClose - RunningPeak) / RunningPeak * 100"
            inputs="Latest close vs 5-year running peak"
          />
        </div>
      )}

      {/* Drawdown History Graph */}
      {(activeFocus === 'all' || activeFocus === 'drawdown') &&
        data.drawdown_series?.length > 0 && (
          <div className="rounded-lg bg-slate-900 border border-slate-700 p-3">
            <div ref={drawdownRef} />
          </div>
        )}

      {/* Cross-Agent Conflicts */}
      {(activeFocus === 'all' || activeFocus === 'conflicts') && data.conflicts?.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-amber-300">Cross-Agent Conflicts</h4>
          <div className="space-y-2">
            {data.conflicts.map((c, idx) => (
              <div
                key={idx}
                className={`rounded-lg border p-3 text-xs ${SEVERITY_STYLE[c.severity] || SEVERITY_STYLE.medium}`}
              >
                <p className="font-semibold">{c.title}</p>
                <p className="mt-0.5 opacity-90">{c.detail}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Risk Flags */}
      {activeFocus === 'all' && data.risk_flags?.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-emerald-400">Identified Risk Factors</h4>
          <div className="grid gap-2 sm:grid-cols-2">
            {data.risk_flags.map((f, idx) => (
              <div
                key={idx}
                className={`rounded-lg border p-3 text-xs ${SEVERITY_STYLE[f.severity] || SEVERITY_STYLE.low}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold">{f.title}</span>
                  <span className="uppercase opacity-75">{f.category}</span>
                </div>
                <p className="mt-1 opacity-90">{f.detail}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Scenarios */}
      {(activeFocus === 'all' || activeFocus === 'scenarios') && data.scenarios?.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-emerald-400">
            Volatility-Derived 1-Month Scenarios
          </h4>
          <div className="grid gap-3 sm:grid-cols-3">
            {data.scenarios.map((sc) => (
              <div key={sc.name} className="rounded-lg bg-slate-900 border border-slate-700 p-3">
                <p className="text-xs font-semibold text-slate-200">{sc.name}</p>
                <p className="mt-1 text-sm font-semibold text-emerald-400 nt-num">
                  {sc.implied_1m_range_pct}
                </p>
                <p className="mt-1 text-xs text-slate-400">{sc.description}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Missing / Outdated Info */}
      {activeFocus === 'all' && data.missing_or_outdated?.length > 0 && (
        <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-200 space-y-1">
          <p className="font-semibold">Missing or Outdated Information:</p>
          {data.missing_or_outdated.map((m, i) => (
            <p key={i}>• {m}</p>
          ))}
        </div>
      )}
    </div>
  )
}
