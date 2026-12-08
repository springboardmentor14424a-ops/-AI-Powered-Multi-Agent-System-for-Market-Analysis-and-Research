import { useState } from 'react';

function NewsSentimentPanel({ defaultMarket = 'NSE' }) {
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
        `http://127.0.0.1:8000/agents/news-sentiment/${encodeURIComponent(symbol.trim().toUpperCase())}?market=${encodeURIComponent(market)}`,
        { headers: { 'Authorization': `Bearer ${token}` } }
      );

      if (response.ok) {
        const data = await response.json();
        setResult(data);
      } else {
        const errData = await response.json();
        setError(errData.detail || 'Failed to analyze news sentiment.');
      }
    } catch (err) {
      setError('Error connecting to the server.');
    } finally {
      setLoading(false);
    }
  };

  const getSentimentStyle = (label) => {
    const l = (label || '').toLowerCase();
    if (l.includes('positive')) return { backgroundColor: '#dcfce7', color: '#166534' };
    if (l.includes('negative')) return { backgroundColor: '#fee2e2', color: '#b91c1c' };
    return { backgroundColor: '#f3f4f6', color: '#374151' };
  };

  return (
    <div style={{
      border: '1px solid #e5e7eb', borderRadius: '10px', padding: '20px',
      backgroundColor: '#ffffff', marginTop: '20px'
    }}>
      <h3 style={{ margin: '0 0 14px 0', color: '#111827', fontSize: '16px', borderBottom: '1px solid #e5e7eb', paddingBottom: '8px' }}>
        News & Sentiment Analysis Agent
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
            backgroundColor: '#2563eb', color: 'white', border: 'none',
            padding: '8px 18px', borderRadius: '6px', fontWeight: '600', cursor: 'pointer'
          }}
        >
          {loading ? 'Analyzing News...' : 'Analyze News'}
        </button>
      </form>

      {error && (
        <div style={{ backgroundColor: '#fef2f2', color: '#b91c1c', padding: '10px 14px', borderRadius: '6px', fontSize: '13px', marginBottom: '14px' }}>
          {error}
        </div>
      )}

      {result && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Summary Metrics */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '12px' }}>
            <div style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px' }}>
              <div style={{ fontSize: '12px', color: '#64748b' }}>Overall Sentiment</div>
              <div style={{ marginTop: '6px' }}>
                <span style={{ ...getSentimentStyle(result.overall_sentiment), padding: '3px 10px', borderRadius: '9999px', fontSize: '13px', fontWeight: '700' }}>
                  {result.overall_sentiment}
                </span>
              </div>
              <div style={{ fontSize: '12px', color: '#475569', marginTop: '6px' }}>
                Score: <strong>{result.sentiment_score}</strong>
              </div>
            </div>

            <div style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px' }}>
              <div style={{ fontSize: '12px', color: '#64748b' }}>Sentiment Breakdown</div>
              <div style={{ fontSize: '13px', marginTop: '6px', color: '#111827' }}>
                <span style={{ color: '#166534', fontWeight: '600' }}>+{result.sentiment_counts.positive} Pos</span> •{' '}
                <span style={{ color: '#b91c1c', fontWeight: '600' }}>-{result.sentiment_counts.negative} Neg</span> •{' '}
                <span style={{ color: '#4b5563', fontWeight: '600' }}>{result.sentiment_counts.neutral} Neu</span>
              </div>
              <div style={{ fontSize: '12px', color: '#64748b', marginTop: '4px' }}>
                Total Articles: {result.total_articles}
              </div>
            </div>

            <div style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px' }}>
              <div style={{ fontSize: '12px', color: '#64748b' }}>Risk & Uncertainty Flags</div>
              <div style={{ fontSize: '13px', fontWeight: '600', marginTop: '6px', color: result.conflicting_reports.has_conflict ? '#b45309' : '#065f46' }}>
                {result.conflicting_reports.has_conflict ? 'Conflicting Reports' : 'Consistent Coverage'}
              </div>
              <div style={{ fontSize: '12px', color: '#475569', marginTop: '4px' }}>
                Uncertain Articles: <strong>{result.uncertain_reports_count}</strong>
              </div>
            </div>
          </div>

          {/* Conflict Alert Banner */}
          {result.conflicting_reports.has_conflict && (
            <div style={{ backgroundColor: '#fffbeb', border: '1px solid #fde68a', color: '#92400e', padding: '10px 14px', borderRadius: '6px', fontSize: '13px' }}>
              <strong>Conflict Notice:</strong> {result.conflicting_reports.note}
            </div>
          )}

          {/* Event Breakdown Tags */}
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
            <span style={{ fontSize: '12px', fontWeight: '600', color: '#374151' }}>Detected Events:</span>
            {Object.entries(result.event_breakdown).map(([evt, count]) => (
              <span key={evt} style={{ backgroundColor: '#eff6ff', color: '#1d4ed8', padding: '3px 10px', borderRadius: '9999px', fontSize: '12px', fontWeight: '600' }}>
                {evt} ({count})
              </span>
            ))}
          </div>

          {/* Articles List */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            {result.articles.map((art, idx) => (
              <div key={idx} style={{ border: '1px solid #e5e7eb', borderRadius: '8px', padding: '14px', backgroundColor: '#fafafa' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '10px', flexWrap: 'wrap' }}>
                  <div style={{ fontWeight: '700', fontSize: '14px', color: '#111827', flex: 1 }}>
                    {art.url ? (
                      <a href={art.url} target="_blank" rel="noopener noreferrer" style={{ color: '#1d4ed8', textDecoration: 'none' }}>
                        {art.title} ↗
                      </a>
                    ) : art.title}
                  </div>
                  <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                    <span style={{ ...getSentimentStyle(art.sentiment), padding: '2px 8px', borderRadius: '12px', fontSize: '11px', fontWeight: '700', textTransform: 'uppercase' }}>
                      {art.sentiment} ({Math.round(art.confidence * 100)}%)
                    </span>
                    <span style={{ backgroundColor: '#e0e7ff', color: '#3730a3', padding: '2px 8px', borderRadius: '12px', fontSize: '11px', fontWeight: '600' }}>
                      {art.event_type}
                    </span>
                    {art.is_uncertain && (
                      <span style={{ backgroundColor: '#fef3c7', color: '#92400e', padding: '2px 8px', borderRadius: '12px', fontSize: '11px', fontWeight: '600' }}>
                        Uncertain
                      </span>
                    )}
                  </div>
                </div>

                <div style={{ fontSize: '12px', color: '#6b7280', marginTop: '4px' }}>
                  {art.source} • {art.content_type} • {art.published_at ? new Date(art.published_at).toLocaleString() : 'Date N/A'}
                </div>

                {art.summary && art.summary !== art.title && (
                  <p style={{ fontSize: '13px', color: '#374151', margin: '8px 0 6px 0', lineHeight: '1.45' }}>
                    {art.summary}
                  </p>
                )}

                <div style={{ fontSize: '12px', color: '#1f2937', backgroundColor: '#f1f5f9', padding: '6px 10px', borderRadius: '6px', marginTop: '6px' }}>
                  <strong>Investor Impact:</strong> {art.investor_impact}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default NewsSentimentPanel;