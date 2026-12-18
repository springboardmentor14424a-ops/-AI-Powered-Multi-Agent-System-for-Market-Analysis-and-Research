import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import toast from 'react-hot-toast';
import {
  Search, Star, Plus, Trash2, TrendingUp, BarChart2, Loader2,
  FolderPlus, Edit3, Check, X, LineChart, Activity, AlertCircle, AlertTriangle, Newspaper, ShieldAlert, GitBranch
} from 'lucide-react';
import api from '../api/axios';

const LINE_COLORS = [
  '#10b981', // emerald
  '#38bdf8', // sky
  '#f59e0b', // amber
  '#a855f7', // purple
  '#fb7185', // rose
  '#22d3ee', // cyan
  '#f97316', // orange
  '#84cc16', // lime
];

const COMPARE_PERIODS = [
  { value: '1mo', label: '1M' },
  { value: '3mo', label: '3M' },
  { value: '6mo', label: '6M' },
  { value: '1y', label: '1Y' },
  { value: '2y', label: '2Y' },
];

/* ─── Multi-Company Comparison Line Chart (SVG with ML Forecast) ─── */
function WatchlistComparisonChart({ comparison, loading, period, onPeriodChange, onSelectTechnical }) {
  const [mode, setMode] = useState('pct'); // 'pct' | 'close'
  const [showForecast, setShowForecast] = useState(true);
  const [hiddenTickers, setHiddenTickers] = useState([]);
  const [hoverIdx, setHoverIdx] = useState(null);

  const seriesList = comparison?.series || [];
  const dates = comparison?.dates || [];
  const forecastDates = showForecast ? (comparison?.forecast_dates || []) : [];
  const totalDates = useMemo(() => [...dates, ...forecastDates], [dates, forecastDates]);

  useEffect(() => {
    setHiddenTickers([]);
    setHoverIdx(null);
  }, [comparison?.watchlist_id]);

  const toggleTicker = (ticker) => {
    setHiddenTickers((prev) =>
      prev.includes(ticker) ? prev.filter((t) => t !== ticker) : [...prev, ticker]
    );
  };

  const visibleSeries = useMemo(
    () =>
      seriesList
        .map((s, idx) => ({ ...s, color: LINE_COLORS[idx % LINE_COLORS.length] }))
        .filter((s) => !hiddenTickers.includes(s.ticker)),
    [seriesList, hiddenTickers]
  );

  const W = 860;
  const H = 305;
  const pad = { top: 20, right: 28, bottom: 28, left: 64 };
  const plotLeft = pad.left;
  const plotRight = W - pad.right;
  const plotW = plotRight - plotLeft;
  const forecastW = forecastDates.length > 0 ? 185 : 0;
  const histW = plotW - forecastW;
  const splitX = plotLeft + histW;

  const { minY, maxY } = useMemo(() => {
    let lo = Infinity;
    let hi = -Infinity;
    visibleSeries.forEach((s) => {
      (s.points || []).forEach((pt) => {
        const v = mode === 'pct' ? pt.pct_change : pt.close;
        if (typeof v === 'number' && Number.isFinite(v)) {
          lo = Math.min(lo, v);
          hi = Math.max(hi, v);
        }
      });
      if (showForecast) {
        (s.forecast_points || []).forEach((fp) => {
          const v = mode === 'pct' ? fp.pct_change : fp.close;
          if (typeof v === 'number' && Number.isFinite(v)) {
            lo = Math.min(lo, v);
            hi = Math.max(hi, v);
          }
        });
      }
    });
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
      return { minY: -5, maxY: 5 };
    }
    if (mode === 'pct') {
      lo = Math.min(lo, 0);
      hi = Math.max(hi, 0);
    }
    const span = Math.max(hi - lo, 1);
    return { minY: lo - span * 0.08, maxY: hi + span * 0.08 };
  }, [visibleSeries, mode, showForecast]);

  const toX = (i) => {
    if (i < dates.length) {
      return plotLeft + (i / Math.max(dates.length - 1, 1)) * histW;
    }
    const k = i - dates.length;
    return splitX + ((k + 1) / Math.max(forecastDates.length, 1)) * forecastW;
  };
  const toY = (v) => pad.top + (1 - (v - minY) / (maxY - minY || 1)) * (H - pad.top - pad.bottom);

  const activeIdx = hoverIdx !== null ? hoverIdx : Math.max(0, dates.length - 1);
  const activeDate = totalDates[activeIdx];
  const isHoverForecast = activeIdx >= dates.length;
  const histStep = histW / Math.max(dates.length, 1);
  const fcStep = forecastDates.length > 0 ? forecastW / forecastDates.length : histStep;
  const forecastDateIndexMap = useMemo(() => {
    const map = {};
    forecastDates.forEach((d, idx) => { map[d] = idx; });
    return map;
  }, [forecastDates]);

  return (
    <div className="bg-gray-950/80 border border-emerald-900/40 rounded-xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <LineChart className="w-4 h-4 text-emerald-400" />
          Watchlist Company Comparison & ML Forecast Chart
        </h3>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowForecast((v) => !v)}
            className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-colors ${
              showForecast
                ? 'border-sky-500/60 bg-sky-950/60 text-sky-300'
                : 'border-gray-700 bg-gray-900 text-gray-400 hover:text-white'
            }`}
          >
            ● ML Forecast
          </button>

          <div className="flex bg-gray-900 border border-gray-800 rounded-lg p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setMode('pct')}
              className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                mode === 'pct' ? 'bg-emerald-600 text-white' : 'text-gray-400 hover:text-white'
              }`}
            >
              % Return Comparison
            </button>
            <button
              type="button"
              onClick={() => setMode('close')}
              className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                mode === 'close' ? 'bg-emerald-600 text-white' : 'text-gray-400 hover:text-white'
              }`}
            >
              Close Price
            </button>
          </div>

          <div className="flex bg-gray-900 border border-gray-800 rounded-lg p-0.5 text-xs">
            {COMPARE_PERIODS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => onPeriodChange(p.value)}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  period === p.value ? 'bg-emerald-600 text-white' : 'text-gray-400 hover:text-white'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {loading ? (
        <div className="flex flex-col items-center justify-center py-16 gap-3">
          <Loader2 className="w-7 h-7 text-emerald-400 animate-spin" />
          <p className="text-xs text-gray-400">Aligning live prices and computing ML forecasts across watchlist companies...</p>
        </div>
      ) : seriesList.length === 0 ? (
        <div className="text-center py-12 text-sm text-gray-500 border border-dashed border-gray-800 rounded-xl">
          Add companies to this watchlist to visualize and compare their performance & ML forecast curves.
        </div>
      ) : (
        <>
          {/* Company Legend & Toggles */}
          <div className="flex flex-wrap items-center gap-2">
            {seriesList.map((s, idx) => {
              const color = LINE_COLORS[idx % LINE_COLORS.length];
              const isHidden = hiddenTickers.includes(s.ticker);
              return (
                <button
                  key={s.ticker}
                  type="button"
                  onClick={() => toggleTicker(s.ticker)}
                  className={`flex items-center gap-2 px-3 py-1 rounded-full text-xs border transition-all ${
                    isHidden
                      ? 'bg-gray-900/40 border-gray-800 text-gray-500 opacity-60'
                      : 'bg-gray-900 border-gray-700 text-white'
                  }`}
                >
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
                  <span className="font-mono font-semibold">{s.ticker}</span>
                  <span className={s.period_return_pct >= 0 ? 'text-emerald-400 font-mono' : 'text-red-400 font-mono'}>
                    {s.period_return_pct >= 0 ? '+' : ''}{s.period_return_pct.toFixed(2)}%
                  </span>
                </button>
              );
            })}
          </div>

          {seriesList.length === 1 && (
            <div className="text-xs text-amber-300/90 bg-amber-950/30 border border-amber-800/40 rounded-lg px-3 py-2 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              Add one or more additional companies to compare multiple stocks side-by-side on this chart.
            </div>
          )}

          {/* Hover Inspection Bar */}
          {activeDate && visibleSeries.length > 0 && (
            <div className={`flex flex-wrap items-center gap-x-4 gap-y-1 border rounded-lg px-3 py-2 text-xs font-mono ${
              isHoverForecast ? 'bg-sky-950/40 border-sky-800/50' : 'bg-gray-900/90 border-emerald-900/40'
            }`}>
              <span className={isHoverForecast ? 'text-sky-300 font-semibold' : 'text-gray-400'}>
                {isHoverForecast ? `ML Forecast · ${activeDate}` : activeDate}
              </span>
              {visibleSeries.map((s) => {
                const pt = isHoverForecast
                  ? (s.forecast_points || []).find((fp) => fp.date === activeDate)
                  : s.points?.[activeIdx];
                if (!pt) return null;
                return (
                  <span key={s.ticker} className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full" style={{ backgroundColor: s.color }} />
                    <span className="text-white font-semibold">{s.ticker}:</span>
                    <span className="text-gray-200">{s.currency_symbol}{pt.close.toFixed(2)}</span>
                    <span className={pt.pct_change >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                      ({pt.pct_change >= 0 ? '+' : ''}{pt.pct_change.toFixed(2)}%{isHoverForecast ? ` | Move ${pt.forecast_move_pct >= 0 ? '+' : ''}${pt.forecast_move_pct.toFixed(2)}%` : ''})
                    </span>
                  </span>
                );
              })}
            </div>
          )}

          {/* Multi-Line SVG Chart (Historical + Dashed ML Forecast) */}
          <div className="w-full overflow-x-auto">
            <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto min-w-[620px]">
              {[0, 0.25, 0.5, 0.75, 1].map((p, idx) => {
                const val = maxY - p * (maxY - minY);
                const y = pad.top + p * (H - pad.top - pad.bottom);
                return (
                  <g key={idx}>
                    <line x1={plotLeft} y1={y} x2={plotRight} y2={y} stroke="#064e3b" strokeDasharray="3 3" strokeOpacity="0.45" />
                    <text x={plotLeft - 8} y={y + 3} fill="#6ee7b7" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                      {mode === 'pct' ? `${val >= 0 ? '+' : ''}${val.toFixed(1)}%` : val.toFixed(1)}
                    </text>
                  </g>
                );
              })}

              {mode === 'pct' && minY <= 0 && maxY >= 0 && (
                <line
                  x1={plotLeft}
                  y1={toY(0)}
                  x2={plotRight}
                  y2={toY(0)}
                  stroke="#9ca3af"
                  strokeDasharray="4 4"
                  strokeOpacity="0.55"
                />
              )}

              {showForecast && forecastDates.length > 0 && (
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
                    ML Forecast (Dashed)
                  </text>
                </g>
              )}

              {visibleSeries.map((s) => {
                const histPts = (s.points || [])
                  .map((pt, i) => `${toX(i).toFixed(1)},${toY(mode === 'pct' ? pt.pct_change : pt.close).toFixed(1)}`)
                  .join(' ');
                const lastPt = s.points?.[s.points.length - 1];
                const fcPtsArr = showForecast && lastPt && (s.forecast_points || []).length > 0
                  ? [`${toX(dates.length - 1).toFixed(1)},${toY(mode === 'pct' ? lastPt.pct_change : lastPt.close).toFixed(1)}`]
                      .concat(
                        s.forecast_points
                          .map((fp) => {
                            const fIdx = forecastDateIndexMap[fp.date];
                            if (fIdx === undefined) return null;
                            return `${toX(dates.length + fIdx).toFixed(1)},${toY(mode === 'pct' ? fp.pct_change : fp.close).toFixed(1)}`;
                          })
                          .filter(Boolean)
                      )
                  : [];
                const lastFc = s.forecast_points?.[s.forecast_points.length - 1];
                const lastFcIdx = lastFc ? forecastDateIndexMap[lastFc.date] : undefined;

                return (
                  <g key={s.ticker}>
                    <polyline
                      fill="none"
                      stroke={s.color}
                      strokeWidth="2.1"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      points={histPts}
                    />
                    {fcPtsArr.length > 1 && (
                      <>
                        <polyline
                          fill="none"
                          stroke={s.color}
                          strokeWidth="2.1"
                          strokeDasharray="5 3"
                          strokeLinecap="round"
                          points={fcPtsArr.join(' ')}
                        />
                        {lastFcIdx !== undefined && (
                          <circle
                            cx={toX(dates.length + lastFcIdx)}
                            cy={toY(mode === 'pct' ? lastFc.pct_change : lastFc.close)}
                            r={3.5}
                            fill={s.color}
                            stroke="#030712"
                            strokeWidth="1.2"
                          />
                        )}
                      </>
                    )}
                  </g>
                );
              })}

              {hoverIdx !== null && (
                <g>
                  <line
                    x1={toX(hoverIdx)}
                    y1={pad.top}
                    x2={toX(hoverIdx)}
                    y2={H - pad.bottom}
                    stroke={hoverIdx >= dates.length ? '#38bdf8' : '#34d399'}
                    strokeWidth="1"
                    strokeDasharray="3 3"
                    strokeOpacity="0.65"
                  />
                  {visibleSeries.map((s) => {
                    const pt = hoverIdx >= dates.length
                      ? (s.forecast_points || []).find((fp) => fp.date === totalDates[hoverIdx])
                      : s.points?.[hoverIdx];
                    if (!pt) return null;
                    return (
                      <circle
                        key={`dot-${s.ticker}`}
                        cx={toX(hoverIdx)}
                        cy={toY(mode === 'pct' ? pt.pct_change : pt.close)}
                        r={4}
                        fill={s.color}
                        stroke="#030712"
                        strokeWidth="1.5"
                      />
                    );
                  })}
                </g>
              )}

              {totalDates.map((_, i) => {
                const stepW = i < dates.length ? Math.max(histStep, 4) : Math.max(fcStep, 8);
                return (
                  <rect
                    key={`hz-${i}`}
                    x={toX(i) - stepW / 2}
                    y={0}
                    width={stepW}
                    height={H}
                    fill="transparent"
                    onMouseEnter={() => setHoverIdx(i)}
                    onMouseLeave={() => setHoverIdx(null)}
                    className="cursor-crosshair"
                  />
                );
              })}

              {dates.length > 1 && (
                <>
                  <text x={plotLeft} y={H - 6} fill="#9ca3af" fontSize="9" textAnchor="start" fontFamily="monospace">
                    {dates[0]}
                  </text>
                  {dates.length > 4 && (
                    <text x={toX(Math.floor(dates.length / 2))} y={H - 6} fill="#9ca3af" fontSize="9" textAnchor="middle" fontFamily="monospace">
                      {dates[Math.floor(dates.length / 2)]}
                    </text>
                  )}
                  <text x={forecastDates.length > 0 ? splitX - 6 : plotRight} y={H - 6} fill="#9ca3af" fontSize="9" textAnchor="end" fontFamily="monospace">
                    {dates[dates.length - 1]}
                  </text>
                  {forecastDates.length > 0 && (
                    <text x={plotRight} y={H - 6} fill="#7dd3fc" fontSize="9" textAnchor="end" fontFamily="monospace">
                      {forecastDates[forecastDates.length - 1]}
                    </text>
                  )}
                </>
              )}
            </svg>
          </div>

          {/* Warning Banner */}
          <div className="flex items-start gap-2 bg-amber-950/30 border border-amber-800/40 rounded-lg px-3 py-2 text-xs text-amber-200/90">
            <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
            <span>
              <strong>Warning:</strong> {comparison?.warning || 'Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.'}
            </span>
          </div>

          {/* Comparison Summary Table */}
          <div className="overflow-x-auto border border-gray-800/80 rounded-xl">
            <table className="w-full text-xs">
              <thead>
                <tr className="bg-gray-900/90 border-b border-gray-800 text-gray-400 uppercase tracking-wider">
                  <th className="text-left px-3 py-2.5">Company</th>
                  <th className="text-right px-3 py-2.5">Latest Close</th>
                  <th className="text-right px-3 py-2.5">Period Return</th>
                  <th className="text-right px-3 py-2.5">ML Forecast Target</th>
                  <th className="text-right px-3 py-2.5">Ann. Volatility</th>
                  <th className="text-center px-3 py-2.5">Stability & Horizon</th>
                  <th className="text-right px-3 py-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800/60">
                {seriesList.map((s, idx) => (
                  <tr key={s.ticker} className="hover:bg-emerald-900/10">
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ backgroundColor: LINE_COLORS[idx % LINE_COLORS.length] }} />
                        <div>
                          <span className="font-mono font-bold text-white">{s.ticker}</span>
                          <p className="text-[11px] text-gray-400">{s.company_name}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-white">
                      {s.currency_symbol}{s.latest_close.toFixed(2)}
                    </td>
                    <td className={`px-3 py-2.5 text-right font-mono font-semibold ${s.period_return_pct >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {s.period_return_pct >= 0 ? '+' : ''}{s.period_return_pct.toFixed(2)}%
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono">
                      {s.forecast_target_close != null ? (
                        <div>
                          <span className="text-sky-200 font-semibold">
                            {s.currency_symbol}{Number(s.forecast_target_close).toFixed(2)}
                          </span>
                          <span className={`block text-[10px] ${(s.forecast_change_pct || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                            {s.forecast_change_pct >= 0 ? '+' : ''}{Number(s.forecast_change_pct).toFixed(2)}%
                          </span>
                        </div>
                      ) : '—'}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-gray-300">
                      {s.annualized_vol_pct.toFixed(2)}%
                    </td>
                    <td className="px-3 py-2.5 text-center">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                          s.stability_status === 'Stable'
                            ? 'bg-emerald-900/40 text-emerald-300 border-emerald-700/50'
                            : 'bg-amber-900/40 text-amber-300 border-amber-700/50'
                        }`}
                      >
                        {s.stability_status} · {s.recommended_horizon}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      {onSelectTechnical && (
                        <button
                          type="button"
                          onClick={() => onSelectTechnical({ ticker: s.ticker, market: s.market })}
                          className="text-cyan-400 hover:text-cyan-300 font-medium inline-flex items-center gap-1"
                        >
                          <Activity className="w-3.5 h-3.5" />
                          Details
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

/* ─── Main Multi-Watchlist Tab ─── */
export default function WatchlistsTab({ onSelectForOHLCV, onAnalyzeTechnical, onAnalyzeNews, onAnalyzeRisk, onAnalyzeSupervisor, onOpenResearch }) {
  const [watchlists, setWatchlists] = useState([]);
  const [activeWatchlistId, setActiveWatchlistId] = useState(null);
  const [loadingLists, setLoadingLists] = useState(true);

  // Create / Rename watchlist state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newListName, setNewListName] = useState('');
  const [newListDesc, setNewListDesc] = useState('');
  const [creatingList, setCreatingList] = useState(false);

  const [editingListId, setEditingListId] = useState(null);
  const [editListName, setEditListName] = useState('');

  // Stock search state
  const [query, setQuery] = useState('');
  const [market, setMarket] = useState('NASDAQ');
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const debounceRef = useRef(null);

  // Comparison state
  const [comparePeriod, setComparePeriod] = useState('6mo');
  const [comparison, setComparison] = useState(null);
  const [loadingComparison, setLoadingComparison] = useState(false);

  const loadWatchlists = useCallback(async (preferredId = null) => {
    try {
      const res = await api.get('/watchlist/lists');
      const lists = res.data || [];
      setWatchlists(lists);
      setActiveWatchlistId((prev) => {
        if (preferredId && lists.some((w) => w.id === preferredId)) return preferredId;
        if (prev && lists.some((w) => w.id === prev)) return prev;
        return lists[0]?.id ?? null;
      });
    } catch {
      toast.error('Failed to load watchlists.');
    } finally {
      setLoadingLists(false);
    }
  }, []);

  useEffect(() => {
    loadWatchlists();
  }, [loadWatchlists]);

  const activeWatchlist = useMemo(
    () => watchlists.find((w) => w.id === activeWatchlistId) || null,
    [watchlists, activeWatchlistId]
  );

  const loadComparison = useCallback(async (wlId, p) => {
    if (!wlId) {
      setComparison(null);
      return;
    }
    setLoadingComparison(true);
    try {
      const res = await api.get(`/watchlist/lists/${wlId}/compare`, { params: { period: p } });
      setComparison(res.data);
    } catch {
      setComparison(null);
    } finally {
      setLoadingComparison(false);
    }
  }, []);

  useEffect(() => {
    if (activeWatchlist) {
      loadComparison(activeWatchlist.id, comparePeriod);
    } else {
      setComparison(null);
    }
  }, [activeWatchlist?.id, activeWatchlist?.stocks?.length, comparePeriod, loadComparison]);

  const handleCreateWatchlist = async (e) => {
    e.preventDefault();
    if (!newListName.trim()) {
      toast.error('Watchlist name is required.');
      return;
    }
    setCreatingList(true);
    try {
      const res = await api.post('/watchlist/lists', {
        name: newListName.trim(),
        description: newListDesc.trim() || null,
      });
      setWatchlists((prev) => [...prev, res.data]);
      setActiveWatchlistId(res.data.id);
      setNewListName('');
      setNewListDesc('');
      setShowCreateForm(false);
      toast.success(`Created watchlist "${res.data.name}"!`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create watchlist.');
    } finally {
      setCreatingList(false);
    }
  };

  const handleRenameWatchlist = async (wlId) => {
    if (!editListName.trim()) return;
    try {
      const res = await api.patch(`/watchlist/lists/${wlId}`, { name: editListName.trim() });
      setWatchlists((prev) => prev.map((w) => (w.id === wlId ? res.data : w)));
      setEditingListId(null);
      toast.success('Watchlist renamed.');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to rename watchlist.');
    }
  };

  const handleDeleteWatchlist = async (wl) => {
    if (watchlists.length <= 1) {
      toast.error('Keep at least one watchlist.');
      return;
    }
    try {
      await api.delete(`/watchlist/lists/${wl.id}`);
      const remaining = watchlists.filter((w) => w.id !== wl.id);
      setWatchlists(remaining);
      if (activeWatchlistId === wl.id) {
        setActiveWatchlistId(remaining[0]?.id ?? null);
      }
      toast.success(`Deleted "${wl.name}".`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to delete watchlist.');
    }
  };

  const handleSearch = useCallback((q, mkt) => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (!q.trim()) {
      setSearchResults([]);
      return;
    }
    debounceRef.current = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await api.get('/stocks/search', { params: { q, market: mkt } });
        setSearchResults(res.data);
      } catch {
        setSearchResults([]);
      } finally {
        setSearching(false);
      }
    }, 450);
  }, []);

  const addToActiveWatchlist = async (stock) => {
    if (!activeWatchlistId) {
      toast.error('Create or select a watchlist first.');
      return;
    }
    try {
      const res = await api.post('/watchlist', {
        ticker: stock.ticker,
        company_name: stock.company_name,
        market: stock.market,
        watchlist_id: activeWatchlistId,
      });
      setWatchlists((prev) =>
        prev.map((wl) =>
          wl.id === activeWatchlistId
            ? { ...wl, stocks: [res.data, ...(wl.stocks || [])] }
            : wl
        )
      );
      toast.success(`${stock.ticker} added to "${activeWatchlist?.name}"!`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to add company.');
    }
  };

  const removeFromWatchlist = async (stockId) => {
    try {
      await api.delete(`/watchlist/${stockId}`);
      setWatchlists((prev) =>
        prev.map((wl) => ({
          ...wl,
          stocks: (wl.stocks || []).filter((s) => s.id !== stockId),
        }))
      );
      toast.success('Removed from watchlist.');
    } catch {
      toast.error('Failed to remove company.');
    }
  };

  const stocks = activeWatchlist?.stocks || [];

  return (
    <div className="space-y-6">
      {/* Multi-Watchlist Header & Selector */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Star className="w-5 h-5 text-emerald-400" />
              Watchlists & Company Comparison
            </h2>
            <p className="text-xs text-gray-400 mt-0.5">
              Organize multiple watchlists with different companies and compare their performance as a line chart.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowCreateForm((v) => !v)}
            className="bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold px-3.5 py-2 rounded-lg flex items-center gap-1.5 transition-colors"
          >
            <FolderPlus className="w-4 h-4" />
            New Watchlist
          </button>
        </div>

        {/* Create Watchlist Inline Form */}
        {showCreateForm && (
          <form
            onSubmit={handleCreateWatchlist}
            className="bg-gray-900/80 border border-emerald-800/50 rounded-xl p-4 flex flex-wrap gap-3 items-end"
          >
            <div className="flex-1 min-w-[200px]">
              <label className="block text-xs text-gray-400 mb-1">Watchlist Name</label>
              <input
                value={newListName}
                onChange={(e) => setNewListName(e.target.value)}
                placeholder="e.g. Indian IT Leaders, US Big Tech..."
                className="w-full bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-2 text-sm text-white outline-none"
              />
            </div>
            <div className="flex-1 min-w-[220px]">
              <label className="block text-xs text-gray-400 mb-1">Description (Optional)</label>
              <input
                value={newListDesc}
                onChange={(e) => setNewListDesc(e.target.value)}
                placeholder="e.g. Large-cap tech compounders"
                className="w-full bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-2 text-sm text-white outline-none"
              />
            </div>
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={creatingList}
                className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-semibold px-4 py-2.5 rounded-lg flex items-center gap-1.5"
              >
                {creatingList ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
                Create
              </button>
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="bg-gray-800 hover:bg-gray-700 text-gray-300 text-xs px-3 py-2.5 rounded-lg"
              >
                Cancel
              </button>
            </div>
          </form>
        )}

        {/* Watchlist Switcher Pills */}
        {loadingLists ? (
          <div className="flex items-center gap-2 text-xs text-gray-400 py-2">
            <Loader2 className="w-4 h-4 animate-spin text-emerald-400" />
            Loading watchlists...
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            {watchlists.map((wl) => {
              const isActive = wl.id === activeWatchlistId;
              return (
                <div
                  key={wl.id}
                  className={`flex items-center gap-2 px-3.5 py-2 rounded-xl border text-xs transition-all cursor-pointer ${
                    isActive
                      ? 'bg-emerald-900/40 border-emerald-500/70 text-white shadow'
                      : 'bg-gray-900/60 border-gray-800 text-gray-400 hover:text-white hover:border-gray-700'
                  }`}
                  onClick={() => setActiveWatchlistId(wl.id)}
                >
                  {editingListId === wl.id ? (
                    <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                      <input
                        value={editListName}
                        onChange={(e) => setEditListName(e.target.value)}
                        className="bg-gray-800 border border-emerald-600 rounded px-2 py-0.5 text-xs text-white outline-none w-36"
                        autoFocus
                      />
                      <button
                        type="button"
                        onClick={() => handleRenameWatchlist(wl.id)}
                        className="text-emerald-400 hover:text-emerald-300"
                      >
                        <Check className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingListId(null)}
                        className="text-gray-400 hover:text-white"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ) : (
                    <>
                      <span className="font-semibold">{wl.name}</span>
                      <span className="px-1.5 py-0.5 rounded-full bg-gray-800 text-emerald-300 font-mono text-[10px]">
                        {wl.stocks?.length ?? 0}
                      </span>
                      {isActive && (
                        <div className="flex items-center gap-1 ml-1" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            title="Rename watchlist"
                            onClick={() => {
                              setEditingListId(wl.id);
                              setEditListName(wl.name);
                            }}
                            className="text-gray-400 hover:text-emerald-300 p-0.5"
                          >
                            <Edit3 className="w-3 h-3" />
                          </button>
                          {watchlists.length > 1 && (
                            <button
                              type="button"
                              title="Delete watchlist"
                              onClick={() => handleDeleteWatchlist(wl)}
                              className="text-gray-400 hover:text-red-400 p-0.5"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          )}
                        </div>
                      )}
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Add Companies to Active Watchlist */}
      <div className="bg-gray-900/50 border border-emerald-900/30 rounded-xl p-4 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <span className="text-xs font-semibold text-gray-300 uppercase tracking-wider">
            Add Companies to "{activeWatchlist?.name || 'Watchlist'}"
          </span>
        </div>
        <div className="flex gap-3 flex-wrap">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
            <input
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                handleSearch(e.target.value, market);
              }}
              placeholder="Search company name or ticker (e.g. AAPL, TCS, Reliance)..."
              className="w-full bg-gray-800/60 border border-gray-700 focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 rounded-lg pl-10 pr-4 py-2.5 text-white placeholder-gray-500 outline-none transition-all text-sm"
            />
          </div>
          <select
            value={market}
            onChange={(e) => {
              setMarket(e.target.value);
              handleSearch(query, e.target.value);
            }}
            className="bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-2.5 text-white outline-none text-sm"
          >
            {['NSE', 'BSE', 'NASDAQ', 'NYSE'].map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
        </div>

        {(searching || searchResults.length > 0) && (
          <div className="bg-gray-950/80 border border-emerald-900/40 rounded-xl overflow-hidden">
            {searching ? (
              <div className="flex items-center justify-center py-6">
                <Loader2 className="w-5 h-5 text-emerald-400 animate-spin" />
              </div>
            ) : (
              <div className="divide-y divide-emerald-900/20">
                {searchResults.map((s, i) => (
                  <div key={i} className="flex items-center justify-between p-3.5 hover:bg-emerald-900/10 transition-colors">
                    <div>
                      <p className="text-white text-sm font-medium">{s.company_name}</p>
                      <p className="text-xs text-gray-400 mt-0.5">
                        <span className="text-emerald-400 font-mono font-semibold">{s.ticker}</span>
                        {s.sector && <span> · {s.sector}</span>}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => addToActiveWatchlist(s)}
                      className="bg-emerald-600 hover:bg-emerald-500 text-white text-xs px-3 py-1.5 rounded-lg font-medium flex items-center gap-1 transition-colors"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Add to List
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Multi-Company Comparison Line Chart */}
      <WatchlistComparisonChart
        comparison={comparison}
        loading={loadingComparison}
        period={comparePeriod}
        onPeriodChange={setComparePeriod}
        onSelectTechnical={onAnalyzeTechnical}
      />

      {/* Saved Companies Table for Active Watchlist */}
      <div>
        <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider mb-3">
          Companies in {activeWatchlist?.name || 'Watchlist'} ({stocks.length})
        </h3>
        {stocks.length === 0 ? (
          <div className="text-center py-12 bg-gray-900/40 rounded-xl border border-emerald-900/30">
            <Star className="w-10 h-10 text-emerald-900 mx-auto mb-2.5" />
            <p className="text-gray-400 font-medium text-sm">This watchlist has no companies yet</p>
            <p className="text-gray-600 text-xs mt-1">Search above to add companies and compare them on the line chart.</p>
          </div>
        ) : (
          <div className="bg-gray-900/60 rounded-xl border border-emerald-900/30 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-emerald-900/30 bg-gray-900/80">
                    {['Ticker', 'Company', 'Market', 'Date Added', 'Actions'].map((h) => (
                      <th key={h} className="text-left px-4 py-3 text-gray-400 font-medium text-xs uppercase tracking-wider">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {stocks.map((s, i) => (
                    <tr
                      key={s.id}
                      className={`border-b border-emerald-900/20 hover:bg-emerald-900/10 transition-colors ${
                        i % 2 === 0 ? 'bg-transparent' : 'bg-gray-900/20'
                      }`}
                    >
                      <td className="px-4 py-3 text-emerald-400 font-mono font-semibold">{s.ticker}</td>
                      <td className="px-4 py-3 text-white">{s.company_name || s.ticker}</td>
                      <td className="px-4 py-3 text-gray-300">{s.market || '—'}</td>
                      <td className="px-4 py-3 text-gray-400">{new Date(s.added_at).toLocaleDateString()}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2.5 flex-wrap">
                          <button
                            type="button"
                            onClick={() => onSelectForOHLCV && onSelectForOHLCV(s)}
                            className="text-cyan-400 hover:text-cyan-300 flex items-center gap-1 text-xs font-medium transition-colors"
                          >
                            <TrendingUp className="w-3.5 h-3.5" />
                            OHLCV
                          </button>
                          <span className="text-gray-700">|</span>
                          <button
                            type="button"
                            onClick={() => onAnalyzeTechnical && onAnalyzeTechnical(s)}
                            className="text-emerald-400 hover:text-emerald-300 flex items-center gap-1 text-xs font-medium transition-colors"
                          >
                            <Activity className="w-3.5 h-3.5" />
                            Forecast
                          </button>
                          <span className="text-gray-700">|</span>
                          <button
                            type="button"
                            onClick={() => onAnalyzeNews && onAnalyzeNews(s)}
                            className="text-violet-400 hover:text-violet-300 flex items-center gap-1 text-xs font-medium transition-colors"
                          >
                            <Newspaper className="w-3.5 h-3.5" />
                            News
                          </button>
                          <span className="text-gray-700">|</span>
                          <button
                            type="button"
                            onClick={() => onAnalyzeRisk && onAnalyzeRisk(s)}
                            className="text-amber-400 hover:text-amber-300 flex items-center gap-1 text-xs font-medium transition-colors"
                          >
                            <ShieldAlert className="w-3.5 h-3.5" />
                            Risk
                          </button>
                          <span className="text-gray-700">|</span>
                          <button
                            type="button"
                            onClick={() => onAnalyzeSupervisor && onAnalyzeSupervisor(s)}
                            className="text-teal-400 hover:text-teal-300 flex items-center gap-1 text-xs font-medium transition-colors"
                          >
                            <GitBranch className="w-3.5 h-3.5" />
                            Supervisor
                          </button>
                          <span className="text-gray-700">|</span>
                          <button
                            type="button"
                            onClick={() => onOpenResearch && onOpenResearch(s)}
                            className="text-purple-400 hover:text-purple-300 flex items-center gap-1 text-xs font-medium transition-colors"
                          >
                            <BarChart2 className="w-3.5 h-3.5" />
                            Research
                          </button>
                          <span className="text-gray-700">|</span>
                          <button
                            type="button"
                            onClick={() => removeFromWatchlist(s.id)}
                            className="text-red-400 hover:text-red-300 flex items-center gap-1 text-xs font-medium transition-colors"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            Remove
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
