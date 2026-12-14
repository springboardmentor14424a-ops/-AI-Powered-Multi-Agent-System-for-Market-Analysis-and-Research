import { useState } from 'react';

function RiskAnalysisPanel({ defaultMarket = 'NSE' }) {
  const [symbol, setSymbol] = useState('RELIANCE');
  const [market, setMarket] = useState(defaultMarket || 'NSE');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleAnalyze = async (e) => {
    e.preventDefault();
    if (!symbol.trim()) return;

    const token = localStorage.getItem('token');
    setLoading(true);
    setError('');
    setResult(null);

    try {
      const response = await fetch(
        `http://127.0.0.1:8000/agents/risk-analysis/${encodeURIComponent(symbol.trim().toUpperCase())}?market=${encodeURIComponent(market)}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );

      if (response.ok) {
        const data = await response.json();
        setResult(data);
      } else {
        const errData = await response.json();
        setError(errData.detail || 'Failed to run risk analysis.');
      }
    } catch {
      setError('Error connecting to the server.');
    } finally {
      setLoading(false);
    }
  };

  const getRiskStyle = (level = '') => {
    const l = level.toLowerCase();
    if (l === 'high') return { backgroundColor: '#fee2e2', color: '#991b1b', border: '1px solid #fca5a5' };
    if (l === 'moderate') return { backgroundColor: '#fef3c7', color: '#92400e', border: '1px solid #fcd34d' };
    return { backgroundColor: '#dcfce7', color: '#166534', border: '1px solid #86efac' };
  };

  const formatPrice = (val, currency = 'INR') => {
    if (val === null || val === undefined) return 'N/A';
    const sign = currency === 'INR' ? '₹' : '$';
    return `${sign}${Number(val).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  return (
    <div style={{
      border: '1px solid #e5e7eb',
      borderRadius: '10px',
      padding: '20px',
      backgroundColor: '#ffffff',
      marginTop: '20px',
      textAlign: 'left',
    }}>
      <h3 style={{ margin: '0 0 14px 0', color: '#111827', fontSize: '16px', borderBottom: '1px solid #e5e7eb', paddingBottom: '8px' }}>
        Risk Analysis Agent (Volatility, Drawdown & Scenarios)
      </h3>

      <form onSubmit={handleAnalyze} style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', marginBottom: '16px' }}>
        <input
          type="text"
          value={symbol}
          onChange={(e) => setSymbol(e.target.value.toUpperCase())}
          placeholder="Ticker (e.g. RELIANCE, TCS, AAPL)"
          style={{
            flex: 1, minWidth: '180px', padding: '8px 12px', fontSize: '14px',
            border: '1px solid #d1d5db', borderRadius: '6px', backgroundColor: '#ffffff', color: '#111827'
          }}
        />
        <select
          value={market}
          onChange={(e) => setMarket(e.target.value)}
          style={{
            padding: '8px 12px', fontSize: '14px', border: '1px solid #d1d5db',
            borderRadius: '6px', backgroundColor: '#ffffff', color: '#111827'
          }}
        >
          <option value="NSE">NSE (India)</option>
          <option value="BSE">BSE (India)</option>
          <option value="NASDAQ">NASDAQ (US)</option>
          <option value="NYSE">NYSE (US)</option>
        </select>
        <button
          type="submit"
          disabled={loading}
          style={{
            backgroundColor: '#dc2626', color: 'white', border: 'none',
            padding: '8px 18px', borderRadius: '6px', fontWeight: '600', cursor: 'pointer'
          }}
        >
          {loading ? 'Analyzing Risk...' : 'Analyze Risk'}
        </button>
      </form>

      {error && (
        <div style={{ backgroundColor: '#fef2f2', color: '#b91c1c', padding: '10px 14px', borderRadius: '6px', fontSize: '13px', marginBottom: '14px' }}>
          {error}
        </div>
      )}

      {result && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Top KPI Strip */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '12px' }}>
            <div style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px' }}>
              <div style={{ fontSize: '12px', color: '#64748b' }}>Overall Risk Rating</div>
              <div style={{ marginTop: '6px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ ...getRiskStyle(result.overall_risk_level), padding: '3px 10px', borderRadius: '9999px', fontSize: '13px', fontWeight: '700' }}>
                  {result.overall_risk_level}
                </span>
                <strong style={{ fontSize: '14px', color: '#0f172a' }}>{result.risk_score}/100</strong>
              </div>
              <div style={{ fontSize: '11px', color: '#64748b', marginTop: '6px' }}>
                {result.company_name} ({result.resolved_symbol})
              </div>
            </div>

            <div style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px' }}>
              <div style={{ fontSize: '12px', color: '#64748b' }}>Annualized Volatility</div>
              <div style={{ fontSize: '18px', fontWeight: '700', color: '#0f172a', marginTop: '4px' }}>
                {result.volatility_and_drawdown.annualized_volatility_pct}%
              </div>
              <div style={{ fontSize: '11px', color: '#475569', marginTop: '4px' }}>
                30D: {result.volatility_and_drawdown.recent_30d_volatility_pct}% • {result.volatility_and_drawdown.volatility_regime}
              </div>
            </div>

            <div style={{ backgroundColor: '#fef2f2', border: '1px solid #fecaca', borderRadius: '8px', padding: '12px' }}>
              <div style={{ fontSize: '12px', color: '#991b1b' }}>Max Drawdown (1Y)</div>
              <div style={{ fontSize: '18px', fontWeight: '700', color: '#b91c1c', marginTop: '4px' }}>
                {result.volatility_and_drawdown.max_drawdown_pct}%
              </div>
              <div style={{ fontSize: '11px', color: '#7f1d1d', marginTop: '4px' }}>
                {result.volatility_and_drawdown.peak_date} → {result.volatility_and_drawdown.trough_date}
              </div>
            </div>

            <div style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px' }}>
              <div style={{ fontSize: '12px', color: '#64748b' }}>Data Reliability</div>
              <div style={{ fontSize: '16px', fontWeight: '700', color: '#0f172a', marginTop: '4px' }}>
                {result.reliability_score}/100
              </div>
              <div style={{ fontSize: '11px', color: '#475569', marginTop: '4px' }}>
                {result.reliability_label}
              </div>
            </div>
          </div>

          {/* Alternative Scenarios (Bull / Base / Bear) */}
          <div>
            <div style={{ fontSize: '13px', fontWeight: '700', color: '#1e293b', marginBottom: '8px' }}>
              Alternative 1-Month Scenarios (Current: {formatPrice(result.current_price, result.currency)})
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '10px' }}>
              {result.alternative_scenarios.map((sc) => {
                const isBull = sc.scenario.includes('Bull');
                const isBear = sc.scenario.includes('Bear');
                return (
                  <div
                    key={sc.scenario}
                    style={{
                      padding: '12px',
                      borderRadius: '8px',
                      backgroundColor: isBull ? '#f0fdf4' : isBear ? '#fef2f2' : '#f8fafc',
                      border: `1px solid ${isBull ? '#bbf7d0' : isBear ? '#fecaca' : '#e2e8f0'}`,
                    }}
                  >
                    <div style={{ fontSize: '12px', fontWeight: '700', color: isBull ? '#166534' : isBear ? '#991b1b' : '#334155' }}>
                      {sc.scenario}
                    </div>
                    <div style={{ fontSize: '16px', fontWeight: '700', color: '#0f172a', marginTop: '4px' }}>
                      {formatPrice(sc.target_price, result.currency)}{' '}
                      <span style={{ fontSize: '12px', color: sc.expected_move_pct >= 0 ? '#15803d' : '#b91c1c' }}>
                        ({sc.expected_move_pct >= 0 ? '+' : ''}{sc.expected_move_pct}%)
                      </span>
                    </div>
                    <div style={{ fontSize: '12px', color: '#475569', marginTop: '6px', lineHeight: '1.4' }}>
                      {sc.trigger}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Financial & Sector Risks */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '12px' }}>
            <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
              <div style={{ fontSize: '13px', fontWeight: '700', color: '#1e293b', marginBottom: '6px' }}>
                Sector Risk ({result.sector})
              </div>
              <div style={{ fontSize: '13px', color: '#334155', lineHeight: '1.45' }}>
                {result.sector_risk}
              </div>
            </div>

            <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
              <div style={{ fontSize: '13px', fontWeight: '700', color: '#1e293b', marginBottom: '6px' }}>
                Financial Risks ({result.financial_risks.length})
              </div>
              {result.financial_risks.length === 0 ? (
                <div style={{ fontSize: '13px', color: '#166534' }}>No major balance-sheet or valuation red flags detected.</div>
              ) : (
                <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: '#334155', lineHeight: '1.45' }}>
                  {result.financial_risks.map((risk, idx) => (
                    <li key={idx}>{risk}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {/* Missing or Outdated Data */}
          {result.missing_or_outdated_data.length > 0 && (
            <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: '#fffbeb', border: '1px solid #fde68a' }}>
              <div style={{ fontSize: '13px', fontWeight: '700', color: '#92400e', marginBottom: '6px' }}>
                Missing / Incomplete Information
              </div>
              <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '12px', color: '#78350f', lineHeight: '1.45' }}>
                {result.missing_or_outdated_data.map((gap, idx) => (
                  <li key={idx}>{gap}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Uncertainty & Limitations */}
          <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: '#f1f5f9', border: '1px solid #cbd5e1' }}>
            <div style={{ fontSize: '12px', fontWeight: '700', color: '#334155', marginBottom: '4px' }}>
              Uncertainty & Limitations
            </div>
            <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '12px', color: '#475569', lineHeight: '1.45' }}>
              {result.limitations.map((lim, idx) => (
                <li key={idx}>{lim}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}

export default RiskAnalysisPanel;