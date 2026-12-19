import React, { useState, useEffect } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid
} from 'recharts';
import Watchlist from './Watchlist';
import Preferences from './Preferences';
import SupervisorAgentView from './SupervisorAgentView';

const APP_NAME = 'Stockens';
const API_BASE = 'http://localhost:8001';

const QUICK_PICKS = [
  { ticker: 'TCS', market: 'NSE', label: 'TCS · NSE' },
  { ticker: 'INFY', market: 'NSE', label: 'INFY · NSE' },
  { ticker: 'RELIANCE', market: 'NSE', label: 'RELIANCE · NSE' },
  { ticker: 'AAPL', market: 'Nasdaq', label: 'AAPL · Nasdaq' },
];

const formatNumber = (val, decimals = 2) => {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'N/A';
  return Number(val).toLocaleString(undefined, { maximumFractionDigits: decimals });
};

const formatPct = (val, signed = false) => {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'N/A';
  const num = Number(val);
  return `${signed && num > 0 ? '+' : ''}${num.toFixed(2)}%`;
};

const getCurrencySymbol = (mkt) => {
  const m = (mkt || '').toUpperCase();
  return m === 'NSE' || m === 'BSE' ? '₹' : '$';
};

function VolatilityScale({ volatilityPct }) {
  if (volatilityPct == null || Number.isNaN(Number(volatilityPct))) {
    return (
      <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
        Volatility scale unavailable.
      </div>
    );
  }

  const rawVal = Number(volatilityPct);
  const clampedPct = Math.min(Math.max(rawVal, 0), 100);

  let regime = 'Moderate';
  let badgeBg = '#fefce8';
  let badgeColor = '#a16207';
  let badgeBorder = '#fde047';

  if (rawVal < 20) {
    regime = 'Low (Calm)';
    badgeBg = '#ecfdf5';
    badgeColor = '#047857';
    badgeBorder = '#a7f3d0';
  } else if (rawVal < 40) {
    regime = 'Moderate (Balanced)';
    badgeBg = '#eff6ff';
    badgeColor = '#1d4ed8';
    badgeBorder = '#bfdbfe';
  } else if (rawVal < 65) {
    regime = 'Elevated (Choppy)';
    badgeBg = '#fff7ed';
    badgeColor = '#c2410c';
    badgeBorder = '#fed7aa';
  } else {
    regime = 'High (Unstable)';
    badgeBg = '#fef2f2';
    badgeColor = '#b91c1c';
    badgeBorder = '#fecaca';
  }

  return (
    <div style={{ marginTop: '0.35rem' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.5rem',
          marginBottom: '0.5rem'
        }}
      >
        <span style={{ fontSize: '0.95rem', fontWeight: 800, color: '#0f172a' }}>
          {rawVal.toFixed(2)}%
        </span>
        <span
          style={{
            fontSize: '0.72rem',
            fontWeight: 700,
            padding: '0.18rem 0.55rem',
            borderRadius: '999px',
            background: badgeBg,
            color: badgeColor,
            border: `1px solid ${badgeBorder}`
          }}
        >
          {regime}
        </span>
      </div>

      {/* Scale Track + Pointer */}
      <div style={{ position: 'relative', paddingTop: '14px', paddingBottom: '4px' }}>
        {/* Pointer Arrow */}
        <div
          style={{
            position: 'absolute',
            top: '0px',
            left: `${clampedPct}%`,
            transform: 'translateX(-50%)',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            transition: 'left 0.25s ease'
          }}
          title={`Volatility: ${rawVal.toFixed(2)}%`}
        >
          <span
            style={{
              fontSize: '0.68rem',
              fontWeight: 800,
              color: '#0f172a',
              background: '#ffffff',
              border: '1px solid #cbd5e1',
              borderRadius: '4px',
              padding: '0 4px',
              lineHeight: 1.2,
              whiteSpace: 'nowrap',
              boxShadow: '0 1px 2px rgba(15, 23, 42, 0.08)'
            }}
          >
            ▼ {clampedPct.toFixed(0)}%
          </span>
        </div>

        {/* Segmented Color Bar (0% to 100%) */}
        <div
          style={{
            display: 'flex',
            height: '12px',
            width: '100%',
            borderRadius: '999px',
            overflow: 'hidden',
            border: '1px solid #e2e8f0',
            marginTop: '6px'
          }}
        >
          <div style={{ width: '20%', background: '#10b981' }} title="0–20%: Low Volatility" />
          <div style={{ width: '20%', background: '#3b82f6' }} title="20–40%: Moderate Volatility" />
          <div style={{ width: '25%', background: '#f59e0b' }} title="40–65%: Elevated Volatility" />
          <div style={{ width: '35%', background: '#ef4444' }} title="65–100%: High Volatility" />
        </div>

        {/* Axis Labels */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            fontSize: '0.68rem',
            color: 'var(--text-faint)',
            marginTop: '4px',
            fontWeight: 600
          }}
        >
          <span>0%</span>
          <span>20%</span>
          <span>40%</span>
          <span>65%</span>
          <span>100%</span>
        </div>
      </div>
    </div>
  );
}

function HistoricalPriceChart({ ohlcvData, currency = '₹', ticker = '' }) {
  const rows = Array.isArray(ohlcvData)
    ? [...ohlcvData]
        .filter((d) => d && Number.isFinite(Number(d.close ?? d.Close)))
        .sort((a, b) =>
          String(a?.date ?? a?.Date ?? '').localeCompare(String(b?.date ?? b?.Date ?? ''))
        )
    : [];

  if (rows.length < 2) {
    return null;
  }

  const closes = rows.map((r) => Number(r.close ?? r.Close));
  const dates = rows.map((r) => String(r?.date ?? r?.Date ?? '').slice(0, 10));

  const calcSMA = (arr, windowSize) =>
    arr.map((_, idx) => {
      if (idx + 1 < windowSize) return null;
      const slice = arr.slice(idx + 1 - windowSize, idx + 1);
      return slice.reduce((sum, v) => sum + v, 0) / windowSize;
    });

  const sma20 = calcSMA(closes, 20);
  const sma50 = calcSMA(closes, 50);

  const allVals = [
    ...closes,
    ...sma20.filter((v) => v != null),
    ...sma50.filter((v) => v != null)
  ];
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const range = maxVal - minVal || 1;

  const width = 760;
  const height = 190;
  const padX = 48;
  const padTop = 14;
  const padBottom = 24;
  const plotW = width - padX - 14;
  const plotH = height - padTop - padBottom;

  const toX = (i) => padX + (i / Math.max(closes.length - 1, 1)) * plotW;
  const toY = (v) => padTop + (1 - (v - minVal) / range) * plotH;

  const buildPath = (series) => {
    let d = '';
    series.forEach((val, idx) => {
      if (val == null || !Number.isFinite(val)) return;
      const cmd = d === '' ? 'M' : 'L';
      d += `${cmd}${toX(idx).toFixed(1)},${toY(val).toFixed(1)} `;
    });
    return d.trim();
  };

  const closePath = buildPath(closes);
  const sma20Path = buildPath(sma20);
  const sma50Path = buildPath(sma50);
  const midIdx = Math.floor((dates.length - 1) / 2);

  return (
    <div
      style={{
        background: '#ffffff',
        border: '1px solid var(--border-soft)',
        borderRadius: '12px',
        padding: '1rem 1.15rem',
        marginBottom: '1rem'
      }}
    >
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.5rem',
          marginBottom: '0.6rem'
        }}
      >
        <div style={{ fontSize: '0.92rem', fontWeight: 800, color: '#0f172a' }}>
          Historical Price Trend {ticker ? `· ${ticker}` : ''}
        </div>

        <div style={{ display: 'flex', gap: '0.9rem', fontSize: '0.75rem', fontWeight: 700, color: '#475569' }}>
          <span><span style={{ color: '#4f46e5' }}>●</span> Close</span>
          {sma20Path && <span><span style={{ color: '#f59e0b' }}>●</span> 20D SMA</span>}
          {sma50Path && <span><span style={{ color: '#10b981' }}>●</span> 50D SMA</span>}
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', height: 'auto', display: 'block', background: '#f8fafc', borderRadius: '8px', border: '1px solid #e2e8f0' }}
      >
        {/* High & Low Y-axis labels */}
        <text x="8" y={padTop + 6} fontSize="10" fill="#64748b" fontWeight="700">
          {currency}{maxVal.toFixed(0)}
        </text>
        <text x="8" y={padTop + plotH} fontSize="10" fill="#64748b" fontWeight="700">
          {currency}{minVal.toFixed(0)}
        </text>

        {/* Horizontal grid reference lines */}
        <line x1={padX} y1={padTop} x2={width - 14} y2={padTop} stroke="#e2e8f0" strokeDasharray="3 3" />
        <line x1={padX} y1={padTop + plotH / 2} x2={width - 14} y2={padTop + plotH / 2} stroke="#e2e8f0" strokeDasharray="3 3" />
        <line x1={padX} y1={padTop + plotH} x2={width - 14} y2={padTop + plotH} stroke="#cbd5e1" />

        {sma50Path && (
          <path d={sma50Path} fill="none" stroke="#10b981" strokeWidth="1.6" strokeDasharray="4 3" />
        )}
        {sma20Path && (
          <path d={sma20Path} fill="none" stroke="#f59e0b" strokeWidth="1.6" />
        )}
        {closePath && (
          <path d={closePath} fill="none" stroke="#4f46e5" strokeWidth="2.4" />
        )}

        {/* X-axis dates */}
        <text x={padX} y={height - 6} fontSize="10" fill="#64748b" fontWeight="600">
          {dates[0]}
        </text>
        <text x={toX(midIdx)} y={height - 6} textAnchor="middle" fontSize="10" fill="#64748b" fontWeight="600">
          {dates[midIdx]}
        </text>
        <text x={width - 14} y={height - 6} textAnchor="end" fontSize="10" fill="#64748b" fontWeight="600">
          {dates[dates.length - 1]}
        </text>
      </svg>
    </div>
  );
}

function MacdHistogram({ ohlcvData, fallbackValue = null, ticker = '' }) {
  const sorted = Array.isArray(ohlcvData)
    ? [...ohlcvData].sort((a, b) =>
        String(a?.date ?? a?.Date ?? '').localeCompare(String(b?.date ?? b?.Date ?? ''))
      )
    : [];

  const closes = sorted
    .map((d) => Number(d?.close ?? d?.Close))
    .filter((v) => Number.isFinite(v));

  const dates = sorted.map((d) => String(d?.date ?? d?.Date ?? '').slice(0, 10));

  const calcEMA = (arr, period) => {
    if (!arr.length) return [];
    const k = 2 / (Math.min(period, arr.length) + 1);
    const out = [arr[0]];
    for (let i = 1; i < arr.length; i++) {
      out.push(arr[i] * k + out[i - 1] * (1 - k));
    }
    return out;
  };

  let bars = [];
  if (closes.length >= 4) {
    const fastSpan = Math.min(12, Math.max(2, Math.floor(closes.length / 3)));
    const slowSpan = Math.min(26, Math.max(fastSpan + 1, Math.floor(closes.length / 1.5)));
    const sigSpan = Math.min(9, Math.max(2, Math.floor(closes.length / 4)));

    const emaFast = calcEMA(closes, fastSpan);
    const emaSlow = calcEMA(closes, slowSpan);
    const macdLine = closes.map((_, i) => emaFast[i] - emaSlow[i]);
    const signalLine = calcEMA(macdLine, sigSpan);
    const fullHist = macdLine.map((m, i) => m - signalLine[i]);

    const sliceStart = Math.max(0, fullHist.length - 30);
    bars = fullHist
      .slice(sliceStart)
      .map((val, idx) => ({
        val: Number(val),
        date: dates[sliceStart + idx] || `#${sliceStart + idx + 1}`
      }))
      .filter((item) => Number.isFinite(item.val));
  }

  const fbNum = Number(fallbackValue);
  const parsedFallback =
    fallbackValue !== null && fallbackValue !== undefined && Number.isFinite(fbNum)
      ? fbNum
      : null;

  const latestVal = bars.length > 0 ? bars[bars.length - 1].val : parsedFallback;
  if (latestVal === null || !Number.isFinite(latestVal)) return null;

  const seriesToPlot =
    bars.length > 1 ? bars : [{ val: latestVal, date: dates[dates.length - 1] || 'Latest' }];
  const maxAbs = Math.max(...seriesToPlot.map((b) => Math.abs(b.val)), 0.0001);
  const isLatestPos = latestVal >= 0;

  return (
    <div
      style={{
        background: '#ffffff',
        border: '1px solid var(--border-soft)',
        borderRadius: '12px',
        padding: '1rem 1.15rem',
        marginTop: '1rem'
      }}
    >
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.5rem',
          marginBottom: '0.7rem'
        }}
      >
        <div>
          <div style={{ fontSize: '0.95rem', fontWeight: 800, color: '#0f172a' }}>
            MACD Histogram {ticker ? `· ${ticker}` : ''}
          </div>
          <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
            Difference between MACD line and Signal line (positive = bullish momentum, negative = bearish pressure)
          </div>
        </div>

        <span
          style={{
            fontSize: '0.82rem',
            fontWeight: 800,
            padding: '0.22rem 0.65rem',
            borderRadius: '999px',
            background: isLatestPos ? '#ecfdf5' : '#fef2f2',
            color: isLatestPos ? '#047857' : '#b91c1c',
            border: `1px solid ${isLatestPos ? '#a7f3d0' : '#fecaca'}`
          }}
        >
          Latest: {latestVal >= 0 ? '+' : ''}
          {latestVal.toFixed(4)}
        </span>
      </div>

      <div
        style={{
          position: 'relative',
          display: 'flex',
          alignItems: 'center',
          gap: '4px',
          height: '115px',
          padding: '8px 10px',
          background: '#f8fafc',
          border: '1px solid #e2e8f0',
          borderRadius: '8px'
        }}
      >
        <div
          style={{
            position: 'absolute',
            left: '8px',
            right: '8px',
            top: '50%',
            height: '1px',
            background: '#94a3b8',
            opacity: 0.65,
            pointerEvents: 'none'
          }}
        />

        {seriesToPlot.map((item, idx) => {
          const pct = Math.min((Math.abs(item.val) / maxAbs) * 46, 46);
          const isPos = item.val >= 0;
          return (
            <div
              key={idx}
              title={`${item.date}: ${item.val >= 0 ? '+' : ''}${item.val.toFixed(4)}`}
              style={{
                flex: 1,
                height: '100%',
                position: 'relative',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                zIndex: 1
              }}
            >
              <div
                style={{
                  width: seriesToPlot.length === 1 ? '32px' : '100%',
                  maxWidth: '22px',
                  height: `${Math.max(pct, 8)}%`,
                  background: isPos ? '#10b981' : '#ef4444',
                  borderRadius: '3px',
                  transform: isPos ? 'translateY(-50%)' : 'translateY(50%)',
                  opacity: idx === seriesToPlot.length - 1 ? 1 : 0.78
                }}
              />
            </div>
          );
        })}
      </div>

      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          fontSize: '0.72rem',
          color: 'var(--text-faint)',
          fontWeight: 600,
          marginTop: '0.4rem'
        }}
      >
        <span>{seriesToPlot[0]?.date}</span>
        <span>0.0000 Zero Line</span>
        <span>{seriesToPlot[seriesToPlot.length - 1]?.date}</span>
      </div>
    </div>
  );
}

