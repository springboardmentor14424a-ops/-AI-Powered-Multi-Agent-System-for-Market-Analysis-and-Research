import { useEffect, useRef, useState } from 'react'
import Plotly from 'plotly.js-dist-min'
import api, { getErrorMessage } from '../api'
import ExplainableMetric from './MetricExplain'
import SkeletonCard from './ui/SkeletonCard'

const LINES = [
  { key: 'sma_20', label: 'SMA 20', color: '#38bdf8', dash: 'solid' },
  { key: 'sma_50', label: 'SMA 50', color: '#f59e0b', dash: 'solid' },
  { key: 'sma_200', label: 'SMA 200', color: '#a78bfa', dash: 'solid' },
  { key: 'ema_20', label: 'EMA 20', color: '#34d399', dash: 'dash' },
  { key: 'ema_50', label: 'EMA 50', color: '#f472b6', dash: 'dash' },
]

const TREND_STYLE = {
  Uptrend: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  Downtrend: 'bg-red-500/20 text-red-300 border-red-500/40',
  Mixed: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
}

const CHECK_STYLE = {
  bullish: 'bg-emerald-500/20 text-emerald-300',
  bearish: 'bg-red-500/20 text-red-300',
  neutral: 'bg-slate-700 text-slate-300',
  unavailable: 'bg-slate-700 text-slate-400',
}

