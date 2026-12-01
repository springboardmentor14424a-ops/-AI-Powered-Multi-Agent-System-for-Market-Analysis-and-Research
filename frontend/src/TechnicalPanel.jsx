import { useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  ComposedChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';

const formatVal = (val, suffix = '') =>
  val === null || val === undefined ? 'N/A' : `${val}${suffix}`;

const formatPrice = (val, currency = 'INR') => {
  if (val === null || val === undefined) return 'N/A';
  const sign = currency === 'INR' ? '₹' : '$';
  return `${sign}${Number(val).toLocaleString()}`;
};

const getSignalPalette = (signal) => {
  if (signal === 'Upward Trend' || signal === 'bullish') {
    return { bg: '#f0fdf4', border: '#bbf7d0', text: '#166534', badgeBg: '#dcfce7' };
  }
  if (signal === 'Downward Trend' || signal === 'bearish') {
    return { bg: '#fef2f2', border: '#fecaca', text: '#991b1b', badgeBg: '#fee2e2' };
  }
  return { bg: '#fffbeb', border: '#fde68a', text: '#92400e', badgeBg: '#fef3c7' };
};

export default function TechnicalPanel({ defaultMarket = 'NSE' }) {
  const [symbol, setSymbol] = useState('RELIANCE');
  const [market, setMarket] = useState(defaultMarket);
  const [period, setPeriod] = useState('1y');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const runAnalysis = async (e) => {
    e.preventDefault();
    if (!symbol.trim()) return;

    setLoading(true);
    setError('');
    setData(null);

    try {
      const token = localStorage.getItem('token');
      const res = await fetch(
        `http://127.0.0.1:8000/agents/technical/${encodeURIComponent(symbol.trim())}?market=${encodeURIComponent(market)}&period=${encodeURIComponent(period)}`,
        {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        }
      );
      const json = await res.json();
      if (!res.ok) {
        setError(json.detail || 'Failed to run technical analysis');
      } else {
        setData(json);
      }
    } catch {
      setError('Could not connect to backend server.');
    } finally {
      setLoading(false);
    }
  };

  const currency = data?.metadata?.currency || 'INR';
  const verdictStyle = getSignalPalette(data?.overall_signal);
  const chartData = data?.chart_series || [];

  return (
    <div style={{
      marginTop: '28px',
      padding: '24px',
      backgroundColor: '#ffffff',
      borderRadius: '12px',
      border: '1px solid #e2e8f0',
      boxShadow: '0 2px 8px rgba(0,0,0,0.04)'
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '16px' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '20px', color: '#0f172a' }}>
            Module 4: Technical Analysis Agent
          </h2>
          <p style={{ margin: '4px 0 0', fontSize: '13px', color: '#64748b' }}>
            Historical price trends, SMA, EMA, RSI, MACD, historical volatility & condition signals
          </p>
        </div>

        <form onSubmit={runAnalysis} style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <input
            type="text"
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            placeholder="Ticker (e.g. RELIANCE, AAPL)"
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid #cbd5e1',
              fontSize: '14px',
              width: '180px'
            }}
          />
          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            style={{
              padding: '8px 10px',
              borderRadius: '6px',
              border: '1px solid #cbd5e1',
              fontSize: '14px'
            }}
          >
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
          </select>
          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            style={{
              padding: '8px 10px',
              borderRadius: '6px',
              border: '1px solid #cbd5e1',
              fontSize: '14px'
            }}
          >
            <option value="3mo">3 Months</option>
            <option value="6mo">6 Months</option>
            <option value="1y">1 Year</option>
            <option value="2y">2 Years</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              border: 'none',
              backgroundColor: loading ? '#94a3b8' : '#2563eb',
              color: '#ffffff',
              fontWeight: '600',
              cursor: loading ? 'not-allowed' : 'pointer'
            }}
          >
            {loading ? 'Analyzing...' : 'Run Technical Agent'}
          </button>
        </form>
      </div>

      {error && (
        <div style={{
          padding: '12px',
          borderRadius: '8px',
          backgroundColor: '#fef2f2',
          border: '1px solid #fecaca',
          color: '#b91c1c',
          fontSize: '14px'
        }}>
          {error}
        </div>
      )}

      {data && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '22px', marginTop: '16px' }}>
          {/* Verdict & Agent Summary */}
          <div style={{
            padding: '16px',
            borderRadius: '8px',
            backgroundColor: verdictStyle.bg,
            border: `1px solid ${verdictStyle.border}`
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '6px' }}>
              <div style={{ fontWeight: '700', color: verdictStyle.text, fontSize: '14px' }}>
                {data.metadata.company_name} ({data.metadata.resolved_symbol}) • As of {data.metadata.latest_date}
              </div>
              <span style={{
                padding: '4px 10px',
                borderRadius: '999px',
                fontSize: '12px',
                fontWeight: '700',
                backgroundColor: verdictStyle.badgeBg,
                color: verdictStyle.text,
                border: `1px solid ${verdictStyle.border}`
              }}>
                {data.overall_signal}
              </span>
            </div>
            <p style={{ margin: 0, color: verdictStyle.text, fontSize: '14px', lineHeight: '1.6' }}>
              {data.agent_summary}
            </p>
          </div>

          {/* Indicator KPI Cards */}
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
            gap: '12px'
          }}>
            {[
              { label: 'Latest Close', value: formatPrice(data.price_summary.latest_close, currency) },
              { label: `Period Return (${data.metadata.period})`, value: formatVal(data.price_summary.period_return_pct, '%') },
              { label: 'SMA 20', value: formatPrice(data.indicators.sma_20, currency) },
              { label: 'SMA 50', value: formatPrice(data.indicators.sma_50, currency) },
              { label: 'SMA 200', value: formatPrice(data.indicators.sma_200, currency) },
              { label: 'EMA 20 / EMA 50', value: `${formatVal(data.indicators.ema_20)} / ${formatVal(data.indicators.ema_50)}` },
              { label: 'RSI (14)', value: formatVal(data.indicators.rsi_14) },
              { label: 'MACD / Signal', value: `${formatVal(data.indicators.macd)} / ${formatVal(data.indicators.macd_signal)}` },
              { label: '20D Volatility (Ann.)', value: formatVal(data.indicators.volatility_20d_pct, '%') },
            ].map((card) => (
              <div key={card.label} style={{
                padding: '12px',
                borderRadius: '8px',
                backgroundColor: '#f8fafc',
                border: '1px solid #e2e8f0'
              }}>
                <div style={{ fontSize: '12px', color: '#64748b' }}>{card.label}</div>
                <div style={{ fontSize: '16px', fontWeight: '700', color: '#0f172a', marginTop: '4px' }}>
                  {card.value}
                </div>
              </div>
            ))}
          </div>

          {/* Chart 1: Price + SMA + EMA */}
          {chartData.length > 0 && (
            <div>
              <h3 style={{ margin: '0 0 10px', fontSize: '15px', color: '#1e293b' }}>
                Price Trend with SMA & EMA ({currency})
              </h3>
              <div style={{ width: '100%', height: '280px' }}>
                <ResponsiveContainer>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" minTickGap={30} fontSize={12} />
                    <YAxis domain={['auto', 'auto']} fontSize={12} />
                    <Tooltip />
                    <Legend />
                    <Line type="monotone" dataKey="close" name="Close" stroke="#0f172a" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="sma_20" name="SMA 20" stroke="#3b82f6" strokeWidth={1.5} dot={false} />
                    <Line type="monotone" dataKey="sma_50" name="SMA 50" stroke="#f59e0b" strokeWidth={1.5} dot={false} />
                    <Line type="monotone" dataKey="ema_20" name="EMA 20" stroke="#10b981" strokeDasharray="4 4" strokeWidth={1.5} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Chart 2: RSI (14) */}
          {chartData.length > 0 && (
            <div>
              <h3 style={{ margin: '0 0 10px', fontSize: '15px', color: '#1e293b' }}>
                Relative Strength Index (RSI-14)
              </h3>
              <div style={{ width: '100%', height: '200px' }}>
                <ResponsiveContainer>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" minTickGap={30} fontSize={12} />
                    <YAxis domain={[0, 100]} fontSize={12} />
                    <Tooltip />
                    <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="4 4" label="Overbought (70)" />
                    <ReferenceLine y={30} stroke="#10b981" strokeDasharray="4 4" label="Oversold (30)" />
                    <Line type="monotone" dataKey="rsi_14" name="RSI (14)" stroke="#8b5cf6" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Chart 3: MACD */}
          {chartData.length > 0 && (
            <div>
              <h3 style={{ margin: '0 0 10px', fontSize: '15px', color: '#1e293b' }}>
                MACD (12, 26, 9)
              </h3>
              <div style={{ width: '100%', height: '220px' }}>
                <ResponsiveContainer>
                  <ComposedChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" minTickGap={30} fontSize={12} />
                    <YAxis fontSize={12} />
                    <Tooltip />
                    <Legend />
                    <ReferenceLine y={0} stroke="#64748b" />
                    <Bar dataKey="macd_histogram" name="Histogram" fill="#94a3b8" />
                    <Line type="monotone" dataKey="macd" name="MACD" stroke="#2563eb" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="macd_signal" name="Signal (9)" stroke="#f97316" strokeWidth={1.8} dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Predefined Technical Conditions */}
          <div>
            <h3 style={{ margin: '0 0 10px', fontSize: '15px', color: '#1e293b' }}>
              Predefined Technical Conditions
            </h3>
            <div style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
              gap: '12px'
            }}>
              {data.conditions.map((cond, idx) => {
                const pal = getSignalPalette(cond.signal);
                return (
                  <div key={idx} style={{
                    padding: '12px 14px',
                    borderRadius: '8px',
                    backgroundColor: '#f8fafc',
                    border: '1px solid #e2e8f0'
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                      <strong style={{ fontSize: '13px', color: '#0f172a' }}>{cond.name}</strong>
                      <span style={{
                        padding: '2px 8px',
                        borderRadius: '999px',
                        fontSize: '11px',
                        fontWeight: '700',
                        backgroundColor: pal.badgeBg,
                        color: pal.text
                      }}>
                        {cond.status}
                      </span>
                    </div>
                    <p style={{ margin: 0, fontSize: '12px', color: '#475569', lineHeight: '1.5' }}>
                      {cond.detail}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Data Cleaning Audit Footer */}
          <div style={{
            padding: '10px 14px',
            borderRadius: '8px',
            backgroundColor: '#f8fafc',
            border: '1px solid #e2e8f0',
            fontSize: '12px',
            color: '#475569'
          }}>
            <strong>OHLCV Preprocessing Audit:</strong> {data.data_cleaning_report.clean_rows} valid trading days analyzed •{' '}
            {data.data_cleaning_report.duplicates_removed} duplicates removed •{' '}
            {data.data_cleaning_report.missing_rows_dropped} missing rows dropped •{' '}
            {data.data_cleaning_report.inconsistent_rows_removed} inconsistent rows filtered.
          </div>
        </div>
      )}
    </div>
  );
}