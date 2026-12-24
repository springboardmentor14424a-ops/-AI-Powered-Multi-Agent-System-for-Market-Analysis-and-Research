import { useState, useEffect, useCallback } from 'react';

const API_BASE = 'http://127.0.0.1:8000';

const getStatusStyle = (status = '') => {
  const s = status.toLowerCase();
  if (s === 'completed') return { backgroundColor: '#dcfce7', color: '#166534', border: '1px solid #86efac' };
  if (s === 'failed') return { backgroundColor: '#fee2e2', color: '#991b1b', border: '1px solid #fca5a5' };
  return { backgroundColor: '#fef3c7', color: '#92400e', border: '1px solid #fcd34d' };
};

export default function ResearchHistoryPanel() {
  const [reports, setReports] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [selectedReport, setSelectedReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [downloadingKey, setDownloadingKey] = useState('');
  const [error, setError] = useState('');

  const authHeaders = () => {
    const token = localStorage.getItem('token');
    return token ? { Authorization: `Bearer ${token}` } : {};
  };

  const fetchHistory = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [repRes, taskRes] = await Promise.all([
        fetch(`${API_BASE}/reports/history`, { headers: authHeaders() }),
        fetch(`${API_BASE}/research/history`, { headers: authHeaders() }),
      ]);

      if (repRes.ok) {
        const repData = await repRes.json();
        setReports(repData.reports || []);
      }
      if (taskRes.ok) {
        const taskData = await taskRes.json();
        setTasks(taskData.history || []);
      }
    } catch {
      setError('Could not load research history from backend.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHistory();
  }, [fetchHistory]);

  const handleViewReport = async (reportId) => {
    setError('');
    try {
      const res = await fetch(`${API_BASE}/reports/${reportId}?format=json`, {
        headers: authHeaders(),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || 'Could not load report.');
      } else {
        setSelectedReport(data);
      }
    } catch {
      setError('Could not connect to backend server.');
    }
  };

  const handleDownloadSaved = async (reportId, symbol, fmt) => {
    const key = `${reportId}-${fmt}`;
    setDownloadingKey(key);
    setError('');
    try {
      const res = await fetch(`${API_BASE}/reports/${reportId}?format=${fmt}`, {
        headers: authHeaders(),
      });
      if (!res.ok) {
        setError(`Failed to export ${fmt.toUpperCase()} for ${symbol}.`);
        return;
      }
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${symbol}_report_${reportId}.${fmt === 'markdown' ? 'md' : 'pdf'}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError(`Error downloading ${fmt.toUpperCase()} report.`);
    } finally {
      setDownloadingKey('');
    }
  };

  const handleDeleteReport = async (reportId) => {
    setError('');
    try {
      const res = await fetch(`${API_BASE}/reports/${reportId}`, {
        method: 'DELETE',
        headers: authHeaders(),
      });
      if (res.ok) {
        if (selectedReport?.report_id === reportId) {
          setSelectedReport(null);
        }
        await fetchHistory();
      }
    } catch {
      setError('Could not delete report.');
    }
  };

  return (
    <div style={{
      border: '1px solid #cbd5e1',
      borderRadius: '12px',
      padding: '22px',
      backgroundColor: '#ffffff',
      marginTop: '24px',
      textAlign: 'left',
      boxShadow: '0 2px 8px rgba(15, 23, 42, 0.05)',
      display: 'flex',
      flexDirection: 'column',
      gap: '20px',
    }}>
      {/* Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px', borderBottom: '1px solid #e2e8f0', paddingBottom: '10px' }}>
        <div>
          <h3 style={{ margin: 0, color: '#0f172a', fontSize: '18px' }}>
            Research History & Saved Consolidated Reports
          </h3>
          <p style={{ margin: '4px 0 0', fontSize: '13px', color: '#64748b' }}>
            Re-open previous consolidated reports, export as PDF or Markdown without re-running agents, and track research task statuses.
          </p>
        </div>
        <button
          type="button"
          onClick={fetchHistory}
          disabled={loading}
          style={{
            padding: '7px 14px',
            borderRadius: '6px',
            border: '1px solid #cbd5e1',
            backgroundColor: '#f8fafc',
            color: '#0f172a',
            fontSize: '13px',
            fontWeight: '600',
            cursor: loading ? 'not-allowed' : 'pointer',
          }}
        >
          {loading ? 'Refreshing...' : 'Refresh History'}
        </button>
      </div>

      {error && (
        <div style={{ padding: '10px 14px', borderRadius: '8px', backgroundColor: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: '13px' }}>
          {error}
        </div>
      )}

      {/* Previous Saved Reports */}
      <div>
        <h4 style={{ margin: '0 0 10px', fontSize: '14px', color: '#1e293b' }}>
          Previous Research Reports ({reports.length})
        </h4>

        {reports.length === 0 ? (
          <div style={{ fontSize: '13px', color: '#64748b', fontStyle: 'italic' }}>
            No saved reports yet. Generate a report in the Research Report Generator above and it will automatically appear here.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {reports.map((rep) => (
              <div
                key={rep.id}
                style={{
                  padding: '12px 14px',
                  borderRadius: '8px',
                  border: '1px solid #e2e8f0',
                  backgroundColor: '#f8fafc',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '10px',
                }}
              >
                <div>
                  <div style={{ fontSize: '14px', fontWeight: '700', color: '#0f172a' }}>
                    {rep.company_name} <span style={{ color: '#64748b', fontWeight: '500' }}>({rep.resolved_symbol})</span>
                  </div>
                  <div style={{ fontSize: '12px', color: '#64748b', marginTop: '2px' }}>
                    Market: {rep.market} • Horizon: {rep.horizon} • Stance: <strong>{rep.overall_stance}</strong> •{' '}
                    {rep.created_at ? new Date(rep.created_at).toLocaleString() : ''}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
                  <span style={{ ...getStatusStyle(rep.status), padding: '3px 9px', borderRadius: '999px', fontSize: '11px', fontWeight: '700' }}>
                    {rep.status}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleViewReport(rep.id)}
                    style={{ padding: '5px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', backgroundColor: '#ffffff', color: '#0f172a', fontSize: '12px', fontWeight: '600', cursor: 'pointer' }}
                  >
                    View
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownloadSaved(rep.id, rep.symbol, 'pdf')}
                    disabled={downloadingKey === `${rep.id}-pdf`}
                    style={{ padding: '5px 10px', borderRadius: '6px', border: 'none', backgroundColor: '#dc2626', color: '#ffffff', fontSize: '12px', fontWeight: '600', cursor: 'pointer' }}
                  >
                    {downloadingKey === `${rep.id}-pdf` ? '...' : 'PDF'}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownloadSaved(rep.id, rep.symbol, 'markdown')}
                    disabled={downloadingKey === `${rep.id}-markdown`}
                    style={{ padding: '5px 10px', borderRadius: '6px', border: 'none', backgroundColor: '#2563eb', color: '#ffffff', fontSize: '12px', fontWeight: '600', cursor: 'pointer' }}
                  >
                    {downloadingKey === `${rep.id}-markdown` ? '...' : 'MD'}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteReport(rep.id)}
                    style={{ padding: '5px 10px', borderRadius: '6px', border: 'none', backgroundColor: '#fee2e2', color: '#b91c1c', fontSize: '12px', fontWeight: '600', cursor: 'pointer' }}
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Inline Preview of Selected Saved Report */}
      {selectedReport && (
        <div style={{ padding: '16px', borderRadius: '10px', border: '1px solid #93c5fd', backgroundColor: '#eff6ff', display: 'flex', flexDirection: 'column', gap: '10px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px' }}>
            <div style={{ fontSize: '15px', fontWeight: '700', color: '#1e3a8a' }}>
              Saved Report #{selectedReport.report_id}: {selectedReport.metadata.report_title}
            </div>
            <button
              type="button"
              onClick={() => setSelectedReport(null)}
              style={{ padding: '4px 10px', borderRadius: '6px', border: '1px solid #93c5fd', backgroundColor: '#ffffff', color: '#1e3a8a', fontSize: '12px', fontWeight: '600', cursor: 'pointer' }}
            >
              Close Preview
            </button>
          </div>
          <div style={{ fontSize: '13px', color: '#1e293b', lineHeight: '1.5' }}>
            <strong>Executive Summary:</strong> {selectedReport.company_overview?.ai_interpretation}
          </div>
          <div style={{ fontSize: '12px', color: '#334155' }}>
            <strong>Fundamental:</strong> {selectedReport.fundamental_analysis?.ai_interpretation}
          </div>
          <div style={{ fontSize: '12px', color: '#334155' }}>
            <strong>Technical & Forecast:</strong> {selectedReport.technical_analysis?.ai_interpretation}
          </div>
          <div style={{ fontSize: '12px', color: '#334155' }}>
            <strong>News:</strong> {selectedReport.news_and_sentiment?.ai_interpretation}
          </div>
          <div style={{ fontSize: '12px', color: '#334155' }}>
            <strong>Risk:</strong> {selectedReport.risk_assessment?.calculated_metrics?.overall_risk_level} ({selectedReport.risk_assessment?.calculated_metrics?.risk_score ?? 'N/A'}/100) •{' '}
            Max DD: {selectedReport.risk_assessment?.calculated_metrics?.max_drawdown_pct ?? 'N/A'}%
          </div>
        </div>
      )}

      {/* Research Task Status Table */}
      <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '14px' }}>
        <h4 style={{ margin: '0 0 10px', fontSize: '14px', color: '#1e293b' }}>
          Recent Research Tasks Status ({tasks.length})
        </h4>
        {tasks.length === 0 ? (
          <div style={{ fontSize: '13px', color: '#64748b', fontStyle: 'italic' }}>
            No research tasks logged yet.
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
              <thead>
                <tr style={{ backgroundColor: '#f1f5f9', color: '#334155', textAlign: 'left' }}>
                  <th style={{ padding: '8px 10px', borderBottom: '1px solid #cbd5e1' }}>Task ID</th>
                  <th style={{ padding: '8px 10px', borderBottom: '1px solid #cbd5e1' }}>Ticker</th>
                  <th style={{ padding: '8px 10px', borderBottom: '1px solid #cbd5e1' }}>Market</th>
                  <th style={{ padding: '8px 10px', borderBottom: '1px solid #cbd5e1' }}>Period</th>
                  <th style={{ padding: '8px 10px', borderBottom: '1px solid #cbd5e1' }}>Status</th>
                  <th style={{ padding: '8px 10px', borderBottom: '1px solid #cbd5e1' }}>Created</th>
                </tr>
              </thead>
              <tbody>
                {tasks.slice(0, 10).map((t) => (
                  <tr key={t.task_id} style={{ borderBottom: '1px solid #e2e8f0' }}>
                    <td style={{ padding: '8px 10px', color: '#475569' }}>#{t.task_id}</td>
                    <td style={{ padding: '8px 10px', fontWeight: '700', color: '#0f172a' }}>{t.ticker}</td>
                    <td style={{ padding: '8px 10px', color: '#475569' }}>{t.market}</td>
                    <td style={{ padding: '8px 10px', color: '#475569' }}>{t.requested_period}</td>
                    <td style={{ padding: '8px 10px' }}>
                      <span style={{ ...getStatusStyle(t.status), padding: '2px 8px', borderRadius: '999px', fontSize: '11px', fontWeight: '700' }}>
                        {t.status}
                      </span>
                    </td>
                    <td style={{ padding: '8px 10px', color: '#64748b' }}>
                      {t.created_at ? new Date(t.created_at).toLocaleString() : 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}