export default function TechnicalAnalysis({ symbol, market, period }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [visible, setVisible] = useState({
    sma_20: true, sma_50: true, sma_200: false, ema_20: true, ema_50: false,
  })
  const [conditionFilter, setConditionFilter] = useState('key')
  const [expandedCheck, setExpandedCheck] = useState(null)
  const chartRef = useRef(null)
  const rsiRef = useRef(null)
  const macdRef = useRef(null)
  const volRef = useRef(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .get(`/stocks/${encodeURIComponent(symbol)}/technical`, { params: { market, period } })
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
  }, [symbol, market, period])

  useEffect(() => {
    const el = chartRef.current
    if (!data || !el) return

    const s = data.series
    const dates = s.map((p) => p.date)
    const traces = [
      {
        type: 'scatter', mode: 'lines', name: 'Close', x: dates, y: s.map((p) => p.close),
        line: { color: '#e2e8f0', width: 1.6 },
      },
    ]
    LINES.forEach((l) => {
      if (!visible[l.key]) return
      traces.push({
        type: 'scatter', mode: 'lines', name: l.label, x: dates, y: s.map((p) => p[l.key]),
        connectgaps: false, line: { color: l.color, width: 1.4, dash: l.dash },
      })
    })

    // Forecast: one predicted price each for 1 week, 2 weeks, 3 weeks and 1 month ahead,
    // joined to the last real close. The shaded area is the likely range.
    const fc = data.forecast
    const shapes = []
    const annotations = []
    if (fc && fc.available) {
      const fx = [fc.as_of, ...fc.points.map((p) => p.date)]
      const centre = [fc.last_close, ...fc.points.map((p) => p.price)]
      const low = [fc.last_close, ...fc.points.map((p) => p.low)]
      const high = [fc.last_close, ...fc.points.map((p) => p.high)]
      traces.push(
        { type: 'scatter', mode: 'lines', x: fx, y: high, line: { width: 0 }, showlegend: false, hoverinfo: 'skip' },
        {
          type: 'scatter', mode: 'lines', name: 'Likely range', x: fx, y: low,
          line: { width: 0 }, fill: 'tonexty', fillcolor: 'rgba(56,189,248,0.18)', hoverinfo: 'skip',
        },
        {
          type: 'scatter', mode: 'lines+markers+text', name: 'Forecast (1 week to 1 month)',
          x: fx, y: centre,
          text: ['', ...fc.points.map((p) => p.horizon)],
          textposition: ['top center', 'top center', 'bottom center', 'top center', 'bottom center'], textfont: { size: 11, color: '#7dd3fc' },
          line: { color: '#7dd3fc', width: 2, dash: 'dot' },
          marker: { size: [0, ...fc.points.map(() => 7)], color: '#7dd3fc' },
          customdata: [null, ...fc.points.map((p) => [p.label, p.change_pct, p.low, p.high])],
          hovertemplate: '%{customdata[0]}: %{y:.2f} (%{customdata[1]:+.1f}%)<br>likely range %{customdata[2]:.2f} to %{customdata[3]:.2f}<extra></extra>',
        },
      )
      shapes.push({
        type: 'line', xref: 'x', yref: 'paper', x0: fc.as_of, x1: fc.as_of, y0: 0, y1: 1,
        line: { color: '#475569', width: 1, dash: 'dot' },
      })
      annotations.push({
        xref: 'x', yref: 'paper', x: fc.as_of, y: 1, text: 'forecast →', showarrow: false,
        xanchor: 'left', yanchor: 'bottom', font: { size: 10, color: '#94a3b8' },
      })
    }

    Plotly.newPlot(
      el,
      traces,
      {
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: '#cbd5e1' },
        margin: { l: 55, r: 20, t: 40, b: 40 },
        title: { text: `${data.analysis.symbol}: price, moving averages and forecast (${data.period})` },
        xaxis: { gridcolor: '#1e293b' },
        yaxis: { gridcolor: '#1e293b' },
        legend: { orientation: 'h', y: -0.15 },
        shapes,
        annotations,
        height: 440,
      },
      { responsive: true, displaylogo: false },
    )
    return () => Plotly.purge(el)
  }, [data, visible])

  useEffect(() => {
    const rsiEl = rsiRef.current
    const macdEl = macdRef.current
    const volEl = volRef.current
    if (!data || !rsiEl || !macdEl || !volEl) return

    const s = data.series
    const dates = s.map((p) => p.date)
    const base = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: { color: '#cbd5e1' },
      margin: { l: 55, r: 20, t: 40, b: 30 },
      xaxis: { gridcolor: '#1e293b' },
      height: 260,
      showlegend: false,
    }
    const config = { responsive: true, displaylogo: false }

    Plotly.newPlot(
      rsiEl,
      [{ type: 'scatter', mode: 'lines', x: dates, y: s.map((p) => p.rsi_14), line: { color: '#38bdf8', width: 1.5 } }],
      {
        ...base,
        title: { text: 'RSI (14-day)' },
        yaxis: { range: [0, 100], gridcolor: '#1e293b', tickvals: [0, 30, 50, 70, 100] },
        shapes: [
          { type: 'rect', xref: 'paper', x0: 0, x1: 1, y0: 70, y1: 100, fillcolor: 'rgba(239,68,68,0.12)', line: { width: 0 } },
          { type: 'rect', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 30, fillcolor: 'rgba(16,185,129,0.12)', line: { width: 0 } },
          { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 70, y1: 70, line: { color: '#ef4444', width: 1, dash: 'dot' } },
          { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 30, y1: 30, line: { color: '#10b981', width: 1, dash: 'dot' } },
        ],
      },
      config,
    )

    Plotly.newPlot(
      macdEl,
      [
        {
          type: 'bar', name: 'Histogram', x: dates, y: s.map((p) => p.macd_hist),
          marker: { color: s.map((p) => ((p.macd_hist ?? 0) >= 0 ? 'rgba(16,185,129,0.6)' : 'rgba(239,68,68,0.6)')) },
        },
        { type: 'scatter', mode: 'lines', name: 'MACD', x: dates, y: s.map((p) => p.macd), line: { color: '#38bdf8', width: 1.4 } },
        { type: 'scatter', mode: 'lines', name: 'Signal', x: dates, y: s.map((p) => p.macd_signal), line: { color: '#f59e0b', width: 1.4 } },
      ],
      { ...base, title: { text: 'MACD (12, 26, 9)' }, yaxis: { gridcolor: '#1e293b', zerolinecolor: '#64748b' } },
      config,
    )
    Plotly.newPlot(
      volEl,
      [{
        type: 'scatter', mode: 'lines', x: dates, y: s.map((p) => p.vol_20),
        line: { color: '#f472b6', width: 1.5 }, fill: 'tozeroy', fillcolor: 'rgba(244,114,182,0.12)',
      }],
      { ...base, title: { text: 'Historical volatility (20-day, annualised %)' }, yaxis: { gridcolor: '#1e293b', ticksuffix: '%' } },
      config,
    )
    return () => {
      Plotly.purge(rsiEl)
      Plotly.purge(macdEl)
      Plotly.purge(volEl)
    }
  }, [data])

  if (loading) return <SkeletonCard title="Technical Analysis" lines={4} />
  if (error) {
    return (
      <div className="mt-8 rounded-xl bg-slate-800 p-6">
        <h3 className="text-lg font-semibold text-emerald-400">Technical analysis</h3>
        <p className="mt-3 text-sm text-red-300">{error}</p>
      </div>
    )
  }
  if (!data) return null

  const a = data.analysis
  const mo = data.momentum
  const sg = data.signals
  const vo = sg.volatility

  return (
    <div className="mt-8 space-y-6">
      <div className="rounded-xl bg-slate-800 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-lg font-semibold text-emerald-400">Technical analysis: trend, SMA and EMA</h3>
          <span className={`rounded-full border px-3 py-1 text-sm font-semibold ${TREND_STYLE[a.trend]}`}>
            {a.trend} (score {a.score > 0 ? '+' : ''}{a.score})
          </span>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          {a.returns.map((r) => (
            <div key={r.window} className="rounded-lg bg-slate-900 p-3">
              <p className="text-xs text-slate-500">Return, {r.window}</p>
              <p className={`text-lg font-semibold ${
                r.return_pct === null ? 'text-slate-500' : r.return_pct >= 0 ? 'text-emerald-400' : 'text-red-400'
              }`}>
                {r.return_pct === null ? '—' : `${r.return_pct >= 0 ? '+' : ''}${r.return_pct.toFixed(2)}%`}
              </p>
            </div>
          ))}
        </div>

        <div className="mt-5 flex flex-wrap gap-4">
          {LINES.map((l) => (
            <label key={l.key} className="flex items-center gap-2 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={visible[l.key]}
                onChange={() => setVisible({ ...visible, [l.key]: !visible[l.key] })}
              />
              <span style={{ color: l.color }}>{l.label}</span>
            </label>
          ))}
        </div>

        <div className="mt-3" ref={chartRef} />
        <p className="text-xs text-slate-500">
          Average lines start once enough days exist (the 200-day SMA needs 200 days). SMA = plain average of the
          last N closes; EMA (dashed) weights recent closes more.
        </p>
        {data.forecast?.available ? (
          <p className="mt-1 text-xs text-amber-300/80">
            Forecast: model estimate for 1 week to 1 month ahead (dotted line, shaded = likely range). It can be wrong.
          </p>
        ) : (
          data.forecast?.note && <p className="mt-1 text-xs text-slate-500">Forecast not shown: {data.forecast.note}</p>
        )}
      </div>

      <div className="rounded-xl bg-slate-800 p-6">
        <h3 className="text-lg font-semibold text-emerald-400">Momentum: RSI and MACD</h3>

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <ExplainableMetric
            label="RSI (14-day)"
            value={mo.rsi.value === null ? '—' : mo.rsi.value.toFixed(1)}
            subtext={`Zone: ${mo.rsi.zone}`}
            valueClass={
              mo.rsi.zone === 'overbought' ? 'text-red-400' : mo.rsi.zone === 'oversold' ? 'text-emerald-400' : 'text-slate-100'
            }
            formula="100 - 100 / (1 + AvgGain_14 / AvgLoss_14) (Wilder smoothing)"
            inputs={`5-day change: ${mo.rsi.change_5d ?? '—'}`}
          />
          <ExplainableMetric
            label="MACD vs signal line"
            value={mo.macd.state}
            subtext={mo.macd.histogram_trend !== 'unavailable' ? `Histogram: ${mo.macd.histogram_trend}` : ''}
            valueClass={
              mo.macd.state === 'bullish' ? 'text-emerald-400' : mo.macd.state === 'bearish' ? 'text-red-400' : 'text-slate-400'
            }
            formula="MACD = EMA(12) - EMA(26); Signal = EMA(9) of MACD"
            inputs={`MACD: ${mo.macd.macd?.toFixed(2) ?? '—'}, Signal: ${mo.macd.signal?.toFixed(2) ?? '—'}`}
          />
        </div>

        <div className="mt-4" ref={rsiRef} />
        <p className="text-xs text-slate-500">
          RSI = 100 - 100 / (1 + average gain / average loss) over 14 days. Above 70 (red zone) means the
          price rose strongly; below 30 (green zone) means it fell strongly.
        </p>

        <div className="mt-4" ref={macdRef} />
        <p className="text-xs text-slate-500">
          MACD line = 12-day EMA minus 26-day EMA. The signal line is a 9-day EMA of the MACD line, and the
          bars show the gap between them.
        </p>

        <div className="mt-4 space-y-1 text-sm text-slate-300">
          {mo.summary.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
        </div>
      </div>

      <div className="rounded-xl bg-slate-800 p-6">
        <h3 className="text-lg font-semibold text-emerald-400">Volatility</h3>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg bg-slate-900 p-4">
            <p className="text-xs text-slate-500">Annualised volatility (20-day)</p>
            <p className="text-2xl font-semibold text-slate-200">
              {vo.annualized_pct === null ? '—' : `${vo.annualized_pct.toFixed(1)}%`}
            </p>
          </div>
          <div className="rounded-lg bg-slate-900 p-4">
            <p className="text-xs text-slate-500">Level vs past year</p>
            <p className={`text-2xl font-semibold ${
              vo.level === 'high' ? 'text-red-400' : vo.level === 'low' ? 'text-emerald-400' : 'text-slate-200'
            }`}>{vo.level}</p>
          </div>
          <div className="rounded-lg bg-slate-900 p-4">
            <p className="text-xs text-slate-500">Typical daily move</p>
            <p className="text-2xl font-semibold text-slate-200">
              {vo.daily_move_pct === null ? '—' : `±${vo.daily_move_pct.toFixed(2)}%`}
            </p>
          </div>
        </div>
        <div className="mt-4" ref={volRef} />
        <p className="mt-2 text-sm text-slate-300">{vo.detail}</p>
        <p className="mt-1 text-xs text-slate-500">
          Volatility = standard deviation of the last 20 daily log returns x square root of 252 trading days.
          Higher means the price swings more.
        </p>
      </div>

      <div className="rounded-xl bg-slate-800 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-emerald-400">Technical conditions</h3>
            <p className="text-xs text-slate-400 mt-0.5">
              {sg.triggered_count} of {sg.conditions.length} conditions triggered
            </p>
          </div>
          <select
            aria-label="Filter technical conditions"
            value={conditionFilter}
            onChange={(e) => setConditionFilter(e.target.value)}
            className="rounded-lg bg-slate-900 border border-slate-600 px-3 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-emerald-400"
          >
            <option value="key">Key conditions (top 3)</option>
            <option value="triggered">Triggered only ({sg.triggered_count})</option>
            <option value="all">All conditions ({sg.conditions.length})</option>
          </select>
        </div>

        {(() => {
          const ordered = [
            ...sg.conditions.filter((c) => c.triggered === true),
            ...sg.conditions.filter((c) => c.triggered !== true),
          ]
          const shown =
            conditionFilter === 'all'
              ? sg.conditions
              : conditionFilter === 'triggered'
              ? sg.conditions.filter((c) => c.triggered === true)
              : ordered.slice(0, 3)

          if (shown.length === 0) {
            return (
              <p className="mt-4 text-sm text-slate-400">
                No conditions are currently triggered. Switch the dropdown to view all {sg.conditions.length} conditions.
              </p>
            )
          }

          return (
            <ul className="mt-4 space-y-2">
              {shown.map((c) => (
                <li key={c.id} className="flex flex-wrap items-center gap-3 rounded-lg bg-slate-900 px-3 py-2 text-sm">
                  <span className={`rounded-full px-2 py-0.5 text-xs ${
                    c.triggered === null ? 'bg-slate-700 text-slate-400'
                      : c.triggered ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-700 text-slate-300'
                  }`}>
                    {c.triggered === null ? 'n/a' : c.triggered ? 'triggered' : 'not triggered'}
                  </span>
                  <span className="text-xs text-slate-500">{c.category}</span>
                  <span className="font-semibold text-slate-200">{c.name}</span>
                  <span className="text-slate-400">{c.detail}</span>
                </li>
              ))}
            </ul>
          )
        })()}
      </div>

      <div className="rounded-xl bg-slate-800 p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-emerald-400">Trend checks</h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Click any check card to inspect its underlying values
            </p>
          </div>
          <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${TREND_STYLE[a.trend]}`}>
            {a.trend} (score {a.score > 0 ? '+' : ''}{a.score} / 6)
          </span>
        </div>

        {/* Visual Bullish vs Bearish Score Meter */}
        {(() => {
          const bullish = a.checks.filter((c) => c.result === 'bullish').length
          const bearish = a.checks.filter((c) => c.result === 'bearish').length
          const neutral = a.checks.length - bullish - bearish
          const total = Math.max(1, a.checks.length)
          return (
            <div className="space-y-2">
              <div className="h-2.5 w-full rounded-full bg-slate-900 overflow-hidden flex">
                {bullish > 0 && (
                  <div
                    className="bg-emerald-500 h-full"
                    style={{ width: `${(bullish / total) * 100}%` }}
                    title={`${bullish} bullish`}
                  />
                )}
                {neutral > 0 && (
                  <div
                    className="bg-slate-600 h-full"
                    style={{ width: `${(neutral / total) * 100}%` }}
                    title={`${neutral} neutral/unavailable`}
                  />
                )}
                {bearish > 0 && (
                  <div
                    className="bg-red-500 h-full"
                    style={{ width: `${(bearish / total) * 100}%` }}
                    title={`${bearish} bearish`}
                  />
                )}
              </div>
              <div className="flex justify-between text-xs text-slate-400">
                <span className="text-emerald-400">{bullish} Bullish</span>
                <span>{neutral} Neutral / N/A</span>
                <span className="text-red-400">{bearish} Bearish</span>
              </div>
            </div>
          )
        })()}

        {/* Interactive 2-column Check Cards */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {a.checks.map((c) => {
            const isOpen = expandedCheck === c.name
            return (
              <button
                key={c.name}
                type="button"
                onClick={() => setExpandedCheck(isOpen ? null : c.name)}
                className="text-left rounded-lg bg-slate-900 border border-slate-700 hover:border-slate-500 p-3.5 transition-colors"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-sm text-slate-100">{c.name}</span>
                  <span className={`rounded-full px-2 py-0.5 text-xs capitalize shrink-0 ${CHECK_STYLE[c.result]}`}>
                    {c.result}
                  </span>
                </div>
                <p className={`mt-2 text-xs text-slate-400 ${isOpen ? '' : 'line-clamp-1'}`}>
                  {c.detail}
                </p>
              </button>
            )
          })}
        </div>

        {/* Concise Highlights Strip */}
        <div className="grid gap-3 sm:grid-cols-3 pt-1">
          <div className="rounded-lg bg-slate-900 p-3">
            <p className="text-xs text-slate-500">60-Day Drift (Log Regression)</p>
            <p className="text-sm font-semibold text-slate-200 mt-0.5">
              {a.trend_slope_pct_per_day !== null && a.trend_slope_pct_per_day !== undefined
                ? `${a.trend_slope_pct_per_day >= 0 ? '+' : ''}${a.trend_slope_pct_per_day.toFixed(2)}% / day (R² ${a.trend_strength_r2 ?? '—'})`
                : 'Unavailable'}
            </p>
          </div>
          <div className="rounded-lg bg-slate-900 p-3">
            <p className="text-xs text-slate-500">Latest Crossover</p>
            <p className="text-sm font-semibold text-slate-200 mt-0.5 capitalize">
              {a.latest_cross ? `${a.latest_cross.kind} (${a.latest_cross.date})` : 'None in window'}
            </p>
          </div>
          <div className="rounded-lg bg-slate-900 p-3">
            <p className="text-xs text-slate-500">Data Coverage</p>
            <p className="text-sm font-semibold text-slate-200 mt-0.5">
              {a.trading_days} days · As of {a.as_of}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
