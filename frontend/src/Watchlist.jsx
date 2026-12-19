import React, { useState, useEffect, useMemo } from 'react';

const API_BASE = 'http://localhost:8001';
const LINE_COLORS = ['#2563eb', '#059669', '#d97706', '#dc2626', '#7c3aed', '#0891b2'];

export default function Watchlist() {
  const [items, setItems] = useState([]);
  const [watchlists, setWatchlists] = useState(['Core Holdings', 'High Growth']);
  const [activeList, setActiveList] = useState('Core Holdings');
  const [newListName, setNewListName] = useState('');

  const [ticker, setTicker] = useState('');
  const [market, setMarket] = useState('NSE');
  const [message, setMessage] = useState('');

  const [compareData, setCompareData] = useState(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState('');

  const token = localStorage.getItem('token');
  const authHeaders = token ? { Authorization: `Bearer ${token}` } : {};

  const fetchWatchlist = async () => {
    try {
      const response = await fetch(`${API_BASE}/watchlist`, {
        headers: authHeaders
      });
      if (response.ok) {
        const data = await response.json();
        const rows = Array.isArray(data) ? data : [];
        setItems(rows);

        const discoveredNames = rows
          .map((r) => (r.list_name || 'Default Watchlist').trim())
          .filter(Boolean);
        setWatchlists((prev) => {
          const merged = Array.from(new Set([...prev, ...discoveredNames]));
          return merged.length ? merged : ['Default Watchlist'];
        });
      }
    } catch (err) {
      console.error('Failed to fetch watchlist', err);
    }
  };

  useEffect(() => {
    fetchWatchlist();
  }, []);

  const currentListItems = useMemo(() => {
    return items.filter((item) => (item.list_name || 'Default Watchlist') === activeList);
  }, [items, activeList]);

  const runComparison = async (targetListName, targetItems) => {
    if (!targetItems || targetItems.length === 0) {
      setCompareData(null);
      setCompareError('');
      return;
    }
    setCompareLoading(true);
    setCompareError('');
    try {
      const res = await fetch(`${API_BASE}/watchlist/compare`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...authHeaders
        },
        body: JSON.stringify({
          list_name: targetListName,
          items: targetItems.map((t) => ({ ticker: t.ticker, market: t.market || 'NSE' }))
        })
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Comparison failed');
      }
      setCompareData(data);
    } catch (err) {
      setCompareError(err.message);
      setCompareData(null);
    } finally {
      setCompareLoading(false);
    }
  };

  useEffect(() => {
    runComparison(activeList, currentListItems);
  }, [activeList, currentListItems.length]);

  const handleCreateWatchlist = (e) => {
    e.preventDefault();
    const cleaned = newListName.trim();
    if (!cleaned) return;
    if (!watchlists.includes(cleaned)) {
      setWatchlists((prev) => [...prev, cleaned]);
    }
    setActiveList(cleaned);
    setNewListName('');
    setMessage(`Switched to watchlist "${cleaned}".`);
  };

  const handleAddTicker = async (e) => {
    e.preventDefault();
    setMessage('');
    const cleanTicker = ticker.trim().toUpperCase();
    if (!cleanTicker) return;

    try {
      const response = await fetch(`${API_BASE}/watchlist`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...authHeaders
        },
        body: JSON.stringify({
          ticker: cleanTicker,
          market: market.trim().toUpperCase() || 'NSE',
          list_name: activeList
        })
      });

      const data = await response.json();

      if (response.ok) {
        setMessage(`Added ${data.ticker} to "${activeList}".`);
        setTicker('');
        await fetchWatchlist();
      } else {
        setMessage(`Error: ${data.detail || 'Failed to add'}`);
      }
    } catch (err) {
      setMessage('Error: Could not connect to server');
    }
  };

  const handleDelete = async (id) => {
    try {
      const response = await fetch(`${API_BASE}/watchlist/${id}`, {
        method: 'DELETE',
        headers: authHeaders
      });
      if (response.ok) {
        await fetchWatchlist();
      }
    } catch (err) {
      console.error('Failed to delete item', err);
    }
  };

  const handleDeleteWatchlist = async () => {
    const targetName = activeList;
    if (!targetName) return;

    const confirmed = window.confirm(
      `Delete watchlist "${targetName}" and all tickers inside it?`
    );
    if (!confirmed) return;

    setMessage('');
    try {
      const response = await fetch(
        `${API_BASE}/watchlist/group/${encodeURIComponent(targetName)}`,
        {
          method: 'DELETE',
          headers: authHeaders
        }
      );

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || 'Failed to delete watchlist');
      }

      const remainingLists = watchlists.filter((w) => w !== targetName);
      const fallbackList = remainingLists.length ? remainingLists : ['Default Watchlist'];
      const nextActive = fallbackList[0];

      setWatchlists(fallbackList);
      setActiveList(nextActive);
      setCompareData(null);
      setCompareError('');
      setMessage(`Deleted watchlist "${targetName}".`);
      await fetchWatchlist();
    } catch (err) {
      setMessage(`Error: ${err.message || 'Could not delete watchlist'}`);
    }
  };

  // Build SVG coordinates for historical + stability-scaled forecast
  const chartLayout = useMemo(() => {
    if (!compareData || !compareData.series?.length) return null;

    const histCount = compareData.dates?.length || 0;
    const forecastCount = compareData.forecast_labels?.length || 0;
    const totalSteps = Math.max(histCount + forecastCount, 2);

    const allValues = [];
    compareData.series.forEach((s) => {
      (s.historical_growth || []).forEach((v) => {
        if (typeof v === 'number' && !Number.isNaN(v)) allValues.push(v);
      });
      (s.forecast_growth || []).forEach((v) => {
        if (typeof v === 'number' && !Number.isNaN(v)) allValues.push(v);
      });
    });

    if (!allValues.length) return null;

    const minVal = Math.min(...allValues, 0);
    const maxVal = Math.max(...allValues, 0);
    const pad = Math.max((maxVal - minVal) * 0.12, 2);
    const yMin = minVal - pad;
    const yMax = maxVal + pad;

    const width = 760;
    const height = 280;
    const leftPad = 48;
    const rightPad = 20;
    const topPad = 18;
    const bottomPad = 32;
    const plotW = width - leftPad - rightPad;
    const plotH = height - topPad - bottomPad;

    const xForIndex = (idx) =>
      leftPad + (idx / Math.max(totalSteps - 1, 1)) * plotW;
    const yForValue = (val) =>
      topPad + (1 - (val - yMin) / Math.max(yMax - yMin, 1e-6)) * plotH;

    const splitX = xForIndex(Math.max(histCount - 1, 0));

    const lines = compareData.series.map((s, sIdx) => {
      const color = LINE_COLORS[sIdx % LINE_COLORS.length];
      const histCoords = [];
      (s.historical_growth || []).forEach((val, idx) => {
        if (typeof val === 'number' && !Number.isNaN(val)) {
          histCoords.push({ x: xForIndex(idx), y: yForValue(val), val });
        }
      });

      const histPath = histCoords
        .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
        .join(' ');

      const lastHist = histCoords[histCoords.length - 1];
      const forecastCoords = [];
      if (lastHist && Array.isArray(s.forecast_growth)) {
        forecastCoords.push(lastHist);
        s.forecast_growth.forEach((val, fIdx) => {
          const stepIdx = histCount - 1 + (fIdx + 1);
          if (typeof val === 'number' && !Number.isNaN(val)) {
            forecastCoords.push({ x: xForIndex(stepIdx), y: yForValue(val), val });
          }
        });
      }

      const forecastPath = forecastCoords
        .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
        .join(' ');

      return {
        ...s,
        color,
        histPath,
        forecastPath,
        endPt: forecastCoords[forecastCoords.length - 1] || lastHist
      };
    });

    const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => {
      const val = yMin + t * (yMax - yMin);
      return { y: yForValue(val), label: `${val >= 0 ? '+' : ''}${val.toFixed(1)}%` };
    });

    return { width, height, splitX, yTicks, lines, histCount };
  }, [compareData]);

  return (
    <div style={{ maxWidth: '920px', margin: '20px auto', padding: '20px', background: '#fff', borderRadius: '10px', color: '#0f172a', border: '1px solid #e2e8f0' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '16px' }}>
        <div>
          <h3 style={{ margin: 0 }}>Multi-Watchlist & Comparative Growth</h3>
          <p style={{ margin: '4px 0 0', fontSize: '0.84rem', color: '#64748b' }}>
            Normalized % growth comparison with stability-based forecast window (1 week for higher volatility, 1 month for higher stability).
          </p>
        </div>
        <button
          type="button"
          onClick={() => runComparison(activeList, currentListItems)}
          disabled={compareLoading || currentListItems.length === 0}
          style={{ padding: '7px 14px', background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '6px', cursor: 'pointer', fontWeight: 600, fontSize: '0.82rem' }}
        >
          {compareLoading ? 'Updating...' : '↻ Refresh Graph'}
        </button>
      </div>

      {/* Watchlist Switcher + New Watchlist Creator */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center', marginBottom: '14px' }}>
        {watchlists.map((wName) => {
          const isActive = wName === activeList;
          return (
            <button
              key={wName}
              type="button"
              onClick={() => setActiveList(wName)}
              style={{
                padding: '6px 12px',
                borderRadius: '999px',
                border: isActive ? '1px solid #2563eb' : '1px solid #cbd5e1',
                background: isActive ? '#eff6ff' : '#fff',
                color: isActive ? '#1d4ed8' : '#334155',
                fontWeight: isActive ? 700 : 500,
                fontSize: '0.82rem',
                cursor: 'pointer'
              }}
            >
              {wName}
            </button>
          );
        })}

        <form onSubmit={handleCreateWatchlist} style={{ display: 'flex', gap: '6px', marginLeft: 'auto' }}>
          <input
            type="text"
            placeholder="New watchlist name..."
            value={newListName}
            onChange={(e) => setNewListName(e.target.value)}
            style={{ padding: '6px 10px', border: '1px solid #cbd5e1', borderRadius: '6px', fontSize: '0.82rem' }}
          />
          <button
            type="submit"
            style={{ padding: '6px 12px', background: '#0f172a', color: '#fff', border: 'none', borderRadius: '6px', fontSize: '0.82rem', fontWeight: 600, cursor: 'pointer' }}
          >
            + List
          </button>
        </form>
        <button
          type="button"
          onClick={handleDeleteWatchlist}
          style={{
            padding: '6px 12px',
            background: '#fef2f2',
            color: '#b91c1c',
            border: '1px solid #fecaca',
            borderRadius: '6px',
            fontSize: '0.82rem',
            fontWeight: 600,
            cursor: 'pointer'
          }}
          title={`Delete "${activeList}"`}
        >
          Delete List
        </button>
      </div>

      {/* Add Ticker to Active Watchlist */}
      <form onSubmit={handleAddTicker} style={{ display: 'flex', gap: '10px', marginBottom: '16px' }}>
        <input
          type="text"
          placeholder={`Ticker to add to ${activeList} (e.g. TCS, INFY, AAPL)`}
          value={ticker}
          onChange={(e) => setTicker(e.target.value)}
          required
          style={{ padding: '8px 10px', flex: 1, border: '1px solid #cbd5e1', borderRadius: '6px' }}
        />
        <input
          type="text"
          placeholder="Market"
          value={market}
          onChange={(e) => setMarket(e.target.value)}
          required
          style={{ padding: '8px 10px', width: '110px', border: '1px solid #cbd5e1', borderRadius: '6px' }}
        />
        <button
          type="submit"
          style={{ padding: '8px 16px', background: '#2563eb', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer', fontWeight: 600 }}
        >
          Add Ticker
        </button>
      </form>

      {message && (
        <p style={{ fontWeight: 600, fontSize: '0.85rem', color: message.includes('Error') ? '#dc2626' : '#059669', marginTop: 0 }}>
          {message}
        </p>
      )}

      {/* Tickers in Active Watchlist */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginBottom: '18px' }}>
        {currentListItems.length === 0 ? (
          <span style={{ fontSize: '0.85rem', color: '#64748b' }}>No tickers in "{activeList}" yet.</span>
        ) : (
          currentListItems.map((item) => (
            <span
              key={item.id}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', padding: '5px 10px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '6px', fontSize: '0.84rem' }}
            >
              <strong>{item.ticker}</strong>
              <span style={{ color: '#64748b', fontSize: '0.76rem' }}>{item.market}</span>
              <button
                type="button"
                onClick={() => handleDelete(item.id)}
                style={{ background: 'transparent', color: '#dc2626', border: 'none', cursor: 'pointer', fontWeight: 700, padding: 0 }}
                title="Remove ticker"
              >
                ×
              </button>
            </span>
          ))
        )}
      </div>

      {/* Comparative Growth + Stability Forecast Chart */}
      {compareError && (
        <div style={{ padding: '10px', background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', borderRadius: '8px', fontSize: '0.85rem', marginBottom: '14px' }}>
          {compareError}
        </div>
      )}

      {chartLayout && (
        <div style={{ border: '1px solid #e2e8f0', borderRadius: '10px', padding: '14px', background: '#f8fafc' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '8px' }}>
            <strong style={{ fontSize: '0.9rem' }}>
              Comparative Growth (%) & Stability Forecast — {compareData.list_name}
            </strong>
            <span style={{ fontSize: '0.76rem', color: '#475569' }}>
              Solid = Historical | Dashed = Stability Forecast (1W if volatile, 1M if stable)
            </span>
          </div>

          <svg viewBox={`0 0 ${chartLayout.width} ${chartLayout.height}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
            {chartLayout.yTicks.map((tick, idx) => (
              <g key={idx}>
                <line x1={48} x2={chartLayout.width - 20} y1={tick.y} y2={tick.y} stroke="#e2e8f0" strokeDasharray="3 3" />
                <text x={42} y={tick.y + 4} textAnchor="end" fontSize="10" fill="#64748b">
                  {tick.label}
                </text>
              </g>
            ))}

            {/* Forecast boundary divider */}
            <line
              x1={chartLayout.splitX}
              x2={chartLayout.splitX}
              y1={16}
              y2={chartLayout.height - 30}
              stroke="#94a3b8"
              strokeDasharray="4 4"
            />
            <text x={chartLayout.splitX + 5} y={26} fontSize="10" fill="#475569" fontWeight="700">
              Forecast →
            </text>

            {chartLayout.lines.map((ln) => (
              <g key={ln.ticker}>
                {ln.histPath && (
                  <path d={ln.histPath} fill="none" stroke={ln.color} strokeWidth="2.2" />
                )}
                {ln.forecastPath && (
                  <path
                    d={ln.forecastPath}
                    fill="none"
                    stroke={ln.color}
                    strokeWidth="2.2"
                    strokeDasharray="5 4"
                  />
                )}
                {ln.endPt && (
                  <circle cx={ln.endPt.x} cy={ln.endPt.y} r="3.5" fill={ln.color} />
                )}
              </g>
            ))}
          </svg>

          {/* Per-Ticker Stability & Horizon Summary */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '10px', marginTop: '12px' }}>
            {compareData.series.map((s, idx) => {
              const color = LINE_COLORS[idx % LINE_COLORS.length];
              return (
                <div key={s.ticker} style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '10px', fontSize: '0.82rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                    <span style={{ fontWeight: 800, color }}>● {s.ticker}</span>
                    <span style={{ fontSize: '0.72rem', fontWeight: 700, padding: '2px 7px', borderRadius: '999px', background: '#f1f5f9', color: '#334155' }}>
                      {s.horizon_label}
                    </span>
                  </div>
                  <div>Volatility: <strong>{s.annualized_volatility_pct}%</strong> ({s.stability})</div>
                  <div>
                    Current: <strong>{s.current_growth_pct >= 0 ? '+' : ''}{s.current_growth_pct}%</strong> → Projected: <strong>{s.projected_end_growth_pct >= 0 ? '+' : ''}{s.projected_end_growth_pct}%</strong>
                  </div>
                </div>
              );
            })}
          </div>

          {compareData.disclaimer && (
            <p style={{ margin: '10px 0 0', fontSize: '0.76rem', color: '#64748b' }}>
              {compareData.disclaimer}
            </p>
          )}
        </div>
      )}
    </div>
  );
}