export default function ResearchDashboard({ onLogout, theme = 'light', onToggleTheme }) {
  const [ticker, setTicker] = useState('');
  const [market, setMarket] = useState('NSE');
  const [period, setPeriod] = useState('1y');
  const [history, setHistory] = useState([]);
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [researchLoading, setResearchLoading] = useState(false);
  const [activeResult, setActiveResult] = useState(null);
  const [ohlcvData, setOhlcvData] = useState([]);

  // Dedicated Fundamental Analysis state
  const [fundamentalData, setFundamentalData] = useState(null);
  const [fundamentalLoading, setFundamentalLoading] = useState(false);
  const [fundamentalError, setFundamentalError] = useState('');
  const [predictionData, setPredictionData] = useState(null);
const [predictionLoading, setPredictionLoading] = useState(false);
const [predictionError, setPredictionError] = useState('');
const [newsData, setNewsData] = useState(null);
const [newsLoading, setNewsLoading] = useState(false);
const [newsError, setNewsError] = useState('');

  // Agent switcher inside Research tab: 'overview' | 'fundamentals'
  const [activeAgentView, setActiveAgentView] = useState('overview');

  // Sidebar navigation state: 'research' | 'watchlist' | 'preferences'
  const [activeTab, setActiveTab] = useState('research');

  const [localTheme, setLocalTheme] = useState(() =>
  document.documentElement.getAttribute('data-theme') || localStorage.getItem('stockens_theme') || 'light'
);

const handleThemeToggle = () => {
  if (onToggleTheme) {
    onToggleTheme();
  }
  setLocalTheme((prev) => {
    const next = prev === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('stockens_theme', next);
    return next;
  });
};

  useEffect(() => {
    const queryParams = new URLSearchParams(window.location.search);
    const tokenParam = queryParams.get('token');
    if (tokenParam) {
      localStorage.setItem('token', tokenParam);
      window.history.replaceState({}, document.title, window.location.pathname);
    }
  }, []);

  const token = localStorage.getItem('token');
  const authHeaders = token ? { Authorization: `Bearer ${token}` } : {};

  const fetchHistory = async () => {
    try {
      const res = await fetch(`${API_BASE}/research/history`, {
        headers: authHeaders
      });
      if (res.ok) {
        const data = await res.json();
        setHistory(data);
      }
    } catch (err) {
      console.error('Failed to fetch history', err);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  const fetchFundamentalAnalysis = async (targetTicker, targetMarket) => {
    const cleanTicker = (targetTicker || '').trim().toUpperCase();
    if (!cleanTicker) return;

    setFundamentalLoading(true);
    setFundamentalError('');
    setActiveAgentView('fundamentals');

    try {
      const res = await fetch(`${API_BASE}/analyze/fundamentals`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...authHeaders
        },
        body: JSON.stringify({
          ticker: cleanTicker,
          market: targetMarket || market
        })
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to fetch fundamental analysis');
      }
      setFundamentalData(data);
    } catch (err) {
      setFundamentalError(err.message);
      setFundamentalData(null);
    } finally {
      setFundamentalLoading(false);
    }
  };

  const fetchTrendPrediction = async (targetTicker, targetMarket) => {
  const cleanTicker = (targetTicker || '').trim().toUpperCase();
  if (!cleanTicker) return;

  setPredictionLoading(true);
  setPredictionError('');
  setActiveAgentView('prediction');

  try {
    const [techRes, predRes] = await Promise.all([
      fetch(`${API_BASE}/analyze/technical`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders },
        body: JSON.stringify({ ticker: cleanTicker, market: targetMarket || market })
      }),
      fetch(`${API_BASE}/predict/trend`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders },
        body: JSON.stringify({ ticker: cleanTicker, market: targetMarket || market })
      })
    ]);

    const techData = await techRes.json();
    const predData = await predRes.json();

    if (!predRes.ok) {
      throw new Error(predData.detail || 'Failed to run ML trend prediction');
    }

    setPredictionData({
      ...predData,
      technical: techRes.ok ? techData : null
    });
  } catch (err) {
    setPredictionError(err.message);
    setPredictionData(null);
  } finally {
    setPredictionLoading(false);
  }
};

const fetchNewsSentiment = async (targetTicker, targetMarket) => {
  const cleanTicker = (targetTicker || '').trim().toUpperCase();
  if (!cleanTicker) return;

  setNewsLoading(true);
  setNewsError('');
  setActiveAgentView('news');

  try {
    const res = await fetch(`${API_BASE}/analyze/news`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...authHeaders
      },
      body: JSON.stringify({
        ticker: cleanTicker,
        market: targetMarket || market
      })
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || 'Failed to run news & sentiment analysis');
    }
    setNewsData(data);
  } catch (err) {
    setNewsError(err.message);
    setNewsData(null);
  } finally {
    setNewsLoading(false);
  }
};

const [riskData, setRiskData] = useState(null);
const [riskLoading, setRiskLoading] = useState(false);
const [riskError, setRiskError] = useState('');

const fetchRiskAnalysis = async (overrideTicker, overrideMarket) => {
  const targetTicker = (overrideTicker ?? ticker).trim();
  const targetMarket = overrideMarket ?? market;
  if (!targetTicker) return;

  setRiskLoading(true);
  setRiskError('');
  setActiveAgentView('risk');

  try {
    const token = localStorage.getItem('token');
    const res = await fetch(`${API_BASE}/analyze/risk`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(typeof authHeaders === 'object' ? authHeaders : {})
      },
      body: JSON.stringify({
        ticker: targetTicker,
        market: targetMarket,
        technical_data: predictionData || null,
        fundamental_data: fundamentalData || null,
        news_data: newsData || null
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to analyze risk');
    setRiskData(data);
  } catch (err) {
    setRiskError(err.message || 'Risk analysis failed');
  } finally {
    setRiskLoading(false);
  }
};
  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMessage('');
    setActiveResult(null);
    setFundamentalData(null);
    setPredictionData(null);
    setNewsData(null);
    setRiskData(null);
    setOhlcvData([]);
    setResearchLoading(true);

    const submittedTicker = ticker.trim().toUpperCase();
    const submittedMarket = market;

    try {
      const res = await fetch(`${API_BASE}/research`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...authHeaders
        },
        body: JSON.stringify({
          ticker: submittedTicker,
          market: submittedMarket,
          requested_period: period
        })
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || 'Failed to create research task');
      }

      setSuccessMessage(`Loaded market data for ${data.ticker} (${data.market})`);
      setActiveResult(data);
      setActiveAgentView('overview');
      if (data.ohlcv) {
        setOhlcvData(data.ohlcv);
      }

      setTicker(data.ticker || submittedTicker);
      fetchHistory();
    } catch (err) {
      setError(err.message);
    } finally {
      setResearchLoading(false);
    }
  };

  const handleQuickPick = (pick) => {
    setTicker(pick.ticker);
    setMarket(pick.market);
    setError('');
    setSuccessMessage('');
  };

  const currentFundTicker = fundamentalData?.ticker || activeResult?.ticker || ticker.trim().toUpperCase();
  const currentFundMarket = fundamentalData?.market || activeResult?.market || market;
  const displayCurrency = getCurrencySymbol(activeResult?.market || market);

  const [selectedScenarioIdx, setSelectedScenarioIdx] = useState(null);

const buildScenarioSeries = (scenario, idx) => {
  const basePrice = Number(
    riskData?.current_price ??
      activeResult?.result_price ??
      predictionData?.latest_close ??
      100
  );
  const annVol = Number(riskData?.volatility_analysis?.annualized_volatility_pct ?? 24);
  const dailyVol = (annVol / 100) / Math.sqrt(252);

  const label = (scenario?.scenario || '').toLowerCase();
  const isBull = label.includes('bull') || idx === 0;
  const isBear = label.includes('bear') || idx === 2;

  const moveMatch = String(scenario?.projected_move || '').match(/([+-]?\d+(?:\.\d+)?)\s*%/);
  const parsedPct = moveMatch ? Number(moveMatch[1]) : isBull ? 8.5 : isBear ? -9.5 : 0;

  const targetPrice = Math.max(1, Number((basePrice * (1 + parsedPct / 100)).toFixed(2)));
  const points = [];
  const steps = 10;

  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const day = Math.round(t * 30);
    // Smooth curve with slight realistic wave for visual clarity
    const wave = Math.sin(t * Math.PI * 2) * (isBull ? 0.008 : isBear ? -0.008 : 0.005) * basePrice;
    const meanVal = basePrice + (targetPrice - basePrice) * Math.pow(t, isBull || isBear ? 0.9 : 1);
    const bandSpread = basePrice * dailyVol * Math.sqrt(Math.max(day, 1)) * 1.15;
    const val = i === 0 ? basePrice : i === steps ? targetPrice : Number((meanVal + wave).toFixed(2));

    points.push({
      day,
      price: val,
      upper: Number((val + bandSpread).toFixed(2)),
      lower: Math.max(0.5, Number((val - bandSpread).toFixed(2)))
    });
  }

  const currencySym =
    (riskData?.market || activeResult?.market || market) === 'NSE' ||
    (riskData?.market || activeResult?.market || market) === 'BSE'
      ? '₹'
      : '$';

  const impliedPct = basePrice > 0 ? (((targetPrice - basePrice) / basePrice) * 100).toFixed(2) : '0.00';

  const investorDetails = isBull
    ? {
        badge: 'Upside Breakout Path',
        accent: '#059669',
        impliedMove: `${currencySym}${basePrice.toFixed(2)} → ${currencySym}${targetPrice.toFixed(2)} (${Number(impliedPct) >= 0 ? '+' : ''}${impliedPct}%)`,
        positionGuide: 'Scale in gradually on pullbacks toward support; trail stop-loss below recent swing lows rather than chasing vertical spikes.',
        confirmationSignals: [
          'Price holds above short-term moving averages with rising volume on green sessions.',
          'Earnings, deal, or sector catalysts align without sharp negative sentiment reversals.'
        ],
        invalidationTrigger: 'Failed breakout followed by a close back inside prior consolidation with expanding downside volume.'
      }
    : isBear
    ? {
        badge: 'Downside Stress Path',
        accent: '#dc2626',
        impliedMove: `${currencySym}${basePrice.toFixed(2)} → ${currencySym}${targetPrice.toFixed(2)} (${impliedPct}%)`,
        positionGuide: 'Keep position sizing conservative, enforce a hard stop-loss or hedge ratio, and avoid averaging down blindly before support stabilizes.',
        confirmationSignals: [
          'Breakdown below key support levels accompanied by elevated volatility or negative news flow.',
          'Cross-agent warnings or macro/sector headwinds weigh on rallies.'
        ],
        invalidationTrigger: 'Sharp reclaim of broken support on strong volume plus stabilizing volatility and sentiment.'
      }
    : {
        badge: 'Range & Mean-Reversion Path',
        accent: '#4f46e5',
        impliedMove: `Band around ${currencySym}${basePrice.toFixed(2)} (±${Math.abs(parsedPct || 4.5).toFixed(2)}% 30D envelope)`,
        positionGuide: 'Favor smaller, range-bound sizing or staged entries near lower-band support instead of sizing for a big directional trend.',
        confirmationSignals: [
          'Price oscillates cleanly between recent range support and resistance without volume expansion.',
          'Mixed or offsetting signals across technical, fundamental, and news agents persist.'
        ],
        invalidationTrigger: 'Decisive high-volume breakout above resistance or breakdown below range floor.'
      };

  return {
    points,
    basePrice,
    targetPrice,
    currencySym,
    investorDetails
  };
};

