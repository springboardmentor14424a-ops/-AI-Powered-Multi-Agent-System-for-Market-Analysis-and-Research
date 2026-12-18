import React, { useState } from 'react';
import {
  ResponsiveContainer, ComposedChart, LineChart, BarChart,
  Line, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, Cell,
} from 'recharts';

import {
  FileText, Download, Send, Sparkles, ShieldAlert,
  AlertTriangle, CheckCircle2, RefreshCw, MessageSquare, Database,
} from 'lucide-react';

const el = React.createElement;

const colors = {
  panel: '#FFFFFF', subPanel: '#F7F9FC', border: '#E3EAF3',
  text: '#17345D', muted: '#61748F', subtle: '#91A1B7',
  primary: '#2167E8', primarySoft: '#EAF2FF',
  green: '#16845B', greenSoft: '#DCFCE7', greenBorder: '#86EFAC',
  amber: '#B45309', amberSoft: '#FEF3C7', amberBorder: '#FCD34D',
  red: '#B91C1C', redSoft: '#FEE2E2', redBorder: '#FCA5A5',
};

const cardStyle = {
  background: colors.panel, border: '1px solid #E3EAF3',
  borderRadius: '16px', padding: '22px',
  boxShadow: '0 4px 18px rgba(35,75,130,0.035)',
};

const sectionTitleStyle = {
  display: 'flex', alignItems: 'center', gap: '9px',
  fontSize: '14px', fontWeight: 800, color: colors.text,
  margin: '0 0 14px', letterSpacing: '0.2px',
};

