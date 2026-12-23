import { useState } from 'react';

const API_BASE = 'http://127.0.0.1:8000';

const badgeStyle = (type) => {
  if (type === 'factual') {
    return { backgroundColor: '#e0f2fe', color: '#075985', border: '1px solid #7dd3fc' };
  }
  if (type === 'calculated') {
    return { backgroundColor: '#ede9fe', color: '#5b21b6', border: '1px solid #c4b5fd' };
  }
  return { backgroundColor: '#fef3c7', color: '#92400e', border: '1px solid #fcd34d' };
};

function TypeTag({ type, label }) {
  return (
    <span
      style={{
        ...badgeStyle(type),
        padding: '2px 8px',
        borderRadius: '999px',
        fontSize: '11px',
        fontWeight: '700',
        display: 'inline-block',
        marginBottom: '6px',
      }}
    >
      {label}
    </span>
  );
}

export default function ResearchReportPanel({ defaultMarket = 'NSE' }) {
  const [symbol, setSymbol] = useState('RELIANCE');
  const [market, setMarket] = useState(defaultMarket || 'NSE');
  const [horizon, setHorizon] = useState('1w');
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState('');
  const [error, setError] = useState('');

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!symbol.trim()) return;

    const token = localStorage.getItem('token');
    setLoading(true);
    setError('');
    setReport(null);

    try {
      const res = await fetch(
        `${API_BASE}/agents/report/${encodeURIComponent(symbol.trim().toUpperCase())}?market=${encodeURIComponent(market)}&horizon=${encodeURIComponent(horizon)}&format=json`,
        { headers: token ? { Authorization: `Bearer ${token}` } : {} }
      );
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || 'Failed to generate research report.');
      } else {
        setReport(data);
      }
    } catch {
      setError('Could not connect to backend server.');
    } finally {
      setLoading(false);
    }
  };

  const handleDownload = async (fmt) => {
    if (!symbol.trim()) return;
    const token = localStorage.getItem('token');
    setDownloading(fmt);
    setError('');

    try {
      const cleanSym = symbol.trim().toUpperCase();
      const res = await fetch(
        `${API_BASE}/agents/report/${encodeURIComponent(cleanSym)}?market=${encodeURIComponent(market)}&horizon=${encodeURIComponent(horizon)}&format=${fmt}`,
        { headers: token ? { Authorization: `Bearer ${token}` } : {} }
      );
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        setError(errData.detail || `Failed to download ${fmt.toUpperCase()} report.`);
        return;
      }

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${cleanSym}_research_report.${fmt === 'markdown' ? 'md' : 'pdf'}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError(`Error downloading ${fmt.toUpperCase()} file.`);
    } finally {
      setDownloading('');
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
    }}>
      <div style={{ borderBottom: '1px solid #e2e8f0', paddingBottom: '10px', marginBottom: '16px' }}>
        <h3 style={{ margin: 0, color: '#0f172a', fontSize: '18px' }}>
          AI-Powered Equity Research Report Generator (PDF / Markdown)
        </h3>
        <p style={{ margin: '4px 0 0', fontSize: '13px', color: '#64748b' }}>
          Combines all agents into one structured report clearly separating Factual Data, Calculated Metrics, and AI-Generated Interpretations.
        </p>
      </div>

      <form onSubmit={handleGenerate} style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', marginBottom: '16px' }}>
        <input
          type="text"
          value={symbol}
          onChange={(e) => setSymbol(e.target.value.toUpperCase())}
          placeholder="Ticker (e.g. RELIANCE, TCS, AAPL)"
          style={{
            width: '180px', padding: '8px 12px', fontSize: '14px',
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

        <button
          type="submit"
          disabled={loading}
          style={{
            backgroundColor: loading ? '#94a3b8' : '#0f172a',
            color: '#ffffff',
            border: 'none',
            padding: '8px 18px',
            borderRadius: '6px',
            fontWeight: '700',
            fontSize: '13px',
            cursor: loading ? 'not-allowed' : 'pointer',
          }}
        >
          {loading ? 'Generating Report...' : 'Preview Report'}
        </button>

        <button
          type="button"
          onClick={() => handleDownload('pdf')}
          disabled={downloading === 'pdf'}
          style={{
            backgroundColor: '#dc2626',
            color: '#ffffff',
            border: 'none',
            padding: '8px 14px',
            borderRadius: '6px',
            fontWeight: '600',
            fontSize: '13px',
            cursor: downloading === 'pdf' ? 'not-allowed' : 'pointer',
          }}
        >
          {downloading === 'pdf' ? 'Exporting PDF...' : 'Download PDF'}
        </button>

        <button
          type="button"
          onClick={() => handleDownload('markdown')}
          disabled={downloading === 'markdown'}
          style={{
            backgroundColor: '#2563eb',
            color: '#ffffff',
            border: 'none',
            padding: '8px 14px',
            borderRadius: '6px',
            fontWeight: '600',
            fontSize: '13px',
            cursor: downloading === 'markdown' ? 'not-allowed' : 'pointer',
          }}
        >
          {downloading === 'markdown' ? 'Exporting MD...' : 'Download Markdown'}
        </button>
      </form>

      {error && (
        <div style={{ padding: '10px 14px', borderRadius: '8px', backgroundColor: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: '13px', marginBottom: '14px' }}>
          {error}
        </div>
      )}

      {report && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Report Header */}
          <div style={{ padding: '14px', borderRadius: '10px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: '17px', fontWeight: '700', color: '#0f172a' }}>
              {report.metadata.report_title}
            </div>
            <div style={{ fontSize: '12px', color: '#64748b', marginTop: '4px' }}>
              Generated (UTC): {report.metadata.generated_at} • Overall Stance: <strong>{report.metadata.overall_stance}</strong>
            </div>
          </div>

          {/* 1. Company Overview */}
          <div style={{ padding: '14px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
            <h4 style={{ margin: '0 0 8px', fontSize: '14px', color: '#0f172a' }}>1. Company Overview</h4>
            <TypeTag type="factual" label="Factual Data" />
            <div style={{ fontSize: '13px', color: '#334155', marginBottom: '10px' }}>
              <strong>{report.company_overview.factual_data.company_name}</strong> ({report.company_overview.factual_data.ticker}) •{' '}
              {report.company_overview.factual_data.exchange} • Sector: {report.company_overview.factual_data.sector} •{' '}
              Price: <strong>{report.company_overview.factual_data.current_price}</strong> (as of {report.company_overview.factual_data.latest_price_date})
            </div>
            <TypeTag type="ai" label="AI-Generated Interpretation" />
            <div style={{ fontSize: '13px', color: '#334155', lineHeight: '1.5' }}>
              {report.company_overview.ai_interpretation}
            </div>
          </div>

          {/* 2 & 3. Fundamental + Technical */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' }}>
            <div style={{ padding: '14px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
              <h4 style={{ margin: '0 0 8px', fontSize: '14px', color: '#0f172a' }}>
                2. Fundamental Analysis ({report.fundamental_analysis.status})
              </h4>
              <TypeTag type="factual" label="Factual Data" />
              <div style={{ fontSize: '13px', color: '#334155', marginBottom: '8px' }}>
                P/E: <strong>{report.fundamental_analysis.factual_data.pe_ratio ?? 'N/A'}</strong> |{' '}
                ROE: <strong>{report.fundamental_analysis.factual_data.roe_pct ?? 'N/A'}%</strong> |{' '}
                Margin: <strong>{report.fundamental_analysis.factual_data.profit_margin_pct ?? 'N/A'}%</strong>
              </div>
              <TypeTag type="ai" label="AI-Generated Interpretation" />
              <div style={{ fontSize: '13px', color: '#334155' }}>
                {report.fundamental_analysis.ai_interpretation}
              </div>
            </div>

            <div style={{ padding: '14px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
              <h4 style={{ margin: '0 0 8px', fontSize: '14px', color: '#0f172a' }}>
                3. Technical & Forecast ({report.technical_analysis.status})
              </h4>
              <TypeTag type="calculated" label="Calculated Metrics" />
              <div style={{ fontSize: '13px', color: '#334155', marginBottom: '8px' }}>
                SMA-20: <strong>{report.technical_analysis.calculated_metrics.sma_20}</strong> |{' '}
                SMA-50: <strong>{report.technical_analysis.calculated_metrics.sma_50}</strong> |{' '}
                RSI-14: <strong>{report.technical_analysis.calculated_metrics.rsi_14 ?? 'N/A'}</strong> |{' '}
                Target: <strong>{report.technical_analysis.calculated_metrics.forecast_target_price}</strong> ({report.technical_analysis.calculated_metrics.expected_growth_pct ?? 'N/A'}%)
              </div>
              <TypeTag type="ai" label="AI-Generated Interpretation" />
              <div style={{ fontSize: '13px', color: '#334155' }}>
                {report.technical_analysis.ai_interpretation}
              </div>
            </div>
          </div>

          {/* 4 & 5. News + Risk */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' }}>
            <div style={{ padding: '14px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
              <h4 style={{ margin: '0 0 8px', fontSize: '14px', color: '#0f172a' }}>
                4. News & Sentiment ({report.news_and_sentiment.status})
              </h4>
              <TypeTag type="calculated" label="Calculated Metrics" />
              <div style={{ fontSize: '13px', color: '#334155', marginBottom: '8px' }}>
                Sentiment: <strong>{report.news_and_sentiment.calculated_metrics.overall_sentiment}</strong> (Score: {report.news_and_sentiment.calculated_metrics.sentiment_score ?? 'N/A'}) |{' '}
                Articles: <strong>{report.news_and_sentiment.calculated_metrics.total_articles}</strong>
              </div>
              <TypeTag type="ai" label="AI-Generated Interpretation" />
              <div style={{ fontSize: '13px', color: '#334155' }}>
                {report.news_and_sentiment.ai_interpretation}
              </div>
            </div>

            <div style={{ padding: '14px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
              <h4 style={{ margin: '0 0 8px', fontSize: '14px', color: '#0f172a' }}>
                5. Risk Assessment ({report.risk_assessment.status})
              </h4>
              <TypeTag type="calculated" label="Calculated Metrics" />
              <div style={{ fontSize: '13px', color: '#334155', marginBottom: '8px' }}>
                Risk: <strong>{report.risk_assessment.calculated_metrics.overall_risk_level} ({report.risk_assessment.calculated_metrics.risk_score ?? 'N/A'}/100)</strong> |{' '}
                Volatility: <strong>{report.risk_assessment.calculated_metrics.annualized_volatility_pct ?? 'N/A'}%</strong> |{' '}
                Max DD: <strong>{report.risk_assessment.calculated_metrics.max_drawdown_pct ?? 'N/A'}%</strong>
              </div>
              <div style={{ fontSize: '12px', color: '#475569' }}>
                <strong>Sector Risk:</strong> {report.risk_assessment.sector_risk}
              </div>
            </div>
          </div>

          {/* 6. Conflicting Findings */}
          <div style={{ padding: '12px 14px', borderRadius: '8px', backgroundColor: '#fffbeb', border: '1px solid #fcd34d' }}>
            <h4 style={{ margin: '0 0 6px', fontSize: '13px', color: '#92400e' }}>
              6. Conflicting Findings ({report.conflicting_findings.length})
            </h4>
            {report.conflicting_findings.length === 0 ? (
              <div style={{ fontSize: '12px', color: '#78350f' }}>No major cross-agent conflicts detected.</div>
            ) : (
              report.conflicting_findings.map((c, idx) => (
                <div key={idx} style={{ fontSize: '12px', color: '#78350f', marginBottom: '4px' }}>
                  <strong>[{c.severity}] {c.pair}:</strong> {c.detail}
                </div>
              ))
            )}
          </div>

          {/* 7. Supporting Sources */}
          <div style={{ padding: '12px 14px', borderRadius: '8px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <h4 style={{ margin: '0 0 6px', fontSize: '13px', color: '#1e293b' }}>
              7. Supporting Sources & Timestamps ({report.supporting_sources.length})
            </h4>
            <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '12px', color: '#334155', lineHeight: '1.6' }}>
              {report.supporting_sources.map((s, idx) => (
                <li key={idx}>
                  <a href={s.url} target="_blank" rel="noreferrer" style={{ color: '#2563eb', textDecoration: 'underline' }}>
                    {s.title}
                  </a>{' '}
                  — <em>{s.source}</em> ({s.timestamp})
                </li>
              ))}
            </ul>
          </div>

          {/* 8. Data Limitations & Uncertainty */}
          <div style={{ padding: '12px 14px', borderRadius: '8px', backgroundColor: '#f1f5f9', border: '1px solid #cbd5e1' }}>
            <h4 style={{ margin: '0 0 6px', fontSize: '13px', color: '#334155' }}>
              8. Data Limitations & Uncertainty
            </h4>
            <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '12px', color: '#475569', lineHeight: '1.5' }}>
              {report.limitations_and_uncertainty.map((lim, idx) => (
                <li key={idx}>{lim}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}