const renderScenarioMiniChart = (series, height = 74, showBand = false) => {
  const { points, investorDetails } = series;
  if (!points || points.length < 2) return null;

  const width = 280;
  const padX = 8;
  const padY = 8;
  const allVals = points.flatMap((p) => (showBand ? [p.price, p.upper, p.lower] : [p.price]));
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = maxVal - minVal || 1;

  const toX = (idx) => padX + (idx / (points.length - 1)) * (width - padX * 2);
  const toY = (val) => padY + (1 - (val - minVal) / span) * (height - padY * 2);

  const linePath = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${toX(i).toFixed(1)} ${toY(p.price).toFixed(1)}`)
    .join(' ');

  const areaPath = `${linePath} L ${toX(points.length - 1).toFixed(1)} ${(height - padY).toFixed(1)} L ${toX(0).toFixed(1)} ${(height - padY).toFixed(1)} Z`;

  const bandPath = showBand
    ? `${points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${toX(i).toFixed(1)} ${toY(p.upper).toFixed(1)}`).join(' ')} ${[...points]
        .reverse()
        .map((p, revIdx) => {
          const origIdx = points.length - 1 - revIdx;
          return `L ${toX(origIdx).toFixed(1)} ${toY(p.lower).toFixed(1)}`;
        })
        .join(' ')} Z`
    : '';

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      style={{ width: '100%', height: `${height}px`, display: 'block', overflow: 'visible' }}
    >
      {showBand && bandPath && (
        <path d={bandPath} fill={investorDetails.accent} fillOpacity="0.12" />
      )}
      <path d={areaPath} fill={investorDetails.accent} fillOpacity="0.14" />
      <path
        d={linePath}
        fill="none"
        stroke={investorDetails.accent}
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle
        cx={toX(points.length - 1)}
        cy={toY(points[points.length - 1].price)}
        r="3.8"
        fill={investorDetails.accent}
      />
    </svg>
  );
};

  return (
    <div style={{ display: 'flex', minHeight: '100vh', background: 'var(--bg-canvas)' }}>
      {/* Left Sidebar */}
      <aside
        style={{
          width: '250px',
          background: 'linear-gradient(180deg, var(--brand-primary) 0%, var(--brand-primary-hover) 100%)',
          borderRight: '1px solid rgba(255, 255, 255, 0.14)',
          padding: '1.75rem 1.15rem',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          position: 'sticky',
          top: 0,
          height: '100vh',
          color: '#ffffff'
        }}
      >
        <div>
          {/* Brand Header */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '2rem', padding: '0 0.4rem' }}>
            <div
              style={{
                width: '36px',
                height: '36px',
                borderRadius: '10px',
                background: '#ffffff',
                color: 'var(--brand-primary)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 800,
                fontSize: '1.05rem',
                boxShadow: '0 4px 10px rgba(15, 23, 42, 0.22)'
              }}
            >
              S
            </div>
            <div>
              <div style={{ fontWeight: 800, fontSize: '1.15rem', color: '#ffffff', letterSpacing: '-0.02em' }}>
                {APP_NAME}
              </div>
              <div style={{ fontSize: '0.72rem', color: 'rgba(255, 255, 255, 0.78)', fontWeight: 600 }}>
                Multi-Agent Equity Lab
              </div>
            </div>
          </div>

          {/* Navigation Buttons */}
          <nav style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
            {[
              { id: 'research', icon: '📊', label: 'Research & Agents' },
              { id: 'watchlist', icon: '⭐', label: 'Watchlist' },
              { id: 'preferences', icon: '⚙️', label: 'Preferences' }
            ].map((item) => {
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  style={{
                    padding: '0.75rem 0.95rem',
                    textAlign: 'left',
                    background: isActive ? '#ffffff' : 'transparent',
                    color: isActive ? 'var(--brand-primary-hover)' : 'rgba(255, 255, 255, 0.88)',
                    border: isActive ? '1px solid #ffffff' : '1px solid transparent',
                    borderRadius: '10px',
                    cursor: 'pointer',
                    fontWeight: isActive ? 700 : 600,
                    fontSize: '0.92rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.6rem',
                    boxShadow: isActive ? '0 4px 12px rgba(15, 23, 42, 0.14)' : 'none',
                    transition: 'all 0.15s ease'
                  }}
                >
                  <span>{item.icon}</span>
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Bottom Workspace Pill + Logout */}
        <div>
          <div
            style={{
              background: 'rgba(255, 255, 255, 0.12)',
              border: '1px solid rgba(255, 255, 255, 0.22)',
              borderRadius: '10px',
              padding: '0.7rem 0.85rem',
              marginBottom: '0.75rem',
              fontSize: '0.78rem',
              color: '#ffffff'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontWeight: 700, color: '#a7f3d0' }}>
              <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: '#34d399', display: 'inline-block' }} />
              Backend Connected
            </div>
            <div style={{ marginTop: '0.2rem', color: 'rgba(255, 255, 255, 0.8)' }}>Live + Static Agents Ready</div>
          </div>

          <button
  type="button"
  onClick={handleThemeToggle}
  style={{
    width: '100%',
    padding: '0.55rem 0.85rem',
    marginBottom: '0.55rem',
    borderRadius: '10px',
    border: '1px solid rgba(255, 255, 255, 0.35)',
    background: 'rgba(255, 255, 255, 0.16)',
    color: '#ffffff',
    fontWeight: 700,
    fontSize: '0.82rem',
    cursor: 'pointer'
  }}
>
  {(onToggleTheme ? theme : localTheme) === 'dark' ? '☀️ Light Mode' : '🌙 Dark Mode'}
</button>

          <button
            onClick={onLogout}
            style={{
              width: '100%',
              padding: '0.7rem 1rem',
              background: '#ffffff',
              color: '#be123c',
              border: '1px solid rgba(255, 255, 255, 0.9)',
              borderRadius: '10px',
              cursor: 'pointer',
              fontWeight: 700,
              fontSize: '0.88rem',
              boxShadow: '0 2px 8px rgba(15, 23, 42, 0.12)'
            }}
          >
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Workspace */}
      <main style={{ flex: 1, padding: '2rem 2.5rem', maxWidth: '1040px', margin: '0 auto' }}>
        {activeTab === 'research' && (
          <div>
            {/* Top Welcome Header */}
            <header
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-end',
                flexWrap: 'wrap',
                gap: '1rem',
                marginBottom: '1.5rem'
              }}
            >
              <div>
                <span
                  style={{
                    display: 'inline-block',
                    background: 'var(--brand-soft)',
                    color: 'var(--brand-primary)',
                    fontSize: '0.75rem',
                    fontWeight: 700,
                    padding: '0.25rem 0.65rem',
                    borderRadius: '999px',
                    marginBottom: '0.45rem'
                  }}
                >
                  {APP_NAME} Workspace
                </span>
                <h1 style={{ margin: 0, fontSize: '1.65rem', fontWeight: 800, letterSpacing: '-0.02em', color: '#0f172a' }}>
                  Stock Research & Agent Desk
                </h1>
                <p style={{ margin: '0.3rem 0 0 0', color: 'var(--text-muted)', fontSize: '0.92rem' }}>
                  Pull live OHLCV snapshots or switch to the Fundamental Analysis Agent for static dataset intelligence.
                </p>
              </div>
            </header>

            {/* Search & Action Card */}
            <form onSubmit={handleSubmit} className="stockens-card" style={{ padding: '1.5rem', marginBottom: '1.5rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
                <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700 }}>New Research Query</h3>

                {/* Quick Pick Chips */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '0.78rem', color: 'var(--text-faint)', fontWeight: 600 }}>Quick picks:</span>
                  {QUICK_PICKS.map((pick) => (
                    <button
                      key={pick.label}
                      type="button"
                      className="stockens-chip"
                      onClick={() => handleQuickPick(pick)}
                    >
                      {pick.label}
                    </button>
                  ))}
                </div>
              </div>

              {error && (
                <div style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '0.7rem 0.9rem', borderRadius: '8px', marginBottom: '1rem', fontSize: '0.88rem', fontWeight: 600 }}>
                  ⚠️ {error}
                </div>
              )}

              {successMessage && (
                <div style={{ background: 'var(--accent-mint-soft)', border: '1px solid #a7f3d0', color: '#065f46', padding: '0.7rem 0.9rem', borderRadius: '8px', marginBottom: '1rem', fontSize: '0.88rem', fontWeight: 600 }}>
                  ✅ {successMessage}
                </div>
              )}

              {/* Compact 3-Column Input Grid */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', marginBottom: '1.15rem' }}>
                <div>
                  <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 700, fontSize: '0.82rem', color: '#334155' }}>
                    Ticker Symbol
                  </label>
                  <input
                    type="text"
                    value={ticker}
                    onChange={(e) => setTicker(e.target.value)}
                    placeholder="e.g. TCS, INFY, AAPL"
                    required
                    style={{
                      padding: '0.6rem 0.8rem',
                      width: '100%',
                      borderRadius: '8px',
                      border: '1px solid #cbd5e1',
                      fontSize: '0.92rem',
                      fontWeight: 600
                    }}
                  />
                </div>

                <div>
                  <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 700, fontSize: '0.82rem', color: '#334155' }}>
                    Market Exchange
                  </label>
                  <select
                    value={market}
                    onChange={(e) => setMarket(e.target.value)}
                    style={{
                      padding: '0.6rem 0.8rem',
                      width: '100%',
                      borderRadius: '8px',
                      border: '1px solid #cbd5e1',
                      fontSize: '0.92rem',
                      background: '#ffffff'
                    }}
                  >
                    <option value="NSE">NSE (India)</option>
                    <option value="BSE">BSE (India)</option>
                    <option value="Nasdaq">Nasdaq (US)</option>
                    <option value="NYSE">NYSE (US)</option>
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 700, fontSize: '0.82rem', color: '#334155' }}>
                    History Period
                  </label>
                  <select
                    value={period}
                    onChange={(e) => setPeriod(e.target.value)}
                    style={{
                      padding: '0.6rem 0.8rem',
                      width: '100%',
                      borderRadius: '8px',
                      border: '1px solid #cbd5e1',
                      fontSize: '0.92rem',
                      background: '#ffffff'
                    }}
                  >
                    <option value="1mo">1 Month (1mo)</option>
                    <option value="3mo">3 Months (3mo)</option>
                    <option value="6mo">6 Months (6mo)</option>
                    <option value="1y">1 Year (1y)</option>
                    <option value="2y">2 Years (2y)</option>
                  </select>
                </div>
              </div>

              <div>
  <button
    type="submit"
    disabled={researchLoading}
    style={{
      padding: '0.7rem 1.5rem',
      background: 'var(--brand-primary)',
      color: '#ffffff',
      border: 'none',
      borderRadius: '8px',
      cursor: 'pointer',
      fontWeight: 700,
      fontSize: '0.92rem'
    }}
  >
    {researchLoading ? 'Analyzing Stock...' : '🚀 Analyze Stock'}
  </button>
