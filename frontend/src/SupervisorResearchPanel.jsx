import { useState } from 'react';

const API_BASE = 'http://127.0.0.1:8000';

const getStatusBadge = (status = '') => {
  const s = status.toLowerCase();
  if (s === 'completed') return { bg: '#dcfce7', color: '#166534', border: '#86efac' };
  if (s === 'unavailable') return { bg: '#fef3c7', color: '#92400e', border: '#fcd34d' };
  if (s === 'failed') return { bg: '#fee2e2', color: '#991b1b', border: '#fca5a5' };
  return { bg: '#f1f5f9', color: '#334155', border: '#cbd5e1' };
};

const getStanceBadge = (stance = '') => {
  const s = stance.toLowerCase();
  if (s.includes('bullish')) return { bg: '#dcfce7', color: '#166534', border: '#86efac' };
  if (s.includes('bearish')) return { bg: '#fee2e2', color: '#991b1b', border: '#fca5a5' };
  if (s.includes('conflicting') || s.includes('cautious')) return { bg: '#fef3c7', color: '#92400e', border: '#fcd34d' };
  return { bg: '#e0f2fe', color: '#075985', border: '#7dd3fc' };
};

export default function SupervisorResearchPanel({ defaultMarket = 'NSE' }) {
  const [symbol, setSymbol] = useState('RELIANCE');
  const [market, setMarket] = useState(defaultMarket || 'NSE');
  const [userQuery, setUserQuery] = useState('Full research report including risk and news');
  const [horizon, setHorizon] = useState('1w');
  const [maxRetries, setMaxRetries] = useState(2);

  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleRunSupervisor = async (e) => {
    e.preventDefault();
    if (!symbol.trim()) return;

    const token = localStorage.getItem('token');
    setLoading(true);
    setError('');
    setReport(null);

    try {
      const res = await fetch(`${API_BASE}/agents/supervisor/research`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          symbol: symbol.trim().toUpperCase(),
          market,
          user_query: userQuery.trim(),
          horizon,
          max_retries: Number(maxRetries),
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || 'Supervisor orchestration failed.');
      } else {
        setReport(data);
      }
    } catch {
      setError('Could not connect to backend server.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      border: '1px solid #c7d2fe',
      borderRadius: '12px',
      padding: '22px',
      backgroundColor: '#ffffff',
      marginTop: '24px',
      textAlign: 'left',
      boxShadow: '0 2px 8px rgba(79, 70, 229, 0.06)',
    }}>
      <div style={{ borderBottom: '1px solid #e2e8f0', paddingBottom: '10px', marginBottom: '16px' }}>
        <h3 style={{ margin: 0, color: '#1e1b4b', fontSize: '18px' }}>
          Supervisor Agent — Multi-Agent Research Orchestrator (LangGraph)
        </h3>
        <p style={{ margin: '4px 0 0', fontSize: '13px', color: '#64748b' }}>
          Plans required agents from your prompt, validates structured outputs, retries failed steps up to your limit, flags conflicts, and synthesizes the final report.
        </p>
      </div>

      <form onSubmit={handleRunSupervisor} style={{ display: 'flex', flexDirection: 'column', gap: '10px', marginBottom: '16px' }}>
        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
          <input
            type="text"
            value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())}
            placeholder="Ticker (e.g. RELIANCE, TCS, AAPL)"
            style={{
              width: '170px', padding: '8px 12px', fontSize: '14px',
              border: '1px solid #cbd5e1', borderRadius: '6px', backgroundColor: '#ffffff', color: '#0f172a',
            }}
          />
          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            style={{
              padding: '8px 12px', fontSize: '14px',
              border: '1px solid #cbd5e1', borderRadius: '6px', backgroundColor: '#ffffff', color: '#0f172a',
            }}
          >
            <option value="NSE">NSE (India)</option>
            <option value="BSE">BSE (India)</option>
            <option value="NASDAQ">NASDAQ (US)</option>
            <option value="NYSE">NYSE (US)</option>
          </select>
          <select
            value={horizon}
            onChange={(e) => setHorizon(e.target.value)}
            style={{
              padding: '8px 12px', fontSize: '14px',
              border: '1px solid #cbd5e1', borderRadius: '6px', backgroundColor: '#ffffff', color: '#0f172a',
            }}
          >
            <option value="1w">1 Week Horizon</option>
            <option value="1m">1 Month Horizon</option>
          </select>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '13px', color: '#334155' }}>
            <span>Max Retries:</span>
            <input
              type="number"
              min="0"
              max="3"
              value={maxRetries}
              onChange={(e) => setMaxRetries(e.target.value)}
              style={{
                width: '56px', padding: '7px 8px', fontSize: '13px',
                border: '1px solid #cbd5e1', borderRadius: '6px', backgroundColor: '#ffffff', color: '#0f172a',
              }}
            />
          </div>
        </div>

        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
          <input
            type="text"
            value={userQuery}
            onChange={(e) => setUserQuery(e.target.value)}
            placeholder="Ask e.g. 'Full research report' or 'Check technicals and news sentiment for 1 month'"
            style={{
              flex: 1, minWidth: '240px', padding: '9px 12px', fontSize: '14px',
              border: '1px solid #cbd5e1', borderRadius: '6px', backgroundColor: '#ffffff', color: '#0f172a',
            }}
          />
          <button
            type="submit"
            disabled={loading}
            style={{
              backgroundColor: loading ? '#94a3b8' : '#4f46e5',
              color: '#ffffff',
              border: 'none',
              padding: '9px 20px',
              borderRadius: '6px',
              fontWeight: '700',
              fontSize: '14px',
              cursor: loading ? 'not-allowed' : 'pointer',
            }}
          >
            {loading ? 'Orchestrating Agents...' : 'Run Supervisor'}
          </button>
        </div>
      </form>

      {error && (
        <div style={{ padding: '10px 14px', borderRadius: '8px', backgroundColor: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: '13px', marginBottom: '14px' }}>
          {error}
        </div>
      )}

      {report && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Executive Summary Banner */}
          <div style={{ padding: '14px', borderRadius: '10px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '8px' }}>
              <div style={{ fontSize: '16px', fontWeight: '700', color: '#0f172a' }}>
                {report.company_name} <span style={{ color: '#64748b', fontWeight: '500' }}>({report.resolved_symbol})</span>
              </div>
              {(() => {
                const st = getStanceBadge(report.overall_stance);
                return (
                  <span style={{
                    padding: '4px 12px',
                    borderRadius: '999px',
                    fontSize: '12px',
                    fontWeight: '700',
                    backgroundColor: st.bg,
                    color: st.color,
                    border: `1px solid ${st.border}`,
                  }}>
                    {report.overall_stance}
                  </span>
                );
              })()}
            </div>
            <p style={{ margin: 0, fontSize: '13px', color: '#334155', lineHeight: '1.55' }}>
              {report.executive_summary}
            </p>
          </div>

          {/* Planned Task Status & Retries */}
          <div>
            <div style={{ fontSize: '13px', fontWeight: '700', color: '#1e293b', marginBottom: '8px' }}>
              Agent Task Tracker (Planned: {report.research_plan.length})
            </div>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              {report.research_plan.map((agent) => {
                const status = report.task_status?.[agent] || 'pending';
                const retries = report.retry_counts?.[agent] || 0;
                const badge = getStatusBadge(status);
                return (
                  <div
                    key={agent}
                    style={{
                      padding: '6px 12px',
                      borderRadius: '8px',
                      backgroundColor: badge.bg,
                      color: badge.color,
                      border: `1px solid ${badge.border}`,
                      fontSize: '12px',
                      fontWeight: '600',
                    }}
                  >
                    {agent.toUpperCase()}: {status}
                    {retries > 0 ? ` (retries: ${retries})` : ''}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Unavailable Modules Notice (No Fabricated Data) */}
          {report.unavailable_agents?.length > 0 && (
            <div style={{ padding: '10px 12px', borderRadius: '8px', backgroundColor: '#fffbeb', border: '1px solid #fcd34d', fontSize: '12px', color: '#92400e' }}>
              <strong>Unavailable Modules:</strong> {report.unavailable_agents.join(', ')} — marked unavailable after reaching retry limit. No synthetic data was invented.
            </div>
          )}

          {/* Cross-Agent Conflicts */}
          {report.conflicts?.length > 0 && (
            <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: '#fef2f2', border: '1px solid #fecaca', display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <div style={{ fontSize: '13px', fontWeight: '700', color: '#991b1b' }}>
                Conflicting Findings ({report.conflicts.length})
              </div>
              {report.conflicts.map((c, idx) => (
                <div key={idx} style={{ fontSize: '12px', color: '#7f1d1d' }}>
                  <strong>[{c.severity}] {c.pair}:</strong> {c.detail}
                </div>
              ))}
            </div>
          )}

          {/* Supervisor Execution Log */}
          <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: '12px', fontWeight: '700', color: '#334155', marginBottom: '8px' }}>
              Supervisor Orchestration Log ({report.execution_log.length} events)
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', maxHeight: '190px', overflowY: 'auto' }}>
              {report.execution_log.map((entry, idx) => (
                <div key={idx} style={{ fontSize: '12px', color: '#475569' }}>
                  <strong style={{ color: '#4f46e5' }}>[{entry.actor}]</strong>{' '}
                  <span style={{ fontWeight: '600', color: '#0f172a' }}>{entry.status}:</span> {entry.detail}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}