function getBadgeTone(label) {
  const s = String(label || '').toLowerCase();
  if (s.includes('bullish') || s.includes('upward') || s.includes('highly') || s.includes('positive') || s.includes('low risk')) {
    return { bg: colors.greenSoft, color: '#15803D', border: colors.greenBorder };
  }
  if (s.includes('bearish') || s.includes('downward') || s.includes('not / low') || s.includes('negative') || s.includes('high risk') || s.includes('conflict')) {
    return { bg: colors.redSoft, color: colors.red, border: colors.redBorder };
  }
  return { bg: colors.amberSoft, color: colors.amber, border: colors.amberBorder };
}
export default function SupervisorReport({ data, loading, error, onRefresh, token }) {
  const [question, setQuestion] = useState('');
  const [qaHistory, setQaHistory] = useState([]);
  const [qaLoading, setQaLoading] = useState(false);
  const [pdfDownloading, setPdfDownloading] = useState(false);

  async function handleDownloadPdf() {
    if (!data) return;
    setPdfDownloading(true);
    try {
      const resp = await fetch('http://localhost:8000/api/report/pdf', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: 'Bearer ' + token } : {}),
        },
        body: JSON.stringify({ ...data, raw_agents: undefined }),
      });
      if (!resp.ok) throw new Error('PDF generation failed.');
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = (data.ticker || 'STOCK') + '_Research_Report.pdf';
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      alert(e.message || 'Unable to download PDF report.');
    } finally {
      setPdfDownloading(false);
    }
  }

  async function handleAskQuestion(e) {
    if (e) e.preventDefault();
    const qText = question.trim();
    if (!qText || !data || qaLoading) return;
    setQaLoading(true);
    setQuestion('');
    try {
      const resp = await fetch('http://localhost:8000/api/report/ask', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: 'Bearer ' + token } : {}),
        },
        body: JSON.stringify({ question: qText, report: data }),
      });
      if (!resp.ok) throw new Error('Server returned ' + resp.status);
      const ansData = await resp.json();
      setQaHistory(prev => Array(
        { q: qText, a: ansData.answer || ansData.detail || 'No answer returned.', agents: ansData.agents_consulted || [] },
        ...prev
      ));
    } catch (err) {
      setQaHistory(prev => Array({ q: qText, a: 'Error querying supervisor: ' + err.message, agents: [] }, ...prev));
    } finally {
      setQaLoading(false);
    }
  }

  if (loading) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '56px 24px' } },
      el('div', { style: { fontSize: '15px', fontWeight: 800, color: colors.text } }, 'LangGraph Supervisor Orchestrating All 4 Specialist Agents...'),
      el('p', { style: { color: colors.muted, fontSize: '13px', marginTop: '8px' } }, 'Synthesizing Fundamental, Technical, News & Sentiment, and Risk agents and saving report to PostgreSQL.')
    );
  }
  if (error) {
    return el('div', { style: { ...cardStyle, background: colors.redSoft, borderColor: colors.redBorder, color: colors.red } },
      el('strong', null, 'Supervisor Synthesis Error: '), error
    );
  }
  if (!data) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '52px 24px' } },
      el(FileText, { size: 28, color: colors.primary, style: { marginBottom: '12px' } }),
      el('h3', { style: { margin: '0 0 8px', color: colors.text, fontSize: '16px' } }, 'No Stock Selected for Multi-Agent Report'),
      el('p', { style: { margin: 0, color: colors.muted, fontSize: '13px' } }, 'Search for any stock in Market Search first, then open AI Research Report.')
    );
  }

  const stanceTone = getBadgeTone(data.consensus_stance);
  const agentCards = data.agent_cards || [];

  const headerSection = el('section', { style: { ...cardStyle, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' } },
    el('div', null,
      el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '1.4px', color: colors.primary, textTransform: 'uppercase', marginBottom: '6px' } }, 'MODULE 7 • LANGGRAPH MULTI-AGENT SUPERVISOR'),
      el('h2', { style: { margin: 0, fontSize: '22px', fontWeight: 900, color: colors.text } },
        data.company_name || data.ticker, ' ',
        el('span', { style: { color: colors.primary, fontSize: '16px' } }, '(' + data.ticker + ')')
      ),
      el('div', { style: { display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap', marginTop: '8px' } },
        el('span', { style: { padding: '4px 10px', borderRadius: '7px', background: stanceTone.bg, color: stanceTone.color, border: '1px solid ' + stanceTone.border, fontSize: '11.5px', fontWeight: 800 } }, data.consensus_stance),
        data.report_id ? el('span', { style: { display: 'inline-flex', alignItems: 'center', gap: '5px', fontSize: '11.5px', color: colors.green, fontWeight: 700 } }, el(Database, { size: 13 }), ' Saved to PostgreSQL (Report #' + data.report_id + ')') : null
      )
    ),
    el('div', { style: { display: 'flex', gap: '10px', flexWrap: 'wrap' } },
      onRefresh ? el('button', { type: 'button', onClick: () => onRefresh(), style: { display: 'inline-flex', alignItems: 'center', gap: '6px', padding: '10px 14px', borderRadius: '10px', border: '1px solid #E3EAF3', background: colors.panel, color: colors.primary, fontSize: '12px', fontWeight: 700, cursor: 'pointer' } },
        el(RefreshCw, { size: 13 }), ' Re-Run Graph'
      ) : null,
      el('button', { type: 'button', onClick: handleDownloadPdf, disabled: pdfDownloading, style: { display: 'inline-flex', alignItems: 'center', gap: '7px', padding: '10px 16px', borderRadius: '10px', border: 'none', background: colors.primary, color: '#FFFFFF', fontSize: '12px', fontWeight: 800, cursor: 'pointer' } },
        el(Download, { size: 14 }), pdfDownloading ? 'Generating PDF...' : 'Download PDF Report'
      )
    )
  );
  const executiveCard = el('section', { style: { ...cardStyle, background: 'linear-gradient(180deg, #F7FAFF 0%, #FFFFFF 100%)', borderColor: '#CFE0FA' } },
    el('h3', { style: sectionTitleStyle }, el(Sparkles, { size: 17, color: colors.primary }), ' SUPERVISOR EXECUTIVE SYNTHESIS'),
    el('p', { style: { margin: 0, fontSize: '13.5px', color: colors.text, lineHeight: 1.65, fontWeight: 500 } }, data.executive_summary),
    (data.conflicts || []).length > 0 ? el('div', { style: { marginTop: '14px', display: 'flex', flexDirection: 'column', gap: '8px' } },
      data.conflicts.map((c, idx) =>
        el('div', { key: idx, style: { display: 'flex', alignItems: 'center', gap: '8px', padding: '10px 14px', borderRadius: '10px', background: colors.redSoft, border: '1px solid #FCA5A5', color: colors.red, fontSize: '12.5px', fontWeight: 700 } },
          el(AlertTriangle, { size: 15 }), c
        )
      )
    ) : null
  );

  const fourAgentsGrid = el('section', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '16px' } },
    agentCards.map((card, idx) => {
      const tone = getBadgeTone(card.verdict);
      return el('div', { key: idx, style: cardStyle },
        el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' } },
          el('span', { style: { fontSize: '11px', fontWeight: 800, color: colors.muted, textTransform: 'uppercase' } }, card.agent),
          el('span', { style: { padding: '3px 8px', borderRadius: '6px', background: tone.bg, color: tone.color, fontSize: '11px', fontWeight: 800 } }, card.confidence_pct + '% Conf.')
        ),
        el('div', { style: { fontSize: '16px', fontWeight: 900, color: tone.color, marginBottom: '6px' } }, card.verdict),
        el('div', { style: { fontSize: '11.5px', fontWeight: 700, color: colors.primary, marginBottom: '8px' } }, card.key_metric),
        el('p', { style: { margin: 0, fontSize: '12.5px', color: colors.muted, lineHeight: 1.55 } }, card.summary)
      );
    })
  );

  const presetQuestions = Array(
    'Why do the agents agree or disagree on ' + data.ticker + '?',
    'What is the 1-month price outlook and RSI momentum?',
    'How strong are profitability, margins, and debt levels?',
    'What are the key risks, drawdown, and news catalysts?'
  );

  const qaSection = el('section', { style: cardStyle },
    el('h3', { style: sectionTitleStyle }, el(MessageSquare, { size: 17, color: colors.primary }), ' ASK THE MULTI-AGENT SUPERVISOR ABOUT ' + data.ticker),
    el('p', { style: { margin: '0 0 12px', fontSize: '12.5px', color: colors.muted } },
      'Ask any question about fundamentals, price targets, news sentiment, or risks—answered directly from all four specialist agents.'
    ),
    el('div', { style: { display: 'flex', gap: '7px', flexWrap: 'wrap', marginBottom: '14px' } },
      presetQuestions.map((pq, i) =>
        el('button', {
          key: i, type: 'button', onClick: () => setQuestion(pq),
          style: { padding: '6px 11px', borderRadius: '8px', border: '1px solid #E3EAF3', background: colors.subPanel, color: colors.primary, fontSize: '11.5px', fontWeight: 700, cursor: 'pointer' }
        }, pq)
      )
    ),
    el('form', { onSubmit: handleAskQuestion, style: { display: 'flex', gap: '10px', flexWrap: 'wrap', marginBottom: qaHistory.length > 0 ? '18px' : '0' } },
      el('input', {
        type: 'text',
        value: question,
        onChange: e => setQuestion(e.target.value),
        placeholder: 'Ask anything about ' + data.ticker + ' (e.g., Should I worry about volatility or debt?)',
        style: { flex: '1 1 280px', padding: '12px 14px', borderRadius: '10px', border: '1px solid #CFE0FA', background: colors.subPanel, color: colors.text, fontSize: '13px', outline: 'none' }
      }),
      el('button', {
        type: 'submit', disabled: qaLoading || !question.trim(),
        style: { display: 'inline-flex', alignItems: 'center', gap: '7px', padding: '12px 18px', borderRadius: '10px', border: 'none', background: colors.primary, color: '#FFFFFF', fontSize: '12.5px', fontWeight: 800, cursor: 'pointer', opacity: qaLoading || !question.trim() ? 0.65 : 1 }
      }, el(Send, { size: 14 }), qaLoading ? 'Synthesizing...' : 'Ask Agents')
    ),
    qaHistory.length > 0 ? el('div', { style: { display: 'flex', flexDirection: 'column', gap: '12px' } },
      qaHistory.map((item, idx) =>
        el('div', { key: idx, style: { padding: '14px 16px', borderRadius: '12px', background: colors.subPanel, border: '1px solid #E3EAF3' } },
          el('div', { style: { fontSize: '13px', fontWeight: 800, color: colors.primary, marginBottom: '6px' } }, 'Q: ' + item.q),
          el('div', { style: { fontSize: '13px', color: colors.text, lineHeight: 1.6, whiteSpace: 'pre-line' } }, item.a),
          item.agents.length > 0 ? el('div', { style: { marginTop: '8px', display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap', fontSize: '11px', color: colors.green, fontWeight: 700 } },
            el(CheckCircle2, { size: 13 }), 'Sources: ' + item.agents.join(' • ')
          ) : null
        )
      )
    ) : null
  );

  const disclaimerBox = el('div', { style: { display: 'flex', alignItems: 'center', gap: '10px', padding: '14px 18px', borderRadius: '12px', background: '#FEF3C7', border: '1px solid #FCD34D', color: '#92400E', fontSize: '12.5px', fontWeight: 600 } },
    el(ShieldAlert, { size: 17 }),
    data.disclaimer
  );

  function renderSectionChart(sec) {
  const cdata = sec.chart_data || [];
  if (!cdata.length) return null;
  if (sec.chart_type === 'technical_forecast') {
    return el('div', { style: { width: '100%', height: 220, marginBottom: '14px' } },
      el(ResponsiveContainer, null,
        el(ComposedChart, { data: cdata },
          el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
          el(XAxis, { dataKey: 'date', tick: { fontSize: 10, fill: colors.muted }, minTickGap: 18 }),
          el(YAxis, { domain: Array('auto', 'auto'), tick: { fontSize: 10.5, fill: colors.muted } }),
          el(Tooltip, null), el(Legend, { wrapperStyle: { fontSize: '11px' } }),
          el(Line, { type: 'monotone', dataKey: 'close', name: 'Close', stroke: '#17345D', strokeWidth: 2, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'sma20', name: 'SMA 20', stroke: '#2167E8', strokeWidth: 1.5, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'predictedPrice', name: '1W–1M ML Forecast', stroke: '#DC2626', strokeWidth: 2.3, strokeDasharray: '5 4', dot: false })
        )
      )
    );
  }
  if (sec.chart_type === 'sentiment_polarity') {
    return el('div', { style: { width: '100%', height: 190, marginBottom: '14px' } },
      el(ResponsiveContainer, null,
        el(BarChart, { data: cdata },
          el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
          el(XAxis, { dataKey: 'name', tick: { fontSize: 11, fill: colors.muted } }),
          el(YAxis, { allowDecimals: false, tick: { fontSize: 10.5, fill: colors.muted } }),
          el(Tooltip, null),
          el(Bar, { dataKey: 'count', name: 'Articles' },
            cdata.map((entry, i) => el(Cell, { key: i, fill: entry.name === 'Positive' ? '#16845B' : entry.name === 'Negative' ? '#DC4C55' : '#D97706' }))
          )
        )
      )
    );
  }
  if (sec.chart_type === 'risk_scenarios') {
    return el('div', { style: { width: '100%', height: 220, marginBottom: '14px' } },
      el(ResponsiveContainer, null,
        el(LineChart, { data: cdata },
          el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
          el(XAxis, { dataKey: 'date', tick: { fontSize: 10, fill: colors.muted }, minTickGap: 18 }),
          el(YAxis, { domain: Array('auto', 'auto'), tick: { fontSize: 10.5, fill: colors.muted } }),
          el(Tooltip, null), el(Legend, { wrapperStyle: { fontSize: '11px' } }),
          el(Line, { type: 'monotone', dataKey: 'upturn', name: 'Upturn (Bull)', stroke: '#16845B', strokeWidth: 2, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'oscillating', name: 'Oscillating', stroke: '#D97706', strokeWidth: 1.8, strokeDasharray: '5 4', dot: false }),
          el(Line, { type: 'monotone', dataKey: 'downturn', name: 'Downturn (Bear)', stroke: '#DC4C55', strokeWidth: 2, dot: false })
        )
      )
    );
  }
  return null;
}

const detailedSectionsBlock = (data.detailed_sections || []).map((sec, sIdx) => {
  const secTone = getBadgeTone(sec.verdict);
  return el('section', { key: sIdx, style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '14px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, sec.title),
      el('span', { style: { padding: '4px 10px', borderRadius: '7px', background: secTone.bg, color: secTone.color, border: '1px solid ' + secTone.border, fontSize: '11.5px', fontWeight: 800 } }, sec.verdict)
    ),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '10px', marginBottom: '14px' } },
      (sec.metrics || []).map((mt, mIdx) =>
        el('div', { key: mIdx, style: { padding: '9px 12px', background: colors.subPanel, borderRadius: '9px', border: '1px solid #E3EAF3' } },
          el('div', { style: { fontSize: '10px', fontWeight: 700, color: colors.muted, textTransform: 'uppercase' } }, mt.label),
          el('div', { style: { fontSize: '13.5px', fontWeight: 800, color: colors.text, marginTop: '3px' } }, mt.value)
        )
      )
    ),
    renderSectionChart(sec),
    el('div', { style: { display: 'flex', flexDirection: 'column', gap: '7px' } },
      (sec.bullets || []).map((b, bIdx) =>
        el('div', { key: bIdx, style: { padding: '9px 12px', background: colors.subPanel, borderRadius: '8px', fontSize: '12.5px', color: colors.muted, lineHeight: 1.55 } }, '• ' + b)
      )
    )
  );
});


  return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '22px' } },
    headerSection,
    executiveCard,
    fourAgentsGrid,
    ...detailedSectionsBlock,
    qaSection,
    disclaimerBox
  );
}