</div>
</form>

            {/* AGENT SELECTOR STRIP */}
            {(activeResult || fundamentalData || ticker.trim()) && (
              <div
                className="stockens-card"
                style={{
                  padding: '0.9rem 1.25rem',
                  marginBottom: '1.5rem',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: '0.75rem'
                }}
              >
                <div>
                  <span style={{ fontWeight: 700, fontSize: '0.92rem', color: '#0f172a' }}>
                    🤖 Choose View / Agent
                  </span>
                  <span style={{ marginLeft: '0.5rem', fontSize: '0.82rem', color: 'var(--text-faint)' }}>
                    Switch between live overview and multiple agents
                  </span>
                </div>

                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    onClick={() => setActiveAgentView('overview')}
                    style={{
                      padding: '0.5rem 0.95rem',
                      borderRadius: '8px',
                      border: activeAgentView === 'overview' ? '1px solid var(--brand-primary)' : '1px solid var(--border-soft)',
                      cursor: 'pointer',
                      fontWeight: 700,
                      fontSize: '0.85rem',
                      background: activeAgentView === 'overview' ? 'var(--brand-primary)' : '#f8fafc',
                      color: activeAgentView === 'overview' ? '#ffffff' : '#334155'
                    }}
                  >
                    📊 Company & Market Overview
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setActiveAgentView('fundamentals');
                      const target = (ticker.trim() || activeResult?.ticker || fundamentalData?.ticker || '').toUpperCase();
                      if (target && fundamentalData?.ticker !== target) {
                        fetchFundamentalAnalysis(target, activeResult?.market || market);
                      }
                    }}
                    style={{
                      padding: '0.5rem 0.95rem',
                      borderRadius: '8px',
                      border: activeAgentView === 'fundamentals' ? '1px solid var(--accent-mint)' : '1px solid var(--border-soft)',
                      cursor: 'pointer',
                      fontWeight: 700,
                      fontSize: '0.85rem',
                      background: activeAgentView === 'fundamentals' ? 'var(--accent-mint)' : '#f8fafc',
                      color: activeAgentView === 'fundamentals' ? '#ffffff' : '#334155'
                    }}
                  >
                    🧭 Fundamental Analysis Agent
                  </button>
                  
<button
  type="button"
  onClick={() => {
    const target = (ticker.trim() || activeResult?.ticker || fundamentalData?.ticker || '').toUpperCase();
    const targetMkt = activeResult?.market || fundamentalData?.market || market;
    setActiveAgentView('prediction');
    if (target && predictionData?.ticker !== target) {
      fetchTrendPrediction(target, targetMkt);
    }
  }}
  style={{
    padding: '0.5rem 0.95rem',
    borderRadius: '8px',
    border: activeAgentView === 'prediction' ? '1px solid #0284c7' : '1px solid var(--border-soft)',
    cursor: 'pointer',
    fontWeight: 700,
    fontSize: '0.85rem',
    background: activeAgentView === 'prediction' ? '#0284c7' : '#f8fafc',
    color: activeAgentView === 'prediction' ? '#ffffff' : '#334155'
  }}
>
  📈 Technical & ML Prediction
</button>

<button
  type="button"
  onClick={() => {
    const target = (ticker.trim() || activeResult?.ticker || fundamentalData?.ticker || predictionData?.ticker || '').toUpperCase();
    const targetMkt = activeResult?.market || fundamentalData?.market || predictionData?.market || market;
    setActiveAgentView('news');
    if (target && newsData?.ticker !== target) {
      fetchNewsSentiment(target, targetMkt);
    }
  }}
  style={{
    padding: '0.5rem 0.95rem',
    borderRadius: '8px',
    border: activeAgentView === 'news' ? '1px solid #7c3aed' : '1px solid var(--border-soft)',
    cursor: 'pointer',
    fontWeight: 700,
    fontSize: '0.85rem',
    background: activeAgentView === 'news' ? '#7c3aed' : '#f8fafc',
    color: activeAgentView === 'news' ? '#ffffff' : '#334155'
  }}
>
  📰 News & Sentiment Agent
</button>

<button
  type="button"
  onClick={() => {
    setActiveAgentView('risk');
    if (!riskData || riskData.ticker !== ticker.trim().toUpperCase()) {
      fetchRiskAnalysis();
    }
  }}
  style={{
    padding: '0.65rem 1rem',
    borderRadius: '10px',
    border: activeAgentView === 'risk' ? '1px solid #4f46e5' : '1px solid var(--border-soft)',
    background: activeAgentView === 'risk' ? 'linear-gradient(135deg, #4f46e5, #6366f1)' : 'var(--bg-subtle)',
    color: activeAgentView === 'risk' ? '#ffffff' : 'var(--text-main)',
    fontWeight: 700,
    fontSize: '0.84rem',
    cursor: 'pointer'
  }}
>
  🛡️ Risk Analysis Agent
</button>

<button
  type="button"
  onClick={() => setActiveAgentView("supervisor")}
  style={{
    padding: "0.65rem 1rem",
    borderRadius: "10px",
    border:
      activeAgentView === "supervisor"
        ? "1px solid #4446e5"
        : "1px solid var(--border-soft)",
    background:
      activeAgentView === "supervisor"
        ? "linear-gradient(135deg, #4f46e5, #6366f1)"
        : "var(--bg-subtle)",
    color:
      activeAgentView === "supervisor" ? "#ffffff" : "var(--text-main)",
    fontWeight: 700,
    fontSize: "0.84rem",
    cursor: "pointer",
  }}
>
  🎛️ Supervisor Agent
