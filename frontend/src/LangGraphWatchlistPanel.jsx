import { useState, useEffect, useCallback } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';

const API_BASE = 'http://127.0.0.1:8000';

const inputBaseStyle = {
  backgroundColor: '#ffffff',
  color: '#0f172a',
  border: '1px solid #cbd5e1',
  borderRadius: '6px',
  fontSize: '13px',
  outline: 'none',
};

const formatPrice = (val, currency = 'INR') => {
  if (val === null || val === undefined) return 'N/A';
  const sign = currency === 'INR' ? '₹' : '$';
  return `${sign}${Number(val).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

const getTagStyle = (tag = '') => {
  const lower = tag.toLowerCase();
  if (lower.includes('growth') || lower.includes('bullish') || lower.includes('accumulate')) {
    return { bg: '#dcfce7', text: '#166534', border: '#86efac' };
  }
  if (lower.includes('downside') || lower.includes('risk')) {
    return { bg: '#fee2e2', text: '#991b1b', border: '#fca5a5' };
  }
  return { bg: '#fef3c7', text: '#92400e', border: '#fcd34d' };
};

const getNewsBadgeStyle = (signal = '') => {
  const lower = signal.toLowerCase();
  if (lower.includes('positive')) {
    return { backgroundColor: '#dcfce7', color: '#166534', border: '1px solid #86efac' };
  }
  if (lower.includes('negative')) {
    return { backgroundColor: '#fee2e2', color: '#991b1b', border: '1px solid #fca5a5' };
  }
  return { backgroundColor: '#f1f5f9', color: '#334155', border: '1px solid #cbd5e1' };
};

const getRiskBadgeStyle = (level = '') => {
  const lower = level.toLowerCase();
  if (lower === 'high') {
    return { backgroundColor: '#fee2e2', color: '#991b1b', border: '1px solid #fca5a5' };
  }
  if (lower === 'moderate') {
    return { backgroundColor: '#fef3c7', color: '#92400e', border: '1px solid #fcd34d' };
  }
  return { backgroundColor: '#dcfce7', color: '#166534', border: '1px solid #86efac' };
};

const getAlertPalette = (alertType) => {
  if (alertType === 'BULLISH_GROWTH') {
    return { bg: '#f0fdf4', border: '#86efac', text: '#166534', badge: '#dcfce7', label: 'GROWTH ALERT' };
  }
  if (alertType === 'DOWNSIDE_RISK') {
    return { bg: '#fef2f2', border: '#fca5a5', text: '#991b1b', badge: '#fee2e2', label: 'RISK ALERT' };
  }
  return { bg: '#fffbeb', border: '#fcd34d', text: '#92400e', badge: '#fef3c7', label: 'WATCH' };
};

export default function LangGraphWatchlistPanel({ defaultMarket = 'NSE' }) {
  // Multi-watchlist state
  const [watchlists, setWatchlists] = useState([]);
  const [selectedGroupId, setSelectedGroupId] = useState(null);
  const [newListName, setNewListName] = useState('');
  const [newListCategory, setNewListCategory] = useState('');

  // Add company to selected watchlist
  const [companySymbol, setCompanySymbol] = useState('');
  const [companyLabel, setCompanyLabel] = useState('');
  const [companyMarket, setCompanyMarket] = useState(defaultMarket || 'NSE');

  // LangGraph run controls
  const [horizon, setHorizon] = useState('1w');
  const [threshold, setThreshold] = useState(2.0);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [runningGraph, setRunningGraph] = useState(false);

  // Quick single-stock forecast
  const [quickSymbol, setQuickSymbol] = useState('RELIANCE');
  const [quickMarket, setQuickMarket] = useState('NSE');
  const [quickHorizon, setQuickHorizon] = useState('1w');
  const [quickForecast, setQuickForecast] = useState(null);
  const [runningQuick, setRunningQuick] = useState(false);

  // Growth Alerts state
  const [alerts, setAlerts] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);

  // UI feedback
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const authHeaders = () => {
    const token = localStorage.getItem('token');
    return {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
  };

  const fetchWatchlists = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/watchlists`, { headers: authHeaders() });
      if (!res.ok) return;
      const json = await res.json();
      const lists = json.watchlists || [];
      setWatchlists(lists);
      setSelectedGroupId((prev) => {
        if (prev && lists.some((w) => w.id === prev)) return prev;
        return lists.length > 0 ? lists[0].id : null;
      });
    } catch {
      console.error('Failed to load watchlists');
    }
  }, []);

  const fetchAlerts = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/alerts`, { headers: authHeaders() });
      if (!res.ok) return;
      const json = await res.json();
      setAlerts(json.alerts || []);
      setUnreadCount(json.unread_count || 0);
    } catch {
      console.error('Failed to load alerts');
    }
  }, []);

  useEffect(() => {
    fetchWatchlists();
    fetchAlerts();
  }, [fetchWatchlists, fetchAlerts]);

  const activeWatchlist = watchlists.find((w) => w.id === selectedGroupId) || null;

  const handleCreateWatchlist = async (e) => {
    e.preventDefault();
    if (!newListName.trim()) return;
    setErrorMsg('');
    setStatusMsg('');

    try {
      const res = await fetch(`${API_BASE}/watchlists`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify({
          name: newListName.trim(),
          category: newListCategory.trim() || null,
        }),
      });
      const json = await res.json();
      if (!res.ok) {
        setErrorMsg(json.detail || 'Could not create watchlist');
        return;
      }
      setNewListName('');
      setNewListCategory('');
      setStatusMsg(json.message);
      await fetchWatchlists();
      if (json.watchlist?.id) {
        setSelectedGroupId(json.watchlist.id);
        setAnalysisResult(null);
      }
    } catch {
      setErrorMsg('Could not connect to backend server.');
    }
  };

  const handleDeleteWatchlist = async (groupId) => {
    setErrorMsg('');
    setStatusMsg('');
    try {
      const res = await fetch(`${API_BASE}/watchlists/${groupId}`, {
        method: 'DELETE',
        headers: authHeaders(),
      });
      const json = await res.json();
      if (!res.ok) {
        setErrorMsg(json.detail || 'Could not delete watchlist');
        return;
      }
      setStatusMsg(json.message);
      if (selectedGroupId === groupId) {
        setAnalysisResult(null);
      }
      await fetchWatchlists();
    } catch {
      setErrorMsg('Could not connect to backend server.');
    }
  };

  const handleAddCompany = async (e) => {
    e.preventDefault();
    if (!selectedGroupId || !companySymbol.trim()) return;
    setErrorMsg('');
    setStatusMsg('');

    try {
      const res = await fetch(`${API_BASE}/watchlists/${selectedGroupId}/companies`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify({
          stock_symbol: companySymbol.trim().toUpperCase(),
          market: companyMarket,
          company_label: companyLabel.trim() || null,
        }),
      });
      const json = await res.json();
      if (!res.ok) {
        setErrorMsg(json.detail || 'Could not add company');
        return;
      }
      setCompanySymbol('');
      setCompanyLabel('');
      setStatusMsg(json.message);
      await fetchWatchlists();
    } catch {
      setErrorMsg('Could not connect to backend server.');
    }
  };

  const handleRemoveCompany = async (groupId, companyId) => {
    setErrorMsg('');
    try {
      const res = await fetch(`${API_BASE}/watchlists/${groupId}/companies/${companyId}`, {
        method: 'DELETE',
        headers: authHeaders(),
      });
      if (res.ok) {
        await fetchWatchlists();
      }
    } catch {
      setErrorMsg('Could not connect to backend server.');
    }
  };

  const handleRunLangGraph = async () => {
    if (!selectedGroupId) return;
    setRunningGraph(true);
    setErrorMsg('');
    setStatusMsg('');
    setAnalysisResult(null);

    try {
      const res = await fetch(
        `${API_BASE}/agents/langgraph/watchlist/${selectedGroupId}?horizon=${encodeURIComponent(horizon)}&threshold=${encodeURIComponent(threshold)}`,
        {
          method: 'POST',
          headers: authHeaders(),
        }
      );
      const json = await res.json();
      if (!res.ok) {
        setErrorMsg(json.detail || 'LangGraph analysis failed');
      } else {
        setAnalysisResult(json);
        setStatusMsg(
          `LangGraph analyzed ${json.analyzed_count} company(s) for ${horizon === '1w' ? '1 Week' : '1 Month'} and generated ${json.alerts_triggered} alert(s).`
        );
        await fetchAlerts();
      }
    } catch {
      setErrorMsg('Could not connect to backend server.');
    } finally {
      setRunningGraph(false);
    }
  };

  const handleQuickForecast = async (e) => {
    e.preventDefault();
    if (!quickSymbol.trim()) return;
    setRunningQuick(true);
    setErrorMsg('');
    setQuickForecast(null);

    try {
      const res = await fetch(
        `${API_BASE}/agents/forecast/${encodeURIComponent(quickSymbol.trim())}?market=${encodeURIComponent(quickMarket)}&horizon=${encodeURIComponent(quickHorizon)}`,
        { headers: authHeaders() }
      );
      const json = await res.json();
      if (!res.ok) {
        setErrorMsg(json.detail || 'Price forecast failed');
      } else {
        setQuickForecast(json);
      }
    } catch {
      setErrorMsg('Could not connect to backend server.');
    } finally {
      setRunningQuick(false);
    }
  };

  const handleMarkAlertRead = async (alertId) => {
    try {
      const res = await fetch(`${API_BASE}/alerts/${alertId}/read`, {
        method: 'PATCH',
        headers: authHeaders(),
      });
      if (res.ok) await fetchAlerts();
    } catch {
      console.error('Failed to mark alert read');
    }
  };

  const handleMarkAllRead = async () => {
    try {
      const res = await fetch(`${API_BASE}/alerts/read-all`, {
        method: 'PATCH',
        headers: authHeaders(),
      });
      if (res.ok) await fetchAlerts();
    } catch {
      console.error('Failed to mark all alerts read');
    }
  };

  const handleDeleteAlert = async (alertId) => {
    try {
      const res = await fetch(`${API_BASE}/alerts/${alertId}`, {
        method: 'DELETE',
        headers: authHeaders(),
      });
      if (res.ok) await fetchAlerts();
    } catch {
      console.error('Failed to delete alert');
    }
  };

  const renderForecastChart = (series, latestDate, currency, growthPct) => {
    const futureStroke = growthPct >= 0 ? '#16a34a' : '#dc2626';
    return (
      <div style={{ width: '100%', height: '250px' }}>
        <ResponsiveContainer>
          <LineChart data={series} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="date" minTickGap={28} fontSize={11} />
            <YAxis domain={['auto', 'auto']} fontSize={11} />
            <Tooltip
              formatter={(value, name) => [
                value !== null && value !== undefined ? formatPrice(value, currency) : 'N/A',
                name,
              ]}
            />
            <Legend />
            {latestDate && (
              <ReferenceLine
                x={latestDate}
                stroke="#64748b"
                strokeDasharray="4 4"
                label={{ value: 'Forecast Start', position: 'top', fontSize: 10, fill: '#475569' }}
              />
            )}
            <Line
              type="monotone"
              dataKey="historical_close"
              name="Historical Price"
              stroke="#2563eb"
              strokeWidth={2}
              dot={false}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="predicted_close"
              name="Future Predicted Price"
              stroke={futureStroke}
              strokeWidth={2.5}
              strokeDasharray="6 4"
              dot={{ r: 2 }}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="upper_bound"
              name="Upper Band"
              stroke="#94a3b8"
              strokeWidth={1}
              strokeDasharray="2 3"
              dot={false}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="lower_bound"
              name="Lower Band"
              stroke="#94a3b8"
              strokeWidth={1}
              strokeDasharray="2 3"
              dot={false}
              connectNulls={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    );
  };

  return (
    <div style={{
      colorScheme: 'light',
      marginTop: '28px',
      padding: '24px',
      backgroundColor: '#ffffff',
      borderRadius: '12px',
      border: '1px solid #e2e8f0',
      boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
      display: 'flex',
      flexDirection: 'column',
      gap: '24px',
      textAlign: 'left',
    }}>
      {/* Panel Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '20px', color: '#0f172a' }}>
            LangGraph Watchlists, Future Price Forecast & Growth Alerts
          </h2>
          <p style={{ margin: '4px 0 0', fontSize: '13px', color: '#64748b' }}>
            Create multiple company watchlists, run LangGraph per-company labelling, compare historical vs. 1-Week / 1-Month predicted prices, and track growth alerts
          </p>
        </div>
        <div style={{
          padding: '6px 12px',
          borderRadius: '999px',
          backgroundColor: unreadCount > 0 ? '#fef2f2' : '#f1f5f9',
          border: `1px solid ${unreadCount > 0 ? '#fca5a5' : '#cbd5e1'}`,
          color: unreadCount > 0 ? '#b91c1c' : '#475569',
          fontSize: '12px',
          fontWeight: '700',
        }}>
          Unread Growth Alerts: {unreadCount}
        </div>
      </div>

      {errorMsg && (
        <div style={{ padding: '10px 14px', borderRadius: '8px', backgroundColor: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: '13px' }}>
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div style={{ padding: '10px 14px', borderRadius: '8px', backgroundColor: '#f0fdf4', border: '1px solid #bbf7d0', color: '#166534', fontSize: '13px' }}>
          {statusMsg}
        </div>
      )}

      {/* SECTION 1: Create & Switch Multiple Watchlists */}
      <div style={{ padding: '16px', borderRadius: '10px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
        <h3 style={{ margin: '0 0 12px', fontSize: '15px', color: '#1e293b' }}>
          1. Multi-Company Watchlists
        </h3>

        <form onSubmit={handleCreateWatchlist} style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '14px' }}>
          <input
            type="text"
            value={newListName}
            onChange={(e) => setNewListName(e.target.value)}
            placeholder="New watchlist name (e.g. IT Sector, US Tech)"
            style={{ ...inputBaseStyle, flex: '1 1 220px', padding: '8px 12px' }}
          />
          <input
            type="text"
            value={newListCategory}
            onChange={(e) => setNewListCategory(e.target.value)}
            placeholder="Category (optional, e.g. Growth, Banking)"
            style={{ ...inputBaseStyle, flex: '1 1 180px', padding: '8px 12px' }}
          />
          <button
            type="submit"
            style={{ padding: '8px 16px', borderRadius: '6px', border: 'none', backgroundColor: '#0f172a', color: '#ffffff', fontWeight: '600', fontSize: '13px', cursor: 'pointer' }}
          >
            + Create Watchlist
          </button>
        </form>

        {/* Watchlist Tabs */}
        {watchlists.length === 0 ? (
          <div style={{ fontSize: '13px', color: '#64748b', fontStyle: 'italic' }}>
            No custom watchlists yet. Create one above to group companies by sector or strategy.
          </div>
        ) : (
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '14px' }}>
            {watchlists.map((wl) => {
              const isActive = wl.id === selectedGroupId;
              return (
                <div
                  key={wl.id}
                  onClick={() => {
                    setSelectedGroupId(wl.id);
                    setAnalysisResult(null);
                  }}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '8px',
                    padding: '7px 12px',
                    borderRadius: '8px',
                    cursor: 'pointer',
                    backgroundColor: isActive ? '#2563eb' : '#ffffff',
                    color: isActive ? '#ffffff' : '#1e293b',
                    border: `1px solid ${isActive ? '#2563eb' : '#cbd5e1'}`,
                    fontSize: '13px',
                    fontWeight: '600',
                  }}
                >
                  <span>
                    {wl.name} {wl.category ? `(${wl.category})` : ''} • {wl.companies.length}
                  </span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDeleteWatchlist(wl.id);
                    }}
                    title="Delete watchlist"
                    style={{
                      background: 'none',
                      border: 'none',
                      color: isActive ? '#fecaca' : '#ef4444',
                      cursor: 'pointer',
                      fontWeight: '700',
                      fontSize: '13px',
                      padding: '0 2px',
                    }}
                  >
                    ×
                  </button>
                </div>
              );
            })}
          </div>
        )}

        {/* Active Watchlist Companies + LangGraph Trigger */}
        {activeWatchlist && (
          <div style={{ paddingTop: '12px', borderTop: '1px solid #e2e8f0' }}>
            <form onSubmit={handleAddCompany} style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '12px' }}>
              <input
                type="text"
                value={companySymbol}
                onChange={(e) => setCompanySymbol(e.target.value.toUpperCase())}
                placeholder="Ticker (e.g. RELIANCE, TCS, AAPL)"
                style={{ ...inputBaseStyle, width: '185px', padding: '8px 10px' }}
              />
              <input
                type="text"
                value={companyLabel}
                onChange={(e) => setCompanyLabel(e.target.value)}
                placeholder="Company label (optional)"
                style={{ ...inputBaseStyle, flex: '1 1 180px', padding: '8px 10px' }}
              />
              <select
                value={companyMarket}
                onChange={(e) => setCompanyMarket(e.target.value)}
                style={{ ...inputBaseStyle, padding: '8px 10px', cursor: 'pointer' }}
              >
                <option value="NSE">NSE</option>
                <option value="BSE">BSE</option>
                <option value="NASDAQ">NASDAQ</option>
                <option value="NYSE">NYSE</option>
              </select>
              <button
                type="submit"
                style={{ padding: '8px 14px', borderRadius: '6px', border: 'none', backgroundColor: '#10b981', color: '#ffffff', fontWeight: '600', fontSize: '13px', cursor: 'pointer' }}
              >
                + Add Company
              </button>
            </form>

            {/* Company Chips */}
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '14px' }}>
              {activeWatchlist.companies.length === 0 ? (
                <span style={{ fontSize: '12px', color: '#64748b' }}>
                  Add companies to "{activeWatchlist.name}" before running LangGraph analysis.
                </span>
              ) : (
                activeWatchlist.companies.map((c) => (
                  <div
                    key={c.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '6px',
                      padding: '5px 10px',
                      borderRadius: '999px',
                      backgroundColor: '#ffffff',
                      border: '1px solid #cbd5e1',
                      fontSize: '12px',
                      color: '#0f172a',
                    }}
                  >
                    <strong>{c.stock_symbol}</strong>
                    <span style={{ color: '#64748b' }}>({c.market})</span>
                    {c.company_label && c.company_label !== c.stock_symbol && (
                      <span style={{ color: '#2563eb' }}>• {c.company_label}</span>
                    )}
                    <button
                      type="button"
                      onClick={() => handleRemoveCompany(activeWatchlist.id, c.id)}
                      style={{ background: 'none', border: 'none', color: '#ef4444', cursor: 'pointer', fontWeight: '700', padding: '0 2px' }}
                    >
                      ×
                    </button>
                  </div>
                ))
              )}
            </div>

            {/* LangGraph Controls */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap', padding: '12px', borderRadius: '8px', backgroundColor: '#eef2ff', border: '1px solid #c7d2fe' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', color: '#1e1b4b', fontWeight: '600' }}>
                <span>Prediction Horizon:</span>
                <button
                  type="button"
                  onClick={() => setHorizon('1w')}
                  style={{
                    padding: '6px 12px',
                    borderRadius: '6px',
                    border: '1px solid #4f46e5',
                    backgroundColor: horizon === '1w' ? '#4f46e5' : '#ffffff',
                    color: horizon === '1w' ? '#ffffff' : '#1e1b4b',
                    fontWeight: '600',
                    fontSize: '12px',
                    cursor: 'pointer',
                  }}
                >
                  1 Week
                </button>
                <button
                  type="button"
                  onClick={() => setHorizon('1m')}
                  style={{
                    padding: '6px 12px',
                    borderRadius: '6px',
                    border: '1px solid #4f46e5',
                    backgroundColor: horizon === '1m' ? '#4f46e5' : '#ffffff',
                    color: horizon === '1m' ? '#ffffff' : '#1e1b4b',
                    fontWeight: '600',
                    fontSize: '12px',
                    cursor: 'pointer',
                  }}
                >
                  1 Month
                </button>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '13px', color: '#1e1b4b', fontWeight: '600' }}>
                <span>Alert Threshold (±%):</span>
                <input
                  type="number"
                  step="0.5"
                  min="0.5"
                  max="20"
                  value={threshold}
                  onChange={(e) => setThreshold(Number(e.target.value))}
                  style={{ ...inputBaseStyle, width: '68px', padding: '6px 8px', borderColor: '#a5b4fc' }}
                />
              </div>

              <button
                type="button"
                onClick={handleRunLangGraph}
                disabled={runningGraph || activeWatchlist.companies.length === 0}
                style={{
                  marginLeft: 'auto',
                  padding: '8px 18px',
                  borderRadius: '6px',
                  border: 'none',
                  backgroundColor: runningGraph || activeWatchlist.companies.length === 0 ? '#94a3b8' : '#4f46e5',
                  color: '#ffffff',
                  fontWeight: '700',
                  fontSize: '13px',
                  cursor: runningGraph || activeWatchlist.companies.length === 0 ? 'not-allowed' : 'pointer',
                }}
              >
                {runningGraph ? 'Running LangGraph Pipeline...' : `Run LangGraph on "${activeWatchlist.name}"`}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* SECTION 2: LangGraph Per-Company Labelled Results + Historical & Future Graphs */}
      {analysisResult && analysisResult.companies?.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
          <h3 style={{ margin: 0, fontSize: '16px', color: '#0f172a' }}>
            LangGraph Company-Labelled Analysis — {analysisResult.watchlist_name} ({analysisResult.horizon === '1w' ? '1 Week' : '1 Month'} Forecast)
          </h3>

          {analysisResult.companies.map((comp) => {
            const tagPal = getTagStyle(comp.company_tag);
            const fSummary = comp.forecast.forecast_summary;
            const fMeta = comp.forecast.metadata;
            const growthPositive = fSummary.expected_growth_pct >= 0;

            return (
              <div
                key={`${comp.symbol}-${comp.market}`}
                style={{
                  padding: '18px',
                  borderRadius: '10px',
                  border: '1px solid #cbd5e1',
                  backgroundColor: '#ffffff',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '14px',
                }}
              >
                {/* Company Header & LangGraph Label */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '10px' }}>
                  <div>
                    <div style={{ fontSize: '16px', fontWeight: '700', color: '#0f172a' }}>
                      {comp.company_label} <span style={{ color: '#64748b', fontWeight: '500' }}>({comp.resolved_symbol})</span>
                    </div>
                    <div style={{ fontSize: '12px', color: '#64748b', marginTop: '2px' }}>
                      Watchlist: <strong>{comp.watchlist_name}</strong> • Sector: {comp.sector} • Risk: <strong>{comp.risk_level}</strong>
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                    <span style={{
                      padding: '4px 10px',
                      borderRadius: '999px',
                      fontSize: '12px',
                      fontWeight: '700',
                      backgroundColor: tagPal.bg,
                      color: tagPal.text,
                      border: `1px solid ${tagPal.border}`,
                    }}>
                      {comp.company_tag}
                    </span>
                    <span style={{ padding: '4px 10px', borderRadius: '999px', fontSize: '12px', backgroundColor: '#f1f5f9', color: '#334155', fontWeight: '600' }}>
                      Fundamental: {comp.fundamental_signal}
                    </span>
                    <span style={{ padding: '4px 10px', borderRadius: '999px', fontSize: '12px', backgroundColor: '#f1f5f9', color: '#334155', fontWeight: '600' }}>
                      Technical: {comp.technical_signal}
                    </span>
                    {comp.news_sentiment_signal && (
                      <span
                        style={{
                          ...getNewsBadgeStyle(comp.news_sentiment_signal),
                          padding: '4px 10px',
                          borderRadius: '999px',
                          fontSize: '12px',
                          fontWeight: '600',
                        }}
                      >
                        News: {comp.news_sentiment_signal}
                        {comp.news_sentiment_data?.sentiment_score !== undefined && (
                          <span>
                            {' '}({comp.news_sentiment_data.sentiment_score > 0 ? '+' : ''}
                            {comp.news_sentiment_data.sentiment_score})
                          </span>
                        )}
                      </span>
                    )}
                    {comp.news_sentiment_data?.has_conflict && (
                      <span
                        title={comp.news_sentiment_data.conflict_note}
                        style={{
                          padding: '4px 10px',
                          borderRadius: '999px',
                          fontSize: '12px',
                          fontWeight: '600',
                          backgroundColor: '#fef3c7',
                          color: '#92400e',
                          border: '1px solid #fcd34d',
                        }}
                      >
                        Conflicting News
                      </span>
                    )}
                    {comp.risk_analysis?.risk_score !== undefined && (
                      <span
                        style={{
                          ...getRiskBadgeStyle(comp.risk_analysis.overall_risk_level || comp.risk_level),
                          padding: '4px 10px',
                          borderRadius: '999px',
                          fontSize: '12px',
                          fontWeight: '600',
                        }}
                      >
                        Risk: {comp.risk_analysis.overall_risk_level || comp.risk_level} ({comp.risk_analysis.risk_score}/100)
                      </span>
                    )}
                    {comp.risk_analysis?.volatility_and_drawdown?.max_drawdown_pct !== null &&
                      comp.risk_analysis?.volatility_and_drawdown?.max_drawdown_pct !== undefined && (
                        <span
                          style={{
                            padding: '4px 10px',
                            borderRadius: '999px',
                            fontSize: '12px',
                            fontWeight: '600',
                            backgroundColor: '#fef2f2',
                            color: '#b91c1c',
                            border: '1px solid #fecaca',
                          }}
                        >
                          Max DD: {comp.risk_analysis.volatility_and_drawdown.max_drawdown_pct}%
                        </span>
                      )}
                  </div>
                </div>

                {/* Summary Text */}
                <p style={{ margin: 0, fontSize: '13px', color: '#334155', lineHeight: '1.55', backgroundColor: '#f8fafc', padding: '10px 12px', borderRadius: '8px' }}>
                  {comp.agent_summary}
                </p>

                {/* Cross-Agent Conflict Alerts from Risk Agent */}
                {comp.risk_analysis?.agent_conflicts?.length > 0 && (
                  <div
                    style={{
                      padding: '10px 12px',
                      borderRadius: '8px',
                      backgroundColor: '#fffbeb',
                      border: '1px solid #fcd34d',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '6px',
                    }}
                  >
                    <div style={{ fontSize: '12px', fontWeight: '700', color: '#92400e' }}>
                      Cross-Agent Disagreements Detected ({comp.risk_analysis.agent_conflicts.length})
                    </div>
                    {comp.risk_analysis.agent_conflicts.map((conflict, idx) => (
                      <div key={idx} style={{ fontSize: '12px', color: '#78350f', lineHeight: '1.4' }}>
                        <strong>[{conflict.severity}] {conflict.pair}:</strong> {conflict.detail}
                      </div>
                    ))}
                  </div>
                )}

                {/* Forecast KPI Strip */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '10px' }}>
                  <div style={{ padding: '10px', borderRadius: '8px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '11px', color: '#64748b' }}>Current Price ({fMeta.latest_date})</div>
                    <div style={{ fontSize: '16px', fontWeight: '700', color: '#0f172a', marginTop: '2px' }}>
                      {formatPrice(fSummary.current_price, comp.currency)}
                    </div>
                  </div>
                  <div style={{ padding: '10px', borderRadius: '8px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '11px', color: '#64748b' }}>Predicted ({fMeta.horizon_label} • {fMeta.target_date})</div>
                    <div style={{ fontSize: '16px', fontWeight: '700', color: growthPositive ? '#15803d' : '#b91c1c', marginTop: '2px' }}>
                      {formatPrice(fSummary.predicted_price, comp.currency)}
                    </div>
                  </div>
                  <div style={{ padding: '10px', borderRadius: '8px', backgroundColor: growthPositive ? '#f0fdf4' : '#fef2f2', border: `1px solid ${growthPositive ? '#bbf7d0' : '#fecaca'}` }}>
                    <div style={{ fontSize: '11px', color: '#64748b' }}>Expected Growth</div>
                    <div style={{ fontSize: '16px', fontWeight: '700', color: growthPositive ? '#15803d' : '#b91c1c', marginTop: '2px' }}>
                      {growthPositive ? '+' : ''}{fSummary.expected_growth_pct}%
                    </div>
                  </div>
                  <div style={{ padding: '10px', borderRadius: '8px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '11px', color: '#64748b' }}>Confidence Range</div>
                    <div style={{ fontSize: '13px', fontWeight: '700', color: '#0f172a', marginTop: '4px' }}>
                      {formatPrice(fSummary.confidence_range.low, comp.currency)} – {formatPrice(fSummary.confidence_range.high, comp.currency)}
                    </div>
                  </div>
                </div>

                {/* Combined Historical + Future Price Graph */}
                <div>
                  <div style={{ fontSize: '13px', fontWeight: '600', color: '#1e293b', marginBottom: '6px' }}>
                    Historical vs. Predicted Future Price ({fMeta.horizon_label})
                  </div>
                  {renderForecastChart(
                    comp.forecast.combined_series,
                    fMeta.latest_date,
                    comp.currency,
                    fSummary.expected_growth_pct
                  )}
                </div>

                {/* LangGraph Execution Trace */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap', fontSize: '11px', color: '#475569' }}>
                  <strong>LangGraph Trace:</strong>
                  {comp.execution_trace.map((node, idx) => (
                    <span key={node} style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                      <span style={{ padding: '2px 8px', borderRadius: '6px', backgroundColor: '#ede9fe', color: '#5b21b6', fontWeight: '600' }}>
                        {node}
                      </span>
                      {idx < comp.execution_trace.length - 1 && <span>→</span>}
                    </span>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* SECTION 3: Quick Single-Stock Historical + Future Price Forecaster */}
      <div style={{ padding: '16px', borderRadius: '10px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px', marginBottom: '12px' }}>
          <h3 style={{ margin: 0, fontSize: '15px', color: '#1e293b' }}>
            2. Quick Price Forecaster (Historical + Future Graph)
          </h3>
          <form onSubmit={handleQuickForecast} style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
            <input
              type="text"
              value={quickSymbol}
              onChange={(e) => setQuickSymbol(e.target.value.toUpperCase())}
              placeholder="Ticker (e.g. RELIANCE, AAPL)"
              style={{ ...inputBaseStyle, width: '160px', padding: '7px 10px' }}
            />
            <select
              value={quickMarket}
              onChange={(e) => setQuickMarket(e.target.value)}
              style={{ ...inputBaseStyle, padding: '7px 10px', cursor: 'pointer' }}
            >
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
            </select>
            <div style={{ display: 'flex', gap: '4px' }}>
              <button
                type="button"
                onClick={() => setQuickHorizon('1w')}
                style={{
                  padding: '7px 11px',
                  borderRadius: '6px',
                  border: '1px solid #2563eb',
                  backgroundColor: quickHorizon === '1w' ? '#2563eb' : '#ffffff',
                  color: quickHorizon === '1w' ? '#ffffff' : '#1e293b',
                  fontWeight: '600',
                  fontSize: '12px',
                  cursor: 'pointer',
                }}
              >
                1 Week
              </button>
              <button
                type="button"
                onClick={() => setQuickHorizon('1m')}
                style={{
                  padding: '7px 11px',
                  borderRadius: '6px',
                  border: '1px solid #2563eb',
                  backgroundColor: quickHorizon === '1m' ? '#2563eb' : '#ffffff',
                  color: quickHorizon === '1m' ? '#ffffff' : '#1e293b',
                  fontWeight: '600',
                  fontSize: '12px',
                  cursor: 'pointer',
                }}
              >
                1 Month
              </button>
            </div>
            <button
              type="submit"
              disabled={runningQuick}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: 'none',
                backgroundColor: runningQuick ? '#94a3b8' : '#0f172a',
                color: '#ffffff',
                fontWeight: '600',
                fontSize: '13px',
                cursor: runningQuick ? 'not-allowed' : 'pointer',
              }}
            >
              {runningQuick ? 'Forecasting...' : 'Forecast Price'}
            </button>
          </form>
        </div>

        {quickForecast && (
          <div style={{ backgroundColor: '#ffffff', padding: '14px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px', marginBottom: '10px', fontSize: '13px', color: '#0f172a' }}>
              <div>
                <strong>{quickForecast.metadata.company_name}</strong> ({quickForecast.metadata.resolved_symbol}) • {quickForecast.metadata.horizon_label} Target ({quickForecast.metadata.target_date})
              </div>
              <div style={{ fontWeight: '700', color: quickForecast.forecast_summary.expected_growth_pct >= 0 ? '#15803d' : '#b91c1c' }}>
                {formatPrice(quickForecast.forecast_summary.current_price, quickForecast.metadata.currency)} →{' '}
                {formatPrice(quickForecast.forecast_summary.predicted_price, quickForecast.metadata.currency)} (
                {quickForecast.forecast_summary.expected_growth_pct >= 0 ? '+' : ''}
                {quickForecast.forecast_summary.expected_growth_pct}%)
              </div>
            </div>
            {renderForecastChart(
              quickForecast.combined_series,
              quickForecast.metadata.latest_date,
              quickForecast.metadata.currency,
              quickForecast.forecast_summary.expected_growth_pct
            )}
          </div>
        )}
      </div>

      {/* SECTION 4: Future Growth Alerts Feed */}
      <div style={{ padding: '16px', borderRadius: '10px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
          <h3 style={{ margin: 0, fontSize: '15px', color: '#1e293b' }}>
            3. Future Growth & Risk Alerts ({alerts.length})
          </h3>
          {unreadCount > 0 && (
            <button
              type="button"
              onClick={handleMarkAllRead}
              style={{ padding: '5px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', backgroundColor: '#ffffff', fontSize: '12px', fontWeight: '600', cursor: 'pointer', color: '#334155' }}
            >
              Mark All Read
            </button>
          )}
        </div>

        {alerts.length === 0 ? (
          <div style={{ fontSize: '13px', color: '#64748b', fontStyle: 'italic' }}>
            No growth alerts yet. Run LangGraph on any watchlist above to generate automated future growth or downside risk alerts.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {alerts.map((alert) => {
              const pal = getAlertPalette(alert.alert_type);
              return (
                <div
                  key={alert.id}
                  style={{
                    padding: '12px 14px',
                    borderRadius: '8px',
                    backgroundColor: alert.is_read ? '#ffffff' : pal.bg,
                    border: `1px solid ${alert.is_read ? '#e2e8f0' : pal.border}`,
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '12px',
                    flexWrap: 'wrap',
                  }}
                >
                  <div style={{ flex: '1 1 320px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', marginBottom: '4px' }}>
                      <span style={{ padding: '2px 8px', borderRadius: '999px', fontSize: '11px', fontWeight: '700', backgroundColor: pal.badge, color: pal.text }}>
                        {pal.label}
                      </span>
                      <strong style={{ fontSize: '13px', color: '#0f172a' }}>
                        {alert.company_label} ({alert.stock_symbol})
                      </strong>
                      <span style={{ fontSize: '11px', color: '#64748b' }}>
                        {alert.horizon === '1w' ? '1 Week' : '1 Month'} • {new Date(alert.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div style={{ fontSize: '13px', color: '#334155' }}>{alert.message}</div>
                  </div>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    {!alert.is_read && (
                      <button
                        type="button"
                        onClick={() => handleMarkAlertRead(alert.id)}
                        style={{ padding: '5px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', backgroundColor: '#ffffff', fontSize: '12px', cursor: 'pointer', color: '#1e293b', fontWeight: '600' }}
                      >
                        Mark Read
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDeleteAlert(alert.id)}
                      style={{ padding: '5px 10px', borderRadius: '6px', border: 'none', backgroundColor: '#fee2e2', fontSize: '12px', cursor: 'pointer', color: '#b91c1c', fontWeight: '600' }}
                    >
                      Delete
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}