</button>
                </div>
              </div>
            )}

            {/* VIEW 1: DEDICATED FUNDAMENTAL ANALYSIS AGENT */}
            {activeAgentView === 'fundamentals' && (
              <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1.15rem' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 800 }}>
                        🧭 Fundamental Analysis{currentFundTicker ? `: ${currentFundTicker}` : ''}
                      </h2>
                      <span style={{ background: 'var(--accent-mint-soft)', color: 'var(--accent-mint)', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.55rem', borderRadius: '999px' }}>
                        Agent Active
                      </span>
                    </div>
                    <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.83rem', color: 'var(--text-faint)' }}>
                      Market: <strong>{currentFundMarket}</strong>
                      {fundamentalData?.as_of_date ? ` · As of ${fundamentalData.as_of_date}` : ''}
                      {fundamentalData?.source ? ` · ${fundamentalData.source}` : ''}
                    </p>
                  </div>

                  {currentFundTicker && (
                    <button
                      type="button"
                      onClick={() => fetchFundamentalAnalysis(currentFundTicker, currentFundMarket)}
                      disabled={fundamentalLoading}
                      style={{
                        padding: '0.45rem 0.9rem',
                        background: '#f8fafc',
                        color: '#0f172a',
                        border: '1px solid var(--border-soft)',
                        borderRadius: '8px',
                        cursor: 'pointer',
                        fontSize: '0.82rem',
                        fontWeight: 700
                      }}
                    >
                      {fundamentalLoading ? 'Refreshing...' : '↻ Refresh Agent'}
                    </button>
                  )}
                </div>

                {fundamentalError && (
                  <div style={{ color: '#b91c1c', background: '#fef2f2', border: '1px solid #fecaca', padding: '0.8rem', borderRadius: '8px', fontSize: '0.88rem' }}>
                    {fundamentalError}
                  </div>
                )}

                {!fundamentalData && !fundamentalLoading && !fundamentalError && (
                  <div style={{ background: '#f8fafc', border: '1px dashed #cbd5e1', borderRadius: '10px', padding: '1.25rem', color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Pick a ticker like <strong>TCS</strong>, <strong>INFY</strong>, or <strong>RELIANCE</strong> above and click <strong>Run Fundamental Agent</strong> to inspect valuation, profitability, peers, and data-quality flags.
                  </div>
                )}

                {fundamentalData && (
                  <div>
                    {/* Investment Takeaway Callout */}
                    {fundamentalData.investment_takeaway && (
                      <div
                        style={{
                          background: 'linear-gradient(135deg, #eef2ff 0%, #f0fdf4 100%)',
                          border: '1px solid #c7d2fe',
                          borderRadius: '12px',
                          padding: '1.1rem 1.25rem',
                          marginBottom: '1.25rem'
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.35rem' }}>
                          <span style={{ background: 'var(--brand-primary)', color: '#fff', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                            {fundamentalData.investment_takeaway.stance}
                          </span>
                        </div>
                        <p style={{ margin: '0 0 0.35rem 0', color: '#0f172a', fontWeight: 700, fontSize: '0.96rem' }}>
                          {fundamentalData.investment_takeaway.one_liner}
                        </p>
                        <p style={{ margin: '0 0 0.4rem 0', fontSize: '0.88rem', color: '#334155' }}>
                          {fundamentalData.investment_takeaway.action_guidance}
                        </p>
                        {fundamentalData.investment_takeaway.disclaimer && (
                          <small style={{ color: '#64748b' }}>{fundamentalData.investment_takeaway.disclaimer}</small>
                        )}
                      </div>
                    )}

                    {/* 4 Core Pillars Grid */}
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '1rem', marginBottom: '1.25rem' }}>
                      <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', background: 'var(--bg-subtle)' }}>
                        <h4 style={{ margin: '0 0 0.55rem 0', fontSize: '0.92rem', color: '#0f172a' }}>1. Revenue & Earnings</h4>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}><strong>Revenue:</strong> {formatNumber(fundamentalData.revenue_and_earnings?.latest_revenue)}</p>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}><strong>Net Income:</strong> {formatNumber(fundamentalData.revenue_and_earnings?.latest_net_income)}</p>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}>
                          <strong>Turnover Proxy:</strong> {formatNumber(fundamentalData.revenue_and_earnings?.turnover_proxy?.latest_turnover, 0)} ({formatPct(fundamentalData.revenue_and_earnings?.turnover_proxy?.turnover_change_pct, true)})
                        </p>
                        <p style={{ margin: '0.55rem 0 0 0', fontSize: '0.8rem', color: '#475569' }}>{fundamentalData.revenue_and_earnings?.summary}</p>
                      </div>

                      <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', background: 'var(--bg-subtle)' }}>
                        <h4 style={{ margin: '0 0 0.55rem 0', fontSize: '0.92rem', color: '#0f172a' }}>2. Profitability</h4>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}>
                          <strong>Gross / Op / Net:</strong> {formatPct(fundamentalData.profitability?.gross_margin_pct)} / {formatPct(fundamentalData.profitability?.operating_margin_pct)} / {formatPct(fundamentalData.profitability?.net_margin_pct)}
                        </p>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}>
                          <strong>Close vs Prev Close:</strong> {formatPct(fundamentalData.profitability?.price_change_vs_prev_close_pct, true)}
                        </p>
                        <p style={{ margin: '0.55rem 0 0 0', fontSize: '0.8rem', color: '#475569' }}>{fundamentalData.profitability?.summary}</p>
                      </div>

                      <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', background: 'var(--bg-subtle)' }}>
                        <h4 style={{ margin: '0 0 0.55rem 0', fontSize: '0.92rem', color: '#0f172a' }}>3. Debt & Stability</h4>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}><strong>Debt / Equity:</strong> {formatNumber(fundamentalData.debt_and_stability?.debt_to_equity)}</p>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}>
                          <strong>VWAP / %Deliverble:</strong> {formatNumber(fundamentalData.debt_and_stability?.trading_stability_context?.vwap)} / {formatPct(fundamentalData.debt_and_stability?.trading_stability_context?.deliverable_pct)}
                        </p>
                        <p style={{ margin: '0.55rem 0 0 0', fontSize: '0.8rem', color: '#475569' }}>{fundamentalData.debt_and_stability?.summary}</p>
                      </div>

                      <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', background: 'var(--bg-subtle)' }}>
                        <h4 style={{ margin: '0 0 0.55rem 0', fontSize: '0.92rem', color: '#0f172a' }}>4. Valuation & Ratios</h4>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}><strong>P/E Ratio:</strong> {formatNumber(fundamentalData.valuation_and_ratios?.pe_ratio)}</p>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}><strong>P/B Ratio:</strong> {formatNumber(fundamentalData.valuation_and_ratios?.pb_ratio)}</p>
                        <p style={{ margin: '0.2rem 0', fontSize: '0.86rem' }}><strong>ROE:</strong> {formatPct(fundamentalData.valuation_and_ratios?.roe_pct)}</p>
                        <p style={{ margin: '0.55rem 0 0 0', fontSize: '0.8rem', color: '#475569' }}>{fundamentalData.valuation_and_ratios?.summary}</p>
                      </div>
                    </div>

                    {/* 5. Historical Comparison */}
                    {fundamentalData.historical_comparison && (
                      <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1.25rem' }}>
                        <h4 style={{ margin: '0 0 0.45rem 0', fontSize: '0.95rem' }}>5. Historical Performance Comparison</h4>
                        <p style={{ margin: '0 0 0.65rem 0', fontSize: '0.86rem', color: '#334155' }}>
                          {fundamentalData.historical_comparison.summary}
                        </p>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', fontSize: '0.84rem', background: '#f8fafc', padding: '0.65rem 0.85rem', borderRadius: '8px' }}>
                          <span><strong>Records:</strong> {fundamentalData.historical_comparison.records_analyzed}</span>
                          <span><strong>Latest Close:</strong> {formatNumber(fundamentalData.historical_comparison.close_comparison?.latest_close)}</span>
                          <span><strong>vs 20d Avg:</strong> {formatPct(fundamentalData.historical_comparison.close_comparison?.vs_20d_avg_pct, true)}</span>
                          <span><strong>vs All-Time Avg:</strong> {formatPct(fundamentalData.historical_comparison.close_comparison?.vs_all_time_avg_pct, true)}</span>
                          <span><strong>Turnover vs 20d:</strong> {formatPct(fundamentalData.historical_comparison.turnover_comparison?.vs_20d_avg_pct, true)}</span>
                        </div>
                      </div>
                    )}

                    {/* 6. Peer Comparison */}
                    {fundamentalData.peer_comparison && (
                      <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1.25rem' }}>
                        <h4 style={{ margin: '0 0 0.45rem 0', fontSize: '0.95rem' }}>6. Peer Comparison</h4>
                        <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.86rem', color: '#334155' }}>
                          {fundamentalData.peer_comparison.summary}
                        </p>
                        {fundamentalData.peer_comparison.peers?.length > 0 && (
                          <div style={{ overflowX: 'auto' }}>
                            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                              <thead>
                                <tr style={{ background: '#f8fafc', textAlign: 'left', color: '#475569' }}>
                                  <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>Peer</th>
                                  <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>As Of</th>
                                  <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>Latest Close</th>
                                  <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>% Change</th>
                                  <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>%Deliverble</th>
                                </tr>
                              </thead>
                              <tbody>
                                {fundamentalData.peer_comparison.peers.map((peer, i) => (
                                  <tr key={i} style={{ borderBottom: '1px solid #f1f5f9' }}>
                                    <td style={{ padding: '8px 10px', fontWeight: 700 }}>{peer.peer_symbol}</td>
                                    <td style={{ padding: '8px 10px', color: '#64748b' }}>{peer.as_of_date || 'N/A'}</td>
                                    <td style={{ padding: '8px 10px' }}>{formatNumber(peer.latest_close)}</td>
                                    <td style={{ padding: '8px 10px', fontWeight: 600, color: Number(peer.change_vs_prev_close_pct) >= 0 ? '#059669' : '#dc2626' }}>
                                      {formatPct(peer.change_vs_prev_close_pct, true)}
                                    </td>
                                    <td style={{ padding: '8px 10px' }}>{formatPct(peer.deliverable_pct)}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>
                    )}

                    {/* 7. Missing or Inconsistent Data */}
                    {fundamentalData.data_quality_issues && (
                      <div style={{ border: '1px solid #fde68a', background: 'var(--accent-amber-soft)', borderRadius: '10px', padding: '1rem' }}>
                        <h4 style={{ margin: '0 0 0.45rem 0', color: '#92400e', fontSize: '0.92rem' }}>7. Data Quality & Missing Fields</h4>
                        <ul style={{ margin: '0 0 0.45rem 0', paddingLeft: '1.2rem', fontSize: '0.84rem', color: '#78350f' }}>
                          {(fundamentalData.data_quality_issues.issues || []).map((issue, idx) => (
                            <li key={idx} style={{ marginBottom: '0.2rem' }}>{issue}</li>
                          ))}
                        </ul>
                        {fundamentalData.data_quality_issues.missing_fundamental_fields?.length > 0 && (
                          <div style={{ fontSize: '0.8rem', color: '#92400e' }}>
                            <strong>Missing Fundamental Fields:</strong> {fundamentalData.data_quality_issues.missing_fundamental_fields.join(', ')}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </section>
            )}

{/* VIEW 2: DEDICATED PREDICTION ANALYSIS AGENT */}
{activeAgentView === 'prediction' && (
  <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
      <div>
        <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 800, color: '#0f172a' }}>
          📈 Technical & ML Trend Prediction{(predictionData?.ticker || currentFundTicker) ? `: ${predictionData?.ticker || currentFundTicker}` : ''}
        </h2>
        <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.82rem', color: 'var(--text-muted)' }}>
          {predictionData?.model || 'HistGradientBoostingClassifier (Trained on NSE Equity Features)'}
        </p>
      </div>
      {(predictionData?.ticker || currentFundTicker) && (
        <button
          type="button"
          onClick={() => fetchTrendPrediction(predictionData?.ticker || currentFundTicker, predictionData?.market || currentFundMarket)}
          disabled={predictionLoading}
          style={{
            padding: '0.45rem 0.9rem',
            background: '#f8fafc',
            color: '#0f172a',
            border: '1px solid var(--border-soft)',
            borderRadius: '8px',
            cursor: 'pointer',
            fontSize: '0.82rem',
            fontWeight: 700
          }}
        >
          {predictionLoading ? 'Running Model...' : '↻ Re-run Model'}
        </button>
      )}
    </div>

    {predictionError && (
      <div style={{ color: '#b91c1c', background: '#fef2f2', border: '1px solid #fecaca', padding: '0.85rem', borderRadius: '8px', fontSize: '0.88rem', marginBottom: '1rem' }}>
        ⚠️ {predictionError}
      </div>
    )}

    {predictionLoading && (
      <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Running HistGradientBoosting inference on latest market data...</p>
    )}

    {!predictionLoading && !predictionData && !predictionError && (
      <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
        Enter a ticker above and click <strong>🚀 Analyze Stock</strong>, or click <strong>↻ Re-run Model</strong> to generate a directional prediction.
      </p>
    )}

    {predictionData && !predictionLoading && (
      <div>
        {typeof HistoricalPriceChart === 'function' && (
          <HistoricalPriceChart
            ohlcvData={ohlcvData}
            currency={
              predictionData?.market === 'NSE' || predictionData?.market === 'BSE'
                ? '₹'
                : '$'
            }
            ticker={predictionData?.ticker || activeResult?.ticker}
          />
        )}

        {/* 1. ML Prediction KPI Cards */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
            gap: '1rem',
            marginBottom: '1rem'
          }}
        >
          <div
            style={{
              background: predictionData.target_up === 1 ? '#ecfdf5' : '#fef2f2',
              border: `1px solid ${predictionData.target_up === 1 ? '#a7f3d0' : '#fecaca'}`,
              borderRadius: '10px',
              padding: '1rem'
            }}
          >
            <div style={{ fontSize: '0.75rem', color: '#475569', fontWeight: 700, letterSpacing: '0.03em' }}>
              PREDICTED TREND
            </div>
            <div
              style={{
                fontSize: '1.3rem',
                fontWeight: 800,
                marginTop: '0.25rem',
                color: predictionData.target_up === 1 ? '#047857' : '#b91c1c'
              }}
            >
              {predictionData.prediction}
            </div>
            <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>
              {predictionData.direction}
            </div>
          </div>

          <div
            style={{
              background: 'var(--bg-subtle)',
              border: '1px solid var(--border-soft)',
              borderRadius: '10px',
              padding: '1rem'
            }}
          >
            <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>
              UPWARD PROBABILITY
            </div>
            <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>
              {predictionData.confidence != null ? `${predictionData.confidence}%` : 'N/A'}
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
              Bullish class probability
            </div>
          </div>

          <div
            style={{
              background: 'var(--bg-subtle)',
              border: '1px solid var(--border-soft)',
              borderRadius: '10px',
              padding: '1rem'
            }}
          >
            <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>
              LATEST CLOSE ({predictionData.market})
            </div>
            <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>
              {predictionData.latest_close != null
                ? `${predictionData.market === 'NSE' || predictionData.market === 'BSE' ? '₹' : '$'}${predictionData.latest_close}`
                : 'N/A'}
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
              Latest daily session
            </div>
          </div>
        </div>

        {/* 2. Section 4 Technical Analysis Breakdown */}
        {predictionData.technical && (
          <>
            <div
              style={{
                marginTop: '1rem',
                marginBottom: '1rem',
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
                gap: '1rem'
              }}
            >
              <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.5rem' }}>
                  Moving Averages & Trend
                </div>
                <div style={{ fontSize: '0.84rem', color: '#334155', lineHeight: 1.6 }}>
                  <div><strong>Trend Signal:</strong> {predictionData.technical.trend_signal}</div>
                  <div><strong>SMA (20 / 50):</strong> {predictionData.technical.moving_averages?.sma_20 ?? 'N/A'} / {predictionData.technical.moving_averages?.sma_50 ?? 'N/A'}</div>
                  <div><strong>EMA (12 / 26):</strong> {predictionData.technical.moving_averages?.ema_12 ?? 'N/A'} / {predictionData.technical.moving_averages?.ema_26 ?? 'N/A'}</div>
                  <div><strong>20D / 60D Return:</strong> {predictionData.technical.price_trend?.return_20d_pct ?? 'N/A'}% / {predictionData.technical.price_trend?.return_60d_pct ?? 'N/A'}%</div>
                </div>
              </div>

              <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.5rem' }}>
                  Momentum & Volatility
                </div>
                <div style={{ fontSize: '0.84rem', color: '#334155', lineHeight: 1.6 }}>
                  <div><strong>RSI (14):</strong> {predictionData.technical.momentum?.rsi_14 ?? 'N/A'}</div>
                  <div><strong>MACD / Signal:</strong> {predictionData.technical.momentum?.macd ?? 'N/A'} / {predictionData.technical.momentum?.macd_signal ?? 'N/A'}</div>
                  <div><strong>MACD Histogram:</strong> {predictionData.technical.momentum?.macd_histogram ?? predictionData.technical.macd?.histogram ?? 'N/A'}</div>
                  <div style={{ marginTop: '0.35rem' }}>
                    <strong>Annualized Volatility Scale:</strong>
                    <VolatilityScale volatilityPct={predictionData.technical.volatility?.annualized_volatility_pct} />
                  </div>
                </div>
              </div>

              <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.5rem' }}>
                  Predefined Technical Conditions
                </div>
                <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.83rem', color: '#334155', lineHeight: 1.55 }}>
                  {(predictionData.technical.technical_conditions || []).map((cond, i) => (
                    <li key={i}>{cond}</li>
                  ))}
                </ul>
              </div>
            </div>

            <MacdHistogram
              ohlcvData={ohlcvData}
              ticker={predictionData?.ticker || activeResult?.ticker}
              fallbackValue={
                predictionData.technical.momentum?.macd_histogram ??
                predictionData.technical.macd?.histogram
              }
            />
          </>
        )}

        {/* 3. Research Disclaimer */}
        <div
          style={{
            background: '#f8fafc',
            border: '1px solid var(--border-soft)',
            borderRadius: '8px',
            padding: '0.75rem 1rem',
            fontSize: '0.82rem',
            color: '#475569'
          }}
        >
          Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.
        </div>
      </div>
    )}
  </section>
)}

{/* VIEW 4: DEDICATED NEWS & SENTIMENT ANALYSIS AGENT */}
{activeAgentView === 'news' && (
  <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
      <div>
        <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 800, color: '#0f172a' }}>
          📰 News & Sentiment Analysis{(newsData?.ticker || currentFundTicker) ? `: ${newsData?.ticker || currentFundTicker}` : ''}
        </h2>
        <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.82rem', color: 'var(--text-muted)' }}>
          Financial headlines, corporate announcements, event extraction & conflict detection
        </p>
      </div>

      {(newsData?.ticker || currentFundTicker) && (
        <button
          type="button"
          onClick={() => fetchNewsSentiment(newsData?.ticker || currentFundTicker, newsData?.market || currentFundMarket)}
          disabled={newsLoading}
          style={{
            padding: '0.45rem 0.9rem',
            background: '#f8fafc',
            color: '#0f172a',
            border: '1px solid var(--border-soft)',
            borderRadius: '8px',
            cursor: 'pointer',
            fontSize: '0.82rem',
            fontWeight: 700
          }}
        >
          {newsLoading ? 'Scanning Feeds...' : '↻ Refresh News'}
        </button>
      )}
    </div>

    {newsError && (
      <div style={{ color: '#b91c1c', background: '#fef2f2', border: '1px solid #fecaca', padding: '0.85rem', borderRadius: '8px', fontSize: '0.88rem', marginBottom: '1rem' }}>
        ⚠️ {newsError}
      </div>
    )}

    {newsLoading && (
      <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
        Fetching recent financial news and classifying corporate events & sentiment...
      </p>
    )}

    {!newsLoading && !newsData && !newsError && (
      <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
        Enter a ticker above and click <strong>🚀 Analyze Stock</strong>, or click <strong>↻ Refresh News</strong> to analyze recent coverage.
      </p>
    )}

    {newsData && !newsLoading && (
      <>
        {/* 1. Sentiment Summary KPIs */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
          <div
            style={{
              background:
                newsData.overall_sentiment === 'Positive'
                  ? '#ecfdf5'
                  : newsData.overall_sentiment === 'Negative'
                  ? '#fef2f2'
                  : '#f8fafc',
              border: `1px solid ${
                newsData.overall_sentiment === 'Positive'
                  ? '#a7f3d0'
                  : newsData.overall_sentiment === 'Negative'
                  ? '#fecaca'
                  : 'var(--border-soft)'
              }`,
              borderRadius: '10px',
              padding: '1rem'
            }}
          >
            <div style={{ fontSize: '0.75rem', color: '#475569', fontWeight: 700, letterSpacing: '0.03em' }}>
              OVERALL SENTIMENT
            </div>
            <div
              style={{
                fontSize: '1.3rem',
                fontWeight: 800,
                marginTop: '0.25rem',
                color:
                  newsData.overall_sentiment === 'Positive'
                    ? '#047857'
                    : newsData.overall_sentiment === 'Negative'
                    ? '#b91c1c'
                    : '#334155'
              }}
            >
              {newsData.overall_sentiment}
            </div>
            <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>
              Net polarity: {newsData.sentiment_score >= 0 ? '+' : ''}{newsData.sentiment_score}
            </div>
          </div>

          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>
              SENTIMENT SPLIT
            </div>
            <div style={{ fontSize: '1.05rem', fontWeight: 800, marginTop: '0.3rem', color: '#0f172a' }}>
              <span style={{ color: '#047857' }}>{newsData.sentiment_breakdown?.positive ?? 0} Pos</span> ·{' '}
              <span style={{ color: '#475569' }}>{newsData.sentiment_breakdown?.neutral ?? 0} Neu</span> ·{' '}
              <span style={{ color: '#b91c1c' }}>{newsData.sentiment_breakdown?.negative ?? 0} Neg</span>
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
              Across {newsData.sentiment_breakdown?.total_articles ?? 0} retrieved articles
            </div>
          </div>

          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>
              ANNOUNCEMENTS & EVENTS
            </div>
            <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>
              {(newsData.company_announcements || []).length} / {(newsData.corporate_events || []).length}
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
              Official filings/releases · Key events
            </div>
          </div>
        </div>

        {/* 2. Executive Summary */}
        <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem', fontSize: '0.86rem', color: '#1e293b', lineHeight: 1.55 }}>
          <strong>Agent Synthesis:</strong> {newsData.executive_summary}
        </div>

        {/* 2B. Corporate Events Summary (Subtask 3) */}
<div
  style={{
    background: '#eff6ff',
    border: '1px solid #bfdbfe',
    borderRadius: '10px',
    padding: '0.95rem 1rem',
    marginBottom: '1rem',
    fontSize: '0.86rem',
    color: '#1e3a8a',
    lineHeight: 1.55
  }}
>
  <div style={{ fontWeight: 800, marginBottom: '0.25rem' }}>
    📋 Corporate Events Summary
  </div>
  <div>{newsData.corporate_events_summary}</div>
</div>

        {/* 3. Conflicting Reports & Uncertainty Alerts */}
        {(newsData.conflicting_and_uncertain || []).length > 0 && (
          <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem' }}>
            <div style={{ fontSize: '0.82rem', fontWeight: 800, color: '#92400e', marginBottom: '0.4rem' }}>
              ⚠️ Conflicting Reports & Uncertainty Flags
            </div>
            <ul style={{ margin: 0, paddingLeft: '1.15rem', fontSize: '0.82rem', color: '#78350f', lineHeight: 1.55 }}>
              {newsData.conflicting_and_uncertain.map((flag, idx) => (
                <li key={idx}>{flag}</li>
              ))}
            </ul>
          </div>
        )}

{/* 3B. Subtask 4: Earnings, Acquisitions & Regulatory Identification */}
{newsData.identified_events && (
  <div
    style={{
      background: '#f8fafc',
      border: '1px solid var(--border-soft)',
      borderRadius: '10px',
      padding: '1rem',
      marginBottom: '1rem'
    }}
  >
    <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.65rem' }}>
      🎯 Identified Catalysts: Earnings, Acquisitions & Regulatory
    </div>

    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '0.85rem' }}>
      {[
        { key: 'earnings', label: '📊 Earnings Announcements', empty: 'No earnings items identified.' },
        { key: 'acquisitions', label: '🤝 Acquisitions & Deals', empty: 'No acquisition items identified.' },
        { key: 'regulatory', label: '⚖️ Regulatory Developments', empty: 'No regulatory items identified.' }
      ].map((bucket) => {
        const items = newsData.identified_events?.[bucket.key] || [];
        return (
          <div
            key={bucket.key}
            style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '8px',
              padding: '0.75rem'
            }}
          >
            <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#1e293b', marginBottom: '0.4rem' }}>
              {bucket.label} ({items.length})
            </div>
            {items.length === 0 ? (
              <div style={{ fontSize: '0.78rem', color: 'var(--text-faint)' }}>{bucket.empty}</div>
            ) : (
              <ul style={{ margin: 0, paddingLeft: '1rem', fontSize: '0.8rem', color: '#334155', lineHeight: 1.45 }}>
                {items.slice(0, 4).map((it, i) => (
                  <li key={i} style={{ marginBottom: '0.3rem' }}>
                    {it.url ? (
                      <a href={it.url} target="_blank" rel="noreferrer" style={{ color: '#0f172a', fontWeight: 600, textDecoration: 'none' }}>
                        {it.title} ↗
                      </a>
                    ) : (
                      <span style={{ fontWeight: 600 }}>{it.title}</span>
                    )}{' '}
                    <span style={{ fontSize: '0.72rem', color: '#64748b' }}>({it.sentiment} · {it.published_at})</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        );
      })}
    </div>
  </div>
)}

        {/* 4. Corporate Events & Official Announcements Grid */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
            <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.55rem' }}>
              🏛️ Official Company & Regulatory Announcements
            </div>
            {(newsData.company_announcements || []).length === 0 ? (
              <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                No formal corporate or regulatory announcements detected in current headlines.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                {newsData.company_announcements.map((ann, i) => (
                  <div key={i} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '0.65rem' }}>
                    <div style={{ fontSize: '0.72rem', fontWeight: 700, color: '#6d28d9', marginBottom: '0.2rem' }}>
                      {ann.event_type} · {ann.sentiment}
                    </div>
                    {ann.url ? (
                      <a href={ann.url} target="_blank" rel="noreferrer" style={{ fontSize: '0.83rem', fontWeight: 700, color: '#0f172a', textDecoration: 'none' }}>
                        {ann.title} ↗
                      </a>
                    ) : (
                      <div style={{ fontSize: '0.83rem', fontWeight: 700, color: '#0f172a' }}>{ann.title}</div>
                    )}
                    <div style={{ fontSize: '0.73rem', color: 'var(--text-faint)', marginTop: '0.25rem' }}>
                      {ann.publisher} · {ann.published_at}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
            <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.55rem' }}>
              📌 Key Corporate Events & Investor Impact
            </div>
            {(newsData.corporate_events || []).length === 0 ? (
              <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                No major earnings, M&A, or regulatory events categorized in current headlines.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                {newsData.corporate_events.map((ev, i) => (
                  <div key={i} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '0.65rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontWeight: 700, marginBottom: '0.2rem' }}>
                      <span style={{ color: '#0284c7' }}>{ev.category}</span>
                      <span style={{ color: ev.sentiment === 'Positive' ? '#047857' : ev.sentiment === 'Negative' ? '#b91c1c' : '#475569' }}>
                        {ev.sentiment}
                      </span>
                    </div>
                    <div style={{ fontSize: '0.83rem', fontWeight: 700, color: '#0f172a' }}>{ev.headline}</div>
                    <div style={{ fontSize: '0.76rem', color: '#475569', marginTop: '0.2rem' }}>{ev.why_it_matters}</div>
                    <div style={{ fontSize: '0.72rem', color: 'var(--text-faint)', marginTop: '0.2rem' }}>{ev.published_at}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* 5. Recent Financial News Feed with Sentiment Badges, Links & Dates */}
        <div style={{ marginBottom: '1rem' }}>
          <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.6rem' }}>
            🗞️ Retrieved Financial News & Citations
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
            {(newsData.articles || []).map((art, idx) => {
              const badgeBg =
                art.sentiment === 'Positive' ? '#ecfdf5' : art.sentiment === 'Negative' ? '#fef2f2' : '#f1f5f9';
              const badgeColor =
                art.sentiment === 'Positive' ? '#047857' : art.sentiment === 'Negative' ? '#b91c1c' : '#334155';

              return (
                <div
                  key={idx}
                  style={{
                    background: '#ffffff',
                    border: '1px solid var(--border-soft)',
                    borderRadius: '10px',
                    padding: '0.85rem 1rem'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.75rem', flexWrap: 'wrap' }}>
                    <div style={{ flex: 1, minWidth: '220px' }}>
                      {art.url ? (
                        <a
                          href={art.url}
                          target="_blank"
                          rel="noreferrer"
                          style={{ fontSize: '0.9rem', fontWeight: 700, color: '#0f172a', textDecoration: 'none' }}
                        >
                          {art.title} ↗
                        </a>
                      ) : (
                        <div style={{ fontSize: '0.9rem', fontWeight: 700, color: '#0f172a' }}>{art.title}</div>
                      )}
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', marginTop: '0.25rem' }}>
                        <strong>{art.publisher}</strong> ({art.feed_source}) · {art.published_at} · <span>{art.event_type}</span>
                      </div>
                    </div>

                    <span
                      style={{
                        fontSize: '0.75rem',
                        fontWeight: 800,
                        padding: '0.22rem 0.65rem',
                        borderRadius: '999px',
                        background: badgeBg,
                        color: badgeColor
                      }}
                    >
                      {art.sentiment}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* 6. Disclaimer */}
        <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '8px', padding: '0.75rem 1rem', fontSize: '0.82rem', color: '#475569' }}>
          {newsData.disclaimer}
        </div>
      </>
    )}
  </section>
)}

{/*VIEW 4: RISK ANALYSIS AGENT*/}
{activeAgentView === 'risk' && (
  <div className="stockens-card" style={{ padding: '1.35rem', marginTop: '1.25rem' }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
      <div>
        <h3 style={{ margin: 0, fontSize: '1.12rem', fontWeight: 800 }}>
          🛡️ Risk Analysis & Reliability Audit: {riskData?.ticker || ticker.toUpperCase()}
        </h3>
        <div style={{ fontSize: '0.8rem', color: 'var(--text-faint)', marginTop: '0.2rem' }}>
          Volatility, max drawdown, sector risks, cross-agent conflicts & scenario stress tests
        </div>
      </div>
      <button
        type="button"
        onClick={() => fetchRiskAnalysis()}
        disabled={riskLoading}
        style={{
          padding: '0.5rem 0.9rem',
          borderRadius: '8px',
          border: '1px solid var(--border-soft)',
          background: 'var(--bg-subtle)',
          color: 'var(--text-main)',
          fontWeight: 700,
          fontSize: '0.8rem',
          cursor: 'pointer'
        }}
      >
        {riskLoading ? 'Auditing Risk...' : '↻ Re-run Risk Audit'}
      </button>
    </div>

    {riskError && (
      <div style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '0.8rem 1rem', borderRadius: '10px', fontSize: '0.84rem', marginBottom: '1rem' }}>
        {riskError}
      </div>
    )}

    {riskLoading && (
      <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-muted)', fontSize: '0.9rem' }}>
        Computing historical volatility, maximum drawdown, and cross-agent risk conflicts...
      </div>
    )}

    {riskData && !riskLoading && (
      <>
        {/* 1. Top KPI Cards */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
          <div
            style={{
              background:
                riskData.overall_risk_level === 'High Risk'
                  ? '#fef2f2'
                  : riskData.overall_risk_level === 'Low Risk'
                  ? '#ecfdf5'
                  : '#fffbeb',
              border: '1px solid var(--border-soft)',
              borderRadius: '10px',
              padding: '1rem'
            }}
          >
            <div style={{ fontSize: '0.74rem', fontWeight: 700, color: '#475569' }}>OVERALL RISK LEVEL</div>
            <div style={{ fontSize: '1.28rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>
              {riskData.overall_risk_level}
            </div>
            <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>
              Composite Risk Score: {riskData.risk_score}/100
            </div>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
            <div style={{ fontSize: '0.74rem', fontWeight: 700, color: '#475569' }}>ANNUALIZED VOLATILITY</div>
            <div style={{ fontSize: '1.28rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>
              {riskData.volatility_analysis?.annualized_volatility_pct != null
                ? `${riskData.volatility_analysis.annualized_volatility_pct}%`
                : 'N/A'}
            </div>
            <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>
              {riskData.volatility_analysis?.volatility_regime} · 1D VaR95: {riskData.volatility_analysis?.var_95_daily_pct ?? 'N/A'}%
            </div>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
            <div style={{ fontSize: '0.74rem', fontWeight: 700, color: '#475569' }}>MAXIMUM DRAWDOWN</div>
            <div style={{ fontSize: '1.28rem', fontWeight: 800, marginTop: '0.25rem', color: '#b91c1c' }}>
              {riskData.drawdown_analysis?.max_drawdown_pct != null
                ? `${riskData.drawdown_analysis.max_drawdown_pct}%`
                : 'N/A'}
            </div>
            <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>
              {riskData.drawdown_analysis?.severity}
            </div>
          </div>
        </div>

        {/* 2. Executive Synthesis */}
        <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem', fontSize: '0.86rem', color: '#1e293b', lineHeight: 1.55 }}>
          <strong>Risk Agent Synthesis:</strong> {riskData.executive_summary}
        </div>

        {/* 3. Subtask 4: Conflicting Findings Across Agents */}
        <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem' }}>
          <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#92400e', marginBottom: '0.4rem' }}>
            ⚡ Cross-Agent Conflicts & Disagreements ({(riskData.conflicting_findings || []).length})
          </div>
          {(riskData.conflicting_findings || []).length === 0 ? (
            <div style={{ fontSize: '0.82rem', color: '#78350f' }}>
              No major contradictions detected across available Technical, Fundamental, and News signals.
            </div>
          ) : (
            <ul style={{ margin: 0, paddingLeft: '1.15rem', fontSize: '0.82rem', color: '#78350f', lineHeight: 1.5 }}>
              {riskData.conflicting_findings.map((c, idx) => (
                <li key={idx} style={{ marginBottom: '0.25rem' }}>
                  <strong>[{c.severity}] {c.pair}:</strong> {c.summary}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.55rem' }}>
    <div style={{ fontSize: '0.84rem', fontWeight: 800 }}>📉 Historical Volatility Breakdown</div>
    {riskData.volatility_analysis?.volatility_regime && (
      <span
        style={{
          fontSize: '0.72rem',
          fontWeight: 800,
          padding: '0.18rem 0.55rem',
          borderRadius: '999px',
          background:
            (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 40
              ? '#fef2f2'
              : (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 22
              ? '#fffbeb'
              : '#ecfdf5',
          color:
            (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 40
              ? '#b91c1c'
              : (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 22
              ? '#b45309'
              : '#047857'
        }}
      >
        {riskData.volatility_analysis.volatility_regime}
      </span>
    )}
  </div>

  {/* Visual Volatility Scale & 30D vs Full-Sample Comparison */}
  {riskData.volatility_analysis?.available && (() => {
    const annVol = Number(riskData.volatility_analysis?.annualized_volatility_pct ?? 0);
    const vol30d = Number(riskData.volatility_analysis?.volatility_30d_pct ?? annVol);
    const scaleMax = Math.max(60, Math.ceil(Math.max(annVol, vol30d) / 10) * 10);
    const annPos = Math.min(Math.max((annVol / scaleMax) * 100, 2), 98);
    const lowEndPct = (22 / scaleMax) * 100;
    const modWidthPct = ((40 - 22) / scaleMax) * 100;
    const highWidthPct = Math.max(0, 100 - lowEndPct - modWidthPct);

    return (
      <div style={{ background: '#ffffff', border: '1px solid var(--border-soft)', borderRadius: '8px', padding: '0.75rem', marginBottom: '0.65rem' }}>
        {/* 1. Regime Spectrum Scale */}
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontWeight: 700, color: '#64748b', marginBottom: '0.35rem' }}>
          <span>Volatility Regime Scale (0% – {scaleMax}%)</span>
          <span style={{ color: '#0f172a' }}>Annualized: {annVol.toFixed(2)}%</span>
        </div>

        <div style={{ position: 'relative', height: '14px', borderRadius: '999px', overflow: 'visible', display: 'flex', marginBottom: '0.35rem' }}>
          <div style={{ width: `${lowEndPct}%`, height: '100%', background: '#34d399', borderTopLeftRadius: '999px', borderBottomLeftRadius: '999px' }} title="Low Volatility (<22%)" />
          <div style={{ width: `${modWidthPct}%`, height: '100%', background: '#fbbf24' }} title="Moderate Volatility (22%–40%)" />
          <div style={{ width: `${highWidthPct}%`, height: '100%', background: '#f87171', borderTopRightRadius: '999px', borderBottomRightRadius: '999px' }} title="High Volatility (>40%)" />

          {/* Marker Pin */}
          <div
            style={{
              position: 'absolute',
              left: `${annPos}%`,
              top: '-4px',
              transform: 'translateX(-50%)',
              width: '4px',
              height: '22px',
              background: '#0f172a',
              borderRadius: '2px',
              boxShadow: '0 0 0 2px #ffffff'
            }}
          />
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.68rem', color: '#64748b', marginBottom: '0.65rem' }}>
          <span>Low (&lt;22%)</span>
          <span>Moderate (22–40%)</span>
          <span>High (&gt;40%)</span>
        </div>

        {/* 2. Full-Sample vs Recent 30-Day Comparison Bars */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', fontWeight: 700, marginBottom: '0.18rem' }}>
              <span>Full-Sample Annualized</span>
              <span>{annVol.toFixed(2)}%</span>
            </div>
            <div style={{ height: '7px', background: '#e2e8f0', borderRadius: '999px', overflow: 'hidden' }}>
              <div style={{ width: `${Math.min((annVol / scaleMax) * 100, 100)}%`, height: '100%', background: '#4f46e5', borderRadius: '999px' }} />
            </div>
          </div>

          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', fontWeight: 700, marginBottom: '0.18rem' }}>
              <span>Recent 30-Day Annualized</span>
              <span>{vol30d.toFixed(2)}%</span>
            </div>
            <div style={{ height: '7px', background: '#e2e8f0', borderRadius: '999px', overflow: 'hidden' }}>
              <div
                style={{
                  width: `${Math.min((vol30d / scaleMax) * 100, 100)}%`,
                  height: '100%',
                  background: vol30d > annVol ? '#ea580c' : '#059669',
                  borderRadius: '999px'
                }}
              />
            </div>
          </div>
        </div>

        {/* 3. Daily Return & VaR Pills */}
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.6rem', fontSize: '0.72rem' }}>
          <span style={{ background: '#f1f5f9', padding: '0.2rem 0.5rem', borderRadius: '6px', fontWeight: 700, color: '#334155' }}>
            Daily Std Dev: {riskData.volatility_analysis?.daily_std_pct ?? 'N/A'}%
          </span>
          <span style={{ background: '#fef2f2', padding: '0.2rem 0.5rem', borderRadius: '6px', fontWeight: 700, color: '#b91c1c' }}>
            95% 1-Day VaR: {riskData.volatility_analysis?.var_95_daily_pct ?? 'N/A'}%
          </span>
        </div>
      </div>
    );
  })()}

  <div style={{ fontSize: '0.82rem', lineHeight: 1.55, color: '#334155' }}>
    {riskData.volatility_analysis?.interpretation}
  </div>
</div>

        {/* 5. Subtask 3: Financial & Sector-Related Risks */}
        <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1rem' }}>
          <div style={{ fontSize: '0.85rem', fontWeight: 800, marginBottom: '0.6rem' }}>
            🏭 Financial & Sector-Related Risks ({riskData.sector || 'Sector'})
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '0.75rem' }}>
            {(riskData.financial_and_sector_risks || []).map((r, idx) => (
              <div key={idx} style={{ background: '#ffffff', border: '1px solid var(--border-soft)', borderRadius: '8px', padding: '0.75rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.3rem' }}>
                  <span>{r.type}</span>
                  <span>{r.severity}</span>
                </div>
                <div style={{ fontSize: '0.79rem', color: '#475569', lineHeight: 1.45 }}>{r.detail}</div>
              </div>
            ))}
          </div>
        </div>

        {/* 6. Subtask 6: Alternative Scenarios with Predictive Graphs & Click-to-Zoom */}
<div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1rem' }}>
  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.6rem' }}>
    <div style={{ fontSize: '0.85rem', fontWeight: 800 }}>
      🎲 Alternative 30-Day Scenarios
    </div>
    <span style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 600 }}>
      Interactive 30D trajectory preview
    </span>
  </div>

  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '0.75rem' }}>
    {(riskData.alternative_scenarios || []).map((sc, idx) => {
      const series = buildScenarioSeries(sc, idx);
      const isSelected = selectedScenarioIdx === idx;
      return (
        <div
          key={idx}
          role="button"
          tabIndex={0}
          onClick={() => setSelectedScenarioIdx(idx)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              setSelectedScenarioIdx(idx);
            }
          }}
          style={{
            background: '#ffffff',
            border: isSelected ? `2px solid ${series.investorDetails.accent}` : '1px solid var(--border-soft)',
            borderRadius: '10px',
            padding: '0.85rem',
            cursor: 'pointer',
            transition: 'transform 0.16s ease, box-shadow 0.16s ease',
            boxShadow: isSelected ? '0 10px 24px rgba(15, 23, 42, 0.14)' : 'none'
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.4rem' }}>
            <div style={{ fontSize: '0.82rem', fontWeight: 800 }}>{sc.scenario}</div>
            <span style={{ fontSize: '0.7rem', fontWeight: 700, color: series.investorDetails.accent }}>
              Zoom ↗
            </span>
          </div>

          <div style={{ fontSize: '0.92rem', fontWeight: 800, color: series.investorDetails.accent, margin: '0.25rem 0 0.45rem' }}>
            {sc.projected_move} · Est. {sc.probability_est}
          </div>

          <div style={{ background: 'var(--bg-subtle)', borderRadius: '8px', padding: '0.4rem 0.5rem', marginBottom: '0.5rem', border: '1px solid var(--border-soft)' }}>
            {renderScenarioMiniChart(series, 66, false)}
          </div>

          <div style={{ fontSize: '0.78rem', color: '#475569', lineHeight: 1.45 }}>{sc.trigger}</div>
        </div>
      );
    })}
  </div>
</div>

{/* Zoomed Scenario Spotlight Modal (Darkens Background + Detailed Investor View) */}
{selectedScenarioIdx !== null && (riskData.alternative_scenarios || [])[selectedScenarioIdx] && (() => {
  const sc = riskData.alternative_scenarios[selectedScenarioIdx];
  const series = buildScenarioSeries(sc, selectedScenarioIdx);
  const { investorDetails, points, currencySym, basePrice, targetPrice } = series;

  return (
    <div
      onClick={() => setSelectedScenarioIdx(null)}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        background: 'rgba(2, 6, 23, 0.78)',
        backdropFilter: 'blur(5px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1.25rem'
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="stockens-card"
        style={{
          width: '100%',
          maxWidth: '720px',
          maxHeight: '88vh',
          overflowY: 'auto',
          padding: '1.5rem',
          transform: 'scale(1.02)',
          transition: 'transform 0.18s ease',
          border: `2px solid ${investorDetails.accent}`,
          boxShadow: '0 25px 60px rgba(0, 0, 0, 0.55)'
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', marginBottom: '1rem' }}>
          <div>
            <span
              style={{
                display: 'inline-block',
                fontSize: '0.73rem',
                fontWeight: 800,
                padding: '0.2rem 0.65rem',
                borderRadius: '999px',
                background: 'var(--bg-subtle)',
                color: investorDetails.accent,
                border: `1px solid ${investorDetails.accent}`,
                marginBottom: '0.35rem'
              }}
            >
              {investorDetails.badge} · Est. Probability {sc.probability_est}
            </span>
            <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 800 }}>
              {sc.scenario} — {riskData.ticker || ticker.toUpperCase()}
            </h3>
            <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
              {investorDetails.impliedMove}
            </div>
          </div>

          <button
            type="button"
            onClick={() => setSelectedScenarioIdx(null)}
            style={{
              padding: '0.4rem 0.75rem',
              borderRadius: '8px',
              border: '1px solid var(--border-soft)',
              background: 'var(--bg-subtle)',
              color: 'var(--text-main)',
              fontWeight: 700,
              fontSize: '0.82rem',
              cursor: 'pointer'
            }}
          >
            ✕ Close
          </button>
        </div>

        {/* Enlarged Predictive Graph with Volatility Band */}
        <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.9rem 1rem', marginBottom: '1rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.76rem', color: 'var(--text-faint)', marginBottom: '0.45rem' }}>
            <span>30-Day Predictive Trajectory & Volatility Band</span>
            <span>
              Start: <strong>{currencySym}{basePrice.toFixed(2)}</strong> → Target: <strong>{currencySym}{targetPrice.toFixed(2)}</strong>
            </span>
          </div>
          {renderScenarioMiniChart(series, 140, true)}
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', color: 'var(--text-faint)', marginTop: '0.45rem' }}>
            <span>Day 0 ({points[0]?.day}d)</span>
            <span>Day 15 ({points[Math.floor(points.length / 2)]?.day}d)</span>
            <span>Day 30 ({points[points.length - 1]?.day}d)</span>
          </div>
        </div>

        {/* Detailed Investor Visualization Breakdown */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0.85rem' }}>
          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
            <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>🎯 Scenario Trigger & Setup</div>
            <div style={{ fontSize: '0.82rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>{sc.trigger}</div>
          </div>

          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
            <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>💼 Position Sizing & Risk Discipline</div>
            <div style={{ fontSize: '0.82rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>{investorDetails.positionGuide}</div>
          </div>

          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
            <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>✅ Confirmation Signals to Watch</div>
            <ul style={{ margin: 0, paddingLeft: '1.05rem', fontSize: '0.8rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>
              {investorDetails.confirmationSignals.map((sig, i) => (
                <li key={i} style={{ marginBottom: '0.2rem' }}>{sig}</li>
              ))}
            </ul>
          </div>

          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
            <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>🛑 What Invalidates This Scenario</div>
            <div style={{ fontSize: '0.82rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>{investorDetails.invalidationTrigger}</div>
          </div>
        </div>
      </div>
    </div>
  );
})()}

        {/* 7. Subtasks 5 & 7: Missing/Outdated Data & Model Limitations */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1rem' }}>
          <div style={{ background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: '10px', padding: '0.95rem 1rem' }}>
            <div style={{ fontSize: '0.83rem', fontWeight: 800, marginBottom: '0.4rem' }}>
              🕒 Missing or Outdated Information ({(riskData.missing_or_outdated_info || []).length})
            </div>
            {(riskData.missing_or_outdated_info || []).length === 0 ? (
              <div style={{ fontSize: '0.8rem' }}>All primary data feeds are fresh and complete.</div>
            ) : (
              <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.8rem', lineHeight: 1.5 }}>
                {riskData.missing_or_outdated_info.map((g, idx) => (
                  <li key={idx} style={{ marginBottom: '0.2rem' }}>{g}</li>
                ))}
              </ul>
            )}
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.95rem 1rem' }}>
            <div style={{ fontSize: '0.83rem', fontWeight: 800, marginBottom: '0.4rem' }}>
              ⚠️ Uncertainty & Model Limitations
            </div>
            <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.8rem', color: '#475569', lineHeight: 1.5 }}>
              {(riskData.uncertainty_and_limitations || []).map((lim, idx) => (
                <li key={idx} style={{ marginBottom: '0.2rem' }}>{lim}</li>
              ))}
            </ul>
          </div>
        </div>

        <div
  style={{
    background: '#fffbeb',
    border: '1px solid #fde68a',
    borderLeft: '4px solid #d97706',
    borderRadius: '8px',
    padding: '0.75rem 0.95rem',
    marginTop: '0.85rem',
    marginBottom: '0',
    fontSize: '0.8rem',
    lineHeight: 1.5,
    color: '#78350f'
  }}
>
  <strong>Note:</strong> An elevated risk score reflects price volatility, drawdown exposure, or cross-agent signal divergence—not an assessment that the security is unworthy of investment. Higher-risk assets may still present viable opportunities when paired with disciplined position sizing, an appropriate time horizon, and defined risk controls.
</div>
      </>
    )}
  </div>
)}

{/*VIEW 6: SUPERVISORY AGENT */}
{activeAgentView === "supervisor" && (
  <SupervisorAgentView
    defaultTicker={ticker}
    defaultMarket={market}
    token={localStorage.getItem("token") || ""}
  />
)}

            {/* VIEW 2: COMPANY & MARKET OVERVIEW */}
            {activeAgentView === 'overview' && activeResult && (
              <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
                {/* Top KPI Strip */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem', marginBottom: '1.25rem' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <h2 style={{ margin: 0, fontSize: '1.3rem', fontWeight: 800 }}>
                        {activeResult.company_name || activeResult.ticker}
                      </h2>
                      <span style={{ background: 'var(--brand-soft)', color: 'var(--brand-primary)', fontSize: '0.76rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                        {activeResult.ticker} · {activeResult.market}
                      </span>
                    </div>
                    <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.84rem', color: 'var(--text-faint)' }}>
                      Period: <strong>{activeResult.requested_period}</strong>
                      {activeResult.profile?.sector ? ` · ${activeResult.profile.sector}` : ''}
                    </p>
                  </div>

                  {activeResult.result_price !== null && activeResult.result_price !== undefined && (
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, textTransform: 'uppercase' }}>
                        Latest Close
                      </div>
                      <div style={{ fontSize: '1.55rem', fontWeight: 800, color: '#0f172a' }}>
                        {displayCurrency}{Number(activeResult.result_price).toFixed(2)}
                      </div>
                    </div>
                  )}
                </div>

                {/* Price Trend Chart */}
                <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 700 }}>Price Trend (Closing Price)</h3>
                {ohlcvData.length === 0 ? (
                  <p style={{ color: 'var(--text-faint)', fontSize: '0.9rem' }}>No chart data available.</p>
                ) : (
                  <div style={{ width: '100%', height: '290px', marginBottom: '1.75rem' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={ohlcvData}>
                        <defs>
                          <linearGradient id="stockensPriceGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.22} />
                            <stop offset="95%" stopColor="#4f46e5" stopOpacity={0.0} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="Date" tick={{ fontSize: 11, fill: '#64748b' }} />
                        <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11, fill: '#64748b' }} />
                        <Tooltip />
                        <Area
                          type="monotone"
                          dataKey="Close"
                          stroke="#4f46e5"
                          strokeWidth={2.2}
                          fillOpacity={1}
                          fill="url(#stockensPriceGrad)"
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {/* Company Profile Box */}
                {activeResult.profile && (
                  <div style={{ background: 'var(--bg-subtle)', padding: '1rem 1.15rem', borderRadius: '10px', border: '1px solid var(--border-soft)', marginBottom: '1.5rem' }}>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', fontSize: '0.84rem', marginBottom: '0.5rem', color: '#334155' }}>
                      <span><strong>Sector:</strong> {activeResult.profile.sector}</span>
                      <span><strong>Industry:</strong> {activeResult.profile.industry}</span>
                      {activeResult.profile.market_cap && (
                        <span><strong>Market Cap:</strong> {displayCurrency}{(activeResult.profile.market_cap / 1e9).toFixed(2)}B</span>
                      )}
                      {activeResult.profile.website && activeResult.profile.website !== 'N/A' && (
                        <span>
                          <strong>Website:</strong>{' '}
                          <a href={activeResult.profile.website} target="_blank" rel="noreferrer" style={{ color: 'var(--brand-primary)', fontWeight: 600 }}>
                            {activeResult.profile.website}
                          </a>
                        </span>
                      )}
                    </div>
                    <p style={{ margin: 0, fontSize: '0.88rem', color: '#475569', lineHeight: '1.55' }}>
                      {activeResult.profile.summary}
                    </p>
                  </div>
                )}

                {/* OHLCV Table */}
                <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 700 }}>OHLCV Historical Data</h3>
                {ohlcvData.length === 0 ? (
                  <p style={{ color: 'var(--text-faint)' }}>No OHLCV records available for this query yet.</p>
                ) : (
                  <div style={{ maxHeight: '280px', overflowY: 'auto', border: '1px solid var(--border-soft)', borderRadius: '10px', marginBottom: '1.75rem' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.86rem' }}>
                      <thead>
                        <tr style={{ background: '#f8fafc', textAlign: 'left', color: '#475569', position: 'sticky', top: 0 }}>
                          <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Date</th>
                          <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Open</th>
                          <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>High</th>
                          <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Low</th>
                          <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Close</th>
                          <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Volume</th>
                        </tr>
                      </thead>
                      <tbody>
                        {ohlcvData.map((row, index) => (
                          <tr key={index} style={{ borderBottom: '1px solid #f1f5f9' }}>
                            <td style={{ padding: '8px 12px', fontWeight: 600 }}>{row.Date}</td>
                            <td style={{ padding: '8px 12px' }}>{row.Open != null ? row.Open.toFixed(2) : 'N/A'}</td>
                            <td style={{ padding: '8px 12px' }}>{row.High != null ? row.High.toFixed(2) : 'N/A'}</td>
                            <td style={{ padding: '8px 12px' }}>{row.Low != null ? row.Low.toFixed(2) : 'N/A'}</td>
                            <td style={{ padding: '8px 12px', fontWeight: 700 }}>{row.Close != null ? row.Close.toFixed(2) : 'N/A'}</td>
                            <td style={{ padding: '8px 12px', color: '#475569' }}>{row.Volume != null ? row.Volume.toLocaleString() : 'N/A'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {/* Annual Financial Statements */}
                <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 700 }}>📑 Key Financial Statements (Annual)</h3>
                {!activeResult.financials || activeResult.financials.length === 0 ? (
                  <p style={{ color: 'var(--text-faint)', fontSize: '0.88rem' }}>No financial statement records available for this ticker.</p>
                ) : (
                  <div style={{ overflowX: 'auto', border: '1px solid var(--border-soft)', borderRadius: '10px', marginBottom: '1.25rem' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.86rem' }}>
                      <thead>
                        <tr style={{ background: '#f8fafc', textAlign: 'left', color: '#475569' }}>
                          <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Metric</th>
                          {Object.keys(activeResult.financials[0])
                            .filter((key) => key !== 'metric')
                            .map((dateCol) => (
                              <th key={dateCol} style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>{dateCol}</th>
                            ))}
                        </tr>
                      </thead>
                      <tbody>
                        {activeResult.financials.map((row, idx) => (
                          <tr key={idx} style={{ borderBottom: '1px solid #f1f5f9' }}>
                            <td style={{ padding: '8px 12px', fontWeight: 700 }}>{row.metric}</td>
                            {Object.keys(row)
                              .filter((key) => key !== 'metric')
                              .map((dateCol) => (
                                <td key={dateCol} style={{ padding: '8px 12px' }}>
                                  {row[dateCol] !== null && row[dateCol] !== undefined
                                    ? `${displayCurrency}${(row[dateCol] / 1e6).toLocaleString(undefined, { maximumFractionDigits: 2 })}M`
                                    : 'N/A'}
                                </td>
                              ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {/* Footer Metadata */}
                <div style={{ paddingTop: '0.75rem', borderTop: '1px solid var(--border-soft)', fontSize: '0.8rem', color: 'var(--text-faint)', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
                  <span><strong>Data Source:</strong> {activeResult.source || 'Yahoo Finance (yfinance)'}</span>
                  <span>
                    <strong>Retrieved At:</strong>{' '}
                    {activeResult.retrieved_at ? new Date(activeResult.retrieved_at).toLocaleString() : 'Just now'}
                  </span>
                </div>
              </section>
            )}

            {/* Recent Research History */}
            <section className="stockens-card" style={{ padding: '1.5rem' }}>
              <h3 style={{ margin: '0 0 0.9rem 0', fontSize: '1.05rem', fontWeight: 700 }}>Recent Research History</h3>
              {history.length === 0 ? (
                <p style={{ color: 'var(--text-faint)', margin: 0, fontSize: '0.9rem' }}>
                  No research history yet. Click one of the quick-pick chips above to run your first search!
                </p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
                  {history.map((item) => (
                    <div
                      key={item.id}
                      style={{
                        background: 'var(--bg-subtle)',
                        border: '1px solid var(--border-soft)',
                        padding: '0.8rem 1rem',
                        borderRadius: '10px',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        flexWrap: 'wrap',
                        gap: '0.5rem'
                      }}
                    >
                      <div style={{ fontSize: '0.9rem' }}>
                        <strong>{item.ticker}</strong>{' '}
                        <span style={{ color: 'var(--text-faint)' }}>({item.market}) · Period: {item.requested_period}</span>
                        {item.result_price && (
                          <span style={{ marginLeft: '0.6rem', color: '#0f172a' }}>
                            · Price: <strong>{getCurrencySymbol(item.market)}{item.result_price}</strong>
                          </span>
                        )}
                      </div>
                      <span
                        style={{
                          fontSize: '0.78rem',
                          fontWeight: 700,
                          padding: '0.22rem 0.6rem',
                          borderRadius: '999px',
                          background: item.status === 'Completed' ? 'var(--accent-mint-soft)' : '#fef2f2',
                          color: item.status === 'Completed' ? 'var(--accent-mint)' : '#dc2626'
                        }}
                      >
                        {item.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )}

        {/* TAB 2: WATCHLIST */}
        {activeTab === 'watchlist' && (
          <div className="stockens-card" style={{ padding: '1.5rem' }}>
            <Watchlist />
          </div>
        )}

        {/* TAB 3: PREFERENCES */}
        {activeTab === 'preferences' && (
          <div className="stockens-card" style={{ padding: '1.5rem' }}>
            <Preferences />
          </div>
        )}
      </main>
    </div>